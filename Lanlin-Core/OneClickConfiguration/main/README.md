# 后台一键配置工具

内部使用的本地工具，通过本机 Web 界面 + Node 代理调用测试环境后台 API，自动化包配置、商品配置、运营配置流程。

## 前置要求

- Node.js 20+
- pnpm 9+

## 快速开始

```bash
# 安装依赖
pnpm install

# 复制并编辑配置（账号、后台地址、模板包等）
cp config/config.example.yaml config/config.local.yaml

# 或分环境各一份（推荐测试 / 正式分开维护）
cp config/config.example.yaml config/config.test.yaml
cp config/config.example.yaml config/config.prod.yaml
# 分别改 api.baseUrl、auth、模板包等

# 启动（同时启动 API :8787 与 Web :5173）
pnpm dev              # 使用 config.local.yaml（无则回退 example）
pnpm dev:test         # 使用 config/config.test.yaml
pnpm dev:prod         # 使用 config/config.prod.yaml
```

浏览器打开 http://localhost:5173

## 配置文件

示例见 `config/config.example.yaml`。本地文件已 gitignore，可任选一种方式：

| 方式 | 配置文件 | 启动命令 |
|------|----------|----------|
| 单文件（默认） | `config/config.local.yaml` | `pnpm dev` |
| 分环境 | `config/config.test.yaml`、`config/config.prod.yaml` | `pnpm dev:test` / `pnpm dev:prod` |
| 自定义路径 | 任意 yaml | `BE_CONFIG_FILE=config/my.yaml pnpm dev` |

环境变量（写入启动命令即可，无需改代码）：

- `BE_CONFIG=test` → 读取 `config/config.test.yaml`
- `BE_CONFIG=prod` → 读取 `config/config.prod.yaml`
- `BE_CONFIG_FILE=相对或绝对路径` → 指定其它配置文件（优先级最高）

各环境登录 token 分别缓存在 `.cache/session-<配置名>.json`，切换环境不会串 token。

`config/config.local.yaml` 字段说明：

| 字段 | 说明 |
|------|------|
| `api.baseUrl` | 测试后台完整 origin，从浏览器地址栏或 Network 获取 |
| `auth.username` / `auth.password` | 后台登录账号 |
| `package.templatePkgCode` | 模板包名默认值（页面可修改） |
| `package.templateNormalGoodsRange` | 模板普通商品 code 区间默认值 |
| `package.templateSubscriptionGoodsRange` | 模板订阅商品 code 区间默认值 |
| `package.defaultStrategyNameContains` | 默认一键策略（如 `激进策略`） |
| `package.team` | 复制策略时的团队，如 `["蓝麟"]` |
| `package.overrides` | `changeConfig` 使用的 attributionSdk 等；`agentNames` 不填时从 `getMarketTeam` 拉取并以 `agentNamesPrefix`（默认 `Blue`）筛选 |
| `package.longTermGift` | 长期礼物默认 teamLabel、title |
| `package.strategyNameContains` | 一键策略名匹配选项（页面下拉选择） |
| `prices.defaultPromotionPrice` | 默认促销商品价格，默认 `1.99` |
| `prices.activityProductPrice` | 活动商品价格，默认 `9.99` |
| `prices.triggerProductPrice` | 触发条件商品价格，默认 `11.99` |
| `feishu.appId` / `feishu.appSecret` | 飞书企业自建应用凭证（批量导入） |
| `feishu.bitable.url` | 默认多维表格链接（含 `table` / `view` 参数），也可在页面粘贴 URL 覆盖 |
| `feishu.bitable.appToken` / `tableId` | 可选，与 `url` 二选一 |
| `feishu.bitable.groupFieldName` | 可选，同步分组列名；默认识别「分组 / 日期」等列 |

## 飞书多维表格批量导入

