# chatgpt-image

基于 OpenAI gpt-image-1 的 AI 图片生成工具，集成飞书机器人和批量 LOGO 生成工作流。

## 功能概览

- **飞书机器人**：通过飞书消息触发图片生成，支持文字生图和参考图编辑
- **LOGO 批量生成**：基于风格库和 prompt 词库，并发批量生成卡通 LOGO
- **启动图生成**：以已选 LOGO 为参考图，生成 9:16 竖版启动图
- **多供应商支持**：可插拔的图片生成后端，支持 4 种 API 接入方式

## 环境要求

- Python 3.9+
- 有效的图片生成 API Key（co.yes.vg 代理或 OpenAI 官方）
- 飞书应用凭证（仅飞书机器人功能需要）

## 快速上手

```bash
# 1. 创建虚拟环境并安装依赖
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 2. 配置环境变量
cp .env.example .env
# 编辑 .env，填入 API Key 等配置

# 3. 启动飞书机器人
python main.py

# 4. 或直接运行 LOGO 批量生成
python logo_workflow.py generate --count 20
```

## .env 配置说明

| 变量 | 说明 | 示例 |
|------|------|------|
| `IMAGE_API_KEY` | 通用 API Key（各供应商兜底） | `sk-xxx` |
| `IMAGE_API_BASE` | 通用 API Base URL | `https://co.yes.vg/v1` |
| `IMAGE_PROVIDER` | 默认供应商 | `openai_images` |
| `IMAGE_MODEL` | 默认模型名 | `gpt-image-1024x1024` |
| `FEISHU_APP_ID` | 飞书应用 App ID | `cli_xxx` |
| `FEISHU_APP_SECRET` | 飞书应用 App Secret | `xxx` |
| `STYLE_ANALYZER_API_KEY` | 风格分析 / 文本 LLM API Key（OpenAI 兼容） | `sk-xxx` |

各供应商也支持独立凭证（`IMAGE_RESPONSES_API_KEY` 等），详见 [docs/provider-guide.md](docs/provider-guide.md)。

## 目录结构

```
chatgpt-image/
├── main.py                    # 飞书机器人启动入口
├── logo_workflow.py           # LOGO 批量生成 CLI（主工作流）
├── feishu_sync.py             # 飞书表格数据访问层
│
├── config/
│   └── settings.py            # 全局配置（Pydantic BaseSettings）
│
├── core/
│   ├── image_generator.py     # 图片生成入口，尺寸策略 + 供应商调度
│   ├── feishu_bot.py          # 飞书机器人业务逻辑
│   ├── style_analyzer.py      # Gemini 多模态风格分析
│   ├── workflow.py            # 风格分析 + 批量生成工作流
│   └── providers/             # 可插拔图片生成供应商
│       ├── base.py            # 抽象基类
│       ├── contracts.py       # 共用数据类（ImageInput、GenerateContext）
│       ├── factory.py         # 供应商工厂 + 别名管理
│       ├── responses_provider.py          # co.yes.vg Responses API
│       ├── openai_images_provider.py      # POST /v1/images/generations
│       ├── openai_images_edits_provider.py # POST /v1/images/edits
│       └── openai_official_provider.py    # 直连 api.openai.com
│
├── utils/
│   └── logger.py              # loguru 日志配置
│
├── logo_workflow/             # LOGO 工作流数据（风格库、词库）
│   ├── styles.json            # 风格库配置
│   ├── prompt_library.json    # 只读参考词库
│   ├── feedback_library.json  # 动态反馈词库（approved logo prompt）
│   └── splash_feedback_library.json  # 启动图反馈词库
│
├── scripts/
│   └── analyze_logos.py       # 用 Gemini 分析参考图，生成初始词库
│
├── tests/
│   ├── test_generate.py       # 测试图片生成
│   ├── test_workflow.py       # 测试风格分析 + 工作流
│   └── test_base_prompt.py    # 测试 prompt 词库质量
│
├── refer/                     # 参考图库（logo1/、logo2/、launch/ 等）
├── output/                    # 生成结果（logo_sessions/、splash_sessions/）
└── logs/                      # 日志文件（按日期轮转）
```

## LOGO 工作流命令速查

```bash
# 批量生成 LOGO
python logo_workflow.py generate --count 50 --provider openai_images

# 标记已选 LOGO（本地）
python logo_workflow.py approve --session 20260521_120000 --ids 1,3,7

# 从飞书同步已通过的 LOGO
python logo_workflow.py approve --session 20260521_120000 --from-feishu

# 生成启动图（基于已选 LOGO）
python logo_workflow.py splash generate --session 20260521_120000

# 标记已选启动图
python logo_workflow.py splash approve --session 20260521_120000 --from-feishu

# 管理风格库
python logo_workflow.py styles list
python logo_workflow.py styles add --id cyberpunk --name 赛博朋克 --keywords "neon, dark, futuristic"
```

完整命令参考见 [docs/logo-workflow-guide.md](docs/logo-workflow-guide.md)。

## 测试脚本

```bash
# 测试图片生成（需要 .env 配置）
python tests/test_generate.py "一只橙色的猫" --provider openai_images

# 测试风格分析工作流
python tests/test_workflow.py run --ref refer/logo1/logo1.png -n 3

# 测试 prompt 词库质量
python tests/test_base_prompt.py --count 5 --provider openai_images
```

## 文档

- [架构文档](docs/architecture.md) — 模块职责、数据流、供应商体系
- [LOGO 工作流操作手册](docs/logo-workflow-guide.md) — 完整 CLI 命令使用说明
- [供应商扩展指南](docs/provider-guide.md) — 如何新增图片生成供应商
