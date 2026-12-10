"""Plan Runner: orchestrate human-authored plans through Claude Code headless."""
import argparse
import datetime
import json
import os
import re
import subprocess
import sys
import time
import urllib.request
from dataclasses import dataclass

DONE_MARKER = "===PLAN_DONE==="
FAIL_MARKER = "===PLAN_FAILED==="
DEFAULT_MAX_RETRIES = 3
BACKOFF_SECONDS = [5, 30, 120]
REQUIRED_SECTIONS = ["## 背景 / 目标", "## 具体改动点", "## 验收标准", "## 执行摘要"]
_FNAME_RE = re.compile(r"^(\d{2,})-(.+)\.md$")
# 「具体改动点」里带稳定编号的步骤：行首（可缩进）的 - [N] ...
_STEP_RE = re.compile(r"^\s*-\s*\[(\d+)\]\s*(.+)$")
# claude 每完成并自检一个步骤后单独打印的标记：===STEP_DONE:N===
_STEP_DONE_RE = re.compile(r"===STEP_DONE:(\d+)===")


@dataclass
class Plan:
    seq: str
    slug: str
    path: str
    plan_id: str
    title: str
    depends_on: list
    max_retries: int
    body: str


def _split_frontmatter(text):
    """Return (frontmatter_str, body_str). Frontmatter is between leading '---' lines."""
    if not text.startswith("---"):
        return "", text
    parts = text.split("---", 2)
    if len(parts) < 3:
        return "", text
    return parts[1], parts[2].lstrip("\n")


def _parse_frontmatter(fm):
    """Minimal YAML-subset parser: 'key: value' and 'key: [a, b]'."""
    data = {}
    for line in fm.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or ":" not in line:
            continue
        key, _, val = line.partition(":")
        key, val = key.strip(), val.strip()
        if val.startswith("[") and val.endswith("]"):
            inner = val[1:-1].strip()
            items = [x.strip().strip('"').strip("'") for x in inner.split(",") if x.strip()]
            data[key] = items if inner else []
        else:
            data[key] = val.strip('"').strip("'")
    return data


def parse_plan(path):
    text = open(path, encoding="utf-8").read()
    fm_str, body = _split_frontmatter(text)
    fm = _parse_frontmatter(fm_str)
    fname = os.path.basename(path)
    m = _FNAME_RE.match(fname)
    seq, slug = (m.group(1), m.group(2)) if m else ("", fname)
    return Plan(
        seq=seq,
        slug=slug,
        path=path,
        plan_id=fm.get("id", ""),
        title=fm.get("title", ""),
        depends_on=fm.get("depends_on", []),
        max_retries=int(fm["max_retries"]) if "max_retries" in fm else DEFAULT_MAX_RETRIES,
        body=body,
    )


def parse_steps(body):
    """从「## 具体改动点」段解析带编号的步骤，返回 [(num, text), ...]（按出现顺序）。

    只识别行首形如 `- [N] 描述` 的行。没有任何编号步骤的旧式 plan 返回 []，
    调用方据此退化为「整体重跑」行为，无需迁移。
    """
    heading = "## 具体改动点"
    idx = body.find(heading)
    if idx == -1:
        return []
    rest = body[idx + len(heading):]
    # 截到下一个二级标题为止
    nxt = rest.find("\n## ")
    section = rest[:nxt] if nxt != -1 else rest
    steps = []
    for line in section.splitlines():
        m = _STEP_RE.match(line)
        if m:
            steps.append((int(m.group(1)), m.group(2).strip()))
    return steps


def parse_done_steps(stdout):
    """从 claude 输出中解析所有 ===STEP_DONE:N=== 标记，返回去重升序的步骤号列表。"""
    nums = {int(m) for m in _STEP_DONE_RE.findall(stdout)}
    return sorted(nums)


def _seq_key(p):
    """按序号数值排序（避免字符串排序把 "100" 排到 "99" 前面）。无序号者垫底。"""
    return (int(p.seq) if p.seq.isdigit() else 10**9, p.slug)


def discover_plans(plans_dir):
    out = []
    for name in os.listdir(plans_dir):
        if name.startswith("_") or not name.endswith(".md"):
            continue
        out.append(parse_plan(os.path.join(plans_dir, name)))
    return sorted(out, key=_seq_key)


