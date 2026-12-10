# 获取官网文件 —— GSC 验证文件批量下载（逻辑文档）

> 本文档是 `gsc_verify_download.py` 的需求与逻辑留存。
> **每次新增或修改功能前，先对照本文档确认现有需求，改完后同步更新本文档。**
> 旁边的 `验证官网/` 目录直接 import 本目录的函数，改动公共函数时请同时看 `../验证官网/README.md`。

---

## 一、运行方式

在本目录（`获取官网文件/`）执行：

```bash
cd 官网验证文件/获取官网文件
pip install -r requirements.txt          # 首次：playwright>=1.40, openpyxl>=3.1
python3 -m playwright install chromium   # 首次：Playwright 需要的浏览器驱动（连接比特窗口时不用它启动浏览器，但驱动库要装）

python3 gsc_verify_download.py                       # 处理账号表中「状态」为空或「失败:」开头的所有行
python3 gsc_verify_download.py --only GG-T001        # 只跑指定窗口（可多个）
python3 gsc_verify_download.py --only GG-T001 --force   # 忽略「状态」已成功，强制重跑
python3 gsc_verify_download.py --limit 5             # 最多处理 5 个
python3 gsc_verify_download.py --day 2026.9.17       # 验证文件写到指定目录名（默认当天 年.月.日）
python3 gsc_verify_download.py --retries 0           # 批次末尾不自动补跑失败项（默认补跑 1 轮）
```

| 参数 | 默认 | 说明 |
|---|---|---|
| `--only WINDOW [WINDOW ...]` | 全部 | 只处理这些窗口名 |
| `--force` | 关 | 「状态」已是成功/已有/已验证的行也重跑 |
| `--limit N` | 不限 | 最多处理前 N 个待处理行 |
| `--day DIR` | 当天 | 输出目录名，格式 `2026.9.7`（月日不补零） |
| `--retries N` | 1 | 主循环跑完后，对「失败:」开头的行再补跑 N 轮；0 关闭 |

**环境检测（换电脑或报错时先跑）**

```bash
python check_env.py                   # 基础检测，几秒；缺依赖时询问是否安装
python check_env.py --check-windows   # 额外核对账号表窗口在比特里是否都存在（约 40s）
python check_env.py --yes             # 缺依赖时不询问直接安装
python check_env.py --no-install      # 只检测，不询问不安装
```

Windows 直接双击 `check_env.bat`（它调用 `check_env.ps1`，参数原样透传）：

1. `check_env.ps1` 找 Python ≥ 3.9：`py -3`、`python`，以及默认安装目录（`%LOCALAPPDATA%\Programs\Python\Python3*`、`Program Files\Python3*`，覆盖装了但没加 PATH 的情况）。
2. 找不到 → 询问「是否现在自动安装 Python 3.12.10」（回车=是）。确认后依次从 python.org、npmmirror、华为云镜像下载官方安装包，**校验 Authenticode 签名为 Python Software Foundation** 后静默安装（当前用户、无需管理员、自动加 PATH）；都失败再试 `winget`。
3. 调用 `check_env.py`；缺 playwright/openpyxl 时询问是否安装，确认后 `pip install -r requirements.txt`（官方源失败自动改清华镜像），装完自动重新检测。

- 检测项：Python ≥ 3.9、playwright/openpyxl 已装且版本够、Playwright 驱动能启动、账号表存在可读且有「窗口」「官网连接」列（被 Excel/WPS 占用会提示）、本目录可写、比特 Local API 可连且请求成功（Token 只显示是否配置，不打印内容）。
- `check_env.py` 只用标准库，依赖缺失也能跑；除经确认的安装外不改任何东西，每个失败项给出「解决」提示。
- `check_env.ps1` 必须保存为 UTF-8 with BOM + CRLF，`check_env.bat` 保持纯 ASCII，否则中文 Windows 上会乱码。
- 退出码：无失败项为 0，否则为 1。
- Windows 上命令是 `python` 或 `py`，不是 `python3`（`python3` 在未装 Python 的 Windows 上会跳到 Microsoft Store）。
- `gsc_verify_download.py` 缺依赖时不再抛 traceback，而是提示运行环境检测。

**运行前提**

