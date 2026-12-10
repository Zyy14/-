# 架构文档

> **符号精准跳转**请查阅 [code-map.md](code-map.md)（函数/类 → file:line 索引）。
> 本文档只描述模块职责与数据流，不重复列行号。

## 模块职责

### 顶层入口

| 文件 | 职责 |
|------|------|
| `main.py` | 飞书机器人启动入口，初始化 `FeishuBot` 并启动长连接 |
| `logo_workflow.py` | LOGO 批量生成 CLI，包含所有工作流业务逻辑（1600+ 行） |
| `store_listing_workflow.py` | Google Play 上架图工作流 CLI（截图 → N 张上架图 + 1 张商店图，N = 截图数） |
| `feishu_sync.py` | 飞书表格数据访问层（DAO，旧表），负责表格读写、图片上传 |
| `feishu_sync2.py` | 新表 DAO（设计批量生产记录表2.0），接口签名与 `feishu_sync.py` 一致（鸭子类型），列映射不同（含「主题」列 C、「产品文档」列 F，图片写 D 列，splash 走 J–M 列）。`/batch` 流程运行时把 `logo_workflow._feishu` 切到此模块。列布局：A=logo说明 B=APPName C=主题 D=logo图 E=状态 **F=产品文档** G=备注 H=mode I=session J=启动图说明 K=启动图 L=启动图状态 M=启动图备注（`COL_PRODUCT_DOC=5`，`COL_SPLASH_DESC..NOTE=9..12`，`_TOTAL_COLS=13`，读范围 `A1:M1000`）。`batch splash generate/approve` 复用 `cmd_splash`/`cmd_splash_approve`（注入 `sheet2=True`），启动图回写 J–M 列。`read_doc_content(url)` 拉取飞书 docx/wiki 正文（供 beauty / cartoon 按产品定制 prompt），空 URL/失败安全返回 None，失败原因经 `logger.warning` 落 `logs/`（上游产品文档段对"填了链接却读不到"的行会跳过不生成） |

### config/

`settings.py` 定义全局配置类 `Settings`（Pydantic BaseSettings），从 `.env` 自动加载。

凭证优先级（以 `responses` 供应商为例）：
```
IMAGE_RESPONSES_API_KEY  >  IMAGE_API_KEY（通用兜底）
IMAGE_RESPONSES_API_BASE >  IMAGE_API_BASE（通用兜底）
IMAGE_RESPONSES_MODEL    >  IMAGE_MODEL（通用兜底）
```
其他三个供应商同理。

### core/

| 文件 | 职责 |
|------|------|
| `image_generator.py` | 图片生成入口。接收 prompt + 尺寸 + 供应商名称，调用 `ProviderRegistry` 选择后端，完成生图和 Pillow 缩放后处理；主供应商失败时按 `IMAGE_FALLBACK_PROVIDER` 自动切换备用供应商重试一次 |
| `feishu_bot.py` | 飞书机器人业务逻辑。通过 WebSocket 长连接接收消息，解析 `/img`、`/workflow`、`/logo` 等指令，调用 `ImageGenerator` 生图后上传回飞书 |
| `style_analyzer.py` | 调用多模态视觉 API 分析参考图风格，返回结构化描述文本（OpenAI 兼容 chat/completions + image_url，与文本 LLM 共用渠道/模型） |
| `workflow.py` | 组合 `StyleAnalyzer` + `ImageGenerator`，实现"分析风格 → 扩展 prompt → 批量生图"的完整工作流 |

### core/providers/

可插拔的图片生成后端体系。

```
ImageGenerationProvider（抽象基类）
├── ResponsesImageProvider      # co.yes.vg Responses API（流式）
├── OpenAIImagesProvider        # POST /v1/images/generations
├── OpenAIImagesEditsProvider   # POST /v1/images/edits（multipart，支持参考图）
├── OpenAIOfficialProvider      # 直连 api.openai.com
└── GeminiImageProvider         # Vertex AI 原生（google-genai，Nano Banana 系列）
```

`ProviderRegistry`（`factory.py`）在启动时预创建全部五个供应商实例，按名称或别名按需返回。
`GeminiImageProvider` 的构造只存配置、不建客户端、不 import genai（客户端在首次生图时惰性创建），因此无 GCP 配置的环境也能正常启动。

### utils/

`logger.py`：loguru 日志配置，输出到 stderr（彩色）+ `logs/` 目录（按日期轮转）。

### logo_workflow/（数据目录）

每个主题对应一个子目录，目前支持 `cartoon`（卡通）、`beauty`（美女）、`fruit`（水果）、`word`（文字排版）、`flat_social`（扁平社交）。

| 文件 | 说明 |
|------|------|
| `{theme}/styles.json` | 风格库，每条记录含 `id`、`name`、`keywords`、`enabled`、可选 `weight`(生成时张数分配权重) |
| `{theme}/prompt_library.json` | 只读参考词库，按类别分组 |
| `{theme}/feedback_library.json` | 动态反馈词库，approved logo prompt 自动写入，按类别分类 |
| `{theme}/splash_feedback_library.json` | 启动图动态反馈词库，按变体分类 |

