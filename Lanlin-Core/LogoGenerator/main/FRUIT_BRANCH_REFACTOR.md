# Fruit 主题双分支改造方案（交接文档）

> 目标：让 fruit 主题在现有"暗示分支"之外，正确支持新加的"潮酷分支"（`cool_mascot` / `sparkle_pop`）。
> 词库 `logo_workflow/fruit/prompt_library.json` 已更新为 8 类 24 条，**本次只改 `logo_workflow.py`**。

---

## 背景：为什么不能只把新类别加进 rotation

新类别 `cool_mascot`（墨镜/酷脸）和 `sparkle_pop`（描边卡通 + ✨）跟现有架构有三层冲突：

1. **规则冲突**：`_FRUIT_SENSUAL_RULES`（logo_workflow.py:662-672）硬写死
   `"no sunglasses / no cartoon face / no eyes / never cute, kawaii / never anthropomorphized"`，
   却在 **4 个点**无差别按 `theme=='fruit'` 注入。选中潮酷类别时约束自相矛盾，出图失败或退回暗示风。
   - 注入点：`845`（direct combo clause 内）、`1088`（LLM 硬约束）、`1204`（fallback）、`1927`（direct 模式 neg）
   - 注意 `845` + `1927` 在 direct 模式下是**重复注入**，本次顺手修掉。

2. **时序脱钩**：combo 在生成循环（1833）用**单一主题级 matrix** 提前生成；
   而 `target_category` 在 `_build_logo_prompt` 内部（913）才随机选。
   要"按分支拆 matrix"，必须让 **category 先于 combo 确定**。

3. **LLM 框架硬编码**：fruit 的 LLM prompt 开场白（1064-1067）和硬约束（1087）整段是暗示调性
   （"dating app innuendo / wet / sensually inviting"），选中潮酷类别时框架本身就矛盾。

---

## 关键数据流（已确认）

- `base_pool` 每条都带 `_cat` 标签（来自 JSON 类别键，1762-1767）→ direct 模式可靠判分支。
- `_pick_base_prompt()`（1793-1822）当前只返回 `prompt` 字符串，单一调用点（1832）。
- `_assign_combo(used_hashes, variation_matrix)`（786）按传入 matrix 逐维度随机。
- `_build_logo_prompt(...)` 调用点唯一（1941）。
- `target_category` 当前在 `_build_logo_prompt` 内部 913 行随机选（与 base 不同的类别）。

---

## 改动清单

### A. 常量层（logo_workflow.py 564-672 区段）

**A1. `_FRUIT_CATEGORY_DESCS`（564-590）补 2 条：**
```python
    "cool_mascot": (
        "a single fruit character with attitude — wearing sunglasses or a cool, confident "
        "expression, designer-toy / sticker vibe, stylish and edgy, deliberately NOT cutesy or "
        "kiddie kawaii"
    ),
    "sparkle_pop": (
        "a clean, appetizing fruit (not anthropomorphized) rendered in bold cartoon style with a "
        "thick black outline, glossy fills, and a few sparkle ✨ accents, bright and poppy"
    ),
```

**A2. `_FRUIT_CATEGORY_ROTATION`（592）追加 2 键：**
```python
_FRUIT_CATEGORY_ROTATION = ["rear_lobes", "glossy_cleft", "juicy_splash", "paired_glossy",
                            "curved_form", "dewy_closeup", "cool_mascot", "sparkle_pop"]
```

**A3. 规则拆 3 套**（保留 `_FRUIT_SENSUAL_RULES` 原文不动，新增两条）：
```python
# 潮酷吉祥物分支：允许墨镜 / 酷表情 / 拟人，但锁死"有态度、非低龄萌"
_FRUIT_MASCOT_RULES = (
    "The fruit is a stylized character mascot with attitude — it MAY wear sunglasses and have a "
    "cool, confident, or playful face. Designer-toy / vinyl-sticker aesthetic: bold, clean, edgy. "
    "Strictly avoid a childish, kiddie, chibi, or saccharine-kawaii look — keep it stylish and "
    "grown-up-cool, not a kids' cartoon. No text, no speech bubbles. Tasteful and non-explicit."
)

# 闪点卡通分支：干净水果（不拟人）+ 粗描边 + ✨，非湿润性感调性
_FRUIT_POP_RULES = (
    "The fruit is the only subject, rendered as a clean, appetizing real fruit — NOT "
    "anthropomorphized (no face, eyes, mouth, or limbs). Bold cartoon treatment: thick black "
    "outline, glossy flat fills, a few sparkle ✨ accents. Bright, poppy, and modern — not "
    "sensual, not wet-and-dripping. No text, no speech bubbles."
)
```

