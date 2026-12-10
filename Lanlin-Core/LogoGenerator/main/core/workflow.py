from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Optional

from core.image_generator import ImageGenerator, ImageInput
from core.style_analyzer import StyleAnalyzer
from utils.logger import logger

_DEFAULT_ANALYSIS_PROMPT = """\
你是一位专业的社交媒体运营设计师。请分析这张卡通IP logo图片，\
提取让它具有「社交传播力」的设计决策，严格按以下格式输出两个部分：

[FIXED_DNA]
提取以下「必须继承」的社交感特征（新设计必须保留这些特质）：
1. 视觉冲击力：第一眼最吸引注意的设计元素是什么（如「超大眼睛占脸部40%」「强对比配色」）
2. 情感共鸣点：角色传递什么情绪、让人想转发或使用的原因（如「纯真快乐」「治愈感」「活泼调皮」）
3. 记忆符号：最独特、最容易被记住的视觉符号（如「腮红」「标志性配色」「夸张比例」「特殊配件」）
4. 社交构图：角色如何在画面中呈现才能最大化社交感（如「正面居中」「眼神直视观众」「占画面60%」）
5. 配色能量：配色方案给人的感觉（如「高饱和度活力感」「清新糖果色」「低调治愈色」）

[VARIABLE_HINTS]
以下维度可以变化（新设计应在这些方向上做差异化）：
6. 渲染风格（当前：X，新设计可选：3D充气/2D扁平/半3D）
7. 描边（当前：有/无，新设计可自由选择）
8. 角色形态（当前：X，新设计应选不同形态）
9. 配色（当前主色：X，新设计应避免重复）
10. 背景配色（当前：X，新设计应避免重复）

每条不超过40字。严格按上述格式输出，不要输出标题文字本身。\
"""