1. 在 [飞书开放平台](https://open.feishu.cn/) 创建企业自建应用，开通 `bitable:app:readonly`（或 `base:record:read`）权限并发布。
2. 将应用添加为多维表格的**协作者**。
3. 在 `config/config.local.yaml` 配置 `feishu` 段（见 `config/config.example.yaml` 注释示例）。
4. 多维表格 **域名信息** 列可含说明头（如 `域名信息：顺序 app/h5/im/log`），后接 4 行有效域名。
5. 商品 code 列映射：

   | 飞书列名 | 对应配置项 | 格式 |
   |----------|------------|------|
   | 商品Code | 配置普通商品 code 区间 | `7230-7240`（与原先一致） |
   | 订阅Code | 配置订阅商品 code 区间 | 多行「价格：code」文本（可含标题行），自动合并为 `8124551-8124553`；也支持直接填 `start-end` |

6. **可选项**编组下的列均为可选，读取规则如下：

   | 飞书列名 | 说明 |
   |----------|------|
   | 投放表名 | 可自定义；未填时自动生成 `{GG账号}-{app名称}` |
   | 应用名 | 可自定义；未填时自动生成 `{GG账号}-{序号}-{app名称}`（需填「账号下的第几个app」） |
   | 模板普通商品 code 区间 | 未填时使用 `package.templateNormalGoodsRange` 配置默认值 |
   | 模板订阅商品 code 区间 | 未填时使用 `package.templateSubscriptionGoodsRange` 配置默认值 |
   | FBId / FBtoken | 合并列，可用 `/`、换行或逗号分隔两个值 |
   | 包限制策略备注 | 未填时默认使用规范化后的 GG 账号 |

   GG账号会自动去除其中的「-」（如 `GG-49` → `GG49`）。
7. **按分组同步**：在表格中添加「分组」或「日期」列（也支持 `groupFieldName` 自定义列名）。页面点击 **加载分组** 选择批次后 **同步**，仅拉取该分组下的任务；不选分组则同步全部。
8. 打开「一键配置」页顶部的「飞书多维表格批量导入」→ 粘贴表格 URL（可选）→ **同步** → 勾选校验通过的行 → **批量一键配置**（串行执行，遇错即停）。也可单条 **填入表单** 后手动配置。

## 配置流程

详见 [后台配置.md](后台配置.md)。「一键配置」Tab 依次执行：数据源校验 → 包(4-9) → 商品(10-11) → 运营(12-15) → 包限制(16-17) → 礼物(18-21) → 长期礼物(22-23)。各阶段可用勾选框单独开关。

## 登录说明

- 点击「一键登录」：自动调用 `/security/getVerifyCode`，用返回的 `verify`→`verifyKey`、`code`→`verifyCode`，再以 `application/x-www-form-urlencoded` 调用 `/security/login`（`userName`、`password`、`verifyCode`、`verifyKey`）；账号密码从配置文件读取。
- 登录成功后 token 缓存在 `.cache/session.json`，重启服务后仍有效（直至后台失效）。
- 后续请求头使用 `Authorization: Bearer <token>`。

## 项目结构

```
apps/server   # Hono 本地 API（代理后台、持 token）
apps/web      # Vite + React 前端
packages/shared  # API 客户端、配置加载、各 workflow（包/商品/运营/一键）
config/       # 配置文件
```

## 查看接口调用与错误

- **页面**：打开「接口日志」Tab 查看请求详情；默认不自动轮询，需要时可打开「自动刷新」，离开该 Tab 即停止。
- **终端**：运行 `pnpm dev` 的窗口会打印 `[后台API][OK|FAIL]` 一行摘要；失败时请同时看页面里展开的完整响应。

## 常见问题

**跨域**：前端只请求 `localhost` 的 `/api`，由 server 转发至测试后台，无浏览器跨域问题。

**配置未找到**：在仓库根目录执行；默认需 `config/config.local.yaml`，或用 `pnpm dev:test` 并准备 `config/config.test.yaml`。

**策略匹配到多个**：在配置中增加更精确的选项，或在页面选择更具体的策略关键字。

## 后续扩展

包限制策略、礼物配置等可在 `packages/shared/src/workflows/` 下继续新增 workflow。
