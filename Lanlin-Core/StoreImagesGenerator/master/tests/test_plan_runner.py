import textwrap
from unittest import mock
from scripts import plan_runner
from scripts.plan_runner import parse_plan, discover_plans, Plan
from scripts.plan_runner import lint_plans
from scripts.plan_runner import judge_result, extract_summary, DONE_MARKER, FAIL_MARKER
from scripts.plan_runner import load_state, save_state, init_state, select_next
from scripts.plan_runner import build_prompt, write_back_summary
from scripts.plan_runner import backoff_delay
from scripts.plan_runner import parse_steps, parse_done_steps

PLAN_TEXT = textwrap.dedent("""\
    ---
    id: 01-scaffold
    title: 搭建骨架
    depends_on: []
    max_retries: 2
    ---

    ## 背景 / 目标
    建立基础。

    ## 具体改动点
    - 新增 a.py

    ## 验收标准
    - pytest 全绿

    ## 执行摘要
    """)

def test_parse_plan_reads_frontmatter_and_body(tmp_path):
    f = tmp_path / "01-scaffold.md"
    f.write_text(PLAN_TEXT, encoding="utf-8")
    p = parse_plan(str(f))
    assert p.seq == "01"
    assert p.slug == "scaffold"
    assert p.plan_id == "01-scaffold"
    assert p.title == "搭建骨架"
    assert p.depends_on == []
    assert p.max_retries == 2
    assert "## 验收标准" in p.body

def test_discover_plans_sorts_and_skips_underscore(tmp_path):
    (tmp_path / "02-b.md").write_text(PLAN_TEXT.replace("01-scaffold", "02-b"), encoding="utf-8")
    (tmp_path / "01-a.md").write_text(PLAN_TEXT.replace("01-scaffold", "01-a"), encoding="utf-8")
    (tmp_path / "_TEMPLATE.md").write_text("ignore me", encoding="utf-8")
    plans = discover_plans(str(tmp_path))
    assert [p.seq for p in plans] == ["01", "02"]


def _mk(plan_id="01-a", title="t", depends_on=None, body=None, seq="01"):
    body = body if body is not None else "\n".join(
        ["## 背景 / 目标", "x", "## 具体改动点", "x", "## 验收标准", "x", "## 执行摘要"])
    return Plan(seq=seq, slug="a", path=f"/tmp/{plan_id}.md", plan_id=plan_id,
                title=title, depends_on=depends_on or [], max_retries=3, body=body)

def test_lint_passes_for_valid_plans():
    assert lint_plans([_mk()]) == []

def test_lint_flags_missing_section():
    bad = _mk(body="## 背景 / 目标\nx\n## 具体改动点\nx\n## 执行摘要")  # 缺验收标准
    errs = lint_plans([bad])
    assert any("验收标准" in e for e in errs)

def test_lint_flags_missing_title():
    errs = lint_plans([_mk(title="")])
    assert any("title" in e for e in errs)

def test_lint_flags_unknown_dependency():
    errs = lint_plans([_mk(plan_id="02-b", seq="02", depends_on=["99-nope"])])
    assert any("99-nope" in e for e in errs)


def test_judge_success_requires_exit0_and_marker():
    ok, _ = judge_result(0, f"did the work\n{DONE_MARKER}\n")
    assert ok is True

def test_judge_fail_on_nonzero_exit_even_with_marker():
    ok, reason = judge_result(1, f"{DONE_MARKER}")
    assert ok is False and "退出码" in reason

def test_judge_fail_when_marker_missing():
    ok, reason = judge_result(0, "did some work but forgot the marker")
    assert ok is False and "完成标记" in reason

def test_judge_fail_when_fail_marker_present():
    ok, reason = judge_result(0, f"could not finish\n{FAIL_MARKER}\n")
    assert ok is False

def test_extract_summary_strips_marker_line():
    s = extract_summary(f"line a\nline b\n{DONE_MARKER}\n")
    assert "line a" in s and DONE_MARKER not in s


def _p(plan_id, seq, deps=None):
    return Plan(seq=seq, slug="s", path=f"/tmp/{plan_id}.md", plan_id=plan_id,
                title="t", depends_on=deps or [], max_retries=3, body="")