_DEFAULT_EXPAND_PROMPT = """\
You are a world-class cartoon IP logo designer. Generate {count} HIGHLY DIVERSE English prompts for cartoon IP logo images.

════════════════════════════════════════════════════════════
MANDATORY SOCIAL DNA — these qualities MUST appear in EVERY prompt. Do NOT skip or modify them:
{fixed_dna}
════════════════════════════════════════════════════════════

For diversity, avoid repeating these elements from the reference (choose different ones):
{variable_hints}

User requirements (strictly follow, especially any "no X" rules):
{user_prompt}

━━━ WHAT MAKES A GREAT CARTOON IP LOGO ━━━
- Instantly recognizable at small sizes (avatar, app icon)
- Character has a clean, strong silhouette — the background always reads as background
- Strong emotional expression that makes people want to share it
- Composition varies: character can be centered OR anchored to a corner with open space — both work great as app icons (see WeChat, Line, KakaoTalk for reference)
- When character is in a corner: the open background area should have one bold accent element (large star, sparkle, geometric shape) in the opposite corner for visual balance
- The Social DNA above is what gives this IP its shareable quality — honor it

━━━ DIVERSITY MATRIX — pick ONE per dimension, never repeat combos ━━━

D1 · CHARACTER CONCEPT (original IP, unrelated to reference images):
  A) chubby round creature with stubby limbs and rosy cheeks
  B) oversized-head animal (bear/bunny/cat/panda) — head 65% height, tiny body
  C) food/object brought to life with an expressive face
  D) animal face close-up portrait — just face and ears, badge-style
  E) abstract shape with face — star/cloud/teardrop, strong silhouette
  F) plant/nature spirit — small botanical form with cheerful face
  G) geometric character — rounded squares/circles, clean modern icon
  H) celestial form — moon/sun/planet with soft expression

D2 · RENDERING STYLE (choose freely — quality over consistency):
  A) 3D inflatable toy — no outline, edges defined by light and shadow, glossy candy finish
  B) 2D flat with double outline — inner colored line + outer white ring, sticker aesthetic
  C) semi-3D hybrid — bold outline + inner 3D lighting, best of both worlds
  D) soft 3D — subtle outline, rounded form, gentle glow and sheen

D3 · BODY PROPORTION:
  A) super chibi — head 65–70%, no neck, tiny body
  B) face portrait only — head fills frame, ears/top of shoulders visible
  C) compact full body — complete figure, balanced and grounded
  D) wide squat — broader than tall, arms close to body
  E) blob form — shape-dominant, no distinct limbs

D3b · COMPOSITION PLACEMENT (vary this — do NOT always center):
  A) centered hero — character fills 55–65% of canvas, equal margins, classic icon
  B) corner anchor — character sits in bottom-right or bottom-left corner (40% of canvas), large open background above/beside with a bold decoration element (star, sparkle, badge) in the opposite corner
  C) off-center lower — character at bottom 40%, generous sky/background space above, creates depth
  D) close crop portrait — character's face fills 75% of frame, slight bleed at edges, very intimate
  E) off-center left — character at left 45%, right side is clean background with one accent element

D4 · EXPRESSION & POSE (social and engaging):
  A) joyful open smile — big grin, bright wide eyes, arms slightly open
  B) confident wave — slight smile, one hand raised at shoulder height
  C) playful wink — one eye closed, smirk, charming and mischievous
  D) sweet shy — small smile, gentle downcast eyes, rosy blush
  E) excited surprise — eyes wide open, eyebrows raised, mouth open in delight

D5 · CHARACTER COLOR PALETTE (must differ from variable_hints colors):
  A) bubblegum pink #FF6EB4 + cream #FFF8F0 + gold #FFD700
  B) vivid cobalt #1A56FF + lime green #B4FF00 + white
  C) deep violet #7C3AED + amber #F59E0B + lilac
  D) sage mint #4ADE80 + off-white #FAFAFA + forest green
  E) cherry red #EF4444 + blush #FBCFE8 + ivory
  F) deep teal #0D9488 + seafoam #6EE7B7 + bright white
  G) warm coral #FF6B6B + sky blue #87CEEB + cream
  H) golden yellow #FACC15 + chestnut #92400E + cream white

D6 · BACKGROUND (must differ from variable_hints colors, enhance social energy):
  A) warm gradient — apricot to buttery yellow, radial from center
  B) cool gradient — pale sky blue to white, top-to-bottom
  C) vibrant pop — bold magenta to hot orange, diagonal
  D) fresh mint — light green to pale yellow, soft vignette
  E) dreamy lavender — soft purple to pale pink, radial
  F) pure white — studio clean, all focus on character
  G) sunny warm — bright yellow to soft orange, radial glow

D7 · BACKGROUND DECORATION (40% of prompts: no decoration):
  None — clean background, full focus on character
  OR one of:
  - small scattered geometric shapes (dots, triangles) in muted tones
  - soft floating translucent bubbles
  - sparkle stars / twinkle accents
  - subtle dot grid pattern

━━━ OUTPUT RULES ━━━
- Open each prompt by naturally embedding the FIXED DNA qualities (don't list them, weave them in)
- Then describe: character concept, rendering style, colors, expression, background
- Each prompt must be self-contained, richly detailed, immediately usable
- Output ONLY a valid JSON array: ["prompt1", "prompt2", ...]
"""


@dataclass
class WorkflowResult:
    image_bytes: bytes
    style_descriptions: list[str]
    merged_prompt: str
    expanded_prompts: list[str] = field(default_factory=list)


@dataclass
class WorkflowProgress:
    stage: str          # "analyzing" | "expanding" | "generating"
    current: int
    total: int
    message: str


def _merge_style_lines(descriptions: list[str]) -> str:
    """把多张参考图的描述合并成一个综合 style block（供兜底和单图场景使用）。"""
    if not descriptions:
        return ""
    if len(descriptions) == 1:
        return descriptions[0]
    return "\n".join(
        f"参考图{i + 1}风格：{desc}" for i, desc in enumerate(descriptions)
    )