- 比特浏览器已启动，Local API 在 `127.0.0.1:54345`。若设置了 API Token，放到环境变量 `BITBROWSER_API_KEY` 或本目录 `.bitbrowser_api_key` 文件。
- 账号表 `官网验证账号表.xlsx` 在本目录，比特中已创建与「窗口」列同名的窗口，且窗口内 Google 账号已登录。
- 退出码：全部成功为 0，有任何非成功项为 1。
- 账号表不要在 WPS/Excel 中打开（Windows 会锁文件）。开跑前会先检查账号表可写；运行中回写「状态」遇到占用时提示关闭并每 5s 重试，最多等 10 分钟，超时只记日志不中断（验证文件已落盘，重跑即可补写状态）。`save_workbook` / `ensure_workbook_writable` 也被 `../验证官网/` 复用。

---

## 二、业务需求（现状）

按《官网验证文件下载.docx》手工 SOP 自动化：

> 打开比特窗口 → Search Console → Add a website → URL prefix 填官网 → CONTINUE → 下载 HTML 验证文件 → 改名为「窗口名.html」→ 关窗，换下一个。

明确的边界：

1. **本脚本只下载，不点 VERIFY。** 验证是 `../验证官网/gsc_verify_site.py` 的事。
2. **串行处理**：一次只开一个比特窗口，做完关掉再开下一个。
3. **必须等文件真正落盘且内容非空，才允许关窗。** 关窗后文件丢失是最不能接受的失败。
4. 默认只处理「状态」为空或「失败:」开头的行；成功/已有/已验证的跳过。
5. 只读远端，不改 Google 账号任何设置；只往账号表「状态」列回写结果。

---

## 三、输入：账号表 `官网验证账号表.xlsx`

取第一个工作表，第 1 行为表头，列名按以下别名匹配（忽略大小写、空格、下划线），找不到时按默认列号：

| 逻辑列 | 可识别表头 | 默认 | 说明 |
|---|---|---|---|
| 窗口 | 窗口 / 窗口名称 / windowname | 第 1 列 | 比特窗口名；空或以「示例」开头的行跳过 |
| 官网 | 官网连接 / 官网 / url / 网站 / site / siteurl | 第 2 列 | 会自动补 `https://` 和结尾 `/` |
| 状态 | 状态 / status | 第 3 列 | 本脚本回写 |
| 验证 | 验证 / verify | 无 | 本脚本不读不写，归验证脚本 |

「窗口」或「官网」列缺失直接报错退出。

**「状态」列取值与含义**

| 值 | 含义 | 下次默认运行 |
|---|---|---|
| 空 | 待处理 | 处理 |
| `成功:googleXXXX.html` | 已下载，冒号后是 Google 给的验证文件名 | 跳过 |
| `已有` | Google 提示该资源已添加过，但页面没出现下载文件 | 跳过 |
| `已验证` | Google 提示所有权已验证。含绿色框「已自动认证拥有权 / 已自動認證擁有權」（繁体用「認證」）。这时不再填网址、不再点验证 | 跳过 |
| `未登录` | 窗口里 Google 账号没登录或要求重新登录 | 处理（但会再次失败，需先手动登录） |
| `失败:原因[诊断]` | 流程失败，见第六节 | 处理（且会被批次末尾补跑） |

---

## 四、输出

| 产物 | 位置 | 说明 |
|---|---|---|
| 验证文件 | `本目录/<年.月.日>/<窗口名>.html` | 内容形如 `google-site-verification: googleXXXX.html`，约 53 字节 |
| 清单 | `本目录/<年.月.日>/<年.月.日>官网链接.txt` | 每个窗口两行：窗口名、官网；同一窗口不重复追加 |
| 账号表回写 | 「状态」列 | 每处理完一个立刻保存 |
| 日志 | `logs/run.log` | 追加写，带时间戳（UTC+8）。每个账号记录当前页面、本次结果、回写结果和「继续下一个」；异常含完整 traceback。单个账号出错不会让后面的账号跟着停 |
| 异常截图 | `异常截图/<窗口名>_<状态>_<时分秒>.png` | 非成功且非「已有/已验证」时截全页；窗口内重试前也截一张 |
| 临时下载 | `.tmp_downloads/` | 每个账号开始前清空，浏览器下载落在这里，复制到日期目录后不再使用 |

---

## 五、单个账号的处理流程

