# 验证官网 —— GSC + Play Console 官网验证（逻辑文档）

> 本文档是 `gsc_verify_site.py` 的需求与逻辑留存。
> **每次新增或修改功能前，先对照本文档确认现有需求，改完后同步更新本文档。**
> 本脚本大量 import `../获取官网文件/gsc_verify_download.py` 和 `bitbrowser_window.py`，下载脚本的公共函数一改，这里也会跟着变，请一并看 `../获取官网文件/README.md`。

---

## 一、运行方式

在本目录（`验证官网/`）执行：

```bash
cd 官网验证文件/验证官网
pip install -r requirements.txt          # 首次：与下载脚本相同

python3 gsc_verify_site.py --check                 # 只检查验证文件是否已放到官网，不开浏览器（推荐先跑）
python3 gsc_verify_site.py                         # 检查通过后，逐个窗口点 VERIFY + Play Console 验证
python3 gsc_verify_site.py --only GG-T001          # 只跑指定窗口（可多个）
python3 gsc_verify_site.py --only GG-T001 --force  # 「验证」列已是已验证也重跑
python3 gsc_verify_site.py --limit 5               # 最多处理 5 个
```

| 参数 | 默认 | 说明 |
|---|---|---|
| `--check` | 关 | 只做本地文件 + 官网在线文件检查，不开比特窗口，不写账号表 |
| `--only WINDOW [WINDOW ...]` | 全部 | 只处理这些窗口名 |
| `--force` | 关 | 「验证」列已是「已验证」的行也重跑 |
| `--limit N` | 不限 | 最多处理前 N 个待处理行 |

**运行前提**

- 已用下载脚本拿到验证文件（账号表「状态」为 `成功:googleXXXX.html`）。
- **验证文件已经按 Google 给的原名 `googleXXXX.html` 上传到官网根目录**，能通过 `https://官网/googleXXXX.html` 访问。这是人工步骤，脚本只检查不上传。
- 比特浏览器已启动，窗口内 Google 账号已登录，且该账号在 Play Console 有开发者账号。
- 账号表仍是 `../获取官网文件/官网验证账号表.xlsx`，本目录不另存一份。
- 退出码：全部已验证为 0，有任何非已验证项为 1。

---

## 二、业务需求（现状）

对应《官网验证文件下载.docx》的后半段：

> 验证文件放到官网后 → Search Console 回到验证页点 VERIFY → 进 Play Console → developers → 选开发者账号 → 账号详情页 Organization website → Send verification request → 等到「Website verified」→ 回到 Home 页面。

明确的边界：

1. **最终以 Play Console 的「Website verified」为准。** Search Console 点 VERIFY 只是前置条件，它的结果单独记在状态里但不作为最终判定。
2. **点 VERIFY 之前必须把关**：本地文件有效、官网在线文件可访问、两者是同一个 googleXXXX 令牌。任何一项不过都不开浏览器，直接记失败，避免白点。
3. 结果只写「验证」列，**不动「状态」列**（那是下载脚本的）。
4. 日志和截图写在本目录，不写进 `获取官网文件/`。
5. 串行处理，一次一个窗口，做完关窗。

---

## 三、输入

### 3.1 账号表（与下载脚本共用）

在下载脚本三列的基础上多读一列：

| 逻辑列 | 可识别表头 | 说明 |
|---|---|---|
| 验证 | 验证 / verify / verification | 本脚本回写；表里没有时自动在末尾新建「验证」列 |

「窗口」「官网」「状态」任一缺失直接报错退出。

**筛选规则**（默认运行）

- 「状态」必须以「成功」开头，否则跳过（没有验证文件）。
- 「验证」为空 或 以「失败」开头 → 处理；`--force` 时「已验证」也处理。
- 官网为空 → 跳过。
- 解析不出 googleXXXX.html 文件名 → 跳过。

**「验证」列取值**

| 值 | 含义 |
|---|---|
| 空 | 待验证 |
| `已验证` | Play Console 显示 Website verified |
| `失败:原因` | 把关不过 / Search Console 失败 / Play Console 失败。Play 失败时附 `｜SC:<Search Console 结果>` |

### 3.2 验证文件名与本地文件的解析

- 文件名 `googleXXXX.html`：优先从「状态」列 `成功:googleXXXX.html` 取；取不到则读本地 `<窗口名>.html` 内容解析。
- 本地文件：在 `../获取官网文件/**/<窗口名>.html` 里找（排除 `.tmp_downloads`），多个时取最新修改的。

---

## 四、输出

| 产物 | 位置 |
|---|---|
| 账号表回写 | 「验证」列，每处理完一个立刻保存 |
| 日志 | `本目录/logs/run.log` |
| 异常截图 | `本目录/异常截图/<窗口名>_<状态>_<时分秒>.png`，非「已验证」时截 |

---

## 五、单个账号的处理流程