def test_save_then_load_roundtrip(tmp_path):
    sp = str(tmp_path / ".state.json")
    save_state(sp, {"01-a": {"status": "done"}})
    assert load_state(sp)["01-a"]["status"] == "done"

def test_load_missing_returns_empty(tmp_path):
    assert load_state(str(tmp_path / "nope.json")) == {}

def test_init_resets_running_to_pending():
    state = {"01-a": {"status": "running", "attempts": 1}}
    out = init_state([_p("01-a", "01")], state)
    assert out["01-a"]["status"] == "pending"

def test_init_adds_missing_entries():
    out = init_state([_p("01-a", "01")], {})
    assert out["01-a"]["status"] == "pending" and out["01-a"]["attempts"] == 0

def test_select_next_respects_dependencies():
    plans = [_p("01-a", "01"), _p("02-b", "02", deps=["01-a"])]
    state = init_state(plans, {})
    # 01 done -> next is 02
    state["01-a"]["status"] = "done"
    assert select_next(plans, state).plan_id == "02-b"

def test_select_next_blocks_on_unmet_dependency():
    plans = [_p("01-a", "01"), _p("02-b", "02", deps=["01-a"])]
    state = init_state(plans, {})
    state["01-a"]["status"] = "failed"  # not done -> 02 blocked; 01 itself retryable
    assert select_next(plans, state).plan_id == "01-a"

def test_select_next_none_when_all_done():
    plans = [_p("01-a", "01")]
    state = init_state(plans, {})
    state["01-a"]["status"] = "done"
    assert select_next(plans, state) is None


def test_feishu_send_posts_text():
    captured = {}
    class FakeResp:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self): return b'{"code":0}'
    def fake_urlopen(req, timeout=0):
        captured["url"] = req.full_url
        captured["body"] = req.data
        return FakeResp()
    with mock.patch.object(plan_runner.urllib.request, "urlopen", fake_urlopen):
        ok = plan_runner.feishu_send("hello", "https://open.feishu.cn/hook/x")
    assert ok is True
    assert b"hello" in captured["body"]
    assert captured["url"] == "https://open.feishu.cn/hook/x"

def test_feishu_send_no_url_returns_false():
    assert plan_runner.feishu_send("hi", None) is False

def test_feishu_send_swallows_errors():
    def boom(req, timeout=0):
        raise OSError("network down")
    with mock.patch.object(plan_runner.urllib.request, "urlopen", boom):
        assert plan_runner.feishu_send("hi", "https://x") is False


def _plan(body="## 背景 / 目标\nG\n## 具体改动点\nC\n## 验收标准\nA\n## 执行摘要\n"):
    return Plan(seq="02", slug="b", path="/tmp/02-b.md", plan_id="02-b",
                title="第二步", depends_on=["01-a"], max_retries=3, body=body)

def test_build_prompt_includes_body_context_and_contract():
    prompt = build_prompt(_plan(), [("01-a", "已经搭好骨架")])
    assert "第二步" in prompt or "具体改动点" in prompt   # plan body present
    assert "已经搭好骨架" in prompt                        # prior context present
    assert DONE_MARKER in prompt                            # marker contract present

def test_build_prompt_without_context_still_has_contract():
    prompt = build_prompt(_plan(), [])
    assert DONE_MARKER in prompt

def test_write_back_summary_replaces_section(tmp_path):
    f = tmp_path / "02-b.md"
    f.write_text("---\nid: 02-b\ntitle: t\ndepends_on: []\n---\n\n"
                 "## 背景 / 目标\nG\n\n## 执行摘要\n（待回写）\n", encoding="utf-8")
    write_back_summary(str(f), "做完了：新增了 X")
    text = f.read_text(encoding="utf-8")
    assert "做完了：新增了 X" in text
    assert "（待回写）" not in text
    # earlier sections untouched
    assert "## 背景 / 目标" in text


def test_run_claude_pipes_prompt_and_logs(tmp_path):
    log = tmp_path / "x.log"
    fake = mock.Mock(returncode=0, stdout="all good\n===PLAN_DONE===\n", stderr="")
    with mock.patch.object(plan_runner.subprocess, "run", return_value=fake) as m:
        code, out = plan_runner.run_claude("do it", str(log), claude_bin="claude")
    assert code == 0
    assert "all good" in out
    # prompt was passed via stdin (input=), not argv
    _, kwargs = m.call_args
    assert kwargs.get("input") == "do it"
    # argv requested headless + bypass permissions
    argv = m.call_args[0][0]
    assert "-p" in argv and "bypassPermissions" in argv
    # log file written
    assert "all good" in log.read_text(encoding="utf-8")

