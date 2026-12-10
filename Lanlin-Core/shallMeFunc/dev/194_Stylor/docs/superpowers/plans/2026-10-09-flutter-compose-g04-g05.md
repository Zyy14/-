# AfterHer / Bestie / Whispr Compose 重写 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在三个互不叠层的新分支上，分别按 Flutter 工程重画 ShallWe 的界面，业务行为保持现有清单，界面架构分别换成代码组合 G04、G05、G05。

**Architecture:** 控制器只调度。每个任务一个全新子代理，在独立 git worktree 里完成该 Flutter 工程的整库重写。三条分支都从同一提交 `965e3e8` 拉出。做完一个，再开下一个。子代理不读上一任务的对话、diff 或 worktree。

**Tech Stack:** 仓库现栈 Kotlin 2.1.21、AGP 8.5.1、compile/target 35、min 24、Java 11、Compose BOM 2024.12.01。网络 Retrofit + OkHttp + Moshi。融云 `cn.rongcloud.sdk:im_lib` 5.21.2。OSS 2.9.21。Billing 8.0.0。Coil 2.7.0。G04 另加 LiveData + Circuit 0.25.0（目录里已有）。G05 另加 Appyx 1.7.1 + DataStore Preferences 1.1.1。

## Global Constraints

用户点名的分支名和代码组合覆盖技能里的默认分支名，以及 `composition.md` 里与该组合冲突的界面架构句。下面这些值执行时照抄。

- 落点仓库：`/Volumes/extra/ShallWeFunction`。Flutter 源工程只读，不改。
- 共同基线：`965e3e8`（`dev/194_Stylor` 的当前 HEAD）。禁止从上一任务的分支继续长。
- 当前工作区在 `dev/194_Stylor` 上有未提交改动。这些改动留在主工作区。不 stash，不 reset，不带到新分支。每个任务用 `git worktree add -b <分支> <目录> 965e3e8`。
- 不 push，不改 git config，不加 `--force`。每个任务审查通过后，在该任务自己的分支上提交一次，把该 worktree 里的重写结果保存进本地 Git。不提交其他分支，不把主工作区 `dev/194_Stylor` 的未提交文件一并提交。
- 界面颜色、字体、字号、圆角、间距、卡片、图标、导航壳只来自该任务的 Flutter 工程。不打开 ShallWeFunction 现有 Pane、旧 Android xml、上一版重写的尺寸当底稿。
- 行为按 `/Users/zesen/.cursor/skills/flutter-compose-rewrite/requirements.md`。栏数、格子、固定英文排版和 Flutter 该屏不一致时，按 Flutter 画，行为留下。
- HTTP 只用 Retrofit + OkHttp + Moshi。不加 Ktor。网络 Model 类加 `@JsonClass(generateAdapter = true)`；Kotlin 名不等于服务端字段名时，同时加 `@SerializedName` 和 `@Json`，值都是服务端原名。
- 加密、融云、支付、宿主 `Init` + `Start` 按 `composition.md` 的「网络与加密」「IM」「支付」「宿主植入」几节，以及现有业务代码。不把解密后的 IM key 或私钥写进日志、注释、提交说明。
- 不用 Material3 组件。颜色、字号、圆角、间距走 Token。
- 编译对应库模块的 debug Kotlin，直到 `BUILD SUCCESSFUL`。没有设备就不声称真机点过。
- 底栏在推入子界面时保持组合。返回不重新进入加载 effect。下拉刷新和重新登录仍然加载。

### 组合覆盖界面架构

G 代码决定这些轴。`composition.md` 里的 Koin、Appyx、`rememberSaveable` + `eventSink`、产品前缀 `Sw`，只在该任务的组合没有改写这一轴时才用。

轴序：跳转 - 数据库 - 状态形态 - 主题 - 注入 - Domain - 命名。

**G04**（任务 1）`S018` `LD-AC-CI` + `O4593` `LE-NO-ML-TK-MN-N-SC` + 模块 `LY` + 新轴 `RC` `SE` `NP`：

