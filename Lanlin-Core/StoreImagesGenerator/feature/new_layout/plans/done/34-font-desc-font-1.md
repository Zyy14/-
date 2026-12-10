---
id: 34-font-desc-font-1
title: 登记字体 font_1：解析元数据 + 看样张写 description + 规整 font_id 注册到 font_styles.json
depends_on: []
max_retries: 3
---

## 背景 / 目标
字体系统的代码链路（描述库 `core/font_styles.json` + 解析层 `resolve_font` + 随机底座 + AI 抉择 + 前端下拉）已由 plan 27~30 全部建好，但 `core/font_styles.json` 的 `fonts` 数组仍为空，用户放进 `assets/fonts/` 的字体还没登记。本 plan 处理其中一个字体：`assets/fonts/font_1.ttf`（同目录附带样张 `assets/fonts/font_1.png`）。目标是把它解析清楚、起一个语义化的 font_id、写好给 LLM 抉择用的 `description`，并追加登记到 `core/font_styles.json`，使其成为可被「随机 / AI / 前端手动」选中的字体维度。`font_1` 这种占位名无语义，本 plan 要把文件改名成语义化 id（依字体真实家族名）。

## 具体改动点
- [1] 解析字体 `assets/fonts/font_1.ttf` 的元数据：用 `fontTools`（`from fontTools.ttLib import TTFont`，缺则 `.venv/bin/pip install fonttools`）读 name table —— nameID 1（家族名 Family）、nameID 2（子家族 Subfamily / 字重）、nameID 4（全名）、nameID 6（PostScript 名）；并读 `OS/2` 表的 PANOSE 字段判断风格大类（衬线 / 无衬线 / 手写 / 装饰）与字重。同时判断字符集是否含中文（CJK Unified Ideographs，可查 `cmap` 是否覆盖 U+4E00 区段），用于描述「中文 / 拉丁」适用性。把解析到的关键信息记录到本 plan 的执行摘要里。
- [2] 看样张 `assets/fonts/font_1.png`（用 Read 工具直接读这张 PNG）判断实际字形气质：笔画粗细、是否圆润 / 尖锐 / 手写感、整体情绪（活泼 / 稳重 / 复古 / 科技 / 优雅 等）、适合的电商品类与主题场景。元数据（步骤 1）与样张（步骤 2）互相印证，样张为准。
- [3] 依字体真实家族名（步骤 1 的 nameID 1）规整出一个语义化 font_id：纯英文 / 数字、无空格（用 CamelCase 或连字符）、去掉冗余的 `-Regular` 之类后缀（除非需要区分字重）。把 `assets/fonts/font_1.ttf` 与样张 `assets/fonts/font_1.png` 同步重命名为 `<新id>.ttf` / `<新id>.png`（优先用 `git mv` 保留追踪；font_1.png 当前是未跟踪文件，用普通 `mv` 即可）。确保改名后两文件主名一致、扩展名不变。
- [4] 在 `core/font_styles.json` 的 `fonts` 数组追加一项 `{"id": "<新id>", "label_cn": "<中文名>", "description": "<步骤 1+2 得出的气质/适用场景描述，写给 LLM 抉择用，可中英文>"}`。`id` 必须与步骤 3 改名后的文件主名完全一致。保持 JSON 合法（注意已有 `_note` / `default` 键、数组逗号）。不改 `default`（留空，交随机 / AI 兜底）。
- [5] 自检（验收：见下）：`.venv/bin/python -c "from core.fonts import list_fonts, valid_font_ids, resolve_font; ids=valid_font_ids(); print(ids); assert '<新id>' in ids; assert {'id':'<新id>','label':'<新id>'} in list_fonts() or any(f['id']=='<新id>' for f in list_fonts()); assert resolve_font(override='<新id>')=='<新id>'; print('OK')"`。

## 验收标准
- `assets/fonts/` 下不再有 `font_1.ttf` / `font_1.png`，取而代之的是语义化命名的 `<新id>.ttf` / `<新id>.png`，两者主名一致。
- `core/font_styles.json` 为合法 JSON，`fonts` 数组含新登记项，`id` 与改名后的文件主名一致。
- `.venv/bin/python -c "from core.fonts import valid_font_ids, resolve_font; print(valid_font_ids()); print(resolve_font(override='<新id>'))"` 打印的列表含新 id，且 `resolve_font(override='<新id>')` 返回该 id。
- `.venv/bin/python -m pytest tests/test_font_styles.py tests/test_fonts.py` 全绿（既有用例零漂移）。

## 执行摘要
已完成全部 plan 并通过验收。

执行摘要：把 `assets/font_1.ttf` 解析清楚（家族名 `Fontquan-XinYilogoTi`，纯拉丁/数字 logo 字体、78 码点不含 CJK、字形粗重宽体），看样张确认其科技/运动/力量气质，规整出语义化 id `XinYiLogo` 并把 `.ttf`/`.png` 同步改名，登记进 `core/font_styles.json`。改/动文件：装 fontTools 进本仓库 venv、`mv` 两个字体文件、编辑 `core/font_styles.json`、回写 plan 执行摘要。自检 one-liner 打印 `['XinYiLogo']`/`OK`，`pytest tests/test_font_styles.py tests/test_fonts.py` 28 passed。
