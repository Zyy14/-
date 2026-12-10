# Android 五图自动页面规划与可变布局设计

> 日期：2026-08-27
> 状态：待审阅
> 范围：Android 五图的 collage 模板族、运行时页面规划和布局参数化；不改标准 iOS 生成器。

## 一、背景与目标

飞书需求文档描述的是一套独立的 Android 五图生产能力，而不是一个固定版式：

- 输出 5 张 `1242×2208`、`9:16` 图片；
- App 页面约占成品 80%，允许错位、切割、倾斜、出血和不同摆放；
- 页面角色包含 gallery、profile、call、chat、chat list 等社交语义；
- 标题、聊天文案、装饰元素和人物内容均随当前 App 变化；
- 首期先验证无美女的 UI 框架，后续再加入美女和男性头像策略。

目标是把 Android 接入现有 `collage` 引擎，但不把需求落成一个坐标固定、输入顺序固定的 JSON。模板提供可组合能力和约束，运行时规划器根据 5 张真实截图生成页面计划，再由模板 DAG 确定性合成。

## 二、设计原则

1. `standard` 继续服务现有 iOS/单页流程；Android 使用 `collage`，两者不共享平台规则。
2. 用户只选择 Android 模板族或风格方向；页面角色、页面排序和布局 profile 默认自动决定。
3. AI 负责识别和生成语义内容；手机、标题、聊天气泡和关键几何由 PIL/handler 确定性渲染。
4. 模板保存的是能力边界与默认 profile，不保存某个 App 的固定文案、人物或截图内容。
5. 每次运行保存解析后的 `page_plan` 和有效模板快照，保证同一批结果可解释、可复跑。
6. 低置信度时使用安全兜底完成任务，并记录 warning，不因角色识别失败而静默错排。

## 三、总体架构

```text
5 张 Android 截图 + App 描述
             |
             v
      Android page planner
       角色识别 / 评分 / 排序
       布局 profile / 内容策略
             |
             v
      page_plan + effective template
             |
             v
        collage engine
  背景 -> 手机 -> 装饰 -> 标题/聊天 -> 切片
             |
             v
     5 张 1242×2208 RGB 图片
```

规划器放在 `core/collage_adapter.py` 调用 engine 之前。它不负责图像合成、不接管 `JOBS`，只产出经过 schema 校验的运行时计划和模板副本。这样现有 demo server 不传规划参数时仍保持原行为。

## 四、Android 模板族

首期不新增一个“固定 Android 模板”，而是建立一个 Android 模板族。模板族可先用 3～4 个布局家族表达飞书文档的四组参考方向，后续再合并为 profile 数据：

```text
android-social-5
  profile: clean_showcase
  profile: tilted_overflow
  profile: chat_focus
  profile: large_call
```

每个 profile 只定义页面拓扑、可用布局、标题区、装饰密度和人物策略，不写死具体截图内容。已有 `resolve_layout` 支持 `layout_id` 和内联 `layout`，可复用 `phone_top_frac`、`phone_height_frac`、`phone_h_shift`、`tilt_angles`、`phone_overflow`、`title_center` 等参数；`place_phone` 与 `gen_title` 共读同一份几何产物。

模板元数据建议增加：

```json
{
  "platform": "android",
  "canvas": {"w": 1242, "h": 2208},
  "tiles": 5,
  "page_roles": ["gallery", "profile", "call", "chat", "chat_list", "profile_detail"],
  "required_roles": ["call"],
  "max_chat_pages": 2,
  "people_policy": {"female": "off", "male": "off"}
}
```

`canvas` 必须由模板或平台配置提供，不能把全局 `CANVAS_WIDTH/CANVAS_HEIGHT` 改成 Android 值，否则会影响现有 iOS 结果。

## 五、运行时页面规划

### 5.1 输入

- 5 张项目截图，允许用户在输入槽位中调整顺序；
- App 名称和完整描述；
- 可选的平台/模板族；
- `seed` 和 `variant`，用于确定性选择 profile 和人物索引。

### 5.2 角色识别

规划器对每张截图输出结构化结果：

```json
{
  "source_page": 3,
  "role": "chat",
  "confidence": 0.91,
  "signals": ["message_bubbles", "input_bar", "avatar"],
  "safe_for_large_phone": true
}
```

角色识别优先使用截图中可见的结构信号：

| 信号 | 角色候选 |
|---|---|
| 多人卡片、推荐列表、发现流 | `gallery` |
| 单人资料、头像、标签和操作按钮 | `profile` / `profile_detail` |
| 通话按钮、大头像、大面积人物内容 | `call` |
| 消息气泡、输入框、头像 | `chat` |
| 多个会话条目、未读状态 | `chat_list` |

规划器随后执行约束优化：

