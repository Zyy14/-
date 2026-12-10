# Logo Prompt v2 剩余缺口修复计划

日期：2026-09-10
背景：`docs/superpowers/plans/2026-09-10-logo-prompt-v2-completion.md` 6 个任务完成后，
用户要求"再次检查是否还有未完成功能"。审计（[Logo Prompt v2 设计台+生产页审计](43795a13-d8fd-4813-8abb-646ff9d9b4e7)）
发现若干真实缺口。本计划只处理**会真实影响正常使用路径**的缺口，明确排除纯架构决策类问题。

## 全局约束

- 中文回复/注释；只跑触及模块的 scoped 测试，不跑全量 pytest。
- 不做同步→异步生成架构改造（`LogoGenerationService.start()` 保持同步，已知缺口，维持 out of scope）。
- 不改 `disable_option`/编译器不一致问题（当前是死代码路径，UI 未暴露，维持 out of scope）。
- 不新增"从候选历史版本恢复"的 UI（`restore` 接口已存在但前端未接线，属于新功能而非缺口修复，维持 out of scope）。
- 不删除 `PUT draft` / `POST compile` 两个前端未消费的路由（无害，可能有其它消费者）。

## 已确认的真实缺口（本计划要修）

1. **P0 数据丢失**：`candidates.py::update` 的 `add_option` 操作后，`promote_to_draft` 不会
   把维度原有 `prompt_fragment` 也纳入可选项——一旦用户新增了任何备选表达，原表达在
   预览/发布时被静默丢弃，且没有任何提示。
2. **P1 状态码不一致**：`promote_candidate` 路由把 `save_draft` 抛出的 `version_conflict`
   ValueError 统一映射成 400 `invalid_request`，与 `update_candidate`/`restore_candidate`/
   `publish`/`save_draft` 四处的 409 处理方式不一致；前端发布链路遇到并发冲突时不会像
   维度编辑那样自动刷新重试。
3. **P1 生成失败无法重试**：生成失败时 `LogoGenerationService.start()` 已经把带 `job_id`
   的失败记录落盘，但路由 `_error("generation_failed", ...)` 返回体里没有 `job_id`；前端
   拿不到 id，`retry_production` 接口形同虚设。连带发现：`retry()` 重建 `GenerationRequest`
   时没有回填 `app_name`/`description`/`logo_requirement`（因为 `start()` 从未把它们存进
   job 记录），重试后的 prompt 会丢失产品上下文——这是本次审计外新发现的关联 bug，一并修。
4. **P2 快速修复**：
   - 生产页没有已发布主题时，表单仍可提交，直接产生一次可预期的 404，体验差。
   - 设计台主题输入框只监听 `change`，未失焦直接点"开始分析"会用旧主题调 API。
5. **P2 硬化**：`analyze_asset` 依赖 Vision 返回的每个 dimension 都有 `id` 字段；若模型
   违规输出缺 `id`，`AnalysisService` 里的 `KeyError` 未被路由捕获，会裸 500（非 JSON），
   前端 `errorMessage()` 解析不到 `error.message`，只能显示网络异常文案。

## 明确不做（已核实为非缺口或超出范围）

- Vision 服务在当前环境实际是否可用：需要真实调用验证，不是代码缺口——见"验证步骤"。
- `disable_option`、`restore` UI、`PUT draft`/`POST compile` 未被消费：如上，维持现状。
- 同步生成架构、`partial` 状态死路径：维持现状。

---

## Task 1：修复 add_option 丢失原表达 + 补充候选操作测试覆盖

**文件**：`core/logo_prompt_v2/candidates.py`、`static/logo_prompt_designer.js`、
`tests/test_logo_prompt_v2_candidates.py`

**改动**：