```
① validate_before_verify（不开浏览器）
   a. read_local_token：本地文件存在、可读、内容含 `google-site-verification: googleXXXX.html`
   b. fetch_online_verification：GET https://官网/googleXXXX.html（失败再试 http↔https 互换），跟随重定向，
      正文含同一令牌才算过；若挂的是另一个 google 文件会明确指出不一致
   c. 本地与在线解析出的文件名必须一致；正文不完全一致只告警不拦截
   不过 → 「失败:<原因>」，写「验证」列，不开窗，下一个

② 开比特窗口（ensure_window_port → connect_over_cdp → 新标签页）

③ verify_in_console：Search Console 点 VERIFY，最多 3 轮
   每轮：
   - reach_verify_page：复用下载脚本的 goto_welcome / open_add_website_dialog / fill_url_prefix_and_continue /
     wait_verify_ownership 回到该官网的验证页
       · 未登录 → 直接返回，不再重试
       · 页面提示已验证且无下载文件 → 「已验证」
       · 「已有」但没进验证页 → 本轮失败
   - 页面上必须出现本账号的 googleXXXX.html，否则本轮失败
   - _click_verify_with_fallbacks：先点开「HTML file」折叠区，JS click 文件名附近的 VERIFY/验证 按钮，
     不行则鼠标坐标点，最多 3 次
   - wait_verify_result（≤60s）：页面新出现「ownership verified / 所有权已验证」→ 已验证；
     新出现「verification failed / 找不到验证文件」→ 失败并截取原因；超时 → 本轮再点一次等 30s
   结果记为 sc_status，不作为最终判定

④ verify_in_play_console：Play Console
   - 打开 play.google.com/console/u/0/developers
   - pc_resolve_account_id（≤75s）：
       · 遇 Google「Choose an account」→ 点第一个带邮箱的账号
       · 遇「Choose developer account」→ 点第一个 /developers/<id> 链接
       · 带「点击冷却 + 等 URL 落定」避免在两个选择页之间来回乱点
       · 遇到要输密码的登录墙 → 「失败:PlayConsole未登录」
   - 打开 /developers/<id>/account/developer-details，滚到 Organization website
   - 已显示 Website verified → 回 Home，返回「已验证」
   - 点「Send verification request」（3 次）；找不到则兜底走 home → View details → Verify website 再点
   - pc_wait_verified（≤90s）：出现 Website verified → 已验证；出现 failed/not verified → 失败
   - 已验证后按 SOP 回到 Home 页（点左侧 Home，失败则直接导航）

⑤ 最终状态：Play 已验证 → 「已验证」；否则「<Play 结果>｜SC:<Search Console 结果>」
   finally：非已验证截图 → browser.close → close_window
   写「验证」列
```

---

## 六、`--check` 模式

只跑第 ① 步的 a、b 两项，逐行打印「已在线上 / 未放置 / 本地文件异常」，并给出「本地文件路径，上传时改名为 googleXXXX.html」的提示。不写账号表、不开浏览器。适合把文件上传到官网后、正式验证前确认一遍。

---

## 七、与下载脚本的耦合点（改下载脚本时必查）

本脚本从 `gsc_verify_download.py` 导入并依赖以下行为不变：

| 导入项 | 依赖的行为 |
|---|---|
| `XLSX_PATH` | 账号表路径 |
| `GOOGLE_HTML_RE` | 匹配 `googleXXXX.html` |
| `_norm_header` | 表头归一化规则 |
| `goto_welcome` / `open_add_website_dialog` / `wait_verify_ownership` / `_on_verify_page` / `detect_existing_status` / `is_login_wall` / `page_text` / `needs_url_fill` | 回到验证页的整套流程。`needs_url_fill` 为假时页面已是下载页，不再填 URL |
| `fill_url_prefix_and_continue` | **必须返回 `bool`**（带诊断的版本是 `_detail` 后缀，本脚本不用） |
| `log` / `setup_file_logging` / `save_error_screenshot` / `normalize_site_url` | 日志、截图、URL 规范化 |
| `ensure_workbook_writable` / `save_workbook` | 账号表被 WPS/Excel 占用时等待重试；`save_workbook` 失败返回 `False` 不抛异常 |

另外本脚本在 import 后**覆写**了 `download.LOGS_DIR / LOG_FILE / SCREENSHOTS_DIR / BASE_DIR`，把日志和截图指到本目录。如果下载脚本把这几个变量改成函数内常量或改名，这里会静默失效（日志写回下载目录）。

---

## 八、已知坑 / 约束

- Play Console 多账号时 Google 会在「Choose an account」和「Choose developer account」之间重定向，必须等 URL 落定再点，否则会乱点。
- Search Console 的 VERIFY 按钮要选文件名芯片下方那个，页面上可能同时有多个验证方式的按钮。
- Play Console 验证是异步的，「Website verified」可能要等一会儿；90s 内没出现记超时失败，下次重跑会先检查是否已经 verified。
- `wait_verify_result` 用「点击前的页面文本」做基线，只认点击后**新出现**的成功/失败文案，避免把页面原有文字误判。
- 文案同样要覆盖简中 / 繁中 / 英文 / 日文。
- 本脚本目前**没有**窗口内重试和批次末尾补跑（下载脚本有），Search Console 内部有 3 轮重试，Play Console 没有。

---

## 九、改动记录

- 2026-11-23：进不了验证页时不再整页刷新三轮，也不再进入 Play Console，直接处理下一个账号。选取资源里已有目标站时只点一次。
- 2026-11-23：已在「验证拥有权」页时直接点「验证」，不再因为正文前几千字没截到文件名而跳过。
- 2026-11-23：绿色框「已自动认证拥有权 / 已自動認證擁有權」记为已验证，不再继续填网址或点验证。
- 2026-11-23：已能看到 google*.html 时用 `needs_url_fill` 跳过填网址，直接进入验证。
- 2026-11-23：进入验证页时把官网地址传给 `open_add_website_dialog`，遇到「选取资源」会点目标站或取消；回写异常写入日志后继续下一个账号。
- 2026-11-20：在线验证文件抓取失败时再探测官网首页；首页也 5xx 或打不开时报「官网首页也返回 500，网站本身故障或未部署好」，不再误导为「请上传验证文件」。
- 2026-11-19：开跑前检查账号表可写；回写「验证」列改用下载脚本的 `save_workbook`，被 WPS/Excel 占用时等待重试而不是崩溃。

- 2026-10-29：下载脚本 `fill_url_prefix_and_continue` 内部改为 `fill()` 首选，本脚本通过兼容包装继续拿 `bool`，行为不变。
