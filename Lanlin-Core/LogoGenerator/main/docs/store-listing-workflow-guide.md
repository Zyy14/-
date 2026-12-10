# 上架图工作流 CLI 参考

把 N 张 APP 截图 → N 张上架图（含统一机模 + slogan）+ 1 张商店图（Feature Graphic）。
N 由截图目录里的图片数决定（≥1 张）。

社交类 APP 的视觉适配 + 长周期差异性保证。

**固定约束（写死在 `store_listing_workflow.py` 顶部常量）：**

- `_DEVICE_REF_FILE = store_listing/device_reference.png` — 统一机模参考图。所有上架图 + 商店图生成时都将此图作为**末尾参考图**传给 API，prompt 以"那张空白白屏的设备框"指代它，确保整套图使用同一款手机外观。换机型只需替换这张图。
- `_DEVICE_REF_CLAUSE` — 注入到所有图像 prompt 中的机型锁定说明（按物理特征描述机模参考图，不含品牌词）。
- `_NO_GOOGLE_CLAUSE` — 中性禁令（不含任何品牌词），应用于**所有上架图 + 商店大图**：禁止出现 app-store 徽章、下载按钮、平台 logo、系统 UI chrome 等商店/系统界面元素。

---

## 数据目录

```
store_listing/
├── device_reference.png             # 统一机模参考图（空白白屏设备框，锁定机型外观）
├── layouts.json                     # 18 种上架图布局模板（含半屏/侧边/特写/透视等截图位置）
├── feature_layouts.json             # 3 种商店图布局（混合型）
├── visual_variables.json            # 背景(30) / 光效(4) / 装饰(4) / slogan 设计风格(12)
├── feedback_library.json            # 上架图反馈词库（按 layout_id 分类）
└── feature_feedback_library.json    # 商店图反馈词库

output/
├── store_listing_sessions/
│   ├── used_combinations.json       # 全局已用组合记录（按 app_name 分组）
│   └── {session_id}/                 # session_id = {原始截图文件夹名}_{YYYYMMDD_HHMMSS}，保留来源目录名便于回溯
│       ├── session.json
│       ├── input/                   # 截图与图标的原始副本
│       ├── listing_001.png .. listing_NNN.png  # NNN = 截图数
│       └── feature_graphic.png
├── good_listing_prompts.json        # approved 上架图 prompt 全集
└── good_feature_prompts.json        # approved 商店图 prompt 全集
```

---

## 命令

### generate — 生成一套（N 上架图 + 1 商店图）

最少参数（仅截图目录）：

```bash
python store_listing_workflow.py generate \
  --screenshots ./input/my_screens \
  --provider openai_images_edits
```

完整参数：

```bash
python store_listing_workflow.py generate \
  --screenshots ./input/my_screens \
  --app-name "ChatApp" \
  --app-icon ./input/icon.png \
  --provider openai_images_edits
```

| 参数 | 说明 |
|------|------|
| `--screenshots` | **必填**。截图目录，≥1 张图（按文件名排序，每张对应一张上架图），支持 png / jpg / jpeg / webp |
| `--app-name` | 可选。APP 名称。**缺省时画面不渲染品牌名**（商店图品牌区只放 icon，上架图只渲染 slogan） |
| `--app-icon` | 可选。APP 图标路径。**缺省时商店图完全不渲染 icon**（构图自动重新平衡，由 headline + 设备图承载视觉） |
| `--provider` | 必须支持参考图。默认走 `settings.IMAGE_PROVIDER`，推荐 `openai_images_edits` |

**流程：**
1. 收集截图（设 N = 截图数量）→ 复制到 `output/store_listing_sessions/{session_id}/input/`
2. `StyleAnalyzer` 分析截图整体视觉风格（写入 `style_summary`）
3. LLM 一次性生成 N 条 slogan + 1 条 headline
4. 维度分配：**整套图统一视觉风格** —— 同批次共享同一个 layout（截图摆放位置）+ background + light + slogan_style（slogan 字体/设计），只有 decoration（装饰细节）与 slogan 文案逐张变化；优先选未在 `used_combinations` 出现的 (layout|bg|light|deco) 组合
5. `ThreadPoolExecutor(min(5, N))` 并发生成 N 张上架图（1080×1920，参考图 = [截图, 机模图]）
6. 串行生成 1 张商店图（1024×500，参考图 = [icon?] + N 张截图 + 机模图，机模图固定放末尾）
7. 把"新鲜"组合写入 `used_combinations.json`