1. `candidates.py::update` 的 `add_option` 分支：如果这是该维度**第一次**新增备选
   （即当前 `dimension.get("options")` 为空，且 `dimension.get("prompt_fragment")` 非空），
   先把原表达"物化"成一个真实的 option（`id = f"{dimension_id}-default"`，
   `name_zh: "原始表达"`），再 append 新增的那个。之后原表达和新增表达在存储层是平等的、
   都可编辑/删除/设为使用的 option。
2. `add_option` 操作也接受可选的 `name_zh` 字段（前端新增输入框传入；留空则用
   `f"备选 {len(options)}"` 兜底），写入新 option 的 `name_zh`，供生产页偏好下拉展示
   （审计发现的 1.5：偏好下拉显示技术 ID 而非可读名称，随本修复一并解决）。
3. `static/logo_prompt_designer.js`：
   - "新增备选表达"那一行加一个可选的"备选名称"输入框，一起传给 `add_option`。
   - 渲染 option 列表时删除按钮的判断条件 `option.id !== 'default'` 改成
     `option.id !== \`${dimension.id}-default\``（当前条件已经是死代码，永远为真，
     因为真实的合成默认 id 从来不是字面 `'default'`）。
4. `promote_to_draft` **不用改**——它已经支持"options 非空就按原样纳入"，物化后
   `options` 里自然包含原表达，不用再走"options 为空才合成默认"的分支。

**测试**：

- `test_promote_to_draft_gives_each_untouched_dimension_a_unique_default_option_id`
  已覆盖"完全没碰过的维度"场景，保留不动。
- 新增：`add_option` 后原表达仍能通过 `promote_to_draft([])`（不筛选）拿到两个 option。
- 新增：`rename_dimension`、`add_option`、`delete_option`、`keep_variant` 四个此前
  零覆盖的操作各补一个基础单测（`disable_option` 因为是已知死代码路径，本次不补）。

**验证**：`.venv/bin/python -m pytest tests/test_logo_prompt_v2_candidates.py -q`；
`node --check static/logo_prompt_designer.js`。

---

## Task 2：修复 promote 版本冲突状态码 + 前端自动刷新

**文件**：`web/logo_prompt_v2.py`、`static/logo_prompt_designer.js`、
`tests/test_logo_prompt_v2_api.py`

**改动**：

1. `promote_candidate` 路由：把 `except (KeyError, TypeError, ValueError)` 拆开，
   `ValueError("version_conflict")` 单独映射成 `_error("version_conflict", ..., 409)`，
   与 `update_candidate`/`publish` 的既有模式保持一致。
2. `static/logo_prompt_designer.js` 的 `publishForm` submit handler：promote 步骤收到
   409 时，重新 `GET` 该 theme 的 draft 取最新 version，更新 `publishStatus` 提示"草稿已被
   更新，请重试发布"，而不是把原始错误字符串糊给用户。发布本身（`packages.publish`）
   遇到 409 时同样刷新提示（这条路径原本就有 409，只是提示文案跟着一起统一）。

**测试**：新增一个 HTTP 层用例——两次并发 promote 到同一 theme（第二次用过期
`expected_version`），断言第二次返回 409 + `error.code == "version_conflict"`。

**验证**：`.venv/bin/python -m pytest tests/test_logo_prompt_v2_api.py tests/test_logo_prompt_v2_packages.py -q`；
`node --check static/logo_prompt_designer.js`。

---

## Task 3：生成失败可重试 + retry 回填 app_name/description/logo_requirement

**文件**：`core/logo_prompt_v2/generation.py`、`web/logo_prompt_v2.py`、
`static/logo_production.js`、`templates/logo_production.html`、
`tests/test_logo_prompt_v2_generation.py`、`tests/test_logo_prompt_v2_generation_contract.py`、
`tests/test_logo_production_api.py`

**改动**：

1. `generation.py::start()` 的 job record 里新增持久化 `app_name`/`description`/
   `logo_requirement`（当前完全没存，`retry()` 也因此拿不到）。