```
run_item（开窗/关窗外壳）
 ├─ ensure_window_port：按窗口名找比特 profile → 已开则复用端口，否则调 /browser/open，轮询 CDP 就绪（≤20s）
 ├─ Playwright connect_over_cdp → 在现有 context 里新开一个标签页（不碰其它业务页）
 ├─ process_one（窗口内最多重试 1 次）
 │    └─ _attempt_once：
 │         1. goto_welcome：直接打开 search-console/welcome；失败则走 about 页点 Start now 兜底
 │         2. is_login_wall → 是：返回「未登录」（不重试）
 │         3. open_add_website_dialog：
 │              · 已在「Select property type」弹窗或验证页 → 直接过
 │              · 不点页底「已经开始验证了吗？请继续完成验证」。点这行才会弹出「选取资源」
 │              · 若「选取资源」已经打开且列表里有目标站 → 只点一次该站进入验证页；点不进或再次弹出就停止，不再刷新
 │              · 否则每 2.5s 点一次「新增网站 / 添加网站 / Add a website」，最多 35s。等待期间每 8s 记当前页
 │            失败 → 查 detect_existing_status（已有/已验证），再等 8s 看是否已在验证页，都不是 → 「失败:找不到 Add a website」
 │         4. 若页面已是验证下载页，或正文后部已有 google*.html（资源已在「选取资源」里、直接打开下载页的少数账号）→ 跳过填 URL，直接点下载。添加资源弹窗仍先填 URL
 │            否则 fill_url_prefix_and_continue_detail（见下）
 │            失败 → 再查未登录 / 已有 / 已验证，否则「失败:填写URL或CONTINUE失败[诊断]」
 │         5. wait_verify_ownership（≤70s）：等页面出现 google*.html，期间反复点开「HTML file」折叠区；
 │            「正在验证…」不算就绪
 │         6. detect_existing_status：若提示已有/已验证且页面没有下载文件 → 返回该状态
 │         7. download_verification_html（见下）
 │            成功 → append_listing 写清单 → 返回「成功:googleXXXX.html」
 └─ finally：
      · 状态为成功 → 再次确认 `<日期>/<窗口名>.html` 存在且非空，否则改为「失败:状态成功但本地文件缺失」
      · 非成功且非已有/已验证 → 截图
      · browser.close() → close_window(pid)
 回写「状态」列
```

### 5.1 填 URL prefix 并点 CONTINUE（`fill_url_prefix_and_continue_detail`）

Google 弹窗左右两张卡片：左「Domain」（输入框 `aria-label="example.com"`），右「URL prefix」（`aria-label="https://www.example.com"`）。**只能填右边。**

1. 关掉可能残留的「Invalid domain」弹窗。
2. 点右侧「URL prefix」卡片标题，然后 `_wait_prefix_input_ready`：轮询直到右侧输入框真正获得焦点（≤12s，期间每秒点一次），不是固定 sleep。
3. **首选 `locator.fill()`** 对右侧输入框写入官网（真实输入事件，`isTrusted=true`），再按 End。
4. 检查左侧网域框，被误填则 JS 清空。
5. `fill()` 没写进去或值不对 → 退回 JS 赋值 `_set_input_js('prefix')` 并派发 input/change 事件。
6. 值长度 < 12 或不含 `://` → 「prefix-incomplete」失败。
7. 等右侧 CONTINUE 的 `aria-disabled` 变为非 true（≤6s）；仍禁用则 JS 再触发一次事件再等 5s；依旧禁用也会继续尝试点。
8. 提交前再清一次网域框。
9. 点 CONTINUE：JS click 取 x 坐标最大（最右）的可用按钮，最多试 25 次×0.4s；都不行则鼠标坐标点一次。
10. 点完若弹「Invalid domain」→ 关掉并整体重试一次（`_retry` 上限 1）。

返回 `(ok, 诊断串)`；旧名 `fill_url_prefix_and_continue` 保留，只返回 `bool`，给验证脚本用。

### 5.2 下载验证文件（`download_verification_html`）

1. 清空 `.tmp_downloads/`，通过 CDP `Browser.setDownloadBehavior` 把浏览器下载目录指到这里（不可用时退回 `Page.setDownloadBehavior`）。
2. 等页面出现 `google*.html` 下载按钮（≤50s），期间反复点开「HTML file」折叠区。
3. 点下载（鼠标坐标优先，失败则 JS 兜底），每次点完等落盘 ≤12s；最多 5 轮。
4. 仍没落盘 → 再点两次，长等 60s。
5. 落盘判定：`.tmp_downloads/` 下出现非 `.crdownload/.tmp/.` 开头、名字匹配 `google*.html` 或以 `.html` 结尾、大小 ≥1 字节的文件；优先取与页面显示文件名一致的。
6. 读文件直到内容连续 0.4s 不再变化（≤5s），写到 `<日期>/<窗口名>.html`，确认目标存在非空，再多等 1s 才返回。

---

## 六、失败诊断字段怎么读

「失败:填写URL或CONTINUE失败[...]」方括号里的内容：

