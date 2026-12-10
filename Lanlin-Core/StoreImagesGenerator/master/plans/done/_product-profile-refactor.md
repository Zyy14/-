# 产品画像分层重构 — App描述 → LLM派生画像 → 各环节各取一片

## 背景与根因

当前「主题」存在两层问题，已用真实数据验证：

1. **数据断裂**：`_get_ai_theme()`（决定贴纸/装饰的唯一 LLM 提炼点）喂的是
   `product.get("intro") or name`，而 `intro` 恒为 `None`，于是 LLM 只拿到项目
   **名字**去猜主题。用户精心写的 App 描述存在 `theme` 字段，根本没传进来。
2. **概念混淆**：`theme` 字段同时被当「App 描述（输入）」和「模特场景（产物）」用。
   实测 8 个项目里 `theme` 长度分布混乱：Felmy=168字(整段App描述)、爬宠=10字(场景)、
   其余=0。一个字段塞两种语义，下游必然各自硬凑。

三个消费环节对「主题」的需求本质不同：
- **背景**：只要通用美学（配色/光效），团队已刻意与产品语义解耦 → **保持解耦，不动**。
- **贴纸**：要离散的「具体代表物名词」（爬虫App→蜥蜴）。
- **模特**：要连续的「人物生活场景 + 道具」（不是 App 功能说明书）。

## 方案：中间加一层「产品画像 product_profile」

```
App描述(description, 用户输入长文)
        │ 一次 LLM 调用(升级 _get_ai_theme)
        ▼
product_profile {
   positioning:     "一句话定位"              (留给文案/未来, 暂不强用)
   key_motifs:      [{subject,label} ×2-3]    → 贴纸取这片
   lifestyle_scene: "模特在做什么+道具(朝左,不含手机)" → 模特取这片
   mood_tone:       "情绪调性"                (背景保持解耦, 暂不接)
}
        ▼
   贴纸读 key_motifs / 模特读 lifestyle_scene / 背景不变
```

每个环节「侧重点不同」在**提炼时一次性分流**完成，而非下游各自硬凑。

## 字段正名（持久化层）

- 新增 `description`：App 描述（输入）。前端表单标签由「主题描述」改为「App 描述」。
- 保留 `theme`：降级为「**用户手动覆盖模特场景**」的高优先级口子（可空）。
- 新增 `profile`：LLM 派生画像（dict），缓存进 meta.json，可前端查看/编辑。
- **迁移兼容**：旧项目 `theme` 存的是 App 描述长文。读取时若 `description` 缺失
  且 `theme` 非空，把 `theme` 当 `description` 读入（一次性软迁移，不写盘除非用户重存）。

## 改动清单（按依赖顺序）

### 1. `core/product_profile.py`（新建）
- `derive_profile(product, client) -> dict | None`：把现 `_get_ai_theme` 的 LLM 调用
  搬来并升级 prompt——输入用**完整 App 描述**，输出结构化画像 schema（含
  `positioning / key_motifs / lifestyle_scene / mood_tone`）。
- 复用现有 `_normalize_theme_stickers` 逻辑规范 `key_motifs`（即旧 theme_stickers）。
- 缓存键改为基于 `description` 内容 hash（描述变才重算），替换现 `_THEME_CACHE`。
- 失败回落 `None`（与现状一致，下游各有兜底）。

### 2. `core/orchestrator.py`
- `_get_ai_theme` 改为薄封装：调 `derive_profile`，并把 profile 投影成下游仍认识的
  `ai_theme` dict（`theme_stickers = profile["key_motifs"]`），**保持 image_utils /
  贴纸链路零改动**（它们继续读 `ai_theme["theme_stickers"]`）。
- meta 里同时存 `profile`（新）和 `ai_theme`（兼容旧 recompose 读取，line 1076）。

### 3. `app.py`
- `_build_product()`（line 480）：`description` 优先级 = `proj.description` →（迁移）
  `proj.theme` → name。把 `description` 放进 `product["description"]`。
  `product["theme"]` 仅当 `proj.theme` 被识别为「短场景覆盖」时才透传（迁移期：
  长文不当 theme 用）。
- `_save_project`（line 2514）：表单收 `description`（新字段名），写入 `proj["description"]`；
  `theme` 字段保留接收（向后兼容前端旧名）。
- profile 查看/编辑端点：复用现有 project meta 读写，加 `/api/project/<pid>/profile`
  GET（返回 profile）+ POST（手动覆盖 profile 字段，写 meta.json）。

### 4. `core/model_prompt.py` — 模特环节取 lifestyle_scene
- `_resolve_theme_desc` 优先级调整：
  1. `product["theme"]`（手动覆盖场景，非空）→ LLM 扩写（**保持现行为，测试不破**）
  2. **新增**：`product["profile"]["lifestyle_scene"]` 非空 → 直接用（已是场景描述，无需再扩写）
  3. 关键词匹配 → 4. default（不变）
- 注意：现有 `test_corner_model_theme.py` 全部基于 `theme` 字段，优先级1 不变即全绿。

### 5. 前端 `templates/index.html` + `static/app.js`
- 表单标签「主题描述（可选）」→「App 描述」，placeholder 改为引导填**应用功能描述**。
- `collectUploadForm`（app.js:463）字段 `theme` → 改提交 `description`（保留 theme 作高级「场景覆盖」可选项，或先合并，二期再拆）。
- 项目详情页加「产品画像」只读展示 + 「重新生成画像」/「手动编辑」入口（复用贴纸编辑器交互范式）。

### 6. 测试
- 新增 `tests/test_product_profile.py`：derive_profile 用 stub client 验证
  schema/缓存/失败回落。
- 新增模特 lifestyle_scene 优先级用例（profile 有、theme 空 → 用 lifestyle_scene）。
- 跑全量 `.venv/bin/python -m pytest`，确保现有 362+ 全绿（尤其 corner_model_theme、
  sticker、orchestrator_transmit）。

## 不做（明确边界）
- 背景不重新接产品语义（团队已解耦，保持）。
- 文案不在本次接入 profile（positioning 字段先占位，二期用）。
- 目标人群维度（第4页男性铁律）不动，profile 暂不建议性别。

## 验证
- `.venv/bin/python -m pytest`（仓库根目录）全绿。
- 手动：用 Felmy（贴纸工具App）跑一遍，确认贴纸主体不再是泛化星星、模特场景贴合
  「装饰照片」而非泛美妆。