- 状态：`ViewModel` + `LiveData`
- 事件：`sealed interface` Action，入口 `trySendAction`
- 导航：Circuit `Screen`
- 跳转：界面里 `LaunchedEffect`
- 数据库轴：无持久化。业务会话例外见下节
- 状态形态：多个平行 `LiveData`，同时有 sealed `Loading / Ready / Error`
- 主题：Token
- 注入：手工容器，例如 `AppContainer`。去掉 Metro
- Domain 轴：无 UseCase。`ViewModel` 调 Repository
- 命名：类型以 `Screen` 结尾，不加产品前缀
- 模块：保持 `:app` 壳 + `:shallWe` 库，包落在 `ui` / `data`
- Reduce：纯函数 `reduce(state, action)`
- Preview：按状态命名，例如 `LoginScreenReady`

**G05**（任务 2、任务 3）`S027` `PR-ON-AP` + `O2975` `NG-SK-SG-TK-NO-Y-CT` + 模块 `FT` + 新轴 `OB` `SE` `PP`：

- 状态：Presenter 直接给出 State
- 事件：`onXxx` lambda，写在 Presenter 的 `intent { }` 里。这是函数形态，不添加 orbit-mvi 依赖
- 导航：Appyx `Node`（`com.bumble.appyx:core` 1.7.1）
- 跳转：持有者内部 navigator，子页用节点回调
- 数据库：SDK 自带库。会话用 `androidx.datastore:datastore-preferences:1.1.1`，去掉 SQLDelight
- 状态形态：单个 State，包在 sealed `Loading / Ready / Error` 的 `UiModel` 里
- 主题：Token
- 注入：无 DI。Presenter、UseCase、Repository 在调用处构造。去掉 Metro
- Domain：保留 UseCase，UseCase 调 Repository
- 命名：类型以 `Content` 结尾，不加产品前缀
- 模块：`:app` 仍只留启动入口。库改成 `feature/<名>/api` + `feature/<名>/impl`。`:app` 依赖 api，impl 放界面和数据
- Preview：`PreviewParameterProvider`

### 业务存储例外

G04 的数据库轴是「无持久化」。登录会话、头像 key、聊天所需的本地记录仍要能在进程重启后读到，否则 `requirements.md` 的登录和聊天不成立。任务 1 保留现有 SQLDelight，只存这些业务记录，并在完成核对里写明这条例外。任务 2 和任务 3 按 G05 把同一批记录迁到 DataStore，不再用 SQLDelight。

### 执行方式

- 串行。禁止两个实现子代理同时改仓库。
- 每个实现子代理只收到自己的任务简报、本文件的 Global Constraints、技能三份文档的路径。不接收上一任务的摘要。
- 每个任务做完后，另派一个只读审查子代理看该 worktree 的 diff。审查通过再开始下一任务。
- 实现子代理和审查子代理都用 Grok 4.7（`grok-4.7-high-fast`）。

---

### Task 1: AfterHer → G04

**Files:**

- 只读：`/Volumes/extra/DQ壳包/AfterHer_Flutter/afterher`（包名 `afterher`，屏幕在 `lib/`）
- 只读：`/Users/zesen/.cursor/skills/flutter-compose-rewrite/SKILL.md`
- 只读：`/Users/zesen/.cursor/skills/flutter-compose-rewrite/requirements.md`
- 只读：`/Users/zesen/.cursor/skills/flutter-compose-rewrite/composition.md`（仅业务、网络、IM、支付、宿主；界面架构以本计划 G04 为准）
- Worktree：`/Volumes/extra/ShallWeFunction-wt/202-afterher`
- 分支：`dev/202_afterher`，起点 `965e3e8`
- 修改：该 worktree 里的 `:app` 与 `:shallWe`。界面按 Flutter 重画。架构按 G04。

**Interfaces:**

- Consumes: 基线 `965e3e8` 上已有的 Retrofit 接口、加密、融云、支付、宿主 `Init`/`Start`
- Produces: 可编译的 `:shallWe`。导航是 Circuit `Screen`。页面状态是 `LiveData<UiState>`，事件是 `trySendAction(Action)`。手工容器提供 ViewModel 和 Repository。无 UseCase

- [ ] **Step 1: 控制器创建 worktree**

