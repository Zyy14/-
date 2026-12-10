"""slogan.py 纯函数单测：校验 / 首词 / 反馈拼装 / 动词台账。不触发真实 LLM。"""
import json

import pytest

from core.feishu_import import slogan


# ── validate_slogans ────────────────────────────────────────────────────────
def _ok_slogan():
    """构造一条满足 词数==3 且 字符数==16 的合规 slogan。"""
    # "Capture daily moments" → 3 词，21 字符，不合字符数；逐个调到 16。
    s = "Frame your stories"  # 3 词
    # 调整到恰好 TARGET_CHARS 字符
    assert len(s.split()) == slogan.WORDS_PER_SLOGAN
    return s


def test_validate_all_pass():
    # 3 词、16 字符、首词不在禁用表
    s = "Frame calm focus"  # 3 词
    assert len(s) == 16 and len(s.split()) == 3
    assert slogan.validate_slogans([s]) == []


def test_validate_word_count_violation():
    v = slogan.validate_slogans(["Only two words here now"])  # 5 词
    assert any("单词" in x for x in v)


def test_validate_char_count_violation():
    # 3 词但字符数不是 16
    s = "Go far now"  # 3 词，10 字符
    assert len(s.split()) == 3 and len(s) != slogan.TARGET_CHARS
    v = slogan.validate_slogans([s])
    assert any("字符" in x for x in v)


def test_validate_banned_first_word_from_global():
    # 首词命中全局封杀表 BANNED_WORDS（"save"）
    s = "Save your photos"  # 3 词
    v = slogan.validate_slogans([s])
    assert any("禁用" in x for x in v)


def test_validate_banned_first_word_from_history():
    # 首词命中历史台账注入的禁用词
    s = "Frame calm focus"
    v = slogan.validate_slogans([s], banned_first_words={"frame"})
    assert any("禁用" in x for x in v)


def test_validate_char_skipped_when_target_none(monkeypatch):
    monkeypatch.setattr(slogan, "TARGET_CHARS", None)
    s = "Discover quiet mornings"  # 3 词，任意字符数
    v = slogan.validate_slogans([s])
    # 不应有字符违规
    assert not any("字符" in x for x in v)


# ── first_verb ───────────────────────────────────────────────────────────────
def test_first_verb_normalizes():
    assert slogan.first_verb("Capture, the moment") == "capture"
    assert slogan.first_verb("  Frame your day ") == "frame"
    assert slogan.first_verb("") == ""
    assert slogan.first_verb("   ") == ""


# ── build_retry_feedback ─────────────────────────────────────────────────────
def test_build_retry_feedback_joins():
    fb = slogan.build_retry_feedback(["第2条17字符需16", "第3条用了 Save"])
    assert "第2条17字符需16" in fb
    assert "第3条用了 Save" in fb


def test_build_retry_feedback_empty():
    assert slogan.build_retry_feedback([]) == ""
    assert slogan.build_retry_feedback(None) == ""


# ── 动词台账读写 ──────────────────────────────────────────────────────────────
def test_ledger_roundtrip(tmp_path, monkeypatch):
    ledger = tmp_path / "_state" / "used_verbs.json"
    monkeypatch.setattr(slogan, "VERBS_LEDGER", ledger)
    # 起始为空（目录尚不存在）
    assert slogan.load_used_verbs() == set()
    slogan.append_used_verbs(["Frame", "capture"])
    assert ledger.exists()
    assert slogan.load_used_verbs() == {"frame", "capture"}
    # 追加去重
    slogan.append_used_verbs(["frame", "Discover"])
    assert slogan.load_used_verbs() == {"frame", "capture", "discover"}


def test_ledger_corrupt_falls_back(tmp_path, monkeypatch):
    ledger = tmp_path / "used_verbs.json"
    ledger.write_text("{ not valid json", encoding="utf-8")
    monkeypatch.setattr(slogan, "VERBS_LEDGER", ledger)
    assert slogan.load_used_verbs() == set()


def test_ledger_wrong_type_falls_back(tmp_path, monkeypatch):
    ledger = tmp_path / "used_verbs.json"
    ledger.write_text(json.dumps({"a": 1}), encoding="utf-8")
    monkeypatch.setattr(slogan, "VERBS_LEDGER", ledger)
    assert slogan.load_used_verbs() == set()


def test_append_empty_noop(tmp_path, monkeypatch):
    ledger = tmp_path / "_state" / "used_verbs.json"
    monkeypatch.setattr(slogan, "VERBS_LEDGER", ledger)
    slogan.append_used_verbs([])
    slogan.append_used_verbs(["", "  "])
    assert not ledger.exists()


def test_concurrent_append_used_verbs_no_loss(tmp_path, monkeypatch):
    """多线程并发 append_used_verbs 各自不同动词，最终台账不丢任何一个。

    无锁时「读全量→并入→写回」会相互覆盖丢动词；_VERBS_LOCK 串行化后应全部落盘。
    """
    import threading

    ledger = tmp_path / "_state" / "used_verbs.json"
    monkeypatch.setattr(slogan, "VERBS_LEDGER", ledger)

    n = 30
    verbs = [f"verb{i}" for i in range(n)]
    barrier = threading.Barrier(n)

    def _work(v):
        barrier.wait()
        slogan.append_used_verbs([v])

    threads = [threading.Thread(target=_work, args=(v,)) for v in verbs]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert slogan.load_used_verbs() == set(verbs)


# ── build_prompt（纯字符串组装，不调 LLM）───────────────────────────────────
def test_build_prompt_contains_rules():
    p = slogan.build_prompt("A focus timer app", 4, banned_first_words={"frame"})
    assert "4" in p
    assert str(slogan.WORDS_PER_SLOGAN) in p
    assert "frame" in p  # 历史禁用词注入
    # 叙事节奏：N=4 → 前2后2
    assert "前 2 条" in p and "后 2 条" in p


