# stitch_tiles handler 设计

## 背景

宽画布分格出图（wide-canvas / tiles）范式：整套只在一幅 `full_w × h` 的宽图上依次叠元素，
最后 `slice_tiles` 按格等分切成 N 张上架图。相邻上架图在货架上并排时天然连成一片。

现有 wide-canvas 的整幅底图（bg）由 `ai_image(size="canvas")` **一次性 AI 出**：该分支读
`canvas.full_w`（如 4×1290=5160），AI 出合法档后 `_fit_cover` 归一到精确 `full_w × h`，
靠 prompt 约束「横向连成一整片渐变」得到跨接缝连续的底图。

现需要一种**新的 bg 来源**：先各自生成单格宽的 bg（可同一张、可多张不同），再横向拼成整幅
宽 canvas，之后流程与 wide-canvas 完全一致。这需要一个新 handler 把 N 张单格图拼成整幅宽图
——本质是 `slice_tiles` 的逆运算。

## 定位

`stitch_tiles`：把调用方传入的 **N 张单格 bg** 从左到右**硬拼**成一整幅
`(N × canvas.w) × canvas.h` 的宽图。产物接入 wide-canvas 现有合成链
（`resolve_layout / place_phone / gen_title / slice_tiles`），下游一行不改。

新旧两种 bg 来源对照：

| | 现有 wide-canvas | 新模式（stitch） |
|---|---|---|
| 谁定整幅宽度 | `canvas.full_w` 派生 | 输入张数 `N × canvas.w` |
| 谁出这个宽度的图 | `ai_image(size="canvas")` 一次出整幅 | N 个 `ai_image` 各出单格 → `stitch_tiles` 拼 |
| 接缝连续性 | AI 一次画成一整片渐变 | 分别出，硬拼（不做混合） |

**唯一分界在 bg 这一步**：只要 stitch 产出精确的整幅尺寸，下游合成链（手机、标题按 tile 平移
后贴到整幅底图）与 wide-canvas 逐像素一致——它们只依赖 `canvas.w` / `canvas.tiles` 与
「传入的 base 是整幅图」这两件事，不关心底图是 AI 一次画的还是拼出来的。

## 契约

```
inputs:  [tile0, tile1, …, tile_{N-1}]   —— N 张单格 bg（按 tile 序，左→右），N 由调用方决定
params:  无
产物:    一张 RGBA Image，尺寸 = (N × canvas.w) × canvas.h
```

- **N = inputs 里的 Image 张数**，handler 不写死任何数字；N 可 >4 也可 <4。
- 输出宽 = `N × canvas.w`——N 变，宽度随之变。
- 只读 `canvas.w` / `canvas.h`（单格尺寸，稳定不变）；**不拿 `full_w` 当输出宽**
  （那会隐含假设 N 等于某个固定值）。

## 尺寸归一（归一放在 stitch 内部）

每张入图先 `_fit_cover(tile, (canvas.w, canvas.h))` 归一到精确单格尺寸，再从左到右
`paste` 到 `x = 0, w, 2w, …`。

理由：AI 出图只能出合法档（如 1456×3152），不会正好是单格 `w×h`。归一放进 stitch，则上游
`ai_image` 出什么档都能拼齐，无需给 `ai_image` 新增「单格档」。`_fit_cover` 是等比铺满 + 居中
裁切，不变形、不留空。纯 PIL、确定性：同一批入图 → 逐像素同样的拼接结果。

> 模板写法提示（不影响 handler）：出单格 bg 时 `ai_image` 不能用 `size="canvas"`（那会读
> `full_w` 出整幅），要用具体档字符串（如 `"1456x3152"`）。这属模板作者的责任。

## 报错策略（拒绝拼歪，口径同 slice_tiles）

- inputs 无 Image → `ValueError`。
- 非 Image 混入 → `ValueError`，点名类型。
- **N ≠ `canvas.tiles` → `ValueError`**，点名实际张数与 `canvas.tiles`。
- `N == 1` 干净退化：归一单张返回 `w×h`（此时整幅宽即单格宽）。

### 为什么校验 N == canvas.tiles

下游全靠 `canvas.tiles` 定位与切分：`resolve_layout(tile=i)` 把元素平移 `i × w`
（要求 `i < tiles`）、`slice_tiles` 按 `tiles` 把整幅等分切回 N 张。因此 stitch 拼出 N 格宽的
图时，必须要求 `canvas.tiles == N`，否则下游平移越界 / 切歪。stitch 在入口处点破这个一致性，
把「调用方 tiles 配错」在第一时间红出来，而不是拖到下游 slice_tiles 才暴露。

宽度依然可变——调用方给几张就拼几宽，只是要求 `canvas.tiles` 与之自洽。

## 交付物

- `handlers/stitch_tiles.py`：`handle_stitch_tiles(ctx, inputs, params)`，带模块级文档字符串，
  风格对齐 `slice_tiles.py`（含 `_stitch_images` 取图校验、`_check_count` 数量校验的小函数拆分）。
- `handlers/__init__.py`：注册 `"stitch_tiles": handle_stitch_tiles`，加入 `__all__`，顶部能力表
  加一行说明。
- `handlers/HANDLERS.md`：§三 增一个 handler 条目；§五 handler 数 19→20、类型全表加一项。
- `tests/test_handler_stitch_tiles.py`：
  - 变长 N（2/3/6）拼接张数与尺寸正确、逐像素落到正确的 `x = i*w` 条带；
  - 拼接是 slice 的逆：stitch(slice(wide)) 逐像素等于 wide；
  - 归一：喂非标准尺寸（如 1456×3152）也能拼成精确 `(N×w)×h`；
  - `N == 1` 干净退化，逐像素等于归一后的单张；
  - `N ≠ canvas.tiles` → 报错并点名两个数；
  - inputs 契约（无图 / 非图类型 / 单值与 [单值] 等价）；
  - 确定性（复跑逐像素一致）、不改入图。
  - 像素比对一律先 `convert("RGB")`（Pillow 12 `getbbox()` 对 RGBA 默认 `alpha_only=True`
    的坑，同 slice_tiles 测试）。

## 不做

- 不做接缝羽化 / 混合——硬拼（本次确定的视觉取舍：各格 bg 可各自独立，接缝硬边界可接受）。
- 不做运行时动态 N（步骤展开 / 循环）——N 由模板作者写死，stitch 自动适配任意固定 N。
- 不改 `ai_image`——不新增单格档，归一在 stitch 内部完成。
- 本次不产出示例模板；只交付 handler 本体、注册、文档、单测。
