---
id: 140-collage-poster-dating-ai-phone
title: pack schema 扩展 phone.mode/mockup + dating 切 ai 手机模式 + 端到端
depends_on: [139-collage-poster-ai-phone-compose]
max_retries: 3
---

## 背景 / 目标
把 138/139 的能力接到真实 pack：pack 的 phone 段支持 `mode`（composite/ai）与 `mockup`
（ai 模式用的手机图路径）两个新字段，缺省 `composite` 保证老 pack（meetup 等）零改动；
dating.json 切到 `ai` 模式并配好 mockup（phones/iphone_flat.png）与左下平躺几何参数。
最后端到端确认 dating 走 ai 分支能跑通不报错。

## 具体改动点
- [1] 若 pipeline 里 pack 加载/校验有对 phone 段的字段约束，放开允许 `mode`/`mockup`/`scale`/`anchor`/`overflow_x`/`overflow_y`/`rotate` 等新键；无严格校验则跳过，仅在 README 记新字段。
- [2] 改 demo/collage_poster/packs/dating.json 的 `phone` 段：加 `"mode": "ai"`、`"mockup": "phones/iphone_flat.png"`，并配左下角/平躺/约 2/3 露出的几何参数（scale/anchor/overflow_x/overflow_y/rotate），保留原 screenshot 字段（作为贴进手机屏的 App 截图）。
- [3] 更新 demo/collage_poster/README.md：补 phone.mode 两种取值（composite/ai）、ai 模式所需字段与几何参数含义、mockup 需透明底的约定。
- [4] 在 demo/collage_poster/tests/test_pipeline.py 增用例：(a) 加载 dating.json 得到 mode=="ai" 且 mockup 路径存在；(b) meetup（或其它老 pack）无 mode 时 `run_deterministic` 仍走 composite；(c) mock 掉 ai_client.phone_screen_replace（返回假透明底手机图），跑 dating 的 `run_deterministic` 端到端得到底图_phone 且尺寸==画布。（验收：`.venv/bin/python -m pytest demo/collage_poster/tests/test_pipeline.py -q`）

## 验收标准
- `.venv/bin/python -m pytest demo/collage_poster/tests/test_pipeline.py -q` 全绿
- `.venv/bin/python -c "from demo.collage_poster import pipeline as p; print(p.load_pack('demo/collage_poster/packs/dating.json')['phone']['mode'])"` 输出 ai
- 老 pack（meetup）无 phone.mode 仍走 composite，行为零漂移
- mockup 文件 demo/collage_poster/phones/iphone_flat.png 存在且为透明底 RGBA

## 执行摘要
All acceptance criteria pass:
- `pytest ... -q` → 26 passed（原 23 + 新 3）
- `load_pack(dating)['phone']['mode']` → `ai`
- 老 pack meetup 无 mode 仍走 composite（`test_run_deterministic_legacy_pack_uses_composite` 用抛错哨兵证明未误入 ai 分支）
- `phones/iphone_flat.png` 存在、RGBA、alpha 最小值 0（透明底）

## 执行摘要

把 138/139 的 AI 手机合成能力接到了真实 pack。

- **[1] 校验放开**：`load_pack` 只强校验 `phone.screenshot`，对 `mode`/`mockup`/`scale`/`anchor`/`overflow_x`/`overflow_y`/`rotate` 等新键无严格约束、原样透传，无需改代码，仅在 README 记录。
- **[2] `packs/dating.json` 的 phone 段**：加 `"mode": "ai"` + `"mockup": "phones/iphone_flat.png"`，配左下平躺几何（`scale 0.9`、`anchor "bottom-left"`、`overflow_x 0.15`、`overflow_y 0.18`、`rotate -8.0`），保留原 `screenshot`（作贴进手机屏的 App 截图）。
- **[3] `README.md`**：新增「phone 段：两种叠手机模式」小节，说明 composite/ai 两种取值、各自字段、ai 模式几何参数含义，以及 mockup 须透明底 RGBA 的约定。
- **[4] `tests/test_pipeline.py`**：新增 3 用例——(a) dating 加载得 `mode=="ai"` 且 `_resolve_mockup` 路径存在；(b) meetup 无 mode 时 `run_deterministic` 走 composite（monkeypatch `phone_screen_replace` 为抛错哨兵作反证）；(c) mock `phone_screen_replace` 返回假透明底手机图，dating 端到端得到 `底图_phone` 且 mode==RGBA、尺寸==画布。

验收：`.venv/bin/python -m pytest demo/collage_poster/tests/test_pipeline.py -q` → **26 passed**；四条验收命令全部符合预期。