def _assign_style_blocks(descriptions: list[str], count: int) -> list[str]:
    """
    为 count 条 expanded prompt 各自分配一个「主参考」风格描述。

    策略：
    - 如果只有 1 张参考图：所有 prompt 共用同一个描述（后续靠 diversity matrix 拉开差异）
    - 如果有多张参考图：轮流分配，使每条 prompt 优先以某张参考图为主
      同时附上其他图的描述作为「次要参考」，避免完全割裂
    """
    if not descriptions:
        return [""] * count
    if len(descriptions) == 1:
        return [descriptions[0]] * count

    result: list[str] = []
    n = len(descriptions)
    for i in range(count):
        primary_idx = i % n
        primary = descriptions[primary_idx]
        others = [
            f"  - 参考图{j + 1}（次要参考，继承质感）：{desc[:80]}…"
            for j, desc in enumerate(descriptions)
            if j != primary_idx
        ]
        block = f"主参考图{primary_idx + 1}风格（重点继承）：\n{primary}"
        if others:
            block += "\n\n其他参考图（质感参考，不作为主导）：\n" + "\n".join(others)
        result.append(block)
    return result


def _final_prompt(merged_descriptions_block: str, user_prompt: str) -> str:
    merged = merged_descriptions_block.strip()
    if not merged:
        return user_prompt
    if user_prompt.strip():
        return f"{merged}\n\n用户要求：{user_prompt}"
    return merged