**beauty 主题双类型分流**:beauty 是**双类型主题**(仿 fruit 双分支)——`anime`(漫画/动漫风插画)与 `silhouette`(纯逆光剪影),`_BEAUTY_CATEGORY_ROTATION = ["anime","silhouette"]` 50/50 轮换。生成时 `base_prompt` 按文本是否含 "silhouette" 分到两个一等类别桶(剪影 base 走剪影 type、其余走 anime type),保证 base 文本与渲染 type 一致。两类型各走 `_beauty_matrix_for(category)` / `_beauty_rules_for(category)` 分派的矩阵与规则:anime 用 `_BEAUTY_ANIME_VARIATION_MATRIX` + `_BEAUTY_ANIME_RULES`(明确「画出来的、非写实」),silhouette 用 `_BEAUTY_SIL_VARIATION_MATRIX`(无 outfit/face_angle/art_treatment) + `_BEAUTY_SIL_RULES`(暗色块、无五官无布料)。剪影质量约束 `_beauty_quality_rules_for` 返回无布料版,避免与 `_BEAUTY_CLOTH_RULE` 的真实布料要求自相矛盾。旧的 `_BEAUTY_SIL_BIAS_CYCLE` base 偏置 hack 已删除。

**flat_social 主题（扁平社交 logo 语系）**:与 cartoon 的暖萌吉祥物调性明确区隔——追求**扁平 2D 矢量 brand-mark**（利落现代、非厚涂 3D）。4 母题 `bubble_face`（对话气泡拟人）/ `blob_face`（圆胖 blob 软体）/ `orbit_ball`（圆球 + 轨道环）/ `dual_bubble`（双气泡陪伴），键与词库 `categories` 一致，由 `_FLAT_SOCIAL_CATEGORY_ROTATION` 轮换、各 desc（`_FLAT_SOCIAL_CATEGORY_DESCS`）尾部拼接独立笼子 `_FLAT_SOCIAL_CAGE`：锁 flat 2D vector / 极简五官（dot·vertical-slit·squint-arc，禁大亮眼高光/腮红/3D 体积厚涂）/ 实底或单向渐变背景（禁多色高饱和渐变）/ 允许气泡尾与短 "Hi" 字 / 禁写实人手。变体矩阵 `_FLAT_SOCIAL_VARIATION_MATRIX`（main_color/bg_style/eye_style/bubble_tail/composition/text_typography/text_backdrop）走**通用 `_assign_combo`**（不走 cartoon 的专属协调采样），落入 category 时序段的通用 `else` 分支。`direct` 与 `llm` 两条路径均已接线——`_get_theme_config`、`_build_direct_combo_clause`、`_build_logo_prompt`（combo_lines + LLM 元提示）及 direct 循环 suffix 各含 `flat_social` 分支，与 cartoon/beauty/fruit/word 现有代码零交叉。

### store_listing/（数据目录）

Google Play 上架图工作流的数据目录。

| 文件 | 说明 |
|------|------|
| `layouts.json` | 上架图布局模板（id / name / rules / distilled_hint），8 种 |
| `feature_layouts.json` | 商店图布局模板（混合型为主），3 种 |
| `visual_variables.json` | `backgrounds` / `lights` / `decorations` 三类视觉变量 |
| `feedback_library.json` | 上架图反馈词库，按 layout_id 分类 |
| `feature_feedback_library.json` | 商店图反馈词库，按 feature_layout_id 分类 |

### scripts/

独立工具脚本，不被其他模块导入。

| 文件 | 说明 |
|------|------|
| `analyze_logos.py` | 调用 Gemini 分析 `refer/logo1/` 下的参考图，生成初始 prompt 词库 |

### tests/

本地手动测试脚本，均可直接执行，不依赖测试框架。

| 文件 | 说明 |
|------|------|
| `test_generate.py` | 直接调用 `ImageGenerator`，测试文字生图和参考图生图 |
| `test_workflow.py` | 测试 `StyleAnalyzer` + `StyleWorkflow` 完整流程 |
| `test_base_prompt.py` | 从 `prompt_library.json` 随机抽样生图，验证词库质量 |

---

## 供应商体系

### 五个供应商对比

| 供应商 | 规范名 | API 端点 | 参考图 | 适用场景 |
|--------|--------|----------|--------|----------|
| co.yes.vg Responses | `responses` | `POST /v1/responses`（流式） | 支持（input_image） | 默认，稳定性好 |
| OpenAI Images | `openai_images` | `POST /v1/images/generations` | 不支持 | 纯文字生图，速度快 |
| OpenAI Images Edits | `openai_images_edits` | `POST /v1/images/edits`（multipart） | 支持（form-data） | 参考图编辑，启动图生成 |
| OpenAI Official | `openai_official` | `POST /v1/images/generations`（直连） | 不支持 | 直连官方 API |
| Gemini（Vertex AI） | `gemini` | `google-genai` SDK `generate_content`（Vertex 原生） | 支持（多模态） | Nano Banana 系列（gemini-3.1-flash-image 等），需 GCP 服务账号 |

### 别名映射

```python
"responses" / "response" / "openai_responses"  →  responses
"openai_images" / "images" / "dmx" / "dmx_images" / "gpt_image"  →  openai_images
"openai_images_edits" / "images_edits" / "dmx_edits" / "dmx_image_edits" / "gpt_image_edits"  →  openai_images_edits
"openai_official" / "official" / "openai"  →  openai_official
"gemini" / "nano_banana" / "vertex"  →  gemini
```

### 供应商选择逻辑

```
调用方传入 provider 参数（字符串或 None）
    ↓
ProviderRegistry.get(name)
    ↓
_normalize(name)  →  规范名称
    ↓
返回预创建的供应商实例
```

**备用供应商自动切换**：`ImageGenerator.generate()` 中主供应商抛 `RuntimeError`
（超并发/上游错误/连接失败等）时，若配置了 `IMAGE_FALLBACK_PROVIDER` 且与主供应商
不同，则用备用供应商以同一 `GenerateContext` 重试一次；备用也失败则抛错。
（当前配置：主 = aishenji `openai_images`/`openai_images_edits`，备用 = niuwa88
`openai_official`。）

---

## 数据流

### 飞书机器人生图流程

