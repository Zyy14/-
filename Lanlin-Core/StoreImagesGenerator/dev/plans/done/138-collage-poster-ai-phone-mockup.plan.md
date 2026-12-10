---
id: 138-collage-poster-ai-phone-mockup
title: ai_client 新增「把 App 截图贴进手机 mockup 屏幕」的生成能力
depends_on: []
max_retries: 3
---

## 背景 / 目标
现在步骤2 用 PIL 确定性贴图，做不出真实手机的 3D 透视 / 金属边框 / 屏幕反光 / 景深。
新增一条 AI 分支：喂一张透明底手机 mockup 图 + 一张 App 截图，让 gpt-image-2（走
/images/edits 多图）把截图「替换」到手机屏幕上，输出一张贴好截图、保留原 mockup 透视与
材质的手机图。本 plan 只做 ai_client 层的生成能力，不接 renderer/pipeline（下个 plan 做）。

约束：手机 mockup 已是透明底（demo/collage_poster/phones/iphone_flat.png，1280×972，
真 alpha），AI 输出后由下游按 alpha 直贴，本层不做抠图。prompt 要强约束「只把屏幕内容
换成给定截图、保持手机机身/透视/边框/反光不变、不重绘 UI 文字」。

## 具体改动点
- [1] 在 demo/collage_poster/ai_client.py 新增模块级常量 `_KEEP_PHONE_MOCKUP`（写死的硬约束串）：要求「把第 2 张参考图的界面内容贴合到第 1 张手机的屏幕显示区，严格保持手机机身、边框、透视角度、反光与景深不变，屏幕内容照抄不要重绘或改写文字，不生成任何多余元素」。
- [2] 在 ai_client.py 新增 `phone_screen_replace(mockup_im, screenshot_im, prompt_extra="") -> Image.Image`：把 `[mockup_im, screenshot_im]` 两张按顺序作参考图，拼 prompt（可选 prompt_extra + `_KEEP_PHONE_MOCKUP`），size 取 mockup_im 就近合法档（复用 `canvas_to_size`），调已有 `_generate(prompt, size, ref_ims=[...])`，返回 RGBA。第 1 张必须是手机 mockup、第 2 张是截图，注释写明顺序契约。
- [3] 复用现有 `image_to_image` 的多图 /images/edits 通路（`_generate` 已支持 ref_ims 多图 image[]），不新增 httpx 逻辑。确认 `phone_screen_replace` 内部不直接碰 httpx。
- [4] 在 demo/collage_poster/tests/test_pipeline.py 增 mock 用例：patch `ai_client.httpx.Client`，喂假 mockup + 假截图，断言 (a) 命中 /images/edits，(b) multipart files 两项均为 image[] 字段，(c) 能解析 b64 返回 RGBA 图。（验收：`.venv/bin/python -m pytest demo/collage_poster/tests/test_pipeline.py -q`）

## 验收标准
- `.venv/bin/python -m pytest demo/collage_poster/tests/test_pipeline.py -q` 全绿（含新增用例）
- `.venv/bin/python -c "from demo.collage_poster import ai_client; print(hasattr(ai_client,'phone_screen_replace'))"` 输出 True
- 新函数不引入 config/Vertex 依赖，仍走 config.OPENAI_IMAGE_MODEL（gpt-image-2）

## 执行摘要
全部 4 个改动点已完成并自检通过。

- 在 `ai_client.py` 新增了 `_KEEP_PHONE_MOCKUP` 硬约束常量和 `phone_screen_replace()` 函数（顺序契约：mockup 在前、截图在后），复用已有多图 `/images/edits` 通路，函数体内不直接碰 httpx。
- 在 `test_pipeline.py` 新增 mock 用例，断言命中 edits 端点、两项均为 `image[]` 字段、b64 解析为 RGBA。
- 验收：`pytest demo/collage_poster/tests/test_pipeline.py -q` → 21 passed；`hasattr` 检查 → True；未引入 config/Vertex 新依赖，仍走 `config.OPENAI_IMAGE_MODEL`。