def test_build_prompt_odd_split():
    p = slogan.build_prompt("desc", 5)
    # N=5 → 前2后3
    assert "前 2 条" in p and "后 3 条" in p


# ── generate 容错（无真实 LLM）────────────────────────────────────────────────
# 195 迁移：generate() 底层改走 core.ai_providers.fallback.analyze_with_fallback，
# 不再自己持有 config.get_client()——mock 改为直接 monkeypatch
# slogan.analyze_with_fallback，返回 {"slogans": [...]} 而非原始文本。
def test_generate_no_backend_returns_placeholder(monkeypatch, tmp_path):
    """底层全部失败（AIGenerationError，等价于「无可用后端」）→ 占位不抛。"""
    monkeypatch.setattr(slogan, "VERBS_LEDGER", tmp_path / "v.json")

    from core.ai_providers.errors import AIGenerationError

    def _boom(*a, **k):
        raise AIGenerationError("全部中转站均失败")

    monkeypatch.setattr(slogan, "analyze_with_fallback", _boom)
    out = slogan.generate("desc", [b"\x89PNG"], 4)
    assert isinstance(out, list) and len(out) == 4
    assert all(isinstance(x, str) for x in out)


def test_generate_zero_n():
    assert slogan.generate("desc", [], 0) == []


def test_generate_backend_exception_returns_placeholder(monkeypatch, tmp_path):
    monkeypatch.setattr(slogan, "VERBS_LEDGER", tmp_path / "v.json")

    def _boom(*a, **k):
        raise RuntimeError("no creds")

    monkeypatch.setattr(slogan, "analyze_with_fallback", _boom)
    out = slogan.generate("desc", [b"img"], 3)
    assert out == ["", "", ""]


def test_generate_retry_then_best_and_ledger(monkeypatch, tmp_path):
    """模拟 LLM 始终返回不达标结果：重试耗尽取最接近一版，首动词落台账。"""
    ledger = tmp_path / "_state" / "used_verbs.json"
    monkeypatch.setattr(slogan, "VERBS_LEDGER", ledger)

    calls = {"n": 0}

    def fake(*a, **k):
        calls["n"] += 1
        # 始终返回 3 词但字符数不对的 slogans（字符校验恒违规）
        return {"slogans": ["Go far now", "Run real fast", "Aim very high"]}

    monkeypatch.setattr(slogan, "analyze_with_fallback", fake)

    out = slogan.generate("desc", [b"a", b"b", b"c"], 3)
    assert isinstance(out, list) and len(out) == 3
    # 重试到上限
    assert calls["n"] == slogan.MAX_RETRIES
    # 首动词落入台账（go/run/aim 之类）
    used = slogan.load_used_verbs()
    assert "go" in used


def test_generate_call_exception_retries_then_succeeds(monkeypatch, tmp_path):
    """首次调用抛异常（超时/限流），重试后成功 → 返回达标结果、不占位。"""
    monkeypatch.setattr(slogan, "VERBS_LEDGER", tmp_path / "_state" / "v.json")

    calls = {"n": 0}

    def fake(*a, **k):
        calls["n"] += 1
        if calls["n"] == 1:
            raise TimeoutError("first attempt times out")
        # 第 2 次返回达标结果（每条 3 词、连空格恰 16 字符、首动词非禁用）
        return {"slogans": ["Frame calm daily", "Craft warm daily"]}

    monkeypatch.setattr(slogan, "analyze_with_fallback", fake)

    out = slogan.generate("desc", [b"a", b"b"], 2)
    # 异常那次不算终局，重试后拿到非空结果
    assert calls["n"] == 2
    assert out == ["Frame calm daily", "Craft warm daily"]


def test_generate_all_attempts_raise_returns_placeholder(monkeypatch, tmp_path):
    """每次调用都抛异常，重试耗尽 → 返回全空占位（不抛）。"""
    monkeypatch.setattr(slogan, "VERBS_LEDGER", tmp_path / "_state" / "v.json")

    calls = {"n": 0}

    def fake(*a, **k):
        calls["n"] += 1
        raise RuntimeError("always fails")

    monkeypatch.setattr(slogan, "analyze_with_fallback", fake)

    out = slogan.generate("desc", [b"a", b"b", b"c"], 3)
    # 异常也重试到上限，而非首次即 break
    assert calls["n"] == slogan.MAX_RETRIES
    assert out == ["", "", ""]


def test_generate_passes_pil_images_and_schema(monkeypatch, tmp_path):
    """截图字节被解码成 PIL Image 列表传入，且 schema 为 {"slogans": [...]}。"""
    monkeypatch.setattr(slogan, "VERBS_LEDGER", tmp_path / "v.json")

    import io as _io
    from PIL import Image as _Image

    png_bytes = _io.BytesIO()
    _Image.new("RGB", (4, 4), (1, 2, 3)).save(png_bytes, format="PNG")
    png_bytes = png_bytes.getvalue()

    captured = {}

    def fake(images, prompt, schema, *, prefer=None):
        captured["images"] = images
        captured["schema"] = schema
        captured["prefer"] = prefer
        return {"slogans": ["Frame calm daily"]}

    monkeypatch.setattr(slogan, "analyze_with_fallback", fake)
    out = slogan.generate("desc", [png_bytes], 1)
    assert out == ["Frame calm daily"]
    assert len(captured["images"]) == 1
    assert isinstance(captured["images"][0], _Image.Image)
    assert captured["schema"] == slogan._SLOGAN_SCHEMA
    assert captured["prefer"] == "gemini"