def test_run_claude_returns_nonzero(tmp_path):
    fake = mock.Mock(returncode=2, stdout="boom", stderr="")
    with mock.patch.object(plan_runner.subprocess, "run", return_value=fake):
        code, out = plan_runner.run_claude("x", str(tmp_path / "l.log"))
    assert code == 2


def test_backoff_delay_clamps():
    assert backoff_delay(0) == 5
    assert backoff_delay(1) == 30
    assert backoff_delay(2) == 120
    assert backoff_delay(9) == 120

def _write_plan(d, seq, pid, deps="[]"):
    body = ("## 背景 / 目标\nG\n\n## 具体改动点\nC\n\n"
            "## 验收标准\nA\n\n## 执行摘要\n")
    (d / f"{seq}-{pid}.md").write_text(
        f"---\nid: {seq}-{pid}\ntitle: T{seq}\ndepends_on: {deps}\n---\n\n{body}",
        encoding="utf-8")

def test_pipeline_runs_all_plans_in_order(tmp_path):
    _write_plan(tmp_path, "01", "a")
    _write_plan(tmp_path, "02", "b", deps='["01-a"]')
    calls = []
    def fake_runner(prompt, log_path, claude_bin="claude"):
        calls.append(log_path)
        return 0, "did it\n===PLAN_DONE===\n"
    notes = []
    rc = plan_runner.run_pipeline(
        str(tmp_path), runner=fake_runner, sleeper=lambda s: None,
        notifier=lambda text, url: notes.append(text))
    assert rc == 0
    assert len(calls) == 2                       # both plans ran
    assert any("🎉" in n for n in notes)         # completion notice sent
    state = plan_runner.load_state(str(tmp_path / ".state.json"))
    assert state["01-a"]["status"] == "done"
    assert state["02-b"]["status"] == "done"

def test_pipeline_retries_then_fails_and_stops(tmp_path):
    _write_plan(tmp_path, "01", "a")
    _write_plan(tmp_path, "02", "b", deps='["01-a"]')
    def always_fail(prompt, log_path, claude_bin="claude"):
        return 1, "nope"
    notes = []
    rc = plan_runner.run_pipeline(
        str(tmp_path), runner=always_fail, sleeper=lambda s: None,
        notifier=lambda text, url: notes.append(text))
    assert rc == 1                               # pipeline stopped on failure
    state = plan_runner.load_state(str(tmp_path / ".state.json"))
    assert state["01-a"]["status"] == "failed"   # 01 failed
    assert state["01-a"]["attempts"] == 4        # 1 initial + 3 retries (max_retries=3)
    assert state["02-b"]["status"] == "pending"  # 02 never ran (pipeline halted)
    assert any("❌" in n for n in notes)

def test_pipeline_resumes_skipping_done(tmp_path):
    _write_plan(tmp_path, "01", "a")
    # pre-seed state: 01 already done
    plan_runner.save_state(str(tmp_path / ".state.json"),
                           {"01-a": {"status": "done", "attempts": 1,
                                     "started_at": None, "finished_at": None,
                                     "last_log": None, "last_error": None}})
    ran = []
    rc = plan_runner.run_pipeline(
        str(tmp_path), runner=lambda *a, **k: ran.append(1) or (0, "===PLAN_DONE==="),
        sleeper=lambda s: None, notifier=lambda text, url: None)
    assert rc == 0
    assert ran == []                             # done plan was skipped, nothing ran


def _seed(tmp_path):
    body = "## 背景 / 目标\nG\n\n## 具体改动点\nC\n\n## 验收标准\nA\n\n## 执行摘要\n"
    (tmp_path / "01-a.md").write_text(
        f"---\nid: 01-a\ntitle: T\ndepends_on: []\n---\n\n{body}", encoding="utf-8")

def test_main_lint_clean_returns_0(tmp_path, capsys):
    _seed(tmp_path)
    rc = plan_runner.main(["lint", "--plans-dir", str(tmp_path)])
    assert rc == 0

