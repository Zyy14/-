# blue-security-suite 造模板流程状态

- 阶段 1a 完成，产物 `01a-brief.md`。
  - 用户已提供真实 `app_desc`，并确认交付为 5 格宽画布、最后切为 5 张图。
  - 用户明确纠正：安全、清理、无痕、广告等均不可作为模板固定功能；仅保留中性视觉关系，具体业务内容由运行时输入主题化。
  - `01a-brief.md` 已标为 `supplemented`。
  - 下一步：阶段 1b 深读，产出精确几何、handler 落地规格与 5 格结构 manifest。

- 阶段 1b 完成，产物 `01-spec.md` 与 `01-layout-manifest.json`。
  - 画布固定为 5 × `1290×2796` 的宽画布，使用实际 `resolve_layout` 取得的手机框与标题中心。
  - 用户的业务去硬编码纠正已贯穿规格：仅固定五种中性版式关系，所有语义走运行时主题槽位。
  - 下一步：阶段 1.5 仅根据 manifest 出 P0/P1 结构骨架与叠加图，供用户确认。

- 阶段 1.5 完成，产物 `01-layout-manifest.json`、`01-layout-skeleton.png` 与 `01-layout-overlay.png`。
  - 已按 manifest 渲染 5 格 P0/P1 骨架与参考叠加图；未修改 spec 或 manifest。
  - 骨架暴露：tile-1 至 tile-4 的 `phone.rect` 使用了宽画布的全局 x 坐标，而渲染器按单格 canvas 读取，故这些手机框越过各自单格右界、没有显示在对应格中；须由用户确认结构后回阶段 1b 修订 manifest。
  - 下一步：仅请用户确认 P0/P1 结构读取；未确认不得进入阶段 2。

- 阶段 1.5 用户已确认，骨架以 `01-layout-skeleton.png` 为准；最终的 p1/p2 跨格手机、p2 右下水平标题、p3–p5 的 4° 旋转规则已回写至 `01-spec.md`。
  - 下一步：阶段 2 独立校验，只出差异报告。

- 阶段 3 编排完成，产物 `03-plan.md`；用户已通过骨架确认关键 P0/P1 几何，`01-spec.md` 标为 `reviewed`。
  - 下一步：确认编排方案后落盘 `templates/blue-security-suite.json`。

- 阶段 1b 结构反馈订正完成。
  - 用户确认第 1、2 格为一台向右倾斜并横跨两格的共享手机，不是两部独立手机。`01-spec.md` 已改为一次 `resolve_layout` + 一次全宽 `place_phone(composite)`；第 1 格外溢卡与第 2 格概览卡都压在该共享手机前。
  - `01-layout-manifest.json` 将共享手机按两个切片段表达，并以同一 `shared_id` 和同一 `source_frame_full` 关联，供单格骨架渲染器正确显示跨格连续关系。
  - 已核对 handler：内联 `resolve_layout` 支持 `phone_h_shift`、`phone_overflow`、`phone_extends_next` 和 `tilt_angles`；`place_phone(composite)` 可把该几何一次贴到全宽底图，故无能力缺口。

- 阶段 1.5 已根据订正后的 manifest 重跑，覆盖产物 `01-layout-skeleton.png` 与 `01-layout-overlay.png`。
  - 本次预演的蓝色描边为 `frame`（手机屏区/跨格续段），红色为 P0 主构图关系，紫色为 `title_zone`，青绿色为 P1 辅助区域，橙色为 AI 定位允许区；这些仅是骨架类别图例，不是模板的最终配色。
  - 未进入阶段 2，未创建或修改模板 JSON。