在主工作区执行。主工作区留在 `dev/194_Stylor`，不要把未提交文件带进新分支。

```bash
git worktree add -b dev/202_afterher /Volumes/extra/ShallWeFunction-wt/202-afterher 965e3e8
git -C /Volumes/extra/ShallWeFunction-wt/202-afterher status -sb
git -C /Volumes/extra/ShallWeFunction-wt/202-afterher rev-parse HEAD
```

Expected: 分支 `dev/202_afterher`，HEAD 为 `965e3e8`，工作区干净。

- [ ] **Step 2: 派实现子代理**

子代理的工作目录是 `/Volumes/extra/ShallWeFunction-wt/202-afterher`。简报要求它先读技能三份文档和本计划 Global Constraints，然后按这个清单做完：

```
- [ ] 列出 AfterHer lib/ 里每个屏幕文件，写成「Flutter 文件 → Compose 文件」
- [ ] 读这些屏幕和主题，抽出 Token，按该屏幕重画
- [ ] 读现有接口、加密、IM、支付，路径不自造
- [ ] 按 G04 改状态、事件、Circuit、手工容器、Screen 命名；:app 只留启动入口
- [ ] 按 requirements.md 实现界面与行为；SQLDelight 只留业务会话，并写明例外
- [ ] ./gradlew :shallWe:compileDebugKotlin 直到 BUILD SUCCESSFUL
- [ ] 对照 requirements.md 勾选，没做的写明原因
- [ ] 有对应屏的已对照层级、卡片、图标、空状态
```

依赖：`androidx.compose.runtime:runtime-livedata`（跟随 Compose BOM），以及 `androidx.lifecycle:lifecycle-viewmodel-compose:2.8.7`、`androidx.lifecycle:lifecycle-livedata-ktx:2.8.7`。去掉界面上的 Metro 和 Material3 组件。Circuit 0.25.0 继续用。

独立运行时登录标题、协议产品名、客服邮箱旁的产品名、会员标题用 `AfterHer`。`applicationId` 保持基线原值。

报告写到 `/Volumes/extra/ShallWeFunction-wt/202-afterher/.superpowers/task-1-report.md`，包含：映射表、`BUILD SUCCESSFUL` 的命令和结尾、requirements 勾选、未做项原因。审查通过后，控制器在该 worktree 提交全部重写文件，提交说明写明这是按 AfterHer 与 G04 重写。`.superpowers/` 报告若被 gitignore 则不必纳入。

- [ ] **Step 3: 审查**

审查子代理只读该 worktree 相对 `965e3e8` 的 diff 和报告。核对 G04 轴、Flutter 映射、requirements 勾选、编译证据。不通过则把缺口退回同一个实现子代理修，最多五轮。通过后再进入任务 2。

---

### Task 2: Bestie → G05

**Files:**

- 只读：`/Volumes/extra/DQ壳包/Bestie-Flutter/bestie`（包名 `bestie`，屏幕在 `lib/`）
- 只读：技能三份文档，路径同任务 1。界面架构以本计划 G05 为准
- Worktree：`/Volumes/extra/ShallWeFunction-wt/203-bestie`
- 分支：`dev/203_bestie`，起点 `965e3e8`
- 修改：该 worktree 的 `:app`、新建 `feature/bestie/api` 与 `feature/bestie/impl`。不读任务 1 的 worktree

**Interfaces:**

- Consumes: 基线 `965e3e8` 的网络、加密、融云、支付、宿主入口。不消费任务 1 的任何类型
- Produces: `feature/bestie/api` 暴露宿主 `Init`/`Start` 和对外导航类型。`impl` 放 Appyx `Node`、Presenter、UseCase、Repository、DataStore。界面事件是 `onXxx`，跳转用节点回调

- [ ] **Step 1: 控制器创建 worktree**

任务 1 的审查已通过才执行。主工作区仍停在 `dev/194_Stylor`。

```bash
git worktree add -b dev/203_bestie /Volumes/extra/ShallWeFunction-wt/203-bestie 965e3e8
git -C /Volumes/extra/ShallWeFunction-wt/203-bestie rev-parse HEAD
```

Expected: HEAD 为 `965e3e8`，工作区干净。

