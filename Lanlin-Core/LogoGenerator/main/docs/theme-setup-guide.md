# 主题配置指南

本文档说明如何为 LOGO 工作流添加新主题。

---

## 快速开始

使用初始化脚本一键配置新主题：

```bash
bash scripts/init_theme.sh <主题名>
```

**示例：**

```bash
# 初始化 fruit 主题
bash scripts/init_theme.sh fruit
```

脚本会自动：
- 检查/创建参考图目录 `refer/{theme}_logo1/`, `refer/{theme}_logo2/`, `refer/{theme}_logo3/`
- 创建主题工作目录 `logo_workflow/{theme}/`
- 初始化必需的配置文件

---

## 手动配置步骤

如果需要手动配置，按以下步骤操作：

### 1. 准备参考图片

在 `refer/` 目录下创建参考图目录（至少一个）：

```bash
mkdir -p refer/{theme}_logo1
mkdir -p refer/{theme}_logo2
mkdir -p refer/{theme}_logo3
```

将参考 LOGO 图片（PNG/JPG）放入这些目录。

### 2. 创建主题工作目录

```bash
mkdir -p logo_workflow/{theme}
```

### 3. 初始化配置文件

```bash
# 动态反馈词库
echo '{"categories":{}}' > logo_workflow/{theme}/feedback_library.json

# 启动图反馈词库
echo '[]' > logo_workflow/{theme}/splash_feedback_library.json
```

### 4. 分析参考图生成词库

```bash
python3 scripts/analyze_logos.py --theme {theme} --build-library
```

这会生成：
- `refer/logo_prompts_{theme}.json` - 中间分析结果
- `logo_workflow/{theme}/prompt_library.json` - 提示词库
- `logo_workflow/{theme}/styles.json` - 风格库

### 5. 开始生成 LOGO

```bash
python3 logo_workflow.py generate --theme {theme} --count 20
```

---

## 主题配置详解

### 目录结构

```
refer/
  ├── {theme}_logo1/          # 参考图目录 1
  ├── {theme}_logo2/          # 参考图目录 2
  ├── {theme}_logo3/          # 参考图目录 3
  └── logo_prompts_{theme}.json  # 分析中间产物

logo_workflow/{theme}/
  ├── prompt_library.json     # 提示词库（自动生成）
  ├── styles.json             # 风格库（自动生成）
  ├── feedback_library.json   # 动态反馈词库
  └── splash_feedback_library.json  # 启动图反馈词库

output/
  ├── good_prompts_{theme}.json      # 优质 prompt 记录
  └── good_splash_prompts_{theme}.json  # 优质启动图 prompt
```

### 自定义分析配置（可选）

如果需要自定义类别和风格，编辑 `scripts/analyze_logos.py`，在 `_THEME_CONFIG` 字典中添加主题配置：

```python
"fruit": {
    "refer_prefix": "fruit_",
    "analysis_prompt": """自定义分析提示词...""",
    "categories": [
        "realistic_fruit",
        "cartoon_fruit",
        "minimal_fruit",
        "abstract_fruit",
    ],
    "default_styles": [
        {
            "id": "realistic_3d",
            "name": "写实3D",
            "keywords": "realistic 3D render, photorealistic fruit, ..."
        },
        # 更多风格...
    ],
}
```

如果不配置，会使用通用模板（类似 cartoon 主题）。

---

## 给已有主题增量加图（重要）

给一个**已有词库**的主题追加新参考图时，**不要**直接跑
`analyze_logos.py --theme {theme} --build-library`。

原因：`run_build_library` 是**全量覆盖**——它重扫该主题所有 refer 目录、重新分析、
整体重写 `prompt_library.json`。如果现有词库经过人工精编（例如 cartoon 从 50 条扩到
125 条、每类手工配平、`_meta` 带手写 description），全量重建会把这些精编成果全部冲掉，
且脚本无法复现。`styles.json` 有"已存在非空则跳过"保护，但 **`prompt_library.json` 没有**。

### 正确姿势：只分析新图 + 增量合并

1. **备份现有词库**（带时间戳，别覆盖旧 `.bak`）：

   ```bash
   cp logo_workflow/{theme}/prompt_library.json \
      "logo_workflow/{theme}/prompt_library.json.$(date +%Y%m%d_%H%M%S).bak"
   ```

2. **只分析新增目录的图**，复用 `analyze_logos.py` 的 `_analyze_image` /
   `_get_theme_config`，中间结果落 `refer/logo_prompts_{theme}_{新目录}.json`（支持断点续传）。

3. **按 source 去重后追加**进现有词库对应分类：
   - category 由模型判定，再按主题 `categories` 白名单做模糊匹配，未命中落第一个类别兜底；
   - 已存在的 `source` 跳过，不重复追加；
   - 只更新 `_meta.total` 和各类计数，**保留** `description` / `usage` 等人工字段。

> 参考实现：`scripts/analyze_new_refer.py`（通用增量脚本）。
> 用法：`python scripts/analyze_new_refer.py --theme cartoon --dir logo4`

### 何时才用全量 `--build-library`

- 首次初始化一个**全新主题**（词库还不存在）；
- 词库尚未做过任何人工精编，全量重建可接受。

---

## 现有主题

| 主题 | 目录 | 说明 |
|------|------|------|
| `cartoon` | `logo_workflow/cartoon/` | 卡通吉祥物 LOGO（默认） |
| `beauty` | `logo_workflow/beauty/` | 美女风格 LOGO |
| `fruit` | `logo_workflow/fruit/` | 水果主题 LOGO |
| `word` | `logo_workflow/word/` | 文字排版 LOGO |

---

## 常见问题

### Q: 参考图需要多少张？

建议每个主题至少 20-30 张参考图，分布在 2-3 个目录中。图片越多，生成的词库越丰富。

### Q: 分析失败怎么办？

分析脚本支持断点续传，直接重新运行即可：

```bash
python3 scripts/analyze_logos.py --theme {theme} --build-library
```

失败的图片会被重新分析。

### Q: 如何查看分析进度？

查看中间产物文件：

```bash
jq '.logos | length' refer/logo_prompts_{theme}.json
jq '.logos | map(select(.prompt != "")) | length' refer/logo_prompts_{theme}.json
```

### Q: 如何修改已生成的词库？

直接编辑 `logo_workflow/{theme}/prompt_library.json` 和 `styles.json`。

或者修改 `scripts/analyze_logos.py` 中的配置后，重新运行：

```bash
python3 scripts/analyze_logos.py --theme {theme} --only-build
```

---

## 相关文档

- [LOGO 工作流操作手册](./logo-workflow-guide.md) - 生成、审核、启动图流程
- [架构文档](./architecture.md) - 系统架构和模块说明
- [供应商指南](./provider-guide.md) - 图片生成供应商配置