```
用户发送飞书消息（/img 提示词）
    ↓
FeishuBot.handle_message()
    ↓
ImageGenerator.generate(prompt, size, n, provider, reference_images)
    ↓
ProviderRegistry.get(provider)  →  具体 Provider 实例
    ↓
Provider.generate_images(GenerateContext)  →  list[bytes]
    ↓
Pillow 缩放（如目标尺寸非标准尺寸）
    ↓
FeishuBot 上传图片 → 回复用户
```

### LOGO 批量生成流程

```
logo_workflow.py generate
    ↓
按风格库均匀分配任务（assignments）
    ↓
按主题选择变体矩阵，为每张图分配唯一 combo 组合
    ↓
LLM 并发生成 prompt（ThreadPoolExecutor × 5）
    ↓
ImageGenerator 并发生图（ThreadPoolExecutor × 5，失败重试 3 次）
    ↓
结果写入 output/logo_sessions/{session_id}/session.json
    ↓
（可选）feishu_sync 上传图片到飞书表格
```

**主题专用变体矩阵系统**：每个主题有独立的类别描述（Category）和变体矩阵（Variation Matrix），保证不同主题生成的 prompt 在构图、元素、色彩等维度上充分差异化。

| 主题 | 类别数 | 变体维度 | 组合数 |
|------|--------|----------|--------|
| cartoon | 5 | shape, color_temp, main_color, expression, background, decoration, gesture, social_prop, **composition, framing, face_style, ambient, text_typography, text_backdrop** | ≈110 亿+ |
| beauty | 2（双类型） | anime: pose_type, hair_style, outfit_style, color_scheme, lighting_mood, background_type, face_angle, accessory, art_treatment, framing / silhouette: 去 outfit/face_angle/art_treatment | anime≈820,019,200 / 剪影≈1,921,920 |
| fruit | 8（双分支） | fruit_type, presentation, color_palette, surface_detail, lighting_style, background_treatment | 暗示≈327,680 / 潮酷≈655,360 |
| word | 6 | letter_style, letter_treatment, color_fill, effect_style, composition, background_style | ≈262,144 |