> 风格分析（OpenAI 兼容视觉协议）未配置（无 `STYLE_ANALYZER_API_KEY`）时降级跳过；slogan / prompt 也都有静态降级路径。

---

### batch — 批量生成多个 App 的上架图

```bash
python store_listing_workflow.py batch \
  --root ./input/all_apps \
  --provider openai_images_edits
```

| 参数 | 说明 |
|------|------|
| `--root` | **必填**。根目录，其下每个子目录是一个 App 的截图文件夹 |
| `--no-app-name` | 可选。不把目录名当作 App 名,画面不渲染品牌名（等同 generate 不传 `--app-name`） |
| `--provider` | 可选。默认 `openai_images_edits` |

**目录约定：**

```
all_apps/
├── ChatApp/            ← 目录名 = app_name
│   ├── icon.png        ← 可选，有则自动作为 --app-icon
│   ├── screen1.png     ← 截图
│   ├── screen2.png
│   └── screen3.png
├── DateApp/
│   ├── icon.png
│   ├── 01.png
│   └── 02.png
└── SocialApp/
    ├── 1.png
    └── 2.png
```

**行为：**
- 串行逐个 App 执行 `generate` 流程（每个 App 内部仍是 5 路并发）
- 子目录名作为 `--app-name`
- 若子目录内存在 `icon.png`（或 .jpg/.jpeg/.webp），自动作为 `--app-icon`，且不计入截图
- 某个 App 失败时跳过，继续下一个，最终打印汇总（成功/失败列表）

---

### approve — 标记已通过 + 反馈词库

```bash
python store_listing_workflow.py approve \
  --session 20260601_120000 \
  --listing-ids 1,3 \
  --feature-approved
```

| 参数 | 说明 |
|------|------|
| `--session` | session_id |
| `--listing-ids` | 通过的上架图编号，逗号分隔。例 `1,3,5`（编号上限 = session 实际生成的张数） |
| `--feature-approved` | 标记商店图通过 |

**写入：**
- 上架图 prompt → `store_listing/feedback_library.json`（按 `layout_id` 分类）+ `output/good_listing_prompts.json`
- 商店图 prompt → `store_listing/feature_feedback_library.json` + `output/good_feature_prompts.json`
- 同 layout 累计 ≥5 条 approved 时，触发 LLM 蒸馏，把 hint 写回 `layouts.json` / `feature_layouts.json` 的 `distilled_hint` 字段（下次构建 prompt 自动注入）

---

### regenerate — 重新生成单张上架图

```bash
python store_listing_workflow.py regenerate \
  --session 20260601_120000 \
  --listing-id 3 \
  --new-slogan
```

| 参数 | 说明 |
|------|------|
| `--session` | session_id |
| `--listing-id` | 上架图编号（1 起，从 session.json 看实际编号） |
| `--new-slogan` | 同时换 slogan（默认沿用原文案） |
| `--provider` | 可选，覆盖原 session 的供应商 |

会强制选一个**与同 session 其它 3 张不重复 + 不在已用组合**里的新组合，覆盖原文件。

---

### repair — 批量补齐所有 session 的缺失图

扫描 `output/store_listing_sessions/` 下**所有** session，自动补齐生成时失败/缺失的上架图（小图）与商店图（大图）。

```bash
# 扫描全部 session，补齐所有缺口
python store_listing_workflow.py repair

# 只看缺口不生成
python store_listing_workflow.py repair --dry-run

# 只修复某个 session
python store_listing_workflow.py repair --session 20260709_174546
```

| 参数 | 说明 |
|------|------|
| `--session` | 可选。只修复指定 session（缺省扫描全部） |
| `--provider` | 可选。覆盖各 session 记录的供应商（缺省沿用 session.json 里的 `provider`） |
| `--dry-run` | 可选。只扫描并打印缺口，不调用 API 生成 |

**缺失判定：**
- 应有上架图数 = `input/` 下非 icon 的截图数（N 可变，与该 session 生成时一致）
- 缺失上架图 = `listing_{idx:03d}.png` 不存在的编号
- 缺失商店图 = `feature_graphic.png` 不存在