**A4. 新增潮酷分支共用 matrix**（紧跟 `_FRUIT_VARIATION_MATRIX` 之后，594-656 区段附近）：
`cool_mascot` 与 `sparkle_pop` **共用**此 matrix，靠规则区分而非 matrix。
```python
_FRUIT_PLAYFUL_VARIATION_MATRIX = {
    "fruit_type": [
        "strawberry", "banana", "lemon", "lemon with a cut slice", "cherry pair",
        "watermelon slice", "pineapple", "orange", "kiwi", "grape cluster",
    ],
    "presentation": [
        "floating centered", "angled dynamic tilt", "bold single hero",
        "slight 3/4 turn", "symmetrical balanced", "diagonal composition",
        "spotlight-focus", "playful bounce pose",
    ],
    "color_palette": [
        "bright saturated pop", "candy pastel", "neon vivid", "warm sunny tones",
        "complementary contrast", "macaron soft hues", "bold primary", "holographic iridescent",
    ],
    "surface_detail": [
        "clean glossy fill", "matte flat", "soft cel-shaded", "subtle gradient sheen",
        "bold highlight blocks", "smooth plastic-toy finish", "crisp vector flats",
        "glossy sticker shine",
    ],
    "lighting_style": [
        "even bright studio light", "soft top light", "playful rim light",
        "flat poppy lighting", "gentle gradient glow", "clean key light",
        "bold high-key", "vibrant ambient glow",
    ],
    "background_treatment": [
        "flat solid color", "linear gradient smooth", "radial gradient centered",
        "sparkle-dotted backdrop", "geometric shapes minimal", "halftone dots",
        "duotone two-color", "confetti pop pattern",
    ],
}
```
> `surface_detail` / `lighting_style` 不含"湿润/性感"词，避免污染潮酷出图。

### B. 三个分派辅助函数（放在常量之后、`_assign_combo` 之前；约 786 行前）

```python
_FRUIT_PLAYFUL_CATEGORIES = {"cool_mascot", "sparkle_pop"}

def _fruit_branch(category: str | None) -> str:
    """fruit 类别 → 分支。未知类别默认 suggestive（向后兼容）。"""
    return "playful" if category in _FRUIT_PLAYFUL_CATEGORIES else "suggestive"

def _fruit_rules_for(category: str | None) -> str:
    if category == "cool_mascot":
        return _FRUIT_MASCOT_RULES
    if category == "sparkle_pop":
        return _FRUIT_POP_RULES
    return _FRUIT_SENSUAL_RULES  # 默认 + 所有暗示类别

def _fruit_matrix_for(category: str | None) -> dict:
    return _FRUIT_PLAYFUL_VARIATION_MATRIX if _fruit_branch(category) == "playful" \
        else _FRUIT_VARIATION_MATRIX
```

### C. 时序解耦（生成循环，约 1772-1833）

**C1. `_pick_base_prompt()` 改为返回 `(prompt, cat)`：**
- 当前（1793-1822）只 `return chosen["prompt"]` / `return pick`。
- 改为同时返回选中条目的类别：`return chosen["prompt"], cat`（无类别分支返回 `(pick, None)`）。

**C2. 循环内（1829-1833）按主题分派：**
```python
if mode != "img2img":
    for idx, meta in enumerate(assignments, start=1):
        meta["idx"] = idx
        base_prompt, base_cat = _pick_base_prompt()
        meta["base_prompt"] = base_prompt
        if theme == "fruit":
            if mode == "direct":
                # direct：直接装饰 base_prompt，category = base 自身类别
                target_cat = base_cat or random.choice(_FRUIT_CATEGORY_ROTATION)
            else:
                # llm：选一个与 base 不同的类别（保留现有多样性逻辑）
                others = [c for c in _FRUIT_CATEGORY_ROTATION if c != base_cat]
                target_cat = random.choice(others) if others else _FRUIT_CATEGORY_ROTATION[0]
            meta["target_category"] = target_cat
            meta["combo"] = _assign_combo(_used_combos, _fruit_matrix_for(target_cat))
        else:
            meta["combo"] = _assign_combo(_used_combos, variation_matrix)
```
> 非 fruit 主题保持原逻辑（用 1827 行的主题级 `variation_matrix`）。
> 注意 `_used_combos` 现在跨两个 matrix 共用，hash 含维度名不会冲突，无需改 `_assign_combo`。

### D. 4 个注入点改为按类别

