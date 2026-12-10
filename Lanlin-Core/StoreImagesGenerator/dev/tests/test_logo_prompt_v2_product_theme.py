"""产品文档提炼与生硬/LLM 双路径注入。

chatgpt-image 的链路是：读文档 → LLM 提炼 theme/prop/mood → 生硬硬接约束句 /
LLM 改写整段 Prompt。本模块把这条链路接到 Logo 生产，不搬旧词库。
"""

from core.logo_prompt_v2.product_theme import (
    ProductDocError,
    distill_product_theme,
    product_clause,
    read_product_doc_text,
    rewrite_image_prompt,
)


def test_beauty_product_clause_weaves_prop_into_hands():
    clause = product_clause("beauty", "theme: plant care; suggested prop: potted plant; mood: fresh green")
    assert "potted plant" in clause
    assert "hands" in clause.lower() or "surroundings" in clause.lower()
    assert "strong constraint" in clause


def test_cartoon_product_clause_weaves_motif_into_scene():
    clause = product_clause("cartoon", "theme: plant care; suggested prop: potted plant; mood: fresh green")
    assert "mascot" in clause.lower()
    assert "potted plant" in clause


def test_word_product_clause_uses_mood_not_handheld_prop():
    clause = product_clause("word", "theme: plant care; suggested prop: leaf motif; mood: fresh green")
    assert "fresh green" in clause or "plant care" in clause
    assert "hands" not in clause.lower()
    assert "mascot" not in clause.lower()


def test_empty_product_theme_yields_no_clause():
    assert product_clause("beauty", "") == ""
    assert product_clause("beauty", "   ") == ""


def test_distill_product_theme_formats_structured_line():
    def fake_analyze(images, prompt, schema, **kwargs):
        assert "植物" in prompt
        assert "beauty" in prompt.lower() or "woman" in prompt.lower()
        return {
            "theme": "plant care app",
            "suggested_prop": "potted plant she is holding",
            "mood": "fresh green gradient background",
        }

    result = distill_product_theme("这是一款植物养护 App。", "beauty", analyzer=fake_analyze)
    assert result == (
        "theme: plant care app; "
        "suggested prop: potted plant she is holding; "
        "mood: fresh green gradient background"
    )


def test_distill_product_theme_cartoon_asks_for_mascot_not_woman():
    seen = {}

    def fake_analyze(images, prompt, schema, **kwargs):
        seen["prompt"] = prompt
        return {"theme": "chat", "suggested_prop": "phone", "mood": "warm"}

    distill_product_theme("社交聊天", "cartoon", analyzer=fake_analyze)
    assert "cartoon" in seen["prompt"].lower() or "mascot" in seen["prompt"].lower()
    assert "attractive woman" not in seen["prompt"].lower()


def test_distill_returns_none_when_content_empty_or_analyzer_blank():
    assert distill_product_theme("", "beauty", analyzer=lambda *a, **k: {}) is None
    assert distill_product_theme("   ", "word", analyzer=lambda *a, **k: {}) is None

    def blank_analyze(images, prompt, schema, **kwargs):
        return {"theme": "", "suggested_prop": "", "mood": ""}

    assert distill_product_theme("有正文", "word", analyzer=blank_analyze) is None


def test_read_product_doc_text_uses_wiki_then_docx_and_joins_blocks():
    calls = []

    def parse_wiki(url):
        calls.append(("wiki", url))
        return "wiki_token" if "wiki" in url else ""

    def resolve_wiki(token):
        calls.append(("resolve", token))
        return "docx", "doc_token"

    def read_docx(url):
        calls.append(("docx", url))
        return [
            {"block_type": 3, "heading1": {"elements": [{"text_run": {"content": "Momo 植物"}}]}},
            {"block_type": 2, "text": {"elements": [{"text_run": {"content": "一款帮助用户养护室内植物的应用。"}}]}},
        ]

    text = read_product_doc_text(
        "https://example.feishu.cn/wiki/wiki_token",
        parse_wiki=parse_wiki,
        resolve_wiki=resolve_wiki,
        read_docx=read_docx,
    )
    assert "Momo" in text
    assert "养护室内植物" in text
    assert calls[0] == ("wiki", "https://example.feishu.cn/wiki/wiki_token")
    assert calls[1] == ("resolve", "wiki_token")
    assert calls[2][0] == "docx"


def test_read_product_doc_text_rejects_non_feishu_url():
    try:
        read_product_doc_text("https://example.com/not-feishu")
    except ProductDocError as exc:
        assert "飞书" in str(exc) or "feishu" in str(exc).lower()
    else:
        raise AssertionError("expected ProductDocError")


def test_rewrite_image_prompt_asks_llm_to_weave_product_theme():
    def fake_analyze(images, prompt, schema, **kwargs):
        assert "clean app logo" in prompt
        assert "plant care" in prompt
        assert 'The only lettering in the image must remain the app name "Momo"' in prompt
        assert "letter-by-letter spelling" in prompt
        return {"prompt": "A lush green wordmark for a plant care app named Momo."}

    rewritten = rewrite_image_prompt(
        compiled_prompt="clean app logo Momo",
        theme="word",
        app_name="Momo",
        product_theme="theme: plant care; suggested prop: leaf; mood: fresh green",
        analyzer=fake_analyze,
    )
    assert rewritten == "A lush green wordmark for a plant care app named Momo."


def test_rewrite_instruction_locks_cartoon_app_name():
    def fake_analyze(images, prompt, schema, **kwargs):
        assert 'The only lettering in the image must remain the app name "Motivo"' in prompt
        assert "letter-by-letter spelling" in prompt
        return {"prompt": "A cartoon logo spelling Motivo."}

    rewritten = rewrite_image_prompt(
        compiled_prompt="cartoon mascot skeleton",
        theme="cartoon",
        app_name="Motivo",
        product_theme="theme: chat; suggested prop: bubble; mood: warm",
        analyzer=fake_analyze,
    )
    assert rewritten == "A cartoon logo spelling Motivo."