**为什么需要 repair 而非 regenerate：** 生成时失败的图**不会被写进 session.json 的 `listings`**（代码只记录成功项），因此 `regenerate --listing-id N` 对这些图会报"找不到"。repair 直接按磁盘文件比对补齐，缺失条目会新建 meta 记录。商店图也只有 repair 能补（regenerate 不支持大图）。

**行为：**
- 补上架图：沿用本套统一 layout/背景/光效/slogan_style，只换 decoration（保证成套感）；slogan 沿用该编号已有文案，缺失时 LLM 现生成一条
- 补商店图：沿用 session.json 中记录的 feature 维度（layout/背景/光效/headline）与全部截图 + 机模参考图
- 每个 session 内多张上架图**并发**补（≤5 路），session 之间串行；组合分配串行预留，避免并发撞组合
- 补完写回 session.json（listings 保持按 id 排序）与 `used_combinations.json`
- 失败项不中断，最后打印成功/失败汇总，可再次运行 repair 重试

---

### variants — 维护变体库

```bash
# 列出
python store_listing_workflow.py variants list --kind layouts
python store_listing_workflow.py variants list --kind backgrounds

# 新增
python store_listing_workflow.py variants add \
  --kind backgrounds --id paper_texture \
  --desc "A subtle paper-grain texture overlay tinted from the screenshot palette"

python store_listing_workflow.py variants add \
  --kind layouts --id stacked_split --name "上下分屏" \
  --desc "1. ... 完整 rules 文本 ..."

# 删除
python store_listing_workflow.py variants remove --kind backgrounds --id paper_texture
```

`--kind` 可选：`layouts` / `feature_layouts` / `backgrounds` / `lights` / `decorations`。

---

## 差异性策略

### 维度组合空间

| 维度 | 数量 | 同批次行为 | 文件 |
|------|------|------------|------|
| layout（截图摆放位置） | 18 | 统一 | `layouts.json` |
| background（背景） | 30 | 统一 | `visual_variables.json` |
| light（光效） | 4 | 统一 | `visual_variables.json` |
| slogan_style（slogan 字体/设计） | 12 | 统一 | `visual_variables.json` |
| decoration（装饰） | 4 | 逐张变化 | `visual_variables.json` |
| slogan 文案 | LLM 生成 | 逐张变化 | — |

**去重组合空间**（`combo_key = layout|bg|light|deco`）= 18 × 30 × 4 × 4 = **8640 种**。
叠加 slogan_style（12 种）后跨批次视觉变体 = 8640 × 12 = **103680 种**。
同一批次内 layout + background + light + slogan_style 固定，只有 decoration 不同（最多 4 种），保证成套感。

> slogan_style 不计入 `combo_key`（去重只看 layout|bg|light|deco），它是在套内统一、跨套变化的风格维度。

### 长周期去重

`output/store_listing_sessions/used_combinations.json` 按 `app_name` 记录已用 `combo_key = layout|bg|light|deco`（未提供 app_name 时归入 `__unnamed__` 桶）。
新批次分配时优先选**未用过**的组合；候选枯竭时退化为允许复用并打告警。

### 三层反馈优化（仿 splash 工作流）

1. **feedback_library 层**：构建 prompt 时随机取 2 条同 layout approved prompt 作为 examples，让 LLM 学结构、不抄内容
2. **distilled_hint 层**：累计阈值（5 条）后蒸馏出英文 hint 永久写入 layout，作为该 layout 的稳定指导
3. **LLM 兜底层**：layout.rules + 视觉变量 + style_summary + slogan 给 LLM 自由发挥；失败降级到静态英文模板

---

## 与现有工作流的关系

| 工作流 | 入口 | 用途 |
|--------|------|------|
| LOGO 生成 | `logo_workflow.py generate` | 卡通 / 美女 LOGO 批量生成 |
| 启动图 | `logo_workflow.py splash generate` | 用 LOGO 作为参考图生成启动图 |
| **上架图** | **`store_listing_workflow.py generate`** | **用截图作为参考图生成上架图 + 商店图** |

三者均：
- 复用 `core.image_generator.ImageGenerator` 与 `openai_images_edits` 供应商
- 同样的 3 层反馈机制
- 相同的 `_load_json` / `_save_json` / `_call_llm_text` 工具语义