def test_main_lint_detects_bad(tmp_path):
    (tmp_path / "01-bad.md").write_text(
        "---\nid:\ntitle:\ndepends_on: []\n---\n\n## 背景 / 目标\n", encoding="utf-8")
    rc = plan_runner.main(["lint", "--plans-dir", str(tmp_path)])
    assert rc == 2

def test_main_status_returns_0(tmp_path, capsys):
    _seed(tmp_path)
    rc = plan_runner.main(["status", "--plans-dir", str(tmp_path)])
    out = capsys.readouterr().out
    assert rc == 0
    assert "01-a" in out


# ---------- 步骤级断点续传 ----------

def test_parse_steps_reads_numbered_bullets():
    body = ("## 背景 / 目标\nG\n\n## 具体改动点\n"
            "- [1] 新增 a.py\n- [2] 改 b.py（验收：pytest tests/test_b.py）\n"
            "## 验收标准\nA\n\n## 执行摘要\n")
    steps = parse_steps(body)
    assert [n for n, _ in steps] == [1, 2]
    assert "新增 a.py" in steps[0][1]

def test_parse_steps_empty_for_unnumbered_bullets():
    # 旧式无编号 plan → 返回 []，退化为整体重跑
    body = ("## 具体改动点\n- 新增 a.py\n- 改 b.py\n## 验收标准\nA\n")
    assert parse_steps(body) == []

def test_parse_steps_only_scans_changes_section():
    # 编号项出现在「具体改动点」之外（如验收标准里）不应被当成步骤
    body = ("## 具体改动点\n- [1] 真步骤\n## 验收标准\n- [2] 这不是步骤\n")
    assert [n for n, _ in parse_steps(body)] == [1]

def test_parse_done_steps_dedupes_and_sorts():
    out = "做了\n===STEP_DONE:2===\n又做\n===STEP_DONE:1===\n===STEP_DONE:2===\n"
    assert parse_done_steps(out) == [1, 2]

def test_parse_done_steps_empty_when_no_marker():
    assert parse_done_steps("纯文本没有标记") == []


def test_lint_flags_duplicate_step_numbers():
    body = ("## 背景 / 目标\nx\n## 具体改动点\n- [1] a\n- [1] b\n"
            "## 验收标准\nx\n## 执行摘要")
    errs = lint_plans([_mk(body=body)])
    assert any("步骤编号" in e or "重复" in e for e in errs)

def test_lint_passes_for_unique_step_numbers():
    body = ("## 背景 / 目标\nx\n## 具体改动点\n- [1] a\n- [2] b\n"
            "## 验收标准\nx\n## 执行摘要")
    assert lint_plans([_mk(body=body)]) == []


def test_extract_summary_strips_step_done_lines():
    s = extract_summary(f"做了 X\n===STEP_DONE:1===\n做了 Y\n{DONE_MARKER}\n")
    assert "做了 X" in s and "做了 Y" in s
    assert "STEP_DONE" not in s


def test_blank_entry_has_done_steps():
    assert plan_runner._blank_entry()["done_steps"] == []

def test_init_backfills_done_steps_on_old_state():
    out = init_state([_p("01-a", "01")], {"01-a": {"status": "done", "attempts": 1}})
    assert out["01-a"]["done_steps"] == []

def test_init_keeps_done_steps_when_resetting_running():
    state = {"01-a": {"status": "running", "attempts": 1, "done_steps": [1, 2]}}
    out = init_state([_p("01-a", "01")], state)
    assert out["01-a"]["status"] == "pending"
    assert out["01-a"]["done_steps"] == [1, 2]   # 续跑保留已完成步骤


_STEPS = [(1, "一"), (2, "二"), (3, "三")]

def test_build_prompt_fresh_run_has_no_resume_hint():
    prompt = build_prompt(_plan(), [], done_steps=[], all_steps=_STEPS)
    assert "续跑提示" not in prompt
    assert "STEP_DONE" in prompt                 # 步骤协议仍注入

def test_build_prompt_partial_injects_remaining():
    prompt = build_prompt(_plan(), [], done_steps=[1], all_steps=_STEPS)
    assert "续跑提示" in prompt
    assert "核对" in prompt
    assert "[2, 3]" in prompt                     # 剩余步骤