| 片段 | 含义 |
|---|---|
| `no-prefix-input` | 页面上找不到右侧输入框（Google 改版、弹窗没弹出、或仍在加载） |
| `prefix-incomplete` | 输入框里的值不完整 |
| `continue-not-clickable` | 找不到可点的 CONTINUE |
| `invalid-domain-dialog` | 重试后仍弹「Invalid domain」 |
| `continue=enabled/disabled/missing` | 截止失败那一刻右侧 CONTINUE 状态 |
| `prefix='…'` | 右侧框当时的值 |
| `domain='…'` | 左侧框当时的值；非空说明误填到了网域框 |

典型：`continue=disabled prefix='https://…/' domain=''` = 值填对了但 Google 没解锁按钮（页面不认合成事件），现在 `fill()` 首选后基本不再出现。

---

## 七、重试策略（三层）

| 层 | 触发 | 动作 | 不重试的情况 |
|---|---|---|---|
| 填 URL 内部 | 点 CONTINUE 后弹 Invalid domain | 关弹窗，整段重填 1 次 | — |
| 窗口内 | 找不到 Add a website / 填 URL 失败 / 未出现验证页 / 下载失败 | 同一窗口回 welcome 页重做 1 次（几秒），重试前截图 | 未登录、已有、已验证 |
| 批次末尾 | 主循环结束后仍有「失败:」项 | 重新开窗完整跑 `--retries` 轮（默认 1） | 未登录、已有、已验证 |

---

## 八、比特浏览器层（`bitbrowser_window.py`）

被两个脚本共用，踩坑记录见其文件头 docstring。要点：

- `/browser/list` 分页 **从 page=0 开始**，`pageSize` 固定 50（100 会漏窗），翻到空页为止，再与 `totalNum` 对账。
- `/browser/list` 在近千个窗口时单页 1~2s，全量约 40s；超时 30s、失败重试 2 次。全量失败不中断脚本，改为逐个按名精确查询。
- 全量未命中时按 `name=窗口名` 精确查询兜底。
- `open` 后轮询 `http://127.0.0.1:<port>/json/version` 直到就绪（≤20s）。
- 脚本启动时会列出当前已打开的窗口（`/browser/ports`），**只读不关**；只关自己打开的那个。

---

## 九、已知坑 / 约束

- Google 对不同账号灰度不同前端版本，部分版本不认 JS 合成的 input 事件，所以填 URL 必须以真实输入为首选。
- `is_login_wall` 只看当前标签页，不扫其它标签（其它页的 sessionexpired 会误判）。
- 页面文字可能是简中 / 繁中 / 英文 / 日文，所有文案匹配都要同时覆盖这四种。
- 一个账号从开窗到关窗约 50~60s；账号之间目前没有额外随机间隔。
- 账号表、日期目录、日志、截图、`.tmp_downloads`、`.bitbrowser_api_key` 都是业务/敏感数据，不要提交到仓库或贴进文档。

---

## 十、改动记录

- 2026-11-23
  - 不再点击页底「已经开始验证了吗？请继续完成验证」。「选取资源」里已有目标站时只点一次；弹窗反复出现就停止，验证脚本不再整页刷新，并跳过 Play Console 继续下一个账号。
  - 资源已经在「选取资源」里、页面直接是验证下载页时，不再误找 URL 输入框。看到 google*.html 就点下载。正常的添加弹窗仍先填网址。
  - 「选取资源 / 選取資源」弹窗以前只认「选择资源」，会干等 35s。现在目标站在列表里就点进去，否则点取消。
  - 单个账号回写或运行中异常时，把 traceback 写入日志并继续下一个，不再整批退出。关比特窗口仍是做完一个关一个。

- 2026-11-19
  - 新增 `check_env.py` / `check_env.bat` 环境检测；主脚本缺依赖时给出友好提示。
  - 账号表被 WPS/Excel 占用时不再 PermissionError 崩溃：开跑前检查可写，回写时等待重试（下载、验证脚本同时生效）。
  - 环境检测改为发现缺失后询问是否安装：缺 Python 由 `check_env.ps1` 下载官方安装包（签名校验）静默安装，缺依赖由 `check_env.py` pip 安装。

- 2026-10-29
  - 比特 `/browser/list` 超时 8s → 30s + 重试 2 次；全量失败改为按名兜底，不再崩溃。
  - 填 URL 改为 `fill()` 首选、JS 赋值兜底；固定等待改为等输入框获得焦点。
  - 失败状态带诊断字段；窗口内重试 1 次；新增 `--retries` 批次末尾补跑。
  - `fill_url_prefix_and_continue` 拆为带诊断的 `_detail` 版本 + 只返回 bool 的兼容包装。
