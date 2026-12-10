---
name: verify-collage-template
description: 手动验收已有 collage_poster 模板的一次真实生成结果。用户说「验收模板」「检查这次模板输出」「跑视觉 QA」「看看生成图是否合格」或提供 template id、outputs 目录、参考图时使用；只产出可执行的验收报告，不自动修改 JSON。
---

# Verify Collage Template

入口：

```
/verify-collage-template <template-id> <outputs/<run-dir> 或最终输出图> [原效果图路径]
```

先读模板 JSON、对应 `references/<id>/01-spec.md` 与 `03-plan.md`（存在时）、最终输出图；有则读
同 run 的 `snapshot.json`、`prompts.json`、`dbg_*.png`。原效果图存在时也读。查 handler 能力时读
`demo/collage_poster/handlers/HANDLERS.md`。

先盲读输出，再与参考图/spec 对照。按 P0 主构图、P1 模板签名关系、P2 细节排序。每项问题写：
现象、可见证据、置信度、最可能的 JSON step/参数、最小改法；不要把几何问题归因于 prompt。

若 run 中有 `dbg_*.png`，验收前还必须做以下可量化核对，并把不符合者作为 P0/P1 明确写入报告：

- **图层尺寸与落点口径**：记录机模、撕纸标题、路线等关键层的实际像素尺寸及 alpha bbox；凡需求是
  「按一张上架图生成后原尺寸贴回」，应为 `1290×2796`，不能把局部条带尺寸误当成单格图层尺寸。
  每个 `gen_layer` 必须检查 `layer_scope`：不跨格为 `kind:"tile"` + 单格 mask；跨格为
  `kind:"span"` + 连续 tile 范围、实际 mask 尺寸和明确的贴回 anchor/offset。span 的 mask 可为 1.5 格宽
  或局部高度，不要求填满范围；验收改查实际 alpha bbox 是否只落在声明格范围内。未声明、实际跨格却标为
  tile、或无法从 overlay 推出贴回位置都是 P0。
- **素材事实**：对固定机模/参考资产按「源素材尺寸 → `generation_size`/raw AI 生成尺寸 →
  `target_size`/最终贴回尺寸 → 最终摆放 bbox」逐段记录并比对。若 JSON 缺少其中任一确定性尺寸、raw
  debug 尺寸和声明不符，或把废弃中间图层当作当前素材来源，均须报告。
- **成对元素一致性**：图 1/4 这类成对标题、撕纸或装饰，要同时比较尺寸、基线、层级和字形处理；不能只
  判断其中一张是否可读。
- **跨格基线**：所有声明复用同一标题样式的格子，比较标题层顶边/文字基线 y 值，而不只报告单格是否贴边。
- **生成文字语言**：逐格检查 AI/LLM 生成的 slogan、功能词、标签和胶囊文案。若模板要求英语，中文、混排或
  未在 `analyze_theme.params.derive` 与消费 prompt 中明确语言约束，均是 P0；报告须指出缺失的是 derive
  来源约束还是下游出图 prompt。

- **旋转方向**：逐个关键手机、标题和跟随前景层，以可见的“顶部向左/向右”记录，再比对 JSON API。
  `resolve_layout.params.layout.tilt_angles` 正值为顶部向左、负值为顶部向右；`overlay_layer.rotation_deg`
  与 `gen_title.rotation_deg` 正值为顺时针、顶部向右，负值为顶部向左。跨 API 复用同一视觉方向却未转换
  符号，或共享主体与其跟随层方向相反，均为 P0。
- **局部标题层字号**：凡 `gen_title(layer_size:[w,h])`，量标题层的文字 bbox 并按该局部层预期字号判断；
  它固定按 `tiles=1` 渲染。最终输出属于五格宽画布不能成为二次缩小标题的理由；出现约按格数缩小的标题，
  记为 P0 并定位到 title layer 的 tiles 缩放。

输出 `references/<id>/05-visual-qa.md`，结尾明确：

- `PASS`：所有 P0/P1 成立；
- `ITERATE`：列出下一步应交给 `refine-collage-template` 的最小 JSON 修改与复跑观察点。

只验证与报告，不改模板 JSON、不调用生图。若用户要求修复，再单独调用 `refine-collage-template`。