def test_build_prompt_all_done_softens_trust():
    prompt = build_prompt(_plan(), [], done_steps=[1, 2, 3], all_steps=_STEPS)
    assert "续跑提示（重要）" in prompt
    assert "重做任意步骤" in prompt

def test_build_prompt_no_steps_skips_step_contract():
    # 旧式 plan：无编号步骤 → 不注入步骤协议
    prompt = build_prompt(_plan(), [], done_steps=[], all_steps=[])
    assert "STEP_DONE" not in prompt
    assert DONE_MARKER in prompt                 # 但整体契约仍在


def _write_step_plan(d, seq, pid, deps="[]"):
    body = ("## 背景 / 目标\nG\n\n## 具体改动点\n"
            "- [1] 步骤一\n- [2] 步骤二\n- [3] 步骤三\n\n"
            "## 验收标准\nA\n\n## 执行摘要\n")
    (d / f"{seq}-{pid}.md").write_text(
        f"---\nid: {seq}-{pid}\ntitle: T{seq}\ndepends_on: {deps}\n---\n\n{body}",
        encoding="utf-8")

def test_pipeline_records_done_steps_on_failure(tmp_path):
    # plan 失败但打了部分 STEP_DONE → done_steps 应被落盘
    _write_step_plan(tmp_path, "01", "a")
    def partial(prompt, log_path, claude_bin="claude"):
        return 1, "做了一二\n===STEP_DONE:1===\n===STEP_DONE:2===\n没做完"
    rc = plan_runner.run_pipeline(
        str(tmp_path), runner=partial, sleeper=lambda s: None,
        notifier=lambda text, url: None)
    assert rc == 1
    state = plan_runner.load_state(str(tmp_path / ".state.json"))
    assert state["01-a"]["done_steps"] == [1, 2]

def test_pipeline_done_steps_accumulate_across_retries(tmp_path):
    # 第一次完成步骤 1，重试时再完成 2、3 → 累积为 [1,2,3]
    _write_step_plan(tmp_path, "01", "a")
    seen_prompts = []
    calls = {"n": 0}
    def progressive(prompt, log_path, claude_bin="claude"):
        seen_prompts.append(prompt)
        calls["n"] += 1
        if calls["n"] == 1:
            return 1, "===STEP_DONE:1===\n部分"
        return 0, "===STEP_DONE:2===\n===STEP_DONE:3===\n完成\n===PLAN_DONE===\n"
    rc = plan_runner.run_pipeline(
        str(tmp_path), runner=progressive, sleeper=lambda s: None,
        notifier=lambda text, url: None)
    assert rc == 0
    state = plan_runner.load_state(str(tmp_path / ".state.json"))
    assert state["01-a"]["status"] == "done"
    assert state["01-a"]["done_steps"] == [1, 2, 3]
    # 第二次调用的 prompt 应带「续跑提示」且提示从剩余步骤继续
    assert "续跑提示" in seen_prompts[1]
    assert "[2, 3]" in seen_prompts[1]

def test_pipeline_ignores_step_markers_out_of_range(tmp_path):
    # claude 打了不存在的步骤号 → 不计入 done_steps
    _write_step_plan(tmp_path, "01", "a")
    def bad(prompt, log_path, claude_bin="claude"):
        return 1, "===STEP_DONE:1===\n===STEP_DONE:9===\n"
    plan_runner.run_pipeline(
        str(tmp_path), runner=bad, sleeper=lambda s: None,
        notifier=lambda text, url: None)
    state = plan_runner.load_state(str(tmp_path / ".state.json"))
    assert state["01-a"]["done_steps"] == [1]   # 9 被过滤

def test_pipeline_old_plan_without_steps_unaffected(tmp_path):
    # 无编号步骤的旧 plan：done_steps 保持空，行为不变
    _write_plan(tmp_path, "01", "a")
    def ok(prompt, log_path, claude_bin="claude"):
        return 0, "做完\n===PLAN_DONE===\n"
    rc = plan_runner.run_pipeline(
        str(tmp_path), runner=ok, sleeper=lambda s: None,
        notifier=lambda text, url: None)
    assert rc == 0
    state = plan_runner.load_state(str(tmp_path / ".state.json"))
    assert state["01-a"]["done_steps"] == []
