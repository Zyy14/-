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
_FNAME_RE = re.compile(r"^(\d{2})-(.+)\.md$")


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


def discover_plans(plans_dir):
    out = []
    for name in os.listdir(plans_dir):
        if name.startswith("_") or not name.endswith(".md"):
            continue
        out.append(parse_plan(os.path.join(plans_dir, name)))
    return sorted(out, key=lambda p: p.seq)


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
        kept.append(line)
    return "\n".join(kept).strip()


def load_state(state_path):
    if not os.path.exists(state_path):
        return {}
    with open(state_path, encoding="utf-8") as fh:
        return json.load(fh)


def save_state(state_path, state):
    os.makedirs(os.path.dirname(state_path) or ".", exist_ok=True)
    with open(state_path, "w", encoding="utf-8") as fh:
        json.dump(state, fh, ensure_ascii=False, indent=2)


def _blank_entry():
    return {"status": "pending", "attempts": 0, "started_at": None,
            "finished_at": None, "last_log": None, "last_error": None}


def init_state(plans, state):
    state = dict(state)
    for p in plans:
        if p.plan_id not in state:
            state[p.plan_id] = _blank_entry()
        elif state[p.plan_id].get("status") == "running":
            state[p.plan_id]["status"] = "pending"
    return state


def select_next(plans, state):
    for p in sorted(plans, key=lambda x: x.seq):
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


def build_prompt(plan, done_summaries):
    parts = []
    if done_summaries:
        parts.append("## 已完成 plan 的执行摘要（上下文）")
        for pid, summary in done_summaries:
            parts.append(f"### {pid}\n{summary}")
        parts.append("---")
    parts.append(plan.body)
    parts.append(_CONTRACT)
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


def _done_summaries(plans, state):
    """(plan_id, summary) for plans already done, in seq order. Summary read from file."""
    out = []
    for p in sorted(plans, key=lambda x: x.seq):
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
    state = init_state(plans, load_state(state_path))
    save_state(state_path, state)

    while True:
        plan = select_next(plans, state)
        if plan is None:
            done = sum(1 for p in plans if state[p.plan_id]["status"] == "done")
            if done == total:
                notifier(f"🎉 全部 {total} 个 plan 已完成", webhook_url)
                return 0
            return 0  # nothing runnable but not all done (shouldn't happen w/o failed)

        entry = state[plan.plan_id]
        pos = f"{int(plan.seq)}/{total}"
        entry["status"] = "running"
        entry["started_at"] = _now_iso()
        save_state(state_path, state)
        notifier(f"▶️ [Plan {pos}] {plan.title} 开始执行", webhook_url)
        start_ts = time.time()

        prompt = build_prompt(plan, _done_summaries(plans, state))
        log_path = os.path.join(logs_dir, f"{plan.seq}-{plan.slug}.{int(start_ts)}.log")
        exit_code, stdout = runner(prompt, log_path, claude_bin=claude_bin)
        ok, reason = judge_result(exit_code, stdout)

        if ok:
            write_back_summary(plan.path, extract_summary(stdout))
            entry["status"] = "done"
            entry["finished_at"] = _now_iso()
            entry["last_log"] = log_path
            save_state(state_path, state)
            elapsed = int(time.time() - start_ts)
            notifier(f"✅ [Plan {pos}] {plan.title} 完成，用时 {elapsed}s", webhook_url)
            continue

        entry["attempts"] += 1
        entry["last_log"] = log_path
        entry["last_error"] = reason + "\n" + "\n".join(stdout.splitlines()[-8:])
        save_state(state_path, state)

        if entry["attempts"] <= plan.max_retries:
            delay = backoff_delay(entry["attempts"] - 1)
            notifier(f"⚠️ [Plan {pos}] {plan.title} 第 {entry['attempts']} 次失败："
                     f"{reason}，{delay}s 后重试", webhook_url)
            entry["status"] = "pending"
            save_state(state_path, state)
            sleeper(delay)
            continue

        entry["status"] = "failed"
        save_state(state_path, state)
        notifier(f"❌ [Plan {pos}] {plan.title} 第 {entry['attempts']} 次重试仍失败，"
                 f"流水线已暂停。错误：{reason}　日志：{log_path}", webhook_url)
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
    state = load_state(os.path.join(plans_dir, ".state.json"))
    for p in plans:
        st = state.get(p.plan_id, {})
        print(f"[{p.seq}] {p.plan_id:<28} {st.get('status', 'pending'):<8} "
              f"attempts={st.get('attempts', 0)}")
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