def lint_plans(plans):
    errors = []
    known_ids = {p.plan_id for p in plans}
    for p in plans:
        where = os.path.basename(p.path)
        if not p.plan_id:
            errors.append(f"{where}: frontmatter 缺少 id")
        if not p.title:
            errors.append(f"{where}: frontmatter 缺少 title")
        if not isinstance(p.depends_on, list):
            errors.append(f"{where}: depends_on 必须是列表")
        for section in REQUIRED_SECTIONS:
            if section not in p.body:
                errors.append(f"{where}: 正文缺少必需段落 '{section}'")
        for dep in (p.depends_on if isinstance(p.depends_on, list) else []):
            if dep not in known_ids:
                errors.append(f"{where}: depends_on 指向不存在的 plan '{dep}'")
        nums = [n for n, _ in parse_steps(p.body)]
        dup = {n for n in nums if nums.count(n) > 1}
        if dup:
            errors.append(f"{where}: 步骤编号重复 {sorted(dup)}（[N] 需唯一）")
    return errors


def judge_result(exit_code, stdout):
    if exit_code != 0:
        return False, f"claude 退出码非 0（{exit_code}）"
    if DONE_MARKER not in stdout:
        return False, "未检测到完成标记 ===PLAN_DONE==="
    return True, "成功"


def extract_summary(stdout):
    lines = stdout.splitlines()
    kept = []
    for line in lines:
        if line.strip() in (DONE_MARKER, FAIL_MARKER):
            break
        if _STEP_DONE_RE.search(line):  # 步骤标记行不进摘要
            continue
        kept.append(line)
    return "\n".join(kept).strip()


def load_state(state_path):
    if not os.path.exists(state_path):
        return {}
    with open(state_path, encoding="utf-8") as fh:
        return json.load(fh)


def load_completed(plans_dir):
    """读 plans/completed.txt，返回已完成 plan_id 集合（跨分支共享的稳定事实）。

    与 .state.json（运行时高频、gitignore）不同，此文件入 git、随分支流转：
    别的分支跑完某 plan 后把其 plan_id 追加到此清单并 commit，其它分支拉到后
    planner 即视其为 done、不再重跑。每行一个 id，# 起注释，空行忽略；
    文件不存在时返回空集合（退化为纯 .state.json 行为）。
    """
    path = os.path.join(plans_dir, "completed.txt")
    if not os.path.exists(path):
        return set()
    ids = set()
    for line in open(path, encoding="utf-8"):
        line = line.split("#", 1)[0].strip()
        if line:
            ids.add(line)
    return ids


def save_state(state_path, state):
    os.makedirs(os.path.dirname(state_path) or ".", exist_ok=True)
    with open(state_path, "w", encoding="utf-8") as fh:
        json.dump(state, fh, ensure_ascii=False, indent=2)


def _blank_entry():
    return {"status": "pending", "attempts": 0, "started_at": None,
            "finished_at": None, "last_log": None, "last_error": None,
            "done_steps": []}


def init_state(plans, state, completed_ids=frozenset()):
    """用磁盘上发现的 plans 归一化 state，并叠加 completed.txt 的共享完成事实。

    completed_ids 里的 plan_id 无条件置为 done（优先级最高）：即便本地 .state.json
    把它标成 pending/running（如换分支后运行时状态没跟过来），也会被覆盖为 done，
    从而不再重跑。清单只单向「标完成」，想重跑某 plan 从 completed.txt 删行即可。
    """
    state = dict(state)
    for p in plans:
        if p.plan_id not in state:
            state[p.plan_id] = _blank_entry()
        entry = state[p.plan_id]
        entry.setdefault("done_steps", [])  # 兼容旧 state 文件
        if p.plan_id in completed_ids:
            # 共享清单说完成 → 强制 done，覆盖本地任何中间态
            entry["status"] = "done"
        elif entry.get("status") == "running":
            # 上次被打断：重置为 pending 重跑，但保留 done_steps 以便续跑跳过已完成步骤
            entry["status"] = "pending"
    return state


def select_next(plans, state):
    for p in sorted(plans, key=_seq_key):
        st = state.get(p.plan_id, {}).get("status", "pending")
        if st not in ("pending", "failed"):
            continue
        deps_done = all(state.get(d, {}).get("status") == "done" for d in p.depends_on)
        if deps_done:
            return p
    return None