- 若存在高置信度通话页，优先分配到 `call` 位置；
- 至少安排一个聊天或社交交互页（有可用候选时）；
- 避免同一截图重复占用多个槽位，除非模板允许复用；
- 按页面内容价值和布局 profile 需要决定五张图的顺序；
- 角色置信度不足时回落 `showcase` 通用角色和安全居中布局。

### 5.3 布局选择

规划器为每个页面选择一个受约束的 layout profile，而不是输出任意无界坐标：

```json
{
  "source_page": 3,
  "role": "chat",
  "layout_profile": "chat_bottom_tilt_right",
  "title_position": "top",
  "decor_zone": "phone_outer_right"
}
```

profile 必须声明手机安全框、标题安全区和装饰禁区。最终几何仍由 `resolve_layout` 计算，禁止规划器直接拼接像素坐标覆盖 handler 的几何规则。

## 六、动态内容能力

### 6.1 标题

规划器根据页面角色和截图摘要请求结构化标题候选，长度限制为 2～4 个英文单词，并标记可强调单词。`gen_title` 使用 PIL 确定性渲染，自动适配顶部/底部和字数，不让最终海报生图模型负责可读文字。

### 6.2 聊天文案

新增通用结构化数据契约，而不是将对话写入模板 JSON：

```json
{
  "mode": "two_sided",
  "messages": [
    {"side": "left", "text": "...", "has_image": false},
    {"side": "right", "text": "...", "has_image": false},
    {"side": "left", "text": "...", "has_image": true}
  ]
}
```

对话数量为 3～4 条，主题限定为社交、吃饭、初次见面等。AI 只生成 JSON 文案，新增的聊天渲染 handler 使用 PIL 绘制气泡、头像和图片消息位，确保文字可读且位置可控。

### 6.3 社交装饰

装饰以槽位和主题类别描述：星星、视频、礼物、相机、聊天气泡等。模板定义允许的 zone、数量范围和层级；运行时根据页面角色和背景颜色选择具体素材。装饰可少量覆盖人物胸部或越出手机边界，但不能覆盖标题和主要 UI。

### 6.4 人物策略

首期默认关闭美女和男性生成，仅验证 UI 框架。第二阶段通过运行时策略开启：

- 美女：欧洲风格、微笑、高露肤度；支持内嵌和外放；
- 男性：20～45 岁、微笑；只能进入头像或小图区域；每张 0～2 个；
- 同一套内人物索引去重，并将最终人物路径写入 manifest。

## 七、结果和复跑

在现有 collage manifest 中增加：

- `platform: android`；
- `canvas`；
- `page_plan`；
- `layout_profile`；
- `content_plan`（标题/聊天 JSON 的摘要或 hash）；
- `people_policy` 和最终人物路径；
- `template_sha256` 与有效 options。

整套重跑读取原模板快照和 `page_plan`。默认不重新识别角色、不随机改变手机布局；用户明确请求“重新规划”时才用新 seed 生成新计划。

## 八、失败与兜底

- 角色识别失败：使用输入顺序 + 通用 `showcase` 角色；
- 没有通话页：不伪造通话 UI，选择最高价值的 profile/gallery 页；
- 标题生成失败：使用项目已有标题或安全短标题；
- 聊天文案失败：使用最小 3 条通用占位文案，并记录 warning；
- 装饰生成失败：保留背景和手机，不阻塞整套；
- 关键截图或背景失败：当前 variant 失败，可按现有 collage 规则整套重跑。

所有降级都要进入 manifest warnings，前端显示任务可解释状态。

## 九、实施边界

首期需要实现：

1. 模板级 Android canvas/schema；
2. 5 张截图输入和 Android 模板目录标记；
3. 运行时角色识别与 `page_plan`；
4. 受约束的 layout profile 选择；
5. 标题结构化生成与确定性渲染接入；
6. 结果 manifest 保存计划和快照。

首期不实现：

- 最终 PNG 上的任意拖拽编辑；
- 让 AI 直接生成可读聊天文字；
- 修改标准 iOS 生成器；
- 为每个 App 创建一份专属 Python 流程；
- 首期就启用美女和男性生成。

## 十、测试策略

- planner：角色识别结果 schema、置信度兜底、通话页约束、角色不重复和确定性 seed；
- layout：每个 profile 的手机/标题安全区、出血边界和 5 格切片尺寸；
- content：标题长度、重点词、聊天 3～4 条和图片消息位；
- adapter：Android canvas 注入、有效模板快照、page_plan 归档和快照复跑；
- API：5 张输入校验、模板目录、单项目/批量任务和历史标准结果兼容；
- 视觉 QA：至少覆盖四种 profile，确认页面主体、标题可读性、装饰禁区和输出 RGB `1242×2208`。