cartoon 主题为**社交感 IP 五类框**：类别 `_CARTOON_CATEGORY_DESCS` = `chat_creature`（亲和萌宠，允许适度扩展到同类友好动物）/ `ghost_blob`（幽灵/麻薯软体,底部波浪褶边）/ `chat_bubble_character`（拟人聊天气泡，暗示沟通打招呼）/ `star_spark`（拟人星星/亮点/能量体）/ `round_orb`（光滑完整圆球:星球/月亮/气泡/亮球,轮廓完整无褶边,与 ghost_blob 区分——明确 NOT ghost/NOT mochi）,四个 desc 尾部共同拼接共享常量 `_CARTOON_SOCIAL_CAGE`（**默认**大头特写 / 大眼+腮红 / 开口笑 / 高饱和渐变 / 热情友好低距离感,但 combo 的 composition/framing/face_style 三维度值可覆盖此默认;**手臂三态（仅第 3 档母题适用，见下文「四肢按母题三档」）——full-body framing→画全身双臂双腿(保持 chibi 大头小身、软四肢无指非写实);否则 gesture≠none→单只卡通软手（圆润无指、与角色同材质、绝非写实人手）;两者都无→完全不画手臂**，避免每张强制长手、且禁写实人手，并 avoid 写实或冷门动物、怪物/外星人、纯几何形、人脸、繁重道具/头饰、**冷淡/狡黠/攻击性表情**），`_CARTOON_CATEGORY_ROTATION` 列出全部母题（**生成时的实际选取已改为下文「子项加权先行」，该轮换表只作母题全集/兼容性校验用**）。`_infer_category` 把 speech/chat bubble→`chat_bubble_character`、ghost/mochi/squishy→`ghost_blob`、star/sparkle/glow→`star_spark`、cat/bunny/bear/bird 等→`chat_creature`，其余回退 `single_character_animal`（词库分类键）。**combo 协调采样防撞色**：通用 `_assign_combo` 对 main_color/color_temp/background 各维独立采样，必然产生「mint 主色 + magenta 色温」这类自相矛盾组合。cartoon 改用 `_assign_cartoon_combo(used_hashes, category=None)`——先从 `_CARTOON_COLOR_FAMILY_ROTATION`（pink/yellow-orange/purple/blue/teal-green 五色系，暖色系 pink/yellow-orange 各多列一份提权约占 4/7 呼应 refer）抽一个 color_family，再从该 family 内协调地选 main_color/color_temp/background 三值保证同色系（候选值全部取自 `_CARTOON_VARIATION_MATRIX`，下游兼容），shape/expression/decoration/**gesture/social_prop** 仍从矩阵独立抽（负责差异化），**`framing` 走 `_cartoon_framing_pool(category)` 按母题过滤**（无四肢母题禁 full-body 取景，详见下文「四肢按母题三档」）；`decoration` 维度已给头饰降权（`none` 重复 9 份占 ~60%，保留 tiny hat / bow ribbon / rounded ears + 新增 pointy ear-tuft / cowlick(ahoge)呆毛 / soft horn nub 三种头顶小尖角，删除 crown/halo ring/antenna nub）；`expression` 已删除 mischievous smirking/determined focused/sleepy droopy-eyed 三个冷淡/狡黠/攻击性表情 + shy blushing（被动羞怯），新增 warm welcoming smile / friendly greeting grin，并扩充 confident beaming / delighted sparkling-eyed / gleeful cheering / hopeful bright-eyed / radiant proud 五个乐观向上表情（现存 11 值）；**新增 `gesture`（12 值含 6 份 none≈50%：挥手/比心/竖拇指/招手等，非 none 均为「单只圆润卡通软手、无指」描述——手势是点缀非强制，约一半图无手，避免每张都长手且雷同）与 `social_prop`（12 值含 4 份 none：聊天气泡"Hi!"/漂浮爱心/闪光/通知点 + 云朵思考气泡"Hello"+爱心 等互动符号，none 占 ~33% 防画面过满）两个社交 IP 维度——让「主动打招呼」这一社交行为在部分画面里发生（挥手正在发生 → 故事感/动态感）。gesture/social_prop 的手部与道具在三路径（LLM 硬约束 / direct combo 子句 + suffix / fallback 模板）均条件化注入，gesture=none 时全链路不出现手臂，非 none 时强制卡通软手 + 禁写实人手。**新增三个「表达覆盖」维度**（打破 cage 写死的单主体/满画面/丰富脸）：`composition`（10 值,single 重复 8 份≈80%,其余为「一大一小双主体」等陪伴构图）、`framing`（8 值,满画面大头特写重复 4 份≈50%,2 值为「边角探出留白」off-center 构图,新增 2 值「全身动态」——整只 chibi 萌宠头到脚出镜、双臂/双翅张开做跳跃打招呼动作,补齐「全身活泼欢迎」这一此前笼子产不出的维度,由 `_CARTOON_SOCIAL_CAGE` 的 full-body 分支放开手臂限制并锁死 chibi 软四肢比例;**这 2 个 full-body 值对第 1 档无四肢母题不可用**——`_cartoon_framing_pool` 会剔除,见下文「四肢按母题三档」）、`face_style`（8 值,expressive 重复 6 份≈75%,其余为「极简性冷淡——纯色块竖眼、无嘴无腮红无高光」）、`ambient`（11 值,none 重复 6 份≈55%,其余为星点/闪光/光斑/bokeh 等背景轻量点缀,由 LLM 硬约束/direct 子句/fallback 条件注入,none 时保持背景干净）。**维度冲突协调 `_cartoon_expression_for(combo)`**：各维度独立随机采样会产生自相矛盾组合——实测 3000 样本中 15.3% 出现「极简无嘴脸 face_style + 张嘴笑/腮红 expression」的矛盾指令。该函数在三路径（LLM combo_lines / direct 子句 / fallback 模板）统一取 expression：当 face_style≠expressive 且 expression 含 laughing/open-mouth/grin/smile/blushing 时，把 expression 降级为「仅用眼神与姿态传达同样情绪基调，不画嘴不画腮红」，与极简脸自洽；expressive 脸原样返回。协调后冲突降为 0。**这是「新维度必须与全体维度自由组合都不翻车」而非仅特定路径生效的保证机制。** **新增两个 app 名称文字维度**（取自 8 张卡通字体参考图，取代旧的「固定简洁 sans-serif、负向禁装饰字」硬约束，改由维度正向驱动）：`text_typography`（7 值 4 类：蓬松气泡字重复 3 份≈43%/圆润粗体无衬线/俏皮粗斜体展示字/复古圆手写体，均带描边不失可读性）、`text_backdrop`（6 值：none 重复 4 份≈67% 文字靠自身描边压场景 / 圆角贴纸胶囊徽章 / 底部页脚色带）。两维在三路径（LLM 硬约束 combo_lines + `_build_app_name_instruction` cartoon 分支 / direct combo 子句 + suffix）统一注入；text_backdrop=footer band 与 framing 的底部页脚色带语义一致不冲突，badge 与 band 可并存交由 LLM 协调。仍保留「拼写准确、清晰可读」底线。

**全量冲突审计（5000 样本，category 轮换 × combo 随机）**：系统扫描「维度×维度」「维度×类别」所有语义可能打架的对，区分真冲突与良性组合，只修真冲突：
- **真冲突（已修，三路径统一协调，各降为 0）**：
  1. face_style 极简 × expression 张嘴笑/腮红 → `_cartoon_expression_for`（见上）。
  2. **A 双气泡冗余**（9.1%）：chat_bubble_character 本体即气泡 × social_prop 又是气泡 → `_cartoon_social_prop_for` 把气泡道具降为 none。
  3. **D 双文字打架**（25.4%）：有 app_name 时气泡内 "Hi"/"Hello" 与底部品牌名两处文字并存伤可读性 → `_cartoon_social_prop_for` 剥掉气泡内 `saying "..."`（保留气泡造型）。
  4. **F 软体长动物耳**（2.3%）：ghost_blob/round_orb/cloud_puff 类别描述明写「no animal features」× decoration=rounded ears → `_cartoon_decoration_for` 降为 none。
  5. **H 空画面**（7.2%）：gesture/decoration/social_prop/ambient 四个「点缀」维度各约一半是 none，独立采样会撞出「四个全 none」，叠加极简脸剥嘴后画面只剩光秃秃主体（见 20260723_182133/logo_003 空脸云朵）→ `_cartoon_ambient_for(combo, category, app_name)` 在协调后判定四点缀全空时，从 4 个背景点缀里确定性回填一个（seed 派生、不引随机、不影响 combo 去重），有任一点缀则保持 none 不过满。
- **良性组合（判定为不矛盾，保留）**：B 双手比心×双主体（比心属同一角色）、C 手势×边角探出（探出露上半身，手在可见区）、E 星星本体×闪光 ambient（本就协调）、G 头饰×边角探出（同 C）。
- 两个协调函数 `_cartoon_social_prop_for(combo, category, app_name)` / `_cartoon_decoration_for(combo, category)` 同样在 LLM combo_lines / direct 子句 / fallback 三路径统一调用；direct 子句签名新增 `app_name` 形参。

**四肢按母题三档（取代旧的「全母题共用」）**：四肢规则原先只写在全母题共用的 `_CARTOON_SOCIAL_CAGE` 里，再加一句全局硬约束 `No full standing-body poses, no legs`，对 7 个母题一视同仁。四肢由两个 combo 维度触发——`framing` 抽中 2 个 full-body 值 → 双臂双腿；`gesture` ≠ none → 单只软手。问题是气泡 / 星星 / 云朵 / 圆球这些非动物母题也会被分到 full-body framing，长出双臂双腿甚至修长四肢。现改为 `_cartoon_limb_clause(category)` 按母题分三档，两路径（direct 子句尾部 / LLM 硬约束）统一注入：

| 档 | 母题 | 四肢约束 | framing |
|---|---|---|---|
| 1 · 无四肢 | `chat_bubble_character` | `No hands, no arms, no legs, no feet — it is a face on a bubble only.`（常量集合 `_NO_LIMB_CATEGORIES`） | **禁 full-body**：`_cartoon_framing_pool(category)` 从候选里剔除 2 个 full-body 值，只在剩余 3 个值里抽（双保险） |
| 2 · 短圆 nub 四肢 | `star_spark` / `cloud_puff` / `round_orb`（`_NUB_LIMB_CATEGORIES`） | 「若出现四肢，只许小短圆 nub 手/腿；绝不许修长、写实或正常比例四肢」 | 保留 full-body（四肢由 limb clause 锁成短圆） |
| 3 · 维持现状 | `chat_creature` / `magical_creature` | **返回空串**，沿用 cage 的手臂三态逻辑 | 完整候选池 |

关键设计点：
- 第 3 档返回空串而非某条约束，是为了**消除矛盾**——旧的全局 `no legs` 与 cage 的 full-body 分支（要求「头到脚双臂双腿」）本身打架。现在 llm 硬约束里那句「禁腿」只在第 1/2 档母题出现，第 3 档整行不注入。
- **母题必须先于 combo 确定**：`_assign_cartoon_combo(used_hashes, category=None)` 新增 `category` 形参，framing 走 `_cartoon_framing_pool(category)` 过滤。`cmd_generate` 的 cartoon 分支已按「先 `_pick_cartoon_subject()` 定母题 → 再采 combo」的顺序（依赖「子项加权先行」改造）。若顺序颠倒，过滤会静默失效（`category=None` → 用完整池）。
- **配套协调 `_cartoon_gesture_for(combo, category)`**：`gesture` 仍独立采样，实测约 **54%** 的 chat_bubble 组合会同时拿到「挥手的卡通软手」和「完全无手」两条矛盾指令。该函数把第 1 档母题的 gesture 降为 none，在 llm combo_lines / direct 子句 / `_cartoon_ambient_for` 的空画面判定三处统一调用（与 `_cartoon_social_prop_for` / `_cartoon_decoration_for` 同一套协调函数模式）。第 2 档的短圆 nub 手可正常做手势。

**cartoon 启用风格（styles.json）**：soft_3d（软3D泡泡,glossy 光泽）/ **soft_matte（柔和软陶,无描边+柔和内阴影+软陶膨胀哑光,对齐"毛绒/软陶质感"参考图)** / flat_vector（扁平矢量,粗描边）/ sticker（贴纸,白描边）/ cream_gradient（奶油渐变,pastel）。**描边与风格冲突协调 `_cartoon_separation_clause(style)`**：LLM 硬约束与 fallback 模板原本硬编码「Thick white outline stroke」，会与无描边风格（soft_matte）冲突。该函数按 style.keywords 是否含 `no outline`/`no stroke` 切换——无描边风格用「柔和投影分离,绝无描边」，描边风格沿用粗白描边；三路径（LLM 硬约束 / direct / fallback）统一调用。新增无描边风格只需在 keywords 写明 `no outline` 即自动生效。三者在 cage 与三路径中「非默认值才注入并覆盖默认基调」,默认值时保持现状不污染主流卡通风;三维同时命中新值≈1.6%,当偶发惊喜。**社交道具放行**：cartoon direct 模式末尾 suffix 与 LLM 硬约束不再一律禁止 chat bubbles/hearts，改为允许 social_prop 驱动的气泡/爱心，仅禁 app 名称文字。沿用 `_assign_combo` 一致的 hash 拼接去重 + 最多 200 次重试。fruit/beauty/word 仍共用通用 `_assign_combo`。**注意**：cartoon 在 direct 模式下是字符串丸拼、combo 无法主导出图，要让「combo 主导、base 只当灵感」的路线生效需走 `--mode llm`。

**cartoon 母题选择流程：子项加权先行（取代旧的风格先行）**。旧流程是「按 styles.json 的 weight 定风格 → 再用 `_pick_cartoon_category` 在兼容该风格的母题里**均匀随机**选母题」，结果「多 IP 母题」和「少 IP 母题」同概率——chat_creature 这种本该出很多角色的母题被压到和 chat_bubble_character 一样的份额。现改为母题先行：

1. `_CARTOON_SUBJECTS` 是母题选择的**单一事实源**：7 个母题各列显式子项（IP）清单，共 38 项——chat_creature 12（cat / bunny / bear / shiba dog / corgi / fox / penguin / hamster / red panda / baby chick / koala / otter）、magical_creature 10（baby unicorn / tiny dragon / little sprite / small phoenix / baby griffin / tiny pegasus / little fairy / mini yeti / small kitsune fox spirit / tiny axolotl spirit）、ghost_blob 4、star_spark 4、round_orb 2（ringed planet / crescent moon）、cloud_puff 3、chat_bubble_character 3。
2. `_pick_cartoon_subject()` 从摊平的 `(母题, 子项)` 池 `_CARTOON_SUBJECT_POOL` **等概率抽一条子项**，抽中的子项决定母题。因此**母题概率 = 该母题子项数 / 38**（chat_creature ≈32%、magical_creature ≈26%，两者合占 ~58%；chat_bubble_character ≈8%），不额外加权：想调某母题份额就增删它的子项。
3. `_pick_compatible_style(category, styles)` 再从**该母题兼容的已启用风格**里（沿用 `_CARTOON_CATEGORY_STYLES` 白名单）均匀随机选风格，覆盖 `meta["style"]`。

抽中的子项英文经 **direct**（`_build_direct_combo_clause` cartoon 分支拼 `Subject: a/an {subject}.`）与 **llm**（Step 2 「Invent a brand-new {subject} character of this type — the subject is mandatory」）**双路径**注入，`build_prompt_task` 透传 `meta["cartoon_subject"]`。这既让「一批全是猫」从源头分散（不再只靠 `_detect_cartoon_subject` 的批内计数缓解），也让 LLM 明确该画哪个 IP。⚠️ **副作用（符合设计意图）**：cartoon 主题下 styles.json 的 `weight` 预分配不再生效（预分配代码保留给其它主题），风格整体分布不再是全局均匀，而由「母题份额 × 母题兼容风格集」共同决定——这是「母题先行」的必然结果。`_pick_cartoon_category` 已随之删除。

beauty 主题为**双类型分流**（仿 fruit 双分支）：**anime 类型**（漫画/动漫风插画）走 `_BEAUTY_ANIME_VARIATION_MATRIX` + `_BEAUTY_ANIME_RULES`，明确要求「画出来的插画、非写实照片」，`art_treatment` 维度动漫/漫画占 5/7、写实（airbrushed / digital painting）降权各 1 份；**silhouette 类型**（纯逆光剪影）走 `_BEAUTY_SIL_VARIATION_MATRIX`（去掉 outfit/face_angle/art_treatment，因剪影无布料无五官） + `_BEAUTY_SIL_RULES`（单一暗色块、无五官无布料、靠轮廓+描边光成形）。规则与矩阵由 `_beauty_rules_for(category)` / `_beauty_matrix_for(category)` 按 category 分派，未知类别回退 anime。剪影质量约束由 `_beauty_quality_rules_for` 返回无布料版（`_BEAUTY_SIL_QUALITY_RULE`），避免与 anime 的 `_BEAUTY_CLOTH_RULE`（要求真实布料）自相矛盾。anime 额外保留 `face_angle`、`accessory`、`art_treatment`、`framing` 等**高感知度维度**解决人物同质撞款。两类型 `_BEAUTY_CATEGORY_ROTATION = ["anime","silhouette"]` 50/50 轮换，与 fruit 同样 **category 先于 combo 确定**（剪影矩阵与 anime 矩阵字段不同，必须先定类型才能选矩阵）。

**产品文档定制数据流（beauty / cartoon，direct / llm 两条 prompt 路径均生效）**：新表 F 列可填飞书 docx/wiki 链接，让 logo 按 App 的实际产品主题定制道具/氛围/背景色。**cartoon 主题走同一条「读文档 + 提炼摘要 + 双路径注入」管线**（`cmd_generate` 的读文档块条件为 `theme in ("beauty", "cartoon")`，`_summarize_product_doc` 按 theme 分流提炼措辞：beauty 面向美女主体、cartoon 面向卡通吉祥物「无真人」，道具改为吉祥物可手持或融入场景的元素），拿到的 `meta["product_theme"]` 与 beauty 同源，注入措辞改为「吉祥物手持道具 / 母题织入场景为环境元素 + 引导氛围与背景色，同时保持吉祥物为温暖友好的社交聊天焦点」。端到端链路：

```
飞书新表 F 列「产品文档」URL
    ↓ feishu_sync2.read_all_rows() / get_pending_app_rows()（读入 product_doc 字段）
    ↓ logo_workflow.cmd_batch()：name_rows 项带上 "product_doc"
    ↓ cmd_generate() name_rows 分配段：meta["product_doc"] 透传
    ↓ mode 分支之前统一处理（direct/llm 共用，在 session 落盘后、生成循环前）：
      theme in ("beauty", "cartoon") 时遍历 assignments
      · product_doc 为空 → product_theme 为空，保留该行走通用生成
      · product_doc 非空 → _summarize_product_doc(url, cache, theme)
        → feishu_sync2.read_doc_content(url) 取正文（docx raw_content / wiki→docx 两路径）
        → _call_llm_text 提炼一行英文摘要「theme: ...; suggested prop: ...; mood: ...」
        → 成功 → 存 meta["product_theme"]（同 URL 复用缓存），保留该行
        → 取不到正文 / 提炼失败 → **剔除该行，不生成**（避免产出与产品不符的图）
    ↓ 注入分两条路径（beauty / cartoon 均已接线，措辞各自分流）：
      · direct：product_theme 非空 → 构造 product_clause（主题道具/氛围/背景色强约束），
        拼接 base + combo_clause + neg + product_clause + divergence + suffix
        （beauty 分支 = 道具进她手里/周围；cartoon 分支 = 吉祥物手持或母题织入场景）
      · llm：product_theme 透传进 _build_logo_prompt，beauty / cartoon 各自分支拼
        `product_section`「## Product theme」创作方向段（方案A：让 LLM 理解并自然融入，
        非硬拼），且两主题的 llm_prompt 字符串都引用了 `{product_section}` 占位
        （位置：`{ref_section}` 之后、app_name 指令之前），随 Step3 后一并喂给 LLM
```

> ⚠️ 新增主题的 prompt 注入定制**必须 direct + llm 两条路径同时接线**，且 llm 侧除了
> 填充 `product_section` 变量外还要在该主题的 `llm_prompt` 字符串里插入
> `{product_section}` 占位——否则 `--mode llm` 会静默回退到通用逻辑、无任何报错
> （beauty 曾踩过此坑）。

**产品文档读取失败的处理差异（重要）**：F 列**留空** → 走通用生成（与未接入前一致）；F 列**填了链接但取不到正文/提炼失败** → 该行被剔除、不生成（`logo_workflow.py` beauty 产品文档段构造 `kept` 列表过滤 assignments），日志打印 `⚠️ N 张因产品文档读取失败被跳过`。设计意图：既然人工指定了要贴合产品，就不接受"读不到时静默产出通用图"。失败具体原因（API code/msg、正文为空、URL 无法识别、wiki 非 docx 等）由 `feishu_sync2.read_doc_content` 通过 `logger.warning` 写入 `logs/bot_*.log`。此处理对 beauty / cartoon 两主题一致；fruit/word/flat_social 分支不受影响。依赖飞书开放平台文档读权限（`docx:document:readonly`、`wiki:wiki:readonly`）。

**维度打架 → 自然姿势协调 `_BEAUTY_NATURAL_COHERENCE`**：beauty 的 combo 各维度（pose / framing / accessory / 产品道具）都以「MUST follow / non-negotiable / strong constraint」最强措辞下发，生图模型会逐条字面硬凑，产出真人不会摆的别扭姿势——实测 case（20260724_111859）combo 撞出「energetic dancing **full-body** pose」×「**close-up** face-and-neckline framing」×产品主题「展示美甲」×硬约束「双手为空」，LLM 折中成「回头 + 双手举脸旁摊开十指亮甲」的做作姿势。修复不软化任何单维约束（保多样性），而是**新增一条凌驾于逐条拼接之上的元规则**：把维度当「意图」协调成自然连贯姿势、framing 与 pose 冲突时以 framing 为准（特写用上半身/肩颈表达 pose 能量）、手自然融入不为展示指甲/道具刻意举手、优先自然可信而非字面满足每个维度。**direct / llm 两路径统一注入**（direct 在 beauty `neg` 段尾追加，llm 作为 Hard constraints 一条），因两路径最终都喂给生图模型、都会遇到维度打架。

fruit 主题为**双分支调性**：**暗示分支**（rear_lobes / glossy_cleft / juicy_splash / paired_glossy / curved_form / dewy_closeup 共 6 类）靠造型、光泽、湿润隐喻传递成熟挑逗感，绝不拟人化，注入 `_FRUIT_SENSUAL_RULES`，走 `_FRUIT_VARIATION_MATRIX`；**潮酷分支**（`cool_mascot` 带态度的水果吉祥物 / `sparkle_pop` 干净水果 + ✨闪点描边卡通）共用 `_FRUIT_PLAYFUL_VARIATION_MATRIX`（其 surface_detail / lighting_style 不含湿润性感词），分别注入 `_FRUIT_MASCOT_RULES` / `_FRUIT_POP_RULES`。规则与矩阵由 `_fruit_rules_for(category)` / `_fruit_matrix_for(category)` 按 category 分派，未知类别回退暗示分支（向后兼容）。因两分支约束互斥（暗示分支硬禁墨镜/拟人，潮酷分支允许），fruit 生成循环内 **category 必须先于 combo 确定**，再据此选矩阵——这是 fruit 专用时序，其余主题仍用主题级单一矩阵。

核心函数：`_get_theme_config(theme)` 返回主题配置，`_assign_combo(used_hashes, variation_matrix)` 从矩阵采样去重组合（cartoon 改用色系协调采样 `_assign_cartoon_combo`，见上文）。

**base_prompt 同批去重**：`cmd_generate` 内的 `_pick_base_prompt()` 维护本批 `_used_base_prompts` 集合，在目标类别内优先返回未用过的参考词，整个类别用尽后才降级允许重复。该机制对所有主题通用，避免一批内反复参考同一段 base_prompt 导致 LLM 输出趋同。**cartoon 批内主体分散**：cartoon 词库主体严重偏科（cat 约占 45%），direct 模式又照抄 base 主体，一批容易全是猫。`_pick_base_prompt` 在 cartoon 主题下额外维护 `_subject_counts`，同类别内优先选本批出现次数最少的主体（用 `_detect_cartoon_subject` 检测），从源头分散主体、减少撞款。

**direct 模式样例名替换（全主题）**：direct 模式把 base_prompt 原样拼进成品（不走 LLM 重写）。参考词库散文里硬编码了样例品牌名（"A modern app logo for BakeX ... The brand name 'BakeX' is rendered in a bold font"），会与真实 app_name 双名并存被焼き込み。`cmd_generate` direct 循环对**所有主题**调用 `_replace_sample_brand_name`（识别 "app logo for X" / "brand name 'X'" / word 的 "wordmark logo for 'X'" 等句式，过滤 "a brand" 泛称与冠词，alnum 边界整词替换），把样例名整体换成真实 app_name。旧的仅 word 生效的 `_replace_word_reference_name` 已废弃，委托到新函数。**direct 正向多样化（cartoon）**：cartoon direct prompt 追加一句正向指令，让 base 描述只作构图/风格灵感、由 combo 的 Shape/Color/Expression 等维度主导出区别于参考主体的原创吉祥物，缓解成品与 base 过于相似。

logo_workflow.py approve --session xxx
    ↓
标记 session.json 中的 approved 字段
    ↓
优质 prompt 写入 output/good_prompts_{theme}.json
    ↓
动态反馈词库 logo_workflow/{theme}/feedback_library.json 更新

logo_workflow.py splash generate --session xxx
    ↓
读取已 approved 的 LOGO 文件
    ↓
_build_splash_prompt()  →  LLM 生成背景 prompt（含 AI 画入的 "Welcome" 艺术字）
    ↓
ImageGenerator 并发生背景（openai_images_edits，参考图 = LOGO 仅取色）
    ↓
_composite_logo_on_splash()  →  LOGO 加圆角+投影合成到背景（中心偏上）
    ↓
结果写入 output/splash_sessions/{session_id}/splash_session.json
```

### Google Play 上架图生成流程

```
store_listing_workflow.py generate
    ↓
收集 N 张截图（N ≥ 1） + 可选 APP 图标 → 复制到 session input/
    ↓
StyleAnalyzer 分析截图整体视觉风格 → style_summary
    ↓
LLM 一次生成 4 条 slogan + 1 条 headline（失败降级静态文案）
    ↓
_assign_dimensions()：N ≤ 8 时 layout 互不相同；N > 8 按整组循环，每组内尽量不重复 + 优先选 used_combinations 之外的组合
    ↓
ImageGenerator 并发生图（openai_images_edits，参考图 = 截图）
    × N 张上架图（1080×1920，固定 _DEVICE_MODEL 机模 + _NO_GOOGLE_CLAUSE 禁令）
    ↓
ImageGenerator 串行生图（参考图 = [icon?] + N 张截图）
    × 1 张商店图（1024×500，强制禁止 Google 标志）
    ↓
新组合写入 output/store_listing_sessions/used_combinations.json
    ↓
session.json 落盘 → output/store_listing_sessions/{session_id}/

store_listing_workflow.py approve --session xxx --listing-ids 1,3 [--feature-approved]
    ↓
标记 session.json approved 字段
    ↓
prompt 写入 store_listing/feedback_library.json（按 layout 分类）
    ↓
同 layout approved ≥ 5 条 → LLM 蒸馏 → distilled_hint 回写 layouts.json
```

---

## 关键数据文件结构

### session.json（LOGO 会话）

```json
{
  "session_id": "20260521_120000",
  "created_at": "2026-05-21T12:00:00",
  "provider": "openai_images",
  "mode": "llm",
  "logos": [
    {
      "id": "logo_001",
      "file": "logo_001.png",
      "style_id": "flat_minimal",
      "style_name": "扁平简约",
      "prompt": "...",
      "approved": false,
      "note": ""
    }
  ]
}
```

**产品文档定制字段（可选，beauty / cartoon 且 F 列填了文档时写入）**：`logos[]` 与 `prompts_pending[]` 的记录会额外带上 `product_doc`（原始飞书文档 URL，仅 `logos[]`）与 `product_theme`（`_summarize_product_doc` 提炼的一行英文主题摘要），便于事后核对「这张图按什么产品主题生成」。空值不写，其它主题 / 无文档的行不受影响。

### splash_session.json（启动图会话）

```json
{
  "session_id": "20260521_120000",
  "provider": "openai_images_edits",
  "splashes": [
    {
      "id": "sp_001_logo_003",
      "file": "splash_001_logo_003.png",
      "logo_id": "logo_003",
      "variant": "v_gradient",
      "prompt": "...",
      "approved": false
    }
  ]
}
```

### styles.json

每个主题独立的风格配置文件。

```json
[
  {
    "id": "flat_minimal",
    "name": "扁平简约",
    "keywords": "flat design, minimal, clean lines, solid colors",
    "enabled": true,
    "weight": 1,
    "distilled_splash_hint": "..."
  }
]
```

**字段说明**:
- `weight`(可选,缺省 1):生成时该**风格**(styles.json 里的 `id`，如 flat_illustration / line_art_beauty)被分配到的张数权重。例如 beauty 主题把 `flat_illustration`、`line_art_beauty` 设 `weight: 5` 多出图。注意：风格(渲染笔触)与 beauty 的 **anime/silhouette 类型**(画面构成)是正交两层——剪影偏好由类型轮换控制(50/50)，不再靠风格 weight。其它主题未设 weight 时全为 1,等同均匀分配。**cartoon 主题不吃 weight**：它走「子项加权先行」（`_pick_cartoon_subject` → `_pick_compatible_style`），风格由母题兼容白名单决定，要调份额请增删 `_CARTOON_SUBJECTS` 的子项。

### store_listing session.json（Google Play 上架图会话）

```json
{
  "session_id": "20260601_120000",
  "created_at": "2026-06-01T12:00:00",
  "app_name": "ChatApp",
  "app_icon_file": "icon.png",
  "provider": "openai_images_edits",
  "device_model": "Samsung Galaxy S25 Ultra",
  "style_summary": "<StyleAnalyzer 提取的风格描述>",
  "headline": "Connect that feels real.",
  "listings": [
    {
      "id": "listing_001",
      "file": "listing_001.png",
      "screenshot_file": "screenshot_1.png",
      "layout_id": "centered_full",
      "background_id": "gradient_aurora",
      "light_id": "soft_glow",
      "decoration_id": "floating_bubbles",
      "combo_key": "centered_full|gradient_aurora|soft_glow|floating_bubbles",
      "slogan": "Find your circle.",
      "prompt": "...",
      "approved": false,
      "note": ""
    }
  ],
  "feature_graphic": {
    "id": "feature_001",
    "file": "feature_graphic.png",
    "feature_layout_id": "hybrid_split",
    "background_id": "gradient_aurora",
    "light_id": "soft_glow",
    "headline": "Connect that feels real.",
    "prompt": "...",
    "approved": false,
    "note": ""
  }
}
```