- [ ] **Step 2: 派实现子代理**

工作目录 `/Volumes/extra/ShallWeFunction-wt/203-bestie`。清单：

```
- [ ] 列出 Bestie lib/ 每个屏幕，写成「Flutter 文件 → Compose 文件」
- [ ] 从 Bestie 主题抽 Token，按该屏幕重画
- [ ] 接口、加密、IM、支付沿用基线，不自造路径
- [ ] 按 G05 拆 feature/bestie/api 与 impl；Appyx Node；Presenter intent { }；UseCase；DataStore；Content 命名；无 DI
- [ ] 按 requirements.md 实现。会话从 SQLDelight 迁到 DataStore
- [ ] ./gradlew :feature:bestie:impl:compileDebugKotlin :app:compileDebugKotlin 直到 BUILD SUCCESSFUL
- [ ] 对照 requirements.md 勾选，没做的写明原因
- [ ] 有对应屏的已对照层级、卡片、图标、空状态
```

`:app` 的 `settings.gradle.kts` 改为 include 这两个 feature 模块。`:shallWe` 的业务迁完后从 settings 移除，避免两套库并存。产品显示名用 `Bestie`。`applicationId` 保持基线原值。

报告：`/Volumes/extra/ShallWeFunction-wt/203-bestie/.superpowers/task-2-report.md`。审查通过后，控制器在该 worktree 提交全部重写文件，提交说明写明这是按 Bestie 与 G05 重写。

- [ ] **Step 3: 审查**

只读 `965e3e8` 到该 worktree 的 diff。核对 G05 轴、没有残留 SQLDelight / Metro / Circuit 导航、Flutter 映射、编译证据。通过后再进入任务 3。

---

### Task 3: Whispr → G05

**Files:**

- 只读：`/Volumes/extra/DQ壳包/Whispr-Flutter/whispr`（包名 `whispr`，屏幕在 `lib/`）
- 只读：技能三份文档。界面架构以本计划 G05 为准
- Worktree：`/Volumes/extra/ShallWeFunction-wt/67-whispr`
- 分支：`dev/67_whispr`，起点 `965e3e8`
- 修改：该 worktree 的 `:app`、`feature/whispr/api`、`feature/whispr/impl`。不读任务 1 或任务 2 的 worktree

**Interfaces:**

- Consumes: 基线 `965e3e8` 的网络、加密、融云、支付、宿主入口
- Produces: 与任务 2 相同的 G05 模块形状，屏幕布局来自 Whispr，类型名独立，不复制 Bestie 的界面文件

- [ ] **Step 1: 控制器创建 worktree**

```bash
git worktree add -b dev/67_whispr /Volumes/extra/ShallWeFunction-wt/67-whispr 965e3e8
git -C /Volumes/extra/ShallWeFunction-wt/67-whispr rev-parse HEAD
```

Expected: HEAD 为 `965e3e8`，工作区干净。

- [ ] **Step 2: 派实现子代理**

工作目录 `/Volumes/extra/ShallWeFunction-wt/67-whispr`。清单与任务 2 相同，Flutter 根换成 Whispr，模块名换成 `feature/whispr/api` 与 `feature/whispr/impl`，产品显示名用 `Whispr`。

编译命令：

```bash
./gradlew :feature:whispr:impl:compileDebugKotlin :app:compileDebugKotlin
```

Expected: `BUILD SUCCESSFUL`。

报告：`/Volumes/extra/ShallWeFunction-wt/67-whispr/.superpowers/task-3-report.md`。审查通过后，控制器在该 worktree 提交全部重写文件，提交说明写明这是按 Whispr 与 G05 重写。

- [ ] **Step 3: 审查**

核对项与任务 2 相同，并确认界面 Token 和层级来自 Whispr，而不是 Bestie 或基线 Stylor。

---

## 完成定义

三个 worktree 都满足：映射表已写、库模块 `BUILD SUCCESSFUL`、requirements 勾选已写入报告、审查子代理无未关闭的规格缺口，并且该分支已有一个本地提交保存重写结果。主工作区 `dev/194_Stylor` 的未提交文件保持原样。三条分支都不推送。