**D1. `_build_logo_prompt` 签名（889-898）**新增参数：
```python
    theme: str = "cartoon",
    target_category: str | None = None,   # 新增
```
内部 910-914：若传入了 `target_category` 就用它，否则维持原随机逻辑（非 fruit / 向后兼容）：
```python
    if target_category is None:
        base_category = _infer_category(style.get("keywords", ""), base_prompt)
        other_categories = [c for c in category_rotation if c != base_category]
        target_category = random.choice(other_categories) if other_categories \
            else (category_rotation[0] if category_rotation else "default")
    target_category_desc = category_descs.get(target_category, "a creative character design")
```

**D2. LLM 模式 fruit 块（1061-1094）**——最大一处编辑，按分支切换开场白 + 硬约束：
```python
    elif theme == "fruit":
        if _fruit_branch(target_category) == "playful":
            intro = (
                "You are a professional illustrator designing playful, eye-catching fruit-themed "
                "app icons for a social app. The icons are bold, modern, and characterful — "
                "stylish pop / designer-toy energy, never childish or kiddie.\n\n"
            )
            appearance = "- Bold, clean, characterful; stylish and modern, not kiddie\n"
        else:
            intro = (
                "You are a professional food photographer and illustrator designing fruit-themed "
                "app icons for a social/dating app. The icons lean on tasteful, implicit "
                "emoji-style innuendo (🍑 curves, 💦 wetness) — alluring and suggestive through "
                "form and lighting, never explicit, never anthropomorphized.\n\n"
            )
            appearance = "- Ripe, glossy, wet, and sensually inviting appearance\n"
        llm_prompt = (
            intro
            + f"## Step 1 — Extract visual principles from reference\n"
            ... （Step1-3 / combo_lines / app_name 部分保持不变）...
            f"Hard constraints:\n"
            f"- Follow the mandatory combo exactly — fruit type, presentation, colors, details are non-negotiable\n"
            + appearance
            + f"- {_fruit_rules_for(target_category)}\n"   # 原 1088 的 _FRUIT_SENSUAL_RULES 改这里
            f"- Square canvas, no rounded corners\n"
            ...（English only 部分不变）...
        )
```

**D3. fallback fruit 块（1191-1206）**：把 1204 的 `{_FRUIT_SENSUAL_RULES}` 改为
`{_fruit_rules_for(target_category)}`。
> 注意：fallback 用的 combo 字段名（fruit_type/surface_detail 等）playful matrix 也有同名键，无需改取值逻辑。

**D4. `_build_direct_combo_clause`（801-859）**：
- 加参数 `category: str | None = None`。
- **删除** 845 行的 `f"{_FRUIT_SENSUAL_RULES}"`（移除重复注入，规则统一由 D5 的 neg 点负责）。

**D5. direct 模式 neg 点（1926-1927）**：
```python
        elif theme == "fruit":
            neg = " " + _fruit_rules_for(meta.get("target_category"))
```
并把 1916 的 `combo_clause = _build_direct_combo_clause(style, combo, theme)` 改为传入类别：
`_build_direct_combo_clause(style, combo, theme, category=meta.get("target_category"))`。
> 此 direct 循环在 `for meta in ...` 内，`meta` 可取 `target_category`（已在 C2 写入）。确认该循环变量名后对齐。

**D6. `_build_logo_prompt` 调用点（1941-1950）**传入类别：
```python
            theme=theme,
            target_category=meta.get("target_category"),
```

---

## 验证（改完必做）

1. 语法 + 导入：`python -c "import logo_workflow"`（在项目根）。
2. JSON 合法性 + 类别对齐：确认 `_FRUIT_CATEGORY_ROTATION` 8 键与 JSON `categories` 键一致。
3. 对每个 fruit 类别 mock 跑一次 `_build_logo_prompt`（llm 与 direct 两路径）：
   - 断言 `cool_mascot` → prompt 含 sunglasses/attitude 措辞，**不含**互斥的 "no sunglasses"。
   - 断言 `sparkle_pop` → 含 sparkle/outline，**不含** "anthropomorphized" 矛盾、不含湿润性感词。
   - 断言暗示类别（如 `rear_lobes`）→ 仍注入 `_FRUIT_SENSUAL_RULES`，行为与改前一致。
4. 清理临时验证脚本。

---

## 不改动 / 爆炸半径

- **不动**：cartoon / beauty / word 三主题任何路径；img2img 模式；JSON 词库（已是 8 类 24 条）。
- **签名变更**：`_pick_base_prompt`（单一调用点）、`_build_logo_prompt`（+ 默认参数，向后兼容）、
  `_build_direct_combo_clause`（+ 默认参数）。
- **安全回退**：所有 `_fruit_rules_for` / `_fruit_matrix_for` 对未知类别默认走 suggestive 分支，
  老数据与非 fruit 主题不受影响。
