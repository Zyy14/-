---
id: 52-font-desc-font-1
title: 登记字体 font_1：解析元数据 + 看样张写 description + 规整 font_id 改名后注册到 font_styles.json
depends_on: [51-font-desc-racingsansone]
max_retries: 3
---

## 背景 / 目标
字体系统代码链路（描述库 `core/font_styles.json` + 解析层 `resolve_font` + 随机底座 + AI 抉择 + 前端下拉）已由 plan 27~30 全部建好。本 plan 处理用户本次新放入 `assets/fonts/` 的一个字体：`assets/fonts/font_1.ttf`（附样张 `assets/fonts/font_1.png`）。注意：历史 plan 34 处理过的旧 `font_1` 已改名为 `XinYiLogo`，本次的 `font_1.ttf` 是占位名被复用后放入的**新文件**（与旧的不是同一字体）。`font_1` 这种占位名无语义，本 plan 要依字体真实家族名把文件改名成语义化 id，再解析、写描述、登记到 `core/font_styles.json`。

## 具体改动点
- [1] 解析字体 `assets/fonts/font_1.ttf` 的元数据：用 `fontTools`（`from fontTools.ttLib import TTFont`，缺则 `.venv/bin/pip install fonttools`）读 name table —— nameID 1（家族名）、2（子家族/字重）、4（全名）、6（PostScript 名）；读 `OS/2` 表 PANOSE 与 usWeightClass 判断风格大类与字重；查 `cmap` 是否覆盖 U+4E00 区段判断是否含中文。把关键信息记入本 plan 执行摘要。
- [2] 看样张 `assets/fonts/font_1.png`（用 Read 工具直接读这张 PNG）判断实际字形气质：笔画粗细、圆润/尖锐/手写感、整体情绪（活泼/稳重/复古/科技/优雅 等）、适合的电商品类与主题场景。元数据与样张互相印证，样张为准。
- [3] 依字体真实家族名（步骤 1 的 nameID 1）规整出一个语义化 font_id：纯英文/数字、无空格（CamelCase 或连字符）、去掉冗余的 `-Regular` 之类后缀（除非需区分字重）。把 `assets/fonts/font_1.ttf` 与样张 `assets/fonts/font_1.png` 同步重命名为 `<新id>.ttf` / `<新id>.png`（均为未跟踪文件，用普通 `mv` 即可）。确保改名后两文件主名一致、扩展名不变；新 id 不得与 `core/font_styles.json` 已有 id 冲突。
- [4] 在 `core/font_styles.json` 的 `fonts` 数组追加一项 `{"id": "<新id>", "label_cn": "<中文名>", "description": "<步骤 1+2 得出的气质/适用场景描述，写给 LLM 抉择用>"}`，笔法参照数组里已有条目。`id` 必须与步骤 3 改名后的文件主名完全一致。保持 JSON 合法。不改 `default`。
- [5] 自检（验收见下）：`.venv/bin/python -c "from core.fonts import list_fonts, valid_font_ids, resolve_font; ids=valid_font_ids(); print(ids); assert '<新id>' in ids; assert any(f['id']=='<新id>' for f in list_fonts()); assert resolve_font(override='<新id>')=='<新id>'; print('OK')"`

## 验收标准
- `assets/fonts/` 下不再有 `font_1.ttf` / `font_1.png`，取而代之的是语义化命名的 `<新id>.ttf` / `<新id>.png`，两者主名一致。
- `core/font_styles.json` 为合法 JSON，`fonts` 数组含新登记项，`id` 与改名后的文件主名一致。
- `.venv/bin/python -c "from core.fonts import valid_font_ids, resolve_font; print(valid_font_ids()); print(resolve_font(override='<新id>'))"` 打印列表含新 id，且返回该 id。
- `.venv/bin/python -m pytest tests/test_font_styles.py tests/test_fonts.py` 全绿（既有用例零漂移）。

## 执行摘要
plan 52 已全部完成并通过验收。

## 执行摘要

承接字体登记系列，处理用户新放入 `assets/fonts/` 的占位名字体 `font_1.ttf`（与 plan 34 处理过、已改名为 `XinYiLogo` 的旧文件不是同一字体）。

改了哪些文件：
- `mv` 把 `font_1.ttf`/`font_1.png` 改名为 `Aguazyuan.ttf`/`Aguazyuan.png`
- `core/font_styles.json`：`fonts` 数组追加 `Aguazyuan` 一项
- `plans/52-font-desc-font-1.md`：回写执行摘要

关键信息：
- 元数据（fontTools）：家族名 `Aguazyuan`、子家族 `bold`、`usWeightClass=700`、95 码点、CJK=0（纯拉丁数字、不含中文）
- 样张：粗壮圆润的几何圆体，笔画终端全圆头、字形敦实饱满、字腔开阔，亲和友好软萌可爱。元数据与样张互相印证
- 依家族名规整 `font_id=Aguazyuan`，label_cn「Aguazyuan 圆体粗」，description 写明圆润亲和气质与适配品类（母婴童趣、休闲零食、生活家居、文创玩具等）

验收结果：
- `assets/fonts/` 下已无 `font_1.*`，取而代之 `Aguazyuan.ttf`/`Aguazyuan.png`，主名一致 ✅
- 自检 one-liner 打印含 `Aguazyuan` 的 19 条字体 id + `OK`，`resolve_font(override='Aguazyuan')` 返回该 id ✅
- `pytest tests/test_font_styles.py tests/test_fonts.py` → 28 passed，零漂移 ✅
- `core/font_styles.json` 合法 JSON，含全部十九条登记项 ✅
