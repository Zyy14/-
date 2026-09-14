# Google Search Console 官网验证文件下载 — 设计

**日期：** 2026-09-03  
**目录：** `/Users/yangyuxin/Desktop/官网验证文件`

## 目标

按账号表批量打开比特浏览器窗口，在 Google Search Console 用 URL prefix 添加官网，下载 HTML 验证文件，改名为 `窗口名.html` 存到项目根目录，并回写 Excel 状态。

## 输入

- SOP：`官网验证文件下载.docx`
- 账号表：`官网验证账号表.xlsx`（sheet「账号」）
  - 列：`窗口` | `官网连接` | `状态`

## 已确认决策

| 项 | 决策 |
|----|------|
| 自动化范围 | 全自动到下载+改名+回写状态（不点 VERIFY） |
| 改名 | `窗口名.html`（如 `GG-T215.html`） |
| 保存位置 | 项目根目录 |
| 已有属性 | 跳过，状态写「已有」或「已验证」 |
| 跑批 | 串行：开窗 → 做完 → 关窗 → 下一个 |
| 未登录 | 状态写「未登录」，关窗，继续下一个 |
| 比特模块 | 本目录自包含，不 import 税务目录 |

## 状态列取值

- `成功` — 已下载并改名
- `已有` / `已验证` — 属性已存在，无需下载
- `未登录` — 未登录或需选账号/验证
- `失败:原因` — 其它失败
- 空 — 待处理（默认只跑空状态行）

## 架构

```
gsc_verify_download.py  → 读 Excel / Playwright 流程 / 回写状态
bitbrowser_window.py    → 比特 API：list / open / close / ensure_window_port
官网验证账号表.xlsx       → 输入 + 状态
GG-Txxx.html            → 验证文件输出（项目根）
logs/run.log            → 日志
```

## 主流程（每账号）

1. 解析窗口名 → 打开比特窗口 → CDP 连接
2. 打开 `https://search.google.com/search-console/about`
3. 检测未登录 → 「未登录」，关窗，下一个
4. Start now → Add a website
5. URL prefix 填官网连接 → CONTINUE
6. 已有/已验证 → 对应状态，关窗，下一个
7. 下载 HTML → 改名为 `窗口名.html` → 项目根
8. 状态「成功」，关窗，下一个

## 非目标

- 不自动上传验证文件到官网
- 不自动点击 VERIFY
- 不处理 Domain 类型属性（只用 URL prefix）
