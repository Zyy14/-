"""据 App 描述 + 全部截图，用 Gemini 多模态一次生成 N 条英文页面文案。

N = 截图张数，输出顺序与截图一一对应（直接落到每页 title）。带「字数 / 字符 /
动词」三道红线的校验重试回路，并跨运行维护一份动词台账，让历次 slogan 的首动词
物理去重。

设计要点（详见 plans/63-feishu-slogan.md 与设计文档）：
- 结构锁死：每条恰好 WORDS_PER_SLOGAN 个英文单词，无多余介词 / 修饰。
- 字符等宽：连空格每条精确 TARGET_CHARS 字符（None = 不锁）。
- 抗干扰：忽略截图上的占位假字，文案 100% 基于产品文档定位 / 功能。
- 动词去重：注入 used_verbs.json 历史首词 + 封杀 BANNED_WORDS。
- 叙事节奏：前半数截图拔高立意（情绪 / 圈层 / 生活方式），后半数优雅结合核心
  功能；奇数前半向下取整（N=5 → 前 2 后 3）。
- 尺度切换：SLOGAN_SCALE 选 social / neutral 对应策略段。

容错：调用异常（超时 / 限流 / 抖动）与校验不达标都走同一条重试回路（上限
MAX_RETRIES）；重试耗尽仍拿不到达标结果 → 返回尽力结果（最接近一版，或全程异常时
全空占位），绝不抛、不阻塞导入。校验逻辑全部抽成纯函数，可离线单测。

多模态范式复用 config.get_client() + core/product_profile.py（gemini-3.5-flash +
client.models.generate_content）。
"""
from __future__ import annotations

import json
import logging
import re
import threading
from pathlib import Path

logger = logging.getLogger(__name__)

# ── 模块顶部静态常量（写死，改代码即调，不做 CLI 参数 / 表格列）─────────────
SLOGAN_SCALE = "neutral"   # "social"（隐晦社交向）| "neutral"（绝对中性向）
WORDS_PER_SLOGAN = 3       # 每条单词数
TARGET_CHARS = 16          # 每条精确字符数（含空格）；None = 不锁字符数
MAX_RETRIES = 3            # 字数 / 字符 / 动词校验不达标时的重试上限
# 封杀的低级工具词（首词命中即违规，改用具场景感的高级动词）。
BANNED_WORDS = {
    "save", "add", "share", "upload", "click", "tap", "open",
    "get", "use", "make", "do", "go", "try", "see", "view",
}
# 跨运行动词台账：历史所有 slogan 的首动词，物理去重。运行期数据，不入 git。
VERBS_LEDGER = Path(__file__).resolve().parent / "_state" / "used_verbs.json"

# 进程内写锁：append_used_verbs 是「读全量→并入→写回」，并发导入多行时会相互覆盖
# 丢动词，用一把模块级锁把这个读-改-写串行化。load_used_verbs 是纯读，不加锁。
# 已知弱化：并发各行在各自开头 load_used_verbs()，看不到对方本轮的首动词，故同一
# 批并发行间的首动词去重会略弱（不丢数据，只是去重不跨并发行）。
_VERBS_LOCK = threading.Lock()


# ── 纯函数：校验 / 归一 / 台账（不调 LLM，可离线单测）──────────────────────
def _norm_word(word: str) -> str:
    """归一单词：小写、去首尾标点。空回落空串。"""
    if not word:
        return ""
    return word.strip().strip(".,!?;:\"'()[]{}—-").lower()


def first_verb(slogan: str) -> str:
    """取 slogan 首词（小写归一），供台账记录与禁用注入。空回落空串。"""
    if not slogan:
        return ""
    parts = str(slogan).strip().split()
    if not parts:
        return ""
    return _norm_word(parts[0])


def validate_slogans(slogans, banned_first_words=None) -> list[str]:
    """逐条校验 slogan，返回违规反馈文案列表（空 = 全通过）。

    每条查三道红线：
      - 单词数 == WORDS_PER_SLOGAN
      - 字符数 == TARGET_CHARS（None 则跳过此项）
      - 首词不在 banned_first_words（历史台账）∪ BANNED_WORDS（封杀表）
    """
    banned = {_norm_word(w) for w in (banned_first_words or set())}
    banned |= {_norm_word(w) for w in BANNED_WORDS}
    banned.discard("")

    violations: list[str] = []
    for i, raw in enumerate(slogans or [], start=1):
        text = str(raw or "").strip()
        words = text.split()
        if len(words) != WORDS_PER_SLOGAN:
            violations.append(
                f"第{i}条「{text}」有{len(words)}个单词，需恰好{WORDS_PER_SLOGAN}个"
            )
        if TARGET_CHARS is not None and len(text) != TARGET_CHARS:
            violations.append(
                f"第{i}条「{text}」{len(text)}字符，需恰好{TARGET_CHARS}字符（含空格）"
            )
        fv = first_verb(text)
        if fv and fv in banned:
            violations.append(f"第{i}条首词用了被禁用的「{fv}」，请换全新的高级动词")
    return violations