def feishu_send(text, webhook_url):
    if not webhook_url:
        print("[feishu] 未配置 FEISHU_WEBHOOK_URL，跳过通知")
        return False
    payload = json.dumps({"msg_type": "text", "content": {"text": text}}).encode("utf-8")
    req = urllib.request.Request(
        webhook_url, data=payload, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            resp.read()
        return True
    except Exception as exc:  # 通知是旁路，任何失败都不应中断主流程
        print(f"[feishu] 通知发送失败（已忽略）：{exc}")
        return False


_CONTRACT = (
    "\n\n---\n"
    "你正在以无人值守方式执行上面这个 plan。请完整实现 plan 的「具体改动点」，"
    "并严格按「验收标准」自检（运行其中列出的测试 / 命令）。\n"
    "完成后，把你做了什么、改了哪些文件、验收结果，简要写进一段「执行摘要」。\n"
    f"若全部完成且验收通过，在输出的最后单独占一行打印：{DONE_MARKER}\n"
    f"若未能完成或验收不通过，单独占一行打印：{FAIL_MARKER}，并说明原因。\n"
)

# 当「具体改动点」是带 [N] 编号的步骤时，追加步骤级打标协议（支持断点续传）
_STEP_CONTRACT = (
    "\n上面的「具体改动点」是带编号的步骤。每完成并自检通过一个步骤，"
    "请立刻单独占一行打印：===STEP_DONE:N===（N 为该步骤编号）。\n"
    "若某步骤标注了验收命令，必须先运行它通过、再打印该步骤的 STEP_DONE 标记。\n"
    "这样即使执行被中途打断，已完成的步骤也能被记录、下次不必重做。\n"
)


def build_prompt(plan, done_summaries, done_steps=None, all_steps=None):
    """拼接交给 claude 的 prompt。

    done_steps / all_steps 用于步骤级断点续传的三态注入：
    - 全新执行（done_steps 为空）：照常执行全部步骤。
    - 部分完成（done_steps ⊂ all_steps）：提示已完成步骤，先核对产物再从下一步继续。
    - 全部步骤已完成但仍被重新调度（验收未过）：软化对 done_steps 的信任，允许重做任意步骤。
    """
    done_steps = sorted(done_steps or [])
    all_nums = [n for n, _ in (all_steps or [])]
    parts = []
    if done_summaries:
        parts.append("## 已完成 plan 的执行摘要（上下文）")
        for pid, summary in done_summaries:
            parts.append(f"### {pid}\n{summary}")
        parts.append("---")
    parts.append(plan.body)

    if all_nums and done_steps:
        done_set = set(done_steps)
        if done_set >= set(all_nums):
            # 全部步骤上轮都标记完成，但 plan 仍被重新调度 → 验收没过，怀疑某步其实有问题
            parts.append(
                "\n---\n## 续跑提示（重要）\n"
                f"上次执行已为全部步骤打过完成标记（{done_steps}），但 plan 整体验收未通过、"
                "因此被重新调度。这说明某个「已完成」步骤可能其实有问题。\n"
                "请重新跑「验收标准」定位失败点，必要时**重做任意步骤**（不要盲目信任之前的完成标记），"
                "修复后按协议重新打对应步骤的 STEP_DONE 标记。\n"
            )
        else:
            remaining = [n for n in all_nums if n not in done_set]
            parts.append(
                "\n---\n## 续跑提示\n"
                f"步骤 {done_steps} 在上次执行中已完成。请先快速核对它们的产物是否存在且连贯"
                "（读相关文件 / grep），**缺失或明显损坏就补做**，否则不要重做。\n"
                f"然后从剩余步骤继续：{remaining}。每完成一步照常打印 ===STEP_DONE:N=== 标记。\n"
            )

    parts.append(_CONTRACT)
    if all_nums:
        parts.append(_STEP_CONTRACT)
    return "\n".join(parts)


def write_back_summary(plan_path, summary):
    text = open(plan_path, encoding="utf-8").read()
    heading = "## 执行摘要"
    idx = text.find(heading)
    if idx == -1:
        text = text.rstrip() + f"\n\n{heading}\n{summary}\n"
    else:
        text = text[: idx + len(heading)] + "\n" + summary + "\n"
    with open(plan_path, "w", encoding="utf-8") as fh:
        fh.write(text)


def run_claude(prompt, log_path, claude_bin="claude"):
    os.makedirs(os.path.dirname(log_path) or ".", exist_ok=True)
    argv = [claude_bin, "-p", "--permission-mode", "bypassPermissions"]
    proc = subprocess.run(
        argv,
        input=prompt,
        capture_output=True,
        text=True,
    )
    stdout = (proc.stdout or "") + (("\n[stderr]\n" + proc.stderr) if proc.stderr else "")
    with open(log_path, "w", encoding="utf-8") as fh:
        fh.write(stdout)
    return proc.returncode, stdout


def backoff_delay(attempt):
    return BACKOFF_SECONDS[min(attempt, len(BACKOFF_SECONDS) - 1)]


def _now_iso():
    return datetime.datetime.now().isoformat(timespec="seconds")


def _say(msg):
    """本地控制台打印（带时间戳，立即 flush），与飞书通知并行，便于盯实时进度。"""
    print(f"[{_now_iso()}] {msg}", flush=True)


def _format_run_report(completed, total):
    """生成「本次运行完成情况」报告文本（多行）。

    completed 是本次 run_pipeline 调用内新完成的 plan 列表（不含本次启动前就已 done 的），
    每项含 pos / plan_id / title / elapsed / steps，便于一眼看清这趟实现了哪些 plan、各自情况。
    """
    if not completed:
        return "📋 本次运行未新完成任何 plan。"
    lines = [f"📋 本次运行完成 {len(completed)} 个 plan："]
    for c in completed:
        line = f"  ✓ [Plan {c['pos']}] {c['plan_id']} — {c['title']}（用时 {c['elapsed']}s）"
        if c.get("steps"):
            line += f"，步骤 {c['steps']}"
        lines.append(line)
    return "\n".join(lines)


def _done_summaries(plans, state):
    """(plan_id, summary) for plans already done, in seq order. Summary read from file."""
    out = []
    for p in sorted(plans, key=_seq_key):
        if state.get(p.plan_id, {}).get("status") == "done":
            parsed = parse_plan(p.path)
            idx = parsed.body.find("## 执行摘要")
            summary = parsed.body[idx + len("## 执行摘要"):].strip() if idx != -1 else ""
            out.append((p.plan_id, summary))
    return out


def run_pipeline(plans_dir, *, webhook_url=None, claude_bin="claude",
                 runner=None, sleeper=None, notifier=None):
    runner = runner or run_claude
    sleeper = sleeper or time.sleep
    notifier = notifier or feishu_send
    state_path = os.path.join(plans_dir, ".state.json")
    logs_dir = os.path.join(plans_dir, "logs")

    plans = discover_plans(plans_dir)
    errs = lint_plans(plans)
    if errs:
        print("Plan lint 失败：")
        for e in errs:
            print("  -", e)
        return 2

    total = len(plans)
    completed_ids = load_completed(plans_dir)
    state = init_state(plans, load_state(state_path), completed_ids)
    save_state(state_path, state)

    done_at_start = sum(1 for p in plans if state[p.plan_id]["status"] == "done")
    _say(f"🚀 流水线启动：共 {total} 个 plan，已完成 {done_at_start} 个，"
         f"待执行 {total - done_at_start} 个")

    completed = []  # 本次调用内新完成的 plan（用于结束时的运行报告）

    while True:
        plan = select_next(plans, state)
        if plan is None:
            done = sum(1 for p in plans if state[p.plan_id]["status"] == "done")
            report = _format_run_report(completed, total)
            if done == total:
                _say(f"🎉 全部 {total} 个 plan 已完成")
                _say(report)
                notifier(f"🎉 全部 {total} 个 plan 已完成\n\n{report}", webhook_url)
                return 0
            _say(f"⏸ 无可执行 plan（已完成 {done}/{total}），可能存在未满足的依赖")
            _say(report)
            return 0  # nothing runnable but not all done (shouldn't happen w/o failed)

        entry = state[plan.plan_id]
        pos = f"{int(plan.seq)}/{total}"
        entry["status"] = "running"
        entry["started_at"] = _now_iso()
        save_state(state_path, state)
        deps = "、".join(plan.depends_on) if plan.depends_on else "无"
        _say(f"▶️ [Plan {pos}] 开始执行 {plan.plan_id}")
        _say(f"    标题：{plan.title}")
        _say(f"    依赖：{deps}")
        notifier(f"▶️ [Plan {pos}] {plan.title} 开始执行", webhook_url)
        start_ts = time.time()

        all_steps = parse_steps(plan.body)
        prev_done = entry.get("done_steps", [])
        prompt = build_prompt(plan, _done_summaries(plans, state),
                              done_steps=prev_done, all_steps=all_steps)
        log_path = os.path.join(logs_dir, f"{plan.seq}-{plan.slug}.{int(start_ts)}.log")
        if all_steps:
            _say(f"    含 {len(all_steps)} 个编号步骤，已完成 {len(prev_done)} 个")
        _say(f"    正在调用 claude 执行（日志：{log_path}）……")
        exit_code, stdout = runner(prompt, log_path, claude_bin=claude_bin)
        ok, reason = judge_result(exit_code, stdout)

        # 无论成败，事后解析本轮 stdout 的 STEP_DONE 标记，并入 done_steps（只增不减、单调累积）
        if all_steps:
            valid = {n for n, _ in all_steps}
            merged = sorted(set(prev_done) | (set(parse_done_steps(stdout)) & valid))
            if merged != prev_done:
                entry["done_steps"] = merged
                save_state(state_path, state)
                _say(f"    步骤进度：已完成 {len(merged)}/{len(all_steps)} → {merged}")

        if ok:
            write_back_summary(plan.path, extract_summary(stdout))
            entry["status"] = "done"
            entry["finished_at"] = _now_iso()
            entry["last_log"] = log_path
            save_state(state_path, state)
            elapsed = int(time.time() - start_ts)
            done = sum(1 for p in plans if state[p.plan_id]["status"] == "done")
            completed.append({
                "pos": pos, "plan_id": plan.plan_id, "title": plan.title,
                "elapsed": elapsed,
                "steps": f"{len(entry.get('done_steps', []))}/{len(all_steps)}" if all_steps else "",
            })
            _say(f"✅ [Plan {pos}] {plan.plan_id} 完成，用时 {elapsed}s"
                 f"（累计完成 {done}/{total}）")
            notifier(f"✅ [Plan {pos}] {plan.title} 完成，用时 {elapsed}s", webhook_url)
            continue

        entry["attempts"] += 1
        entry["last_log"] = log_path
        entry["last_error"] = reason + "\n" + "\n".join(stdout.splitlines()[-8:])
        save_state(state_path, state)

        if entry["attempts"] <= plan.max_retries:
            delay = backoff_delay(entry["attempts"] - 1)
            _say(f"⚠️ [Plan {pos}] {plan.plan_id} 第 {entry['attempts']} 次失败："
                 f"{reason}，{delay}s 后重试")
            notifier(f"⚠️ [Plan {pos}] {plan.title} 第 {entry['attempts']} 次失败："
                     f"{reason}，{delay}s 后重试", webhook_url)
            entry["status"] = "pending"
            save_state(state_path, state)
            sleeper(delay)
            continue

        entry["status"] = "failed"
        save_state(state_path, state)
        report = _format_run_report(completed, total)
        _say(f"❌ [Plan {pos}] {plan.plan_id} 第 {entry['attempts']} 次重试仍失败，"
             f"流水线已暂停。错误：{reason}　日志：{log_path}")
        _say(report)
        notifier(f"❌ [Plan {pos}] {plan.title} 第 {entry['attempts']} 次重试仍失败，"
                 f"流水线已暂停。错误：{reason}　日志：{log_path}\n\n{report}", webhook_url)
        return 1


def cmd_lint(plans_dir):
    plans = discover_plans(plans_dir)
    errs = lint_plans(plans)
    if not errs:
        print(f"Lint 通过：{len(plans)} 个 plan 全部合规")
        return 0
    print("Lint 失败：")
    for e in errs:
        print("  -", e)
    return 2


def cmd_status(plans_dir):
    plans = discover_plans(plans_dir)
    # 叠加 completed.txt 的共享完成事实，使 status 与 run 的实际判断一致
    state = init_state(plans, load_state(os.path.join(plans_dir, ".state.json")),
                       load_completed(plans_dir))
    for p in plans:
        st = state.get(p.plan_id, {})
        total_steps = len(parse_steps(p.body))
        steps = ""
        if total_steps:
            steps = f" steps={len(st.get('done_steps', []))}/{total_steps}"
        print(f"[{p.seq}] {p.plan_id:<28} {st.get('status', 'pending'):<8} "
              f"attempts={st.get('attempts', 0)}{steps}")
    return 0


def _load_dotenv_webhook():
    """Read FEISHU_WEBHOOK_URL from environment, falling back to a .env file."""
    url = os.environ.get("FEISHU_WEBHOOK_URL")
    if url:
        return url
    if os.path.exists(".env"):
        for line in open(".env", encoding="utf-8"):
            line = line.strip()
            if line.startswith("FEISHU_WEBHOOK_URL="):
                return line.split("=", 1)[1].strip().strip('"').strip("'")
    return None


def main(argv=None):
    parser = argparse.ArgumentParser(prog="plan_runner")
    sub = parser.add_subparsers(dest="cmd", required=True)
    for name in ("run", "lint", "status"):
        sp = sub.add_parser(name)
        sp.add_argument("--plans-dir", default="plans")
    args = parser.parse_args(argv)

    if args.cmd == "lint":
        return cmd_lint(args.plans_dir)
    if args.cmd == "status":
        return cmd_status(args.plans_dir)
    if args.cmd == "run":
        return run_pipeline(args.plans_dir, webhook_url=_load_dotenv_webhook())
    return 1


if __name__ == "__main__":
    sys.exit(main())
