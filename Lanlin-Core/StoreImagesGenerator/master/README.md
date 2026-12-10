# BatchStoreImages · App Store 营销图批量生成系统

BatchStoreImages 是一款专为 App Store 商店营销图（A面展示图）设计的高效自动化生成系统。系统基于 **Gemini 与 OpenAI 图像/文本大模型**（默认生图模型 `gemini-3.1-flash-image`；生图统一走 `gpt-image-2`），结合本地高精度图像合成与编排引擎，实现了从产品截图、模板贴合、模特人脸替换（Replace Mode）、背景生成到文案排版的全链路自动化设计。

> 所有 Gemini / OpenAI 调用均通过**中转站凭据**接入（见 `core/ai_providers/`），不依赖官方 Google Cloud 项目或密钥文件，也不区分「企业 GCP 账号」——只需一个可用的 API Key + Base URL 即可跑通。

---

## 目录
- [一、 快速开始](#一-快速开始)
- [二、 产品操作指南](#二-产品操作指南)
- [三、 核心架构与模块分工](#三-核心架构与模块分工)
- [四、 质量调优与生成参数](#四-质量调优与生成参数)
- [五、 八级图生成流程映射](#五-八级图生成流程映射)
- [六、 架构升级与技术细节（2026年6月）](#六-架构升级与技术细节2026年6月)
- [七、 二次开发与素材更新指引](#七-二次开发与素材更新指引)
- [八、 常见问题（FAQ）](#八-常见问题faq)

---

## 一、 快速开始

> 交付包内**不含** `.env` 文件。使用方需准备好自己的 Gemini / OpenAI **中转站凭据**（API Key + Base URL），按本节配置并启动——不涉及任何官方 Google Cloud 项目开通或服务账号密钥。

### 1. 运行环境

| 项目 | 要求 |
| :--- | :--- |
| 操作系统 | macOS / Linux（推荐）；Windows 见下文「手动启动」 |
| Python | **3.10+**（`python3 --version` 确认） |
| 网络 | 本机可访问所配置的中转站域名（企业代理环境需放行） |
| AI 凭据 | 至少一组可用的 Gemini 或 OpenAI 中转站 `api_key` + `api_base` |

### 2. AI 中转站凭据准备

系统的全部 Gemini / OpenAI 调用都通过 `core/ai_providers/` 统一入口发出，按「供应商 × 用途」分成 5 组独立凭据，互不影响：

| 分组 | 用途 | 涉及功能 |
| :--- | :--- | :--- |
| Gemini 生图 | 主生成阶段背景图 / 右下角模特 / 标题艺术字等 | 首页生成、模板生成、Logo Prompt |
| OpenAI 生图 1K 池 | 官方三档尺寸内（`1024x1024`/`1024x1536`/`1536x1024`）的生图 | 「模特引擎」选 ChatGPT Image、Gemini 生图全站失败退化 |
| OpenAI 生图 HD 池（可选） | 2K/4K 等大画布生图 | 需要超大分辨率输出的场景，不需要可留空 |
| Gemini 文本/视觉理解 | 产品画像派生、Logo 维度推荐、模特工坊 AI 润色等结构化文本任务 | 首页生成、Logo Prompt 设计台、模特工坊 |
| OpenAI 文本/视觉理解（可选） | Gemini 文本全站失败时的退化目标 | 同上，不配置则不退化 |

每组最多可配 2~3 对 `api_key`/`api_base`，指向不同中转站/套餐，逐对轮换、全组耗尽才报错；生图与文本各自还有 **Gemini → OpenAI 的跨供应商退化**：Gemini 侧全部凭据失败（非内容安全拦截）时自动切到 OpenAI 侧继续尝试。只要**任意一组生图凭据 + 任意一组文本凭据**配置齐全即可跑通全部功能；只配 Gemini 或只配 OpenAI 均可运行，缺失的一侧只是不参与退化。

获取中转站凭据的方式因供应商而异（企业自建中转、第三方转发服务等），请向你的凭据提供方索取对应 `api_key` 与 `api_base`（部分中转站按官方协议转发，`api_base` 通常形如 `https://your-relay.example.com` 或 `.../v1`）。

### 3. 初始化配置

复制环境变量模板：

```bash
cp .env.example .env
```

`.env` **最少需填写一组生图凭据 + 一组文本凭据**（其余可保持默认）：

| 变量名 | 必填 | 默认值 | 说明 |
| :--- | :--- | :--- | :--- |
| `GEMINI_IMAGE_API_KEY` / `GEMINI_IMAGE_API_BASE` | 二选一（与 OpenAI 1K 池至少配一组） | — | Gemini 生图中转站凭据 |
| `OPENAI_IMAGE_1K_API_KEY` / `OPENAI_IMAGE_1K_API_BASE` | 二选一（与 Gemini 生图至少配一组） | — | OpenAI 生图 1K 池凭据 |
| `OPENAI_IMAGE_HD_API_KEY` / `OPENAI_IMAGE_HD_API_BASE` | 否 | — | OpenAI 生图 HD 池凭据（2K/4K 大画布，可选）|
| `GEMINI_TEXT_API_KEY` / `GEMINI_TEXT_API_BASE` | 二选一（与 OpenAI 文本至少配一组） | — | Gemini 文本/视觉理解中转站凭据 |
| `OPENAI_TEXT_API_KEY` / `OPENAI_TEXT_API_BASE` | 否 | — | OpenAI 文本/视觉理解凭据（Gemini 文本的退化目标，可选）|
| `IMAGE_MODEL` | 否 | `gemini-3.1-flash-image` | 默认生图模型（Gemini 侧） |
| `IMAGE_TEMPERATURE` | 否 | `0.3` | 生成随机性，见 [§ 四](#四-质量调优与生成参数) |

每组凭据还支持 `_2`/`_3` 后缀追加备用凭据（同组内按顺序轮换），完整清单与说明见 [`.env.example`](.env.example)。

`.env` 示例（请替换为实际值）：

```bash
# 生图：Gemini（首选）
GEMINI_IMAGE_API_KEY=sk-your-gemini-relay-key
GEMINI_IMAGE_API_BASE=https://your-relay.example.com

# 生图：OpenAI 1K 池（Gemini 全站失败时的退化目标，或直接选用 ChatGPT Image 模特引擎）
OPENAI_IMAGE_1K_API_KEY=sk-your-openai-or-relay-key
OPENAI_IMAGE_1K_API_BASE=https://api.openai.com/v1

# 文本/视觉理解：Gemini（首选）
GEMINI_TEXT_API_KEY=sk-your-gemini-text-relay-key
GEMINI_TEXT_API_BASE=https://your-relay.example.com

IMAGE_MODEL=gemini-3.1-flash-image
IMAGE_TEMPERATURE=0.3
```

### 4. 启动服务

**macOS / Linux**（推荐）：

```bash
chmod +x run.sh   # 首次解压后若提示 Permission denied 再执行
./run.sh
```

`run.sh` 会自动创建 `.venv`、安装 `requirements.txt` 依赖，并启动 Flask（默认端口 **5001**）。

**Windows**（PowerShell）：

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

启动成功后，浏览器访问：**http://127.0.0.1:5001**

### 4.1 Logo Prompt v2 设计与生产

工具台中的 **Logo Prompt 设计台** 用于维护公共 Seed、主题维度、生成规则、版本和发布；设计台的草稿不会直接影响生产。**Logo 生产** 只读取已发布的 Prompt revision，可填写产品信息、上传一张参考图并查看生成结果与本次版本溯源。原有 Logo 页面仍保留为兼容入口，暂不参与 v2 生产链路。

v2 数据默认保存到 `logo_prompt_data/`，可用 `LOGO_PROMPT_DATA_DIR` 指定绝对路径。需要关闭入口时设置 `LOGO_PROMPT_V2_ENABLED=false` 或 `LOGO_PRODUCTION_V2_ENABLED=false`。v2 页面不要求配置 `LOGO_WORKFLOW_ROOT`、`LOGO_WORKFLOW_PYTHON`；真实生产请求仍需配置好 `OPENAI_IMAGE_{1K,HD}_API_KEY`（见 [§ 一.2](#一-快速开始)）。

### 5. 首次跑通验证

建议按以下顺序自测，确认环境与中转站链路正常：

1. 打开 **「🗂 示例素材」** → 左侧选择 `livia` 或 `raina`。
2. 方案数选 **1**，模型保持默认，点击 **🚀 生成商店图**。
3. 等待下方画廊出现 4 张图；若某格失败，卡片会显示错误码，可点击「重试」。
4. 验证通过后，再切换 **「📤 上传生成」** 测试自有 App 截图流程。

生成日志位于 `logs/generation.log`；失败详情见 `logs/failures/*.json`（首次运行后自动创建）。

### 6. 可选：Logo / 启动图生成部署（相邻 chatgpt-image 仓库）

Logo 与启动图生成能力**不在本仓库运行**，而是留在相邻的 `chatgpt-image` 仓库；本项目只负责**调度子进程与归档产物**。不需要该能力时可完全跳过本节，主流程不受影响——相关配置**仅在 Logo 功能实际被调用时**才校验。

部署前置条件（务必满足，否则 `core.logo_runtime.validate_runtime()` 会返回可读的部署错误、不创建任务也不启动子进程）：

| 前置条件 | 说明 |
| :--- | :--- |
| **两个仓库同机 checkout** | 同一台机器上分别 checkout `StoreImagesGenerator` 与 `chatgpt-image`，默认取同级兄弟目录（`../chatgpt-image`）|
| **两个独立虚拟环境** | 各自 `python -m venv .venv && pip install -r requirements.txt`；两仓库依赖互不共用 |
| **各自模型凭证** | 两个仓库各自维护 `.env` 与模型凭证，互不共用 |
| **绝对路径配置** | 部署到非默认位置时，用 `.env` 以**绝对路径**覆盖下表配置 |
| **目录读写权限** | 运行本服务的服务账号需对**两个仓库目录**（尤其 `LOGO_JOB_DIR` 与 `chatgpt-image` 产物目录）均有读写权限 |
| **chatgpt-image 不起服务** | `chatgpt-image` 仅作为**子进程被调用**，不启动 Web 服务、不暴露任何端口 |

在本项目 `.env` 配置（变量名 / 默认值与 `config.py`、`.env.example` 一致）：

| 变量名 | 必填 | 默认值 | 说明 |
| :--- | :--- | :--- | :--- |
| `LOGO_WORKFLOW_ROOT` | 否 | `../chatgpt-image` | `chatgpt-image` 仓库根目录（绝对路径）|
| `LOGO_WORKFLOW_PYTHON` | 否 | `<LOGO_WORKFLOW_ROOT>/.venv/bin/python` | `chatgpt-image` 独立虚拟环境的 python 可执行文件 |
| `LOGO_JOB_DIR` | 否 | `<本仓库>/logo_jobs` | 本项目侧存放 Logo 任务运行期文件（request/events/result/产物）的根目录，每个 job 映射到其下受控子目录 |
| `LOGO_BRIDGE_TIMEOUT_SECONDS` | 否 | `1800` | 调用 `chatgpt-image` 侧 bridge 子进程的整体超时（秒），Logo+启动图生成较慢 |

**部署后健康检查**（确认调度链路可用，未部署本节可跳过）：

1. **配置自检**：在本仓库执行 `.venv/bin/python -c "from core import logo_runtime; logo_runtime.validate_runtime()"`。无输出即通过；抛 `LogoRuntimeError` 时错误信息会直接指出缺失项（根目录 / bridge 脚本 / python 不存在或不可执行）与修复方法。
2. **端到端冒烟**：在 Logo Tab 选 1 个项目、方案数 1，点生成，到「📋 任务」页看任务是否走到 `done`；产物应归档到 `outputs/<项目ID>/logo/v<N>/{logo.png,splash.png}`。

**常见故障排查**：

| 现象 | 排查方向 |
| :--- | :--- |
| 生成一提交就报 503 / 部署错误 | `validate_runtime()` 未过：核对 `LOGO_WORKFLOW_ROOT`、`LOGO_WORKFLOW_PYTHON` 是否为**绝对路径**且文件存在、python 可执行 |
| 任务卡住到超时（timeout→canceled） | Logo+启动图生成较慢，适当调大 `LOGO_BRIDGE_TIMEOUT_SECONDS`；或看 `LOGO_JOB_DIR/<job_id>/` 下 stderr 日志定位 bridge 侧异常 |
| 任务 error 且 `result.json` 缺失 | bridge 子进程在写出结果前崩溃：查 `chatgpt-image` 侧模型凭证（各自 `.env`）、依赖是否装全（两个独立虚拟环境） |
| 产物归档失败 / 权限报错 | 服务账号对**两个仓库目录**（尤其 `LOGO_JOB_DIR` 与 `chatgpt-image` 产物目录）需有读写权限 |
| 某方案部分失败（缺 splash） | 仅该 item 标失败、不阻塞其它方案；可在 Logo Tab 用「仅重试失败」重跑 retryable 项。**未确认或缺素材的 Logo 不会进上包下载包** |

---

## 二、 产品操作指南

系统提供两种使用模式（通过页面顶部的 Tab 进行切换）：

### 标准生成与模板生成

项目编辑页可随时切换「标准生成」和「模板生成」，历史结果在同一画廊共存。标准生成仍是默认值，保留单图重试与重合成；模板生成从模板目录选择编排，并按模板声明的 `need` 配置有序截图输入。批量模板任务对所有选中项目使用同一个模板，提交前会拒绝截图不足或对应页缺图的项目。

模板结果为动态 1-N 张，按整套选择、下载、删除和重新生成，不支持标准模式的单图重试。归档位于 `outputs/<pid>/collage/<batch>/v<N>/`：`meta.json` 是结果事实源，`template.json` 是本次有效模板快照，图片按 `01.png`、`02.png` 顺序保存。整套重跑始终读取快照并写入新批次，不覆盖历史结果。

模板 AI 调用先执行 provider 自身的快速重试；handler 可对非关键失败回退，并把 warning 展示在结果和任务详情中。网络、限流等瞬时失败可按失败方案重试；OpenAI moderation 是不可重试的确定性失败，并记录命中的模特黑名单。Gemini safety 或网络错误不会写入模特黑名单。`demo/collage_poster` 仍可独立运行，主工具只通过 adapter 和 AI facade 注入这些共享策略。

### 1. 内置示例素材生成
1. 默认进入 **「🗂 示例素材」** 页面。
2. 在左侧列表中选择预设产品（如 `raina`、`climo`），右侧会展示对应的 4 个页面的文案与原始截图。
3. 选择所需的“方案数”（1~3 套，不同套数会自动轮换背景配色）。
4. 点击 **🚀 生成商店图**，系统将异步执行任务，下方的生成画廊会实时渲染生成进度和最终大图。

### 2. 自定义上传生成
1. 切换至 **「📤 上传生成」** 页面，点击左侧列表的「+ 新建」。
2. 输入项目名称，并依次上传 4 张 App 原始截图。
   - **视觉设计规范**：系统默认将图 1~3 分配给女性模特场景，图 4 分配给男性模特场景。
   - 每张图均可填入一句英文标题，排版时系统会自动高亮首个单词。
3. 选择方案数，点击 **🚀 生成商店图**，系统将自动保存项目并执行生成。
4. **删除项目**：鼠标悬停在左侧「我的项目」卡片上，点击垃圾桶图标 `🗑` 确认后，即可物理删除该项目及其所有的原图和生成图。如果删除的是当前活跃项目，系统会自动重置表单状态。

### 3. 画廊交互与异常控制

| 操作按钮 | 作用描述 | 触发机制与行为 |
| :--- | :--- | :--- |
| **单张下载** | 下载单张生成的商店图 | 点击卡片上的“下载”按钮，直接下载高清 PNG。 |
| **精准重试** | 重新生成特定的商店图 | 点击“重试”按钮，使用**页面顶部当前选中的模型**重新渲染该格。成功后自动替换原图；若曾失败，系统会以原批次号和方案号进行补图。 |
| **单张删除** | 删除单张图片 | 点击卡片上的 `✕` 按钮物理删除图片。 |
| **⬇ 打包下载** | 批量导出当前项目结果 | 打包当前项目该批次的所有成功生成图为 ZIP 文件并下载。 |
| **🗑 清空结果** | 清理当前项目历史 | 删除当前产品下的所有生成图，清空 `failures.json` 失败记录（需要二次确认，不删除 `logs/` 日志）。 |

#### 实用细节说明
- **灯箱预览**：点击画廊中的图片可放大预览，支持键盘 `←` `→` 键切换及 `Esc` 退出。
- **持久化状态**：生成结果物理存储于 `outputs/<产品ID>/`，失败记录保存在 `outputs/<产品ID>/failures.json`。刷新页面时，画廊直接读取该 JSON，避免从日志中恢复历史记录导致界面刷屏。
- **原图对照**：上传模式下原图展示在上方槽位；示例模式展示在“文案与素材”区。画廊中仅当槽位未加载完毕时临时展示原图，加载后仅展示生成结果，保持列对齐。
- **错误卡片渲染**：如果生成触发安全策略被拦截（如 `PROMPT_IMAGE_SAFETY`），画廊对应位置会显示红色失败卡并附带错误码，提供“生成/重试”按钮。

### 4. 模特工坊（透明背景模特图）

模特工坊是一个独立页面，从「参考美女照片 + 主题文本」批量生成透明背景的主题模特图：上传一张或多张参考图、填写主题描述（如「在海边穿白色连衣裙，日落暖光」），每张参考图固定生成 3 个变体，结果统一为透明 PNG，可直接用于后续合成。

- **入口**：顶部导航「模特工坊 →」，或直接访问 `/model-studio`；页面内「← 商店图生成」可返回首页。
- **依赖**：复用 `OPENAI_IMAGE_{1K,HD}_*` 配置（走 `core.ai_providers.openai_image` + `background=transparent`）。未配置任一池的凭据时页面提示「未启用」且批量生成按钮禁用。
- **透明兜底**：上游返回真透明则直接保留；返回白底时自动 BFS 去白，保证结果可叠加。
- **持久化**：项目元数据与参考图存于 `model_uploads/<项目ID>/`，生成结果存于 `model_outputs/<项目ID>/`（两者均不进版本库）。画廊按批次倒序、组内按 (参考图, 变体) 升序排列，支持灯箱预览与按项目打包 ZIP 下载。

### 5. 上包页（提包）与素材包下载

「📦 上包」页汇总所有**已确认**的包，供提包人员检索与批量下载。已选定套图（在生成器 Tab 确认过一套）的 App 才会出现在这里，按提审日期分组、支持按 App 名检索、可同步过审状态徽标。

- **资产类型筛选**：搜索栏内「商店图 / Logo / 全部」三选一，决定批量下载打什么包（默认商店图）。
  - **商店图**：每个 App 一个文件夹，套图压到 <1M 后按页序命名 `1.jpg`/`2.jpg`…（与历史行为完全一致，`outputs/` 原图不改动）。
  - **Logo**：只收「**已确认且完整**」的 Logo（在 Logo Tab 选中过某版本、且该版本 `logo.png` + `splash.png` 两张素材齐全）；未确认 / 部分失败缺素材的 App 会标灰、不可勾选、不进包。每个 App 一个文件夹，内固定 `Logo/icon.png` + `Logo/splash.png`。
  - **全部**：同时打商店图与 Logo，为避免文件名冲突，商店图放 `<App名>/商店图/`、Logo 放 `<App名>/Logo/` 分目录；无已确认 Logo 的 App 只出商店图。
- **Logo 已确认徽标**：已确认 Logo 的 App 行显示「🎯 Logo 已确认」徽标，便于识别哪些包可连 Logo 一起提。
- **同名 App 安全命名**：多个 App 名相同时，ZIP 内文件夹自动加 `_2`/`_3` 序号区分，互不覆盖。
- **完整提包路径**：生成器确认套图 → Logo Tab 生成并选中 Logo 版本 → 上包页按「全部」筛选勾选 → 批量下载得到含商店图与 Logo 的素材包。

---

## 三、 核心架构与模块分工

### 1. 架构设计与工作流

系统采用模块化设计，将 Web 调度、提示词装配、图像后期合成与 AI 供应商调用解耦。

```mermaid
graph TD
    User([运营/开发人员]) -->|Web 交互/API| App[Flask 调度层 app.py]
    App -->|异步任务队列| Orchestrator[核心控制器 core/orchestrator.py]
    Orchestrator -->|1. 组装提示词| PromptBuilder[提示词拼装器 core/prompt_builder.py]
    Orchestrator -->|2. 背景一致性控制| CacheManager[缓存管理器 core/cache_manager.py]
    Orchestrator -->|3. AI 生成/理解统一入口| AIProviders[core/ai_providers/：RelayPool 凭据轮换 + 跨供应商退化]
    AIProviders -->|中转站| Gemini[Gemini 生图/文本]
    AIProviders -->|中转站/官方| OpenAI[OpenAI 生图/文本]
    Orchestrator -->|4. 去白底/贴合/人脸融合| ImageUtils[图像合成包 core/image_utils.py]
    Orchestrator -->|5. 标题叠加与首词高亮| TextOverlay[文案排版 text_overlay.py]
    Orchestrator -->|6. 物料输出与归档| Outputs[(本地存储 outputs/ & logs/)]
```

`core/ai_providers/` 是全部 AI 调用的统一入口，按「供应商 × 用途」拆成 `gemini_image` / `openai_image` / `gemini_text` / `openai_text` 四个 provider，每个内部持有一个 `RelayPool`（凭据轮换 + 指数退避重试 + 内容安全拦截识别），并由 `fallback.py` 编排 Gemini → OpenAI 的跨供应商退化。业务代码（`orchestrator.py`、`title_gen.py`、`product_profile.py` 等）只调 `generate_image_with_fallback()` / `analyze_with_fallback()` 这类统一入口，不直接持有任何 SDK client。

### 2. 目录结构与详细说明

```
BatchStoreImages/
├── app.py                     # Flask 后端服务：提供 Web 路由、异步生成任务调度与 API 控制
│                                ├── GET /api/projects - 获取所有项目列表
│                                ├── POST /api/upload - 上传并保存用户项目截图和标题
│                                ├── POST /api/generate - 异步生成任务（注册 queued 后台线程）
│                                ├── GET /api/job/<id> - 前端轮询任务状态和已完成的单图结果
│                                ├── POST /api/retry - 锁定特定方案和图序，携带原批次号和新模型重生成
│                                ├── POST /api/project/<pid>/delete - 从磁盘物理删除上传项目及原图和生成图
│                                ├── POST /api/clear - 清空某项目下所有生成图及 failures.json
│                                └── GET /api/download_zip - 按项目ID与批次号打包生成图为 ZIP 返回
├── config.py                  # 基础配置文件：加载环境变量，初始化 SDK，配置 9:16 长宽比与 22% 顶端留白参数
├── materials.py               # 示例素材装载器：解析 assets/A面商店图基本资料.xlsx 并读取 Screenshots 转换为预设产品结构
├── generator.py               # 兼容性生成接口包装器：向后兼容，包裹了 core 核心生成器并暴露出 generate_single 入口
├── core/                      # 核心生图引擎算法包
│   ├── __init__.py            # 包初始化：显式暴露并统一包装 generate_single
│   ├── prompt_builder.py      # 提示词拼装器：
│   │                            ├── build_background_prompt - 拼装 9:16 纯背景图生成提示词（整合渐变色块、LLM 主题装饰文案）
│   │                            ├── build_replace_prompt - 拼装屏幕内大图人像替换的 Imagen 3 编辑提示词（Replace Mode）
│   │                            ├── _build_corner_model_prompt - 薄转发到 core/model_prompt（prompt 文本已解耦至 model_prompt_config.json）
│   │                            └── resolve_palette_index - 将 variant 方案轮换与配置的 7 大高饱渐变色卡进行安全映射
│   ├── model_prompt.py         # 模特人像 prompt 装配器：读 model_prompt_config.json，按 gender/theme/background 拼接（零内嵌文本）
│   ├── model_prompt_config.json # 模特 prompt 配置：template/shared/gender/themes/product_theme_map/background 分层，改 prompt 改此处
│   ├── model_backend.py        # 模特生成后端注册表：chatgpt_image（默认）/ gemini，决定 generate_image_with_fallback 的首选供应商
│   ├── ai_providers/           # 全部 Gemini/OpenAI 调用的统一入口包：
│   │                            ├── relay_pool.py - 凭据轮换 + 指数退避重试 + 内容安全拦截识别的公共骨架（RelayPool）
│   │                            ├── gemini_image.py / openai_image.py - 生图 provider（OpenAI 按尺寸自动分流 1K/HD 池）
│   │                            ├── gemini_text.py / openai_text.py - 文本/视觉理解 provider（结构化 JSON 输出）
│   │                            ├── fallback.py - 跨供应商退化编排：generate_image_with_fallback / analyze_with_fallback
│   │                            └── errors.py - 统一异常：AIClientError / ModerationBlocked / AIGenerationError
│   ├── openai_image_client.py  # ChatGPT Image 角落模特生成的薄封装：拼 prompt/refs 后转发到 core.ai_providers.openai_image
│   ├── image_utils.py         # 图像合成与算法处理工具箱：
│   │                            ├── _composite_sticker_layers - 按 meta.stickers 的 *_frac 缩放定位贴入 AI 生成的贴纸图层（带阴影）
│   │                            ├── _remove_solid_background - 采样四角主色泛洪抠图（贴纸绿底 → 透明，泛化自 _remove_white_background）
│   │                            ├── _has_meaningful_alpha - 探测模特图是否自带透明通道，决定 preserve 直贴 / BFS 去白底
│   │                            ├── _remove_white_background - 白底抠图算法（含 BFS 泛洪扩散与透明边界相邻亮度清洗算法）
│   │                            ├── _paste_corner_model - 将人像贴入右下角（按 alpha 自动选 preserve / 去白底），施加高斯模糊软阴影
│   │                            ├── _composite_app_layer - 剪裁手机模板，将 App 截图贴入并在其上覆盖斜切高光反射层
│   │                            └── _merge_replace_only_people - 大图人物融合组件（剪裁边界拓宽至 5%~96%，自然融合人物）
│   ├── vertex_client.py       # 角落模特生成的薄封装：拼 prompt/refs 后转发到 core.ai_providers.fallback.generate_image_with_fallback
│   ├── cache_manager.py       # 全景一致性背景缓存管理器：将批次号与方案号映射到本地 `outputs/<pid>/_bg_cache/`
│   └── orchestrator.py        # 核心控制器：解析 intro 主题贴纸、控制生图流程、调用抠图与合成、覆盖文案与日志写入
├── text_overlay.py            # 标题文案叠加层：使用 PIL 绘制文字，在背景图顶端叠加标题，并将首英文单词高亮为指定 accent 颜色
├── run.sh                     # 运行脚本：拉取依赖，自建虚拟环境并以后台运行 flask 服务（Port: 5001）
├── .env.example               # 本地开发环境变量配置模板
├── templates/                 # 网页模板目录（基于毛玻璃和暗色霓虹风格）
└── static/                    # 静态资源包（包含前端自定义模态弹窗控制 app.js 与 style.css）
```

---

## 四、 质量调优与生成参数

### 1. 温度控制（`IMAGE_TEMPERATURE`）
控制生图模型的随机性，是调节画面版式的核心参数。在 `config.py` 或 `.env` 中设置：
- **`0.2 ~ 0.4`（推荐，默认 `0.3`）**：构图收敛，背景光影和元素占比稳定，适合生产环境。
- **`0.5 ~ 0.8`**：画面更具多样性与创意，但可能导致主体布局偏移。

### 2. 方案数（Variants）
每次生成 1~3 套方案，方案之间背景配色会自动在内置的 7 大高饱和度色卡中轮换，便于运营筛选最合适的配色效果。

### 3. 模型选型
可在页面下拉菜单中切换：
- **全部图像模型**：系统默认的生图策略是**仅向大模型请求纯背景板图**（`background_only` -> `background_style`）。App 截图、设备框、右下角悬浮模特、前景贴纸等均由本地后期渲染引擎完成，不仅缩短了调用延迟，还最大程度规避了直接将原图上传导致的 `PROMPT_IMAGE_SAFETY` 拦截。

---

## 五、 八级图生成流程映射

系统将设计团队的“八级图规范”映射为 `generator.py` 和 `core/` 下的算法步骤：

| 八级图设计步骤 | 算法实现要点与职责划分 |
| :--- | :--- |
| **一、 模特选择** | 存储在 `assets/female_models/` 与 `assets/male_models/`。用于大图人像人脸替换（Replace）与右下角 AI 肖像生成。**注意：为防止安全过滤，背景生图时不传递模特参考图**。 |
| **二、 主题模特** | 图 1~3 右下角强制生成白底女模（通过 `_build_corner_model_prompt` + 产品定制姿态动作）；图 4 强制生成男模。 |
| **三、 贴合截图** | 截图居中完整不裁剪。通过提示词 `GENDER CASTING` 强制设定角色性别分流（图 1~3 为女性，图 4 为男性）。 |
| **四、 二次创作** | 手机模型框由代码底层合成；背景 AI 绘制 3D 装饰；前景贴纸（3D emoji）由 Gemini 按主题随机生成 2-3 张（绿底→BFS 抠图）后，以透明图层贴在手机框边缘外侧（不遮挡截图主体），并支持结果页可视化拖拽 / 缩放 / 增删。 |
| **五、 背景渲染** | 生成高饱和发光渐变，按方案轮换配色，保持全景渐变流畅。 |
| **六、 文案标题** | 顶端留白 22% 用于排版文案。由 PIL 叠加标题（高清晰度字体、首个英文单词按配色方案高亮、加阴影描边）。 |

---

## 六、 架构升级与技术细节（2026年6月）

为提升商店推广图的视觉一致性、生成速率并满足设计运营的高标准要求，系统引入了以下关键升级：

### 1. 全景背景一致性缓存（Panoramic Background Consistency）
- **机制**：在生成一组（4 张）图时，第一张图（Page 1）调用 AI 正常绘制纯背景板底图，并将其写入本地缓存目录 `outputs/<pid>/_bg_cache/bg_<stamp>_v<variant>.png`。后续 3 张图直接从磁盘秒级加载该背景，只调用 AI 补齐各自的模特图，最后通过本地图层合成与标题覆盖合成商店图。
- **效果**：全套 4 张推广图的**背景渐变流向、3D abstract 装饰、光效达到 100% 绝对一致**，消除了此前每张背景随机突变的杂乱感；同时**整体生成速度提升约 75%**，API 配额消耗降低 75%。

### 2. 全量图片强制贴人（Forced Corner Model Overlay）
- **机制**：应运营设计要求，绕过基于原图皮肤面积占比的自动检测逻辑，强制令 `should_force_corner_model` 恒返回 `True`。
- **效果**：前 3 张图均强制渲染叠加右下角女模特，第 4 张图强制叠加男模特，确保整套商店图的结构和视觉节奏高度统一。

### 3. 右下角模特提示词控制规范（`_build_corner_model_prompt`）
- **女性模特描述**：
  - 核心关键词：`fit-and-curvy voluptuous hourglass` (`full prominent bust`, `very slim defined waist`, `lean torso`)。
  - 服装搭配：`tailored fit / slim-fit short-sleeve / spaghetti-strap top` 紧身衣物，突出 `three-dimensional upper-body silhouette`（三维上半身轮廓）。
  - 负面词排斥：显式排除 `overweight, chubby, plump, thick waist, belly bulge` 等。
- **男性模特描述**：`healthy, fit`，宽肩，搭配 `fitted T-shirt / summer shirt / tank top`。
- **背景与布光**：要求 `waist-up`（腰部以上半身照）、纯白底（`pure white background 255`）、专业人像美妆布光，并融合产品专属道具进行摆拍。
- **屏幕内替换（`build_replace_prompt`）**：仅更换截图内人物的脸部、气质和环境光影，**严格保持 IMAGE 1 原人物框的剪裁和身材比例**，严禁写入 hourglass/丰胸等身材重塑描述，实现自然无痕人脸替换。

### 4. 产品定制化故事设定（Product-Specific Custom Poses）
废除 corner 模特单调的“手里抓着手机”的动作，对不同品类产品深度定制了动作与道具摆拍：
*   **`climo`（衣橱）**：优雅展示夏季时尚穿搭（高街穿搭风）。
*   **`raina`（日记）**：手持精致手账本或用钢笔书写（清新温和风）。
*   **`pavi`（咖啡）**：手捧咖啡杯或享受手冲咖啡（悠闲生活风）。
*   **`charo`（办公）**：在符合工学设计的桌前放松落座（现代舒适风）。
*   **`livia`（美妆）**：手持高端唇膏贴近面部（彩妆大片风）。

### 5. 内嵌融合边界拓宽（Expanded Crop Height Bounds）
- **机制**：为防止 App 截图内原人物大图卡片的底部边缘漏出（未被新生成的模特人物完全覆盖），将 `_merge_replace_only_people` 图像合并算法的剪裁限制由原先的 `11% ~ 90%` 放宽至 **`5% ~ 96%`**。
- **效果**：在安全避开系统状态栏与底部手势条的前提下，确保大图卡片彻底被新人物覆盖，消除底部拼贴缝隙。

### 6. AI 驱动前景主题贴纸（Theme Stickers，AI 生图 + 可视化编辑）
- **生成**：`orchestrator._get_ai_theme()` 读取产品 `intro`，由 `gemini-3.5-flash` **自由产出**主题相关贴纸主体 `theme_stickers`（每条 `{subject(英文 prompt), label(中文)}`，不再受固定白名单约束——爬虫/爬行类 App 会得到「蜥蜴」这类主题专属 emoji）；生成时 `pick_random_sticker_subjects` 随机选 **2-3** 个主体，逐个调 `sticker_gen.generate_sticker_bytes(subject)`（Gemini 1:1、纯绿底 chroma-key）→ `_remove_solid_background`（采样四角主色泛洪抠图）→ 裁剪存为 `_layers/<stem>__sticker_{i}.png` 透明图层。位置/大小/角度（`*_frac` + `angle`）写入 `meta["stickers"]`，初始位置沿用 `_theme_sticker_slots` 槽位。
- **合成**：`_composite_sticker_layers` 按 `meta["stickers"]` 的 `*_frac` 缩放定位贴入（`angle≠0` 时绕框中心旋转，带阴影），替代旧的代码手绘 `_overlay_foreground_elements`。
- **可视化编辑（即时调整）**：结果卡「🎨 调整贴纸」打开编辑器（结构镜像「🎯 调整模特」），支持**拖拽移动 / 右下角手柄缩放 / 顶部圆点旋转 / × 删除 / + 新增**。新增为**自由文本输入**（中/英任意 emoji 主体，如「蜥蜴」或 `a cute lizard`）+ **主题快捷标签**（一键填入 AI 给出的主题主体），同步调 Gemini 生成、按钮转 loading。保存走 `POST /api/recompose` 带 `stickers_array`（含 `subject/label/angle`，纯 PIL 重画，零 AI）。后端端点：`GET /api/recompose/stickers`（列表+预览+`theme_suggestions`）、`POST /api/recompose/stickers/add`（自由 `subject` 同步生成）、`DELETE /api/recompose/stickers/<index>`（删图层+meta）。
- **开关**：即时调整下拉「贴纸」三态（默认/显示/隐藏）；隐藏只是不合成，`meta["stickers"]` 与图层保留可切回。
- **兜底**：LLM 提取失败时回退星星预设主体；`sticker_gen_prompt.json` 的 `subjects` 字典仍为预设 type id（star/heart…）提供英文展开，自由主体则净化后直接进 prompt。任一张生成失败仅跳过该张，不影响整图产出。

### 7. 模特生成后端可选（Model Backend：Gemini / ChatGPT Image）
为右下角真人模特图新增一个**独立于「模特摆位」的命名维度** `model_backend`，决定模特图「由谁生成」。两个维度正交：`model_spec` 管摆位/大小，`model_backend` 管生成引擎。
- **`chatgpt_image`（默认）**：使用 OpenAI Images API（统一走 `gpt-image-2`），请求 `background=transparent` + `output_format=png`，直接产出带真 alpha 通道的**透明背景人像**。有参考图走 `/images/edits`（multipart），无参考图走 `/images/generations`；按目标尺寸自动路由到 `core.ai_providers.openai_image` 的 1K 或 HD 凭据池。
- **`gemini`**：使用 `core.ai_providers.gemini_image`（中转站）生成，白底结果交给本地抠图层处理。
- **统一入口**：`core/openai_image_client.py` 与 `core/vertex_client.py` 均已收敛为薄封装，实际请求经 `core/ai_providers/` 的 `RelayPool` 发出，凭据轮换、重试、内容安全识别逻辑全部集中在此，不再各自维护。凭据由 `.env` 配置：`OPENAI_IMAGE_{1K,HD}_API_KEY/_API_BASE/_MODEL/_SIZE/_QUALITY`。
- **安全回退**：任一供应商全部凭据耗尽（非内容安全拦截）时按 [§ 一.2](#一-快速开始) 所述规则跨供应商退化；确实无可用凭据或触发内容安全拦截时返回 `None`，上游自动回退到 `model_ref` + BFS 抠图，不中断生成。
- **前端**：上传 / 示例两个面板新增「模特引擎」下拉（`/api/model_backends` 提供选项，第一项默认 `chatgpt_image`）。重合成（recompose）卡片**不含**此维度——重合成是纯 PIL、复用已持久化的模特图层、不重生模特，后端在那里不起作用。

### 8. 透明背景自动抠图（Auto Alpha Detection）
`_paste_corner_model` 不再写死「AI 产出必走 BFS 去白底」，改为先用 `_has_meaningful_alpha()` 探测模特图是否自带有效透明通道：
- **自带真 alpha（ChatGPT Image 透明产出）** → 直接 preserve alpha 贴入，**跳过 BFS**，边缘更干净（无半透明灰边、无发丝糊边）。
- **白底图（Gemini 产出，alpha 全 255）** → 仍走 BFS 去白底，**逐像素与历史一致**。
- 该机制也兜住「上游不支持透明而返回白底」的情况：alpha 全不透明会被判为白底图，自动回退 BFS。

### 9. 模特提示词解耦到 JSON（Decoupled Prompt Config）
模特人像 prompt 不再硬编码在 Python 里，全部外置到 **[`core/model_prompt_config.json`](file:///Users/admin/ME_Project/BatchStoreImages/core/model_prompt_config.json)**，装配逻辑收敛到 `core/model_prompt.py`，`_build_corner_model_prompt()` 退化为薄转发（函数名与签名不变，向后兼容）。
- **分层结构**（仿成熟解耦范式）：`template`（骨架）+ `shared`（通用 pose / 构图 / 画质）+ `gender`（男 / 女各自的体型 / 服装 / 布光 / 负面词）+ `themes`（各场景一句话描述 + 关键词）+ `product_theme_map`（产品 id → 主题）+ `background`（white / transparent 两套背景与边缘段）。
- **解析优先级**（与历史逐字一致，已与旧函数逐字节比对验证零漂移）：`product["theme"]` 自定义场景 → `product_theme_map` → `themes` 关键词子串匹配 → `default_theme`。
- **效果**：调整模特场景、体型、服装、负面词、新增主题，**只改 JSON 不动代码**。

---

## 七、 二次开发与素材更新指引

对于二次开发团队，在更新素材或扩展功能时，请务必注意以下设计原则：

### 1. 原始素材与运行资产的解耦
项目根目录下的 `原始素材/` 文件夹**仅作为原始需求备份**，运行时代码**完全不会读取**该文件夹中的任何内容。所有的运行时配置和静态资源必须在 **`assets/`** 目录中更新：
- **更新内置产品的文案与标题**：请直接修改 **[`assets/A面商店图基本资料.xlsx`](file:///Users/admin/ME_Project/BatchStoreImages/assets/A%E9%9D%A2%E5%95%86%E5%BA%97%E5%9B%BE%E5%9F%BA%E6%9C%AC%E8%B5%84%E6%96%99.xlsx)**。
- **更新内置产品页面截图**：请直接替换 **[`assets/screenshots/<产品英文ID>/`](file:///Users/admin/ME_Project/BatchStoreImages/assets/screenshots)** 下的图片。
- **更新构图与排版参考图**：请替换 **[`assets/references/`](file:///Users/admin/ME_Project/BatchStoreImages/assets/references)** 下的物料。
- **更新模特参考图（2.5 降级模式）**：请修改 **[`assets/female_models/`](file:///Users/admin/ME_Project/BatchStoreImages/assets/female_models)** 与 **[`assets/male_models/`](file:///Users/admin/ME_Project/BatchStoreImages/assets/male_models)**。

> [!WARNING]
> 修改 `原始素材/` 目录下的任何内容均不会在 Web 页面或生成结果中生效。

### 2. 核心模块二次开发建议

生图引擎的核心参数、提示词模板或合成算法，请统一在 **`core/`** 文件夹中修改，严禁在根目录 `generator.py` 中编写业务逻辑。常见开发任务与代码映射如下：

*   **修改大模型提示词（背景、模特姿态、人脸替换）**：
    *   背景生成 Prompt：修改 [`core/prompt_builder.py`](file:///Users/admin/ME_Project/BatchStoreImages/core/prompt_builder.py) -> `build_background_prompt()`。
    *   右下角悬浮模特 Prompt：**改 JSON 即可**，编辑 [`core/model_prompt_config.json`](file:///Users/admin/ME_Project/BatchStoreImages/core/model_prompt_config.json)（场景 / 体型 / 服装 / 布光 / 负面词 / 主题映射 / 背景段全在此）；装配逻辑在 [`core/model_prompt.py`](file:///Users/admin/ME_Project/BatchStoreImages/core/model_prompt.py)，`prompt_builder._build_corner_model_prompt()` 仅薄转发。
    *   屏幕内大图人脸替换 (Replace Mode) Prompt：修改 [`core/prompt_builder.py`](file:///Users/admin/ME_Project/BatchStoreImages/core/prompt_builder.py) -> `build_replace_prompt()`。
*   **新增 / 调整模特生成后端（Gemini / ChatGPT Image）**：
    *   后端注册表（加后端 = 字典加一行）：修改 [`core/model_backend.py`](file:///Users/admin/ME_Project/BatchStoreImages/core/model_backend.py) -> `_MODEL_BACKENDS`。
    *   OpenAI Images 调用与重试：改 [`core/ai_providers/openai_image.py`](file:///Users/admin/ME_Project/BatchStoreImages/core/ai_providers/openai_image.py)（`core/openai_image_client.py` 只是拼 prompt/refs 的薄封装）；分发判定在 [`core/orchestrator.py`](file:///Users/admin/ME_Project/BatchStoreImages/core/orchestrator.py) 的 Step A（按 `model_backend.kind` 选生成函数）。
    *   透明 / 白底抠图自动切换：修改 [`core/image_utils.py`](file:///Users/admin/ME_Project/BatchStoreImages/core/image_utils.py) -> `_has_meaningful_alpha()` 与 `_paste_corner_model()`。
*   **修改前景 3D 贴纸判定及绘制逻辑**：
    *   主题主体生成 (LLM 自由产出 `{subject,label}`)：修改 [`core/orchestrator.py`](file:///Users/admin/ME_Project/BatchStoreImages/core/orchestrator.py) -> `_get_ai_theme()` / `_normalize_theme_stickers()`。
    *   贴纸主体选取与几何/旋转合成：修改 [`core/image_utils.py`](file:///Users/admin/ME_Project/BatchStoreImages/core/image_utils.py) -> `pick_random_sticker_subjects()` / `compute_initial_sticker_specs()` / `_composite_sticker_layers()`。
    *   贴纸生成 prompt 与预设兜底主体：修改 [`core/sticker_gen.py`](file:///Users/admin/ME_Project/BatchStoreImages/core/sticker_gen.py)（`build_sticker_prompt` / `resolve_subject`）与 [`core/sticker_gen_prompt.json`](file:///Users/admin/ME_Project/BatchStoreImages/core/sticker_gen_prompt.json)。
*   **调整图像合成、抠图与人脸融合物理算法**：
    *   物理手机模板套壳与高光层合成：修改 [`core/image_utils.py`](file:///Users/admin/ME_Project/BatchStoreImages/core/image_utils.py) -> `_composite_app_layer()`。
    *   右下角悬浮模特去白底及软阴影：修改 [`core/image_utils.py`](file:///Users/admin/ME_Project/BatchStoreImages/core/image_utils.py) -> `_remove_white_background()` 与 `_paste_corner_model()`。
    *   屏幕大图人脸融合区域剪裁边界：修改 [`core/image_utils.py`](file:///Users/admin/ME_Project/BatchStoreImages/core/image_utils.py) -> `_merge_replace_only_people()`。
*   **修改 AI 接口调用、凭据轮换与容灾重试**：
    *   凭据轮换、指数退避重试与内容安全识别的公共骨架：修改 [`core/ai_providers/relay_pool.py`](file:///Users/admin/ME_Project/BatchStoreImages/core/ai_providers/relay_pool.py)。
    *   具体供应商的请求/解析/退化逻辑：修改 [`core/ai_providers/`](file:///Users/admin/ME_Project/BatchStoreImages/core/ai_providers/) 下对应的 `gemini_image.py` / `openai_image.py` / `gemini_text.py` / `openai_text.py` / `fallback.py`。
*   **修改背景图缓存与复用策略**：
    *   背景图全景一致性缓存：修改 [`core/cache_manager.py`](file:///Users/admin/ME_Project/BatchStoreImages/core/cache_manager.py)。

---

## 八、 常见问题（FAQ）

**Q：启动时提示未配置任何可用的生图/文本凭据？**
- 未创建 `.env` 或未按 [§ 一.2/一.3](#一-快速开始) 填写任意一组生图凭据（`GEMINI_IMAGE_*` 或 `OPENAI_IMAGE_1K_*`）与任意一组文本凭据（`GEMINI_TEXT_*` 或 `OPENAI_TEXT_*`）。执行 `cp .env.example .env` 并至少各填一组。

**Q：报错「凭据耗尽 / all credentials exhausted」（`AIGenerationError`）？**
- 说明该 provider 组内配置的**所有** `api_key`/`api_base` 依次重试后仍失败（网络错误、鉴权失败、5xx 等），且跨供应商退化也未成功（对端未配置或同样耗尽）。请检查对应分组的 Key/Base 是否有效、中转站是否可达；必要时在同一组追加 `_2`/`_3` 备用凭据。

**Q：图片被「安全过滤拦截」（`ModerationBlocked`）该如何处理？**
- 命中了供应商的内容安全策略（多发生于原图中人物肤色或特定敏感元素），这是**确定性失败**，不会重试也不会跨供应商退化。您可以尝试调整标题内容或更换截图，亦可在页面顶部切换生图模型后点击失败格上的「重试」按钮重新生成。

**Q：某个 provider 分组要不要都配满 `_1/_2/_3`？**
- 不强制。只配一对 `api_key`/`api_base` 也能正常工作，多配几对是为了在某个中转站临时不可用时自动换下一对，属于可靠性增强而非必需项。

**Q：只配了 Gemini（或只配了 OpenAI）能用吗？**
- 可以。生图与文本各自独立判断「是否配置」，只要**一侧**配齐即可跑通全部功能；另一侧缺失时相关的跨供应商退化会被跳过（失败即失败，不影响已配置一侧的正常使用）。

**Q：刷新页面后看不到之前生成的商店图？**
- 系统画廊按产品/项目进行隔离展示。默认选中的产品如果无历史生成记录会显示为空，您只需在左侧列表中切回生成过结果的项目即可。

**Q：为什么提示「请先上传截图并保存项目」？**
- 说明您当前处于「📤 上传生成」Tab 且未上传完整的 4 张 App 截图。若要使用示例数据进行快速体验，请直接切回「🗂 示例素材」Tab。

**Q：如何获取生图过程中的底层报错？**
- 系统在 `logs/generation.log` 记录了单行 JSON 格式的请求日志。如果请求失败，系统还会在 `logs/failures/` 目录下保存一份包含失败原因、完整提示词、输入图路径及模型名称的快照 JSON 文件，方便定位问题。