def build_retry_feedback(violations) -> str:
    """把违规列表拼成给 LLM 的具体反馈段。空列表回落空串。"""
    items = [v for v in (violations or []) if v]
    if not items:
        return ""
    lines = "\n".join(f"  - {v}" for v in items)
    return (
        "上一版以下条目不达标，请只修正这些问题、保持其余条目风格不变后重新输出全部"
        f"文案：\n{lines}"
    )


def load_used_verbs() -> set[str]:
    """读动词台账，返回历史首动词集合。缺失 / 损坏 / 非法结构回落空集。"""
    try:
        if not VERBS_LEDGER.exists():
            return set()
        data = json.loads(VERBS_LEDGER.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return set()
    if not isinstance(data, list):
        return set()
    out = {_norm_word(str(v)) for v in data if isinstance(v, str)}
    out.discard("")
    return out


def append_used_verbs(verbs) -> None:
    """把首动词并入台账（去重、排序写回）。目录不存在则建。失败静默不抛。"""
    incoming = {_norm_word(str(v)) for v in (verbs or [])}
    incoming.discard("")
    if not incoming:
        return
    with _VERBS_LOCK:
        merged = sorted(load_used_verbs() | incoming)
        try:
            VERBS_LEDGER.parent.mkdir(parents=True, exist_ok=True)
            VERBS_LEDGER.write_text(
                json.dumps(merged, ensure_ascii=False, indent=2), encoding="utf-8"
            )
        except OSError as e:  # noqa: BLE001 — 台账写失败不阻塞导入。
            logger.warning(f"写动词台账失败（忽略）: {e}")


# ── Prompt 组装 ────────────────────────────────────────────────────────────
def _scale_block() -> str:
    """按 SLOGAN_SCALE 注入尺度策略段。"""
    if SLOGAN_SCALE == "social":
        return (
            "TONE — SOCIAL（隐晦社交向）：表面是实用工具的克制表达，字里行间留出"
            "情感想象空间，隐隐暗示寻找同好 / 灵魂共鸣 / 日常羁绊，但绝不直白点破"
            "「交友」「匹配」字样。"
        )
    return (
        "TONE — NEUTRAL（绝对中性向）：彻底切断任何交友 / 匹配 / 社交暗示，回归"
        "极简克制的高品质记录 / 效率工具定位，措辞干净专业、过审优先。"
    )


def build_prompt(description: str, n: int, banned_first_words=None) -> str:
    """组装多模态文案生成的文字 prompt（不含图片）。"""
    front = n // 2          # 前半数（拔高立意）；奇数向下取整
    back = n - front        # 后半数（结合功能）
    banned = sorted({_norm_word(w) for w in (banned_first_words or set())} - {""})
    char_rule = (
        f"- 字符等宽：每条连空格在内精确 {TARGET_CHARS} 个字符（既不多也不少）。\n"
        if TARGET_CHARS is not None else ""
    )
    banned_rule = (
        f"- 动词去重：以下首词已被历史文案用过，禁止再用，请换全新的高级动词：{', '.join(banned)}。\n"
        if banned else ""
    )
    if front > 0 and back > 0:
        rhythm = (
            f"- 叙事节奏（共 {n} 张，顺序对应）：前 {front} 条拔高立意——讲情绪价值 / "
            f"生活方式 / 圈层共鸣，脱离具体功能；后 {back} 条优雅地结合 App 核心功能，"
            "但仍要有质感、不堆砌功能名词。\n"
        )
    elif n == 1:
        rhythm = "- 仅 1 条：在一句话里同时点立意与核心价值，优雅克制。\n"
    else:
        rhythm = f"- 叙事节奏：{n} 条整体由抽象立意平滑过渡到具体价值。\n"

    return (
        "你是顶级 App Store 截图文案撰写专家。下面给你一个 App 的产品文档描述，以及"
        f"它的 {n} 张应用截图（按展示顺序排列）。请生成 {n} 条**英文**页面文案，"
        "顺序与截图一一对应。\n\n"
        f"【产品文档描述】\n{(description or '').strip() or '(描述缺失，仅依据截图与下述规范)'}\n\n"
        "【硬性规范】\n"
        f"- 结构锁死：每条恰好 {WORDS_PER_SLOGAN} 个英文单词，不多不少，无多余介词 / 冠词 / 修饰词堆砌。\n"
        f"{char_rule}"
        "- 抗干扰：截图上可能有占位假字（placeholder / lorem 等），一律忽略；文案 100% 基于"
        "上面的产品文档定位与功能，绝不照抄截图文字。\n"
        f"{banned_rule}"
        "- 每条首动词彼此不同，且都是有场景感的高级动词，避免 save/add/share/click 这类低级工具词。\n"
        f"{rhythm}"
        f"{_scale_block()}\n\n"
        "【输出格式】\n"
        f"只输出一个 JSON 数组，含恰好 {n} 个字符串，顺序对应第 1..{n} 张截图，"
        "不要任何额外解释、编号或 Markdown 包裹。"
    )


# ── 主函数 ─────────────────────────────────────────────────────────────────
def _placeholder(n: int) -> list[str]:
    """LLM 不可用时的安全占位：n 个空串（落盘时即留空 title，不阻塞）。"""
    return ["" for _ in range(max(0, n))]


def _parse_slogans(text: str, n: int) -> list[str]:
    """把 LLM 返回的文本解析成 n 条字符串。

    优先解析 JSON 数组；解析失败时退而按行切。无论如何裁/补到恰好 n 条。
    """
    out: list[str] = []
    raw = (text or "").strip()
    # 去掉可能的 ```json fenced 包裹
    fence = re.match(r"^```(?:json)?\s*(.*?)\s*```$", raw, re.DOTALL)
    if fence:
        raw = fence.group(1).strip()
    try:
        data = json.loads(raw)
        if isinstance(data, list):
            out = [str(x).strip() for x in data]
    except ValueError:
        out = []
    if not out:
        out = [ln.strip() for ln in raw.splitlines() if ln.strip()]
    # 裁 / 补到恰好 n 条
    out = out[:n]
    while len(out) < n:
        out.append("")
    return out


def generate(description: str, screenshots: list, n: int) -> list[str]:
    """据 App 描述 + 全部截图，生成 n 条英文页面文案（顺序与截图对应）。

    LLM 不可用或重试耗尽仍不达标 → 返回尽力结果（不抛、不阻塞）。
    """
    if not n or n <= 0:
        return []

    banned_first = load_used_verbs()

    # 取 client：无 client / 异常 → 安全占位回落。
    try:
        import config
        client = config.get_client()
    except Exception as e:  # noqa: BLE001
        logger.warning(f"slogan 生成无可用 LLM client，返回占位: {e}")
        return _placeholder(n)
    if client is None:
        logger.warning("slogan 生成 client 为 None，返回占位")
        return _placeholder(n)

    from google.genai import types

    img_parts = []
    for img in (screenshots or []):
        if isinstance(img, (bytes, bytearray)):
            img_parts.append(
                types.Part.from_bytes(data=bytes(img), mime_type="image/png")
            )

    base_prompt = build_prompt(description, n, banned_first)
    best: list[str] | None = None
    best_violation_count = None
    feedback = ""
    call_failed = False  # 最后一次尝试是否因调用异常告终（用于耗尽后的日志区分）

    for attempt in range(1, MAX_RETRIES + 1):
        prompt = base_prompt if not feedback else f"{base_prompt}\n\n【上一版反馈】\n{feedback}"
        try:
            resp = client.models.generate_content(
                model="gemini-3.5-flash",
                contents=[prompt, *img_parts],
                config=types.GenerateContentConfig(
                    thinking_config=types.ThinkingConfig(thinking_level="low"),
                    response_mime_type="application/json",
                    response_schema=dict(type="ARRAY", items=dict(type="STRING")),
                ),
            )
            slogans = _parse_slogans(getattr(resp, "text", "") or "", n)
        except Exception as e:  # noqa: BLE001 — 调用异常：也重试（超时 / 限流 / 抖动多为瞬时）。
            call_failed = True
            logger.warning(f"slogan 第 {attempt}/{MAX_RETRIES} 次生成调用失败: {e}")
            if attempt < MAX_RETRIES:
                # 调用异常无「上一版」可反馈，清空 feedback 让下次用原始 prompt 重发。
                feedback = ""
                continue
            break  # 末次仍异常：退出回路，用已有最优或占位。

        call_failed = False
        violations = validate_slogans(slogans, banned_first)
        if best is None or len(violations) < best_violation_count:
            best = slogans
            best_violation_count = len(violations)
        if not violations:
            logger.info(f"slogan 第 {attempt} 次生成全部达标: {slogans}")
            break
        logger.info(
            f"slogan 第 {attempt}/{MAX_RETRIES} 次有 {len(violations)} 处违规，重试"
        )
        feedback = build_retry_feedback(violations)
    else:
        if best is not None and best_violation_count:
            logger.warning(
                f"slogan 重试 {MAX_RETRIES} 次仍有 {best_violation_count} 处违规，"
                f"取最接近一版: {best}"
            )

    if call_failed and best is None:
        logger.warning(f"slogan 重试 {MAX_RETRIES} 次调用均异常，返回占位（全空）")

    result = best if best is not None else _placeholder(n)
    # 把每条首动词追加进台账（即便重试耗尽也记，避免下次重复）。
    append_used_verbs([first_verb(s) for s in result if s])
    return result