2. `generation.py::retry()` 重建 `GenerationRequest` 时从 record 里回填这三个字段。
3. `web/logo_prompt_v2.py::start_production` 路由：`RuntimeError`（生成失败）分支的
   `_error("generation_failed", ...)` 返回体里加上 `job_id`（`_error` helper 目前不支持
   附加字段，给它加一个可选 `extra: dict | None` 参数，合并进返回体）。
4. `static/logo_production.js`：生成失败时如果响应体里有 `job_id`，在失败提示旁加一个
   "重试"按钮，点击调用 `POST /api/logo-production/jobs/<job_id>/retry`，成功后按现有
   `renderJob` 逻辑渲染新任务。

**测试**：

- `test_logo_prompt_v2_generation.py`/`_contract.py`：retry 后 `final_prompt` 仍包含原始
  `app_name`（用现有 `_service` fixture 加一个新用例）。
- `test_logo_production_api.py`：mock 生成失败场景，断言错误响应体含 `job_id`；已有的
  retry mock 测试不用动。

**验证**：`.venv/bin/python -m pytest tests/test_logo_prompt_v2_generation.py tests/test_logo_prompt_v2_generation_contract.py tests/test_logo_production_api.py -q`；
`node --check static/logo_production.js`。

---

## Task 4：P2 快速修复 + Vision 服务真实可用性验证

**文件**：`static/logo_production.js`、`static/logo_prompt_designer.js`、
`core/logo_prompt_v2/analysis.py`、`web/logo_prompt_v2.py`

**改动**：

1. `logo_production.js`：`loadThemes()` 拿到空列表时，禁用提交按钮
   （`form.querySelector('button[type=submit]')`），并在 `#production-status` 给出
   "暂无已发布主题，请先在设计台发布" 提示；拿到非空列表后要记得重新启用（覆盖"先无
   后有"的场景，比如设计台刚发布完，用户切回生产页刷新）。
2. `logo_prompt_designer.js`：主题输入框从只监听 `change` 改成同时监听 `input`
   （更新 `state.theme` 的逻辑不变，只是触发时机更及时）。
3. `core/logo_prompt_v2/analysis.py` + `web/logo_prompt_v2.py::analyze_asset`：Vision
   返回的 dimension 缺 `id`/`name_zh`/`prompt_fragment` 等必需字段时，`AnalysisService`
   内部捕获并抛出 `RuntimeError`（复用路由已有的 502 处理），而不是让 `KeyError` 冒到
   Flask 默认 500 HTML 处理器。

**验证步骤（我自己跑，不是 subagent 任务）**：用真实 `.env` 配置（`GCP_PROJECT_ID` 已设）
调一次真实 `analyze_asset` 流程（上传一张真实小图 + 调 `/analyses`），确认 Vision 分析
在当前环境下真的能跑通，而不只是"接口存在"。如果失败，如实记录失败原因，不强行掩盖。

**测试**：`analysis.py` 缺字段场景补一个单测（分析结果缺 `id` → 抛 `RuntimeError`，
路由返回 502 JSON 而非 500 HTML）。

**验证**：`.venv/bin/python -m pytest tests/test_logo_prompt_v2_analysis.py tests/test_logo_prompt_v2_api.py -q`；
`node --check static/logo_production.js static/logo_prompt_designer.js`。

---

## 执行方式

Task 1/2/3 有少量文件交叉（`web/logo_prompt_v2.py` 被 Task 2/3 同时改，
`static/logo_prompt_designer.js` 被 Task 1/2 同时改），为避免并行 subagent 冲突，
**由我（controller）自己顺序完成 Task 1-3 的后端改动**；Task 4 的前端 UX 小修复
可以独立于其它任务，交给一个 subagent 并行做，我自己同时做 Vision 真实可用性验证。

完成后跑一次覆盖 Task 1-4 触及模块的合并回归，再给用户一份中文总结报告。