class StyleWorkflow:
    def __init__(self, analyzer: StyleAnalyzer, generator: ImageGenerator) -> None:
        self._analyzer = analyzer
        self._generator = generator

    def _expand_prompts(
        self,
        fixed_dna: str,
        variable_hints: str,
        user_prompt: str,
        count: int,
        expand_prompt_template: str,
    ) -> list[str]:
        """
        调用 Gemini 生成 count 条差异化的生图 prompt（JSON 数组格式）。
        失败时返回空列表。
        """
        import json as _json
        import httpx

        filled = expand_prompt_template.format(
            count=count,
            fixed_dna=fixed_dna,
            variable_hints=variable_hints,
            user_prompt=user_prompt,
        )

        base_url = self._analyzer._base_url
        api_key = self._analyzer._api_key
        model = self._analyzer._model
        url = f"{base_url}/v1beta/models/{model}:generateContent"
        body = {"contents": [{"parts": [{"text": filled}]}]}
        headers = {"Authorization": f"Bearer {api_key}"}
        params = {"key": api_key}

        try:
            with httpx.Client(timeout=httpx.Timeout(60.0)) as client:
                resp = client.post(url, headers=headers, params=params, json=body)
        except Exception as exc:
            logger.warning("prompt 扩散 HTTP 失败: %s", exc)
            return []

        if resp.status_code != 200:
            logger.warning("prompt 扩散 API 错误 (HTTP %s): %s", resp.status_code, resp.text[:200])
            return []

        data = resp.json()
        raw = ""
        try:
            parts = data["candidates"][0]["content"]["parts"]
            for part in parts:
                if isinstance(part, dict) and "text" in part:
                    raw = part["text"].strip()
                    break
        except (KeyError, IndexError, TypeError):
            pass

        if not raw:
            logger.warning("prompt 扩散响应无文本")
            return []

        # 去除可能的 markdown 代码块包裹
        if raw.startswith("```"):
            lines = raw.splitlines()
            inner = lines[1:-1] if lines and lines[-1].strip() in ("```", "```json") else lines[1:]
            raw = "\n".join(inner)

        try:
            parsed = _json.loads(raw)
            if isinstance(parsed, list) and all(isinstance(p, str) for p in parsed):
                logger.info("prompt 扩散成功，共 %s 条", len(parsed))
                return [p.strip() for p in parsed if p.strip()]
        except _json.JSONDecodeError:
            pass

        logger.warning("prompt 扩散返回内容无法解析为 JSON 数组: %s", raw[:300])
        return []

    def run(
        self,
        reference_images: list[ImageInput],
        user_prompt: str,
        count: int,
        *,
        size: Optional[str] = None,
        provider: Optional[str] = None,
        analysis_prompt: str = _DEFAULT_ANALYSIS_PROMPT,
        on_progress: Optional[Callable[[WorkflowProgress], None]] = None,
    ) -> list[WorkflowResult]:
        style_descriptions: list[str] = []
        total_refs = len(reference_images)

        for i, img in enumerate(reference_images):
            try:
                desc = self._analyzer.analyze([img], analysis_prompt)
                style_descriptions.append(desc.strip())
            except Exception as exc:
                logger.warning(
                    "参考图风格分析失败 (第 %s/%s 张): %s",
                    i + 1,
                    total_refs,
                    exc,
                )

            if on_progress is not None:
                on_progress(
                    WorkflowProgress(
                        stage="analyzing",
                        current=i + 1,
                        total=total_refs,
                        message=f"已分析第 {i + 1}/{total_refs} 张参考图",
                    )
                )

        merged_block = _merge_style_lines(style_descriptions)
        base_prompt = _final_prompt(merged_block, user_prompt)

        # 从每张参考图的描述中提取 FIXED_DNA 和 VARIABLE_HINTS
        fixed_dna_parts: list[str] = []
        variable_hints_parts: list[str] = []
        for desc in style_descriptions:
            if "[FIXED_DNA]" in desc and "[VARIABLE_HINTS]" in desc:
                parts = desc.split("[VARIABLE_HINTS]", 1)
                fixed_part = parts[0].replace("[FIXED_DNA]", "").strip()
                variable_part = parts[1].strip()
                fixed_dna_parts.append(fixed_part)
                variable_hints_parts.append(variable_part)
            else:
                # 兜底：整段都作为 fixed_dna
                fixed_dna_parts.append(desc.strip())

        if len(fixed_dna_parts) == 1:
            combined_fixed_dna = fixed_dna_parts[0]
        else:
            combined_fixed_dna = "\n\n".join(
                f"Reference image {i + 1} style DNA:\n{part}"
                for i, part in enumerate(fixed_dna_parts)
            )

        if len(variable_hints_parts) == 1:
            combined_variable_hints = variable_hints_parts[0]
        elif variable_hints_parts:
            combined_variable_hints = "\n".join(
                f"Ref {i + 1}: {part}" for i, part in enumerate(variable_hints_parts)
            )
        else:
            combined_variable_hints = "(no specific hints)"

        # 扩散：让 Gemini 生成 count 条差异化 prompt
        if on_progress is not None:
            on_progress(WorkflowProgress(
                stage="expanding",
                current=0,
                total=1,
                message=f"正在生成 {count} 条差异化提示词（{len(style_descriptions)} 张参考图）…",
            ))

        expanded = self._expand_prompts(
            fixed_dna=combined_fixed_dna,
            variable_hints=combined_variable_hints,
            user_prompt=user_prompt,
            count=count,
            expand_prompt_template=_DEFAULT_EXPAND_PROMPT,
        )

        # 若扩散失败或数量不足，用 base_prompt 补齐
        while len(expanded) < count:
            expanded.append(base_prompt)
        expanded = expanded[:count]

        if on_progress is not None:
            on_progress(WorkflowProgress(
                stage="expanding",
                current=1,
                total=1,
                message=f"差异化提示词已生成（{len([p for p in expanded if p != base_prompt])} 条来自扩散，{len([p for p in expanded if p == base_prompt])} 条使用兜底）",
            ))

        gen_provider = provider if provider is not None else "openai_images"
        results: list[WorkflowResult] = []

        for i in range(count):
            current_prompt = expanded[i]
            try:
                image_result = self._generator.generate(
                    current_prompt,
                    size=size,
                    provider=gen_provider,
                    n=1,
                )
                if not image_result.images:
                    logger.warning(
                        "文生图返回空结果 (第 %s/%s 次)",
                        i + 1,
                        count,
                    )
                else:
                    results.append(
                        WorkflowResult(
                            image_bytes=image_result.images[0],
                            style_descriptions=list(style_descriptions),
                            merged_prompt=current_prompt,
                            expanded_prompts=list(expanded),
                        )
                    )
            except Exception as exc:
                logger.warning(
                    "文生图失败 (第 %s/%s 次): %s",
                    i + 1,
                    count,
                    exc,
                )

            if on_progress is not None:
                on_progress(
                    WorkflowProgress(
                        stage="generating",
                        current=i + 1,
                        total=count,
                        message=f"已生成第 {i + 1}/{count} 张图片",
                    )
                )

        return results


def create_workflow(
    analyzer: StyleAnalyzer,
    generator: ImageGenerator,
) -> StyleWorkflow:
    return StyleWorkflow(analyzer, generator)
