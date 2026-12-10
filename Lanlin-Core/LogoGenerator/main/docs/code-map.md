# 代码地图

> **用途**：符号 → `file:line` 精准索引，供快速跳转，避免全文件扫描。
> **职责说明**见 [architecture.md](architecture.md)，本文件只负责"在哪一行"。
>
> **维护规则**：增删函数/类，或行号因大改动而漂移时，同步更新本文件。
> 行号用 `grep -nE '^(class |def |    def |@dataclass)'` 抽取，**不要凭记忆估算**。
> 最后核对：2026-06-10（行号经 `grep` 全量验证）。

## 文件规模总览（真实行数）

| 文件 | 行数 | 角色 |
|------|------|------|
| `logo_workflow.py` | 3643 | LOGO 批量生成 CLI（最大文件） |
| `store_listing_workflow.py` | 1543 | 上架图 CLI |
| `core/feishu_bot.py` | 1239 | 飞书机器人 |
| `beauty_workflow.py` | 587 | 美女主题独立工作流 CLI |
| `scripts/analyze_logos.py` | 450 | 离线参考图分析工具 |
| `core/workflow.py` | 426 | StyleWorkflow 编排 |
| `core/image_generator.py` | 269 | 生图入口 + 尺寸后处理 + 备用供应商自动切换 |
| `feishu_sync.py` | 242 | 飞书表格 DAO（旧表） |
| `feishu_sync2.py` | 348 | 飞书表格 DAO（新表2.0，含主题列 + 产品文档列 + splash 列 J–M） |
| `config/settings.py` | 287 | 全局配置 |
| `core/providers/responses_provider.py` | 232 | responses 供应商 |
| `core/auto_refresh.py` | 212 | 浏览器自动刷新 |
| `core/app_scene_generator.py` | 175 | APP 场景生成 |
| `core/providers/openai_official_provider.py` | 172 | 直连官方供应商 |
| `core/providers/factory.py` | 162 | 供应商注册表 |
| `core/providers/gemini_provider.py` | 321 | gemini 供应商（Vertex AI 原生） |
| `core/providers/openai_images_edits_provider.py` | 113 | edits 供应商 |
| `core/providers/openai_images_provider.py` | 105 | images 供应商 |
| `core/style_analyzer.py` | 93 | 风格分析 |
| 其余 | <50 | base/contracts/http_utils/logger/main/refresh 等 |

---

## 入口层

### main.py
| 行 | 符号 |
|----|------|
| 28 | `main()` — 启动 FeishuBot 长连接 |

### refresh.py
| 行 | 符号 |
|----|------|
| 24 | `main()` |

---

## logo_workflow.py（3643 行）

### 路径 / 词库辅助
| 行 | 符号 |
|----|------|
| 81 | `_theme_paths(theme)` |
| 94 | `_infer_category(style_keywords, prompt)` — 关键词→类别（含 cloud_puff: cloud character/cloud puff/fluffy cloud 等；magical_creature: unicorn/dragon/sprite/fairy/winged 等；round_orb: planet/moon/orb/sphere/celestial 等） |
| 114 | `_load_prompt_library(...)` |
| 124 | `_load_feedback_library(...)` |
| 134 | `_sample_library_prompts(...)` |
| 161 | `_sample_dimensions(...)` |
| 173 | `_collect_entries(lib)`（嵌套于 `_sample_dimensions`） |
| 283 | `_append_to_feedback_library(...)` |
| 322 | `_load_splash_feedback_library(...)` |
| 332 | `_append_to_splash_feedback_library(...)` |
| 230 | `_SAMPLE_BRAND_NAME_PATTERNS` / `_SAMPLE_BRAND_NAME_STOPWORDS` — 样例品牌名句式与泛称/冠词过滤集 |
| 248 | `_replace_sample_brand_name(base_prompt, app_name, theme)` — **全主题** direct：把 base_prompt 里硬编码的样例品牌名（"app logo for X" / "brand name 'X'" / word 的 "wordmark logo for 'X'" 等）整词换成真实 app_name，消除双名冲突（修 logo_006 焼き込み BakeX 的 bug） |
| 276 | `_replace_word_reference_name(base_prompt, app_name)` — **[已废弃]** 旧版仅 word，现委托到 `_replace_sample_brand_name` |
| 369 | `_load_json(path, default)` |
| 376 | `_save_json(path, data)` |
| 382 | `LLMGenerationError` / `_call_llm_text(prompt, max_tokens=2000, max_retries=3)` — 可重试错误（超时/网络/429/5xx/空正文/**finish_reason=length 截断**）指数退避重试(1s/2s/4s)，不可重试(无 key/其它 4xx)立即返回 None；全败返回 None。**截断检测**：正文非空但 finish_reason=length（reasoning 模型 thinking token 吃预算致输出砍半、丢失结尾 app name 指令）当作失败重试，不返回半截 prompt |
| 453 | `_summarize_product_doc(url, _cache, theme="beauty")` — **beauty / cartoon 产品文档定制**：调 `feishu_sync2.read_doc_content(url)` 取正文，`_call_llm_text` 提炼一行英文摘要（`theme: ...; suggested prop: ...; mood: ...`）；提炼措辞按 theme 分流（beauty=美女主体+她手持/环绕的道具；cartoon=卡通吉祥物主体（无真人）+它手持/融入场景的元素），三段分号结构与一行输出格式共用。空 URL / 缓存命中 / LLM 失败安全短路，结果写 `_cache` 复用 |

### 主题变体矩阵 + prompt 构建
| 行 | 符号 |
|----|------|
| 453 | `_summarize_product_doc(url, _cache, theme="beauty")` — **beauty / cartoon 产品文档定制**：调 `feishu_sync2.read_doc_content(url)` 取正文，`_call_llm_text` 提炼一行英文摘要（`theme: ...; suggested prop: ...; mood: ...`）；提炼措辞按 theme 分流（beauty=美女主体；cartoon=卡通吉祥物主体，无真人），空 URL / 缓存命中 / LLM 失败安全短路，结果写 `_cache` 复用 |
| 529 | `_CARTOON_SUBJECT_KEYWORDS` — cartoon 主体关键词表，供批内主体分散 |
| 538 | `_detect_cartoon_subject(prompt)` — 从 base_prompt 检测主体（cat/squirrel/... 或 "_other"） |
| 555 | `_CARTOON_SOCIAL_CAGE` — cartoon 共享社交感笼子常量（大头特写/渐变；**五官随 Facial expression 值变化、不同表情必须画出明显不同的眼/嘴/腮红,不再固定大眼腮红开口笑**；composition/framing/face_style 三维度值可覆盖；**手臂三态：full-body framing→画全身双臂双腿(chibi 软四肢无指);否则 gesture≠none→单只软手;两者都无→完全不画手臂** + avoid 冷门动物/怪物/几何/人脸/写实人手/头饰/冷淡狡黠攻击性表情） |
| 582 | `_CARTOON_CATEGORY_DESCS` — 社交感 IP 七类框：chat_creature/**magical_creature（神话软萌生物:独角兽/小龙/小精灵,圆胖软体+1~2 个小魔法特征如独角/小耳/小翅,非写实神兽）**/ghost_blob/**chat_bubble_character（扁平 2D 矢量,简化五官,禁大亮眼/立体）**/star_spark/**cloud_puff（拟人蓬松云朵,圆胖扇贝边软体,无动物特征,剪影完整不飘散）**/**round_orb（光滑完整圆球,NOT ghost/mochi）**，各 desc 尾部拼 `_CARTOON_SOCIAL_CAGE` |
| 632 | `_CARTOON_CATEGORY_ROTATION` — 七类轮换表 |
| 638 | `_CARTOON_CATEGORY_STYLES` — **母题×风格白名单（单一事实源）**：每母题只配调性合的风格（chat_bubble→仅 flat_vector/sticker；round_orb→soft_3d/cream_gradient；ghost_blob→立体+sticker；chat_creature→全部；magical_creature/cloud_puff→全部启用风格(soft_3d/flat_vector/sticker/cream_gradient)；star_spark→扁平/贴纸/柔渐变），杜绝弱母题×错风格 |
| 659 | `_CARTOON_SUBJECTS` — **母题→子项(IP)清单，母题选择的单一事实源**：共 38 项，chat_creature 12（cat/bunny/bear/shiba dog/corgi/fox/penguin/hamster/red panda/baby chick/koala/otter）/ magical_creature 10（baby unicorn/tiny dragon/little sprite/small phoenix/baby griffin/tiny pegasus/little fairy/mini yeti/small kitsune fox spirit/tiny axolotl spirit）/ ghost_blob 4 / star_spark 4 / round_orb 2（ringed planet/crescent moon）/ cloud_puff 3 / chat_bubble_character 3。母题概率 = 子项数占比（chat_creature ≈32%、magical_creature ≈26%），「多 IP 母题」自然占更多张数 |
| 717 | `_CARTOON_SUBJECT_POOL` — 摊平的 `(母题, 子项)` 池，每子项一条、等概率抽取，无需额外权重 |
| 722 | `_pick_cartoon_subject() -> (category, subject_en)` — 从 `_CARTOON_SUBJECT_POOL` 等概率抽一条；**取代旧 `_pick_cartoon_category`（风格先行、母题均匀随机）**，改为子项加权先行，抽中子项英文写进 direct / llm 双路径 prompt，防「一批全是猫」 |
| 734 | `_pick_compatible_style(category, styles)` — 母题先行：从启用风格里按 `_CARTOON_CATEGORY_STYLES` 白名单筛兼容风格均匀随机选，无兼容时回退整表随机。**副作用（符合意图）**：风格整体分布不再全局均匀，由母题兼容性决定 |
| 743 | `_CARTOON_VARIATION_MATRIX` — cartoon 变体矩阵 13 维（**shape 已移除：身体轮廓交母题描述+LLM，旧全局随机 shape 会与母题固有剪影打架致「形状奇怪」**）：color_temp/main_color/expression/background/decoration/**gesture（含 6 份 none≈50%,非 none 均单手卡通软手）/social_prop/composition（single≈80%+双主体）/framing（8值:满画面大头特写重复4份≈50%+边角留白2值(大IP从顶/侧角探出+底部页脚色块托 app name,其一带~45°斜切)+**全身动态2值(整只chibi头到脚出镜、双臂/双翅张开跳跃打招呼,补齐「全身活泼欢迎」)**）/face_style（expressive≈75%+极简性冷淡）/ambient（none≈55%+星点/闪光/bokeh）/text_typography（app名字体4类:气泡字≈43%/圆润粗体/俏皮斜体/复古手写,取自8张卡通字体参考图）/text_backdrop（文字衬底:none≈67%/贴纸胶囊徽章/页脚色带）** |
| 923 | `_FLAT_SOCIAL_CAGE` — flat_social 独立笼子常量（扁平 2D vector brand-mark / 极简五官 dot·vertical-slit·squint-arc,禁大亮眼高光/腮红/3D 体积厚涂 / 实底或单向渐变背景,禁多色高饱和渐变 / 允许气泡尾与短 "Hi" 字 / 禁写实人手），与 cartoon 暖萌调性区隔 |
| 937 | `_FLAT_SOCIAL_CATEGORY_DESCS` — flat_social 4 母题框：bubble_face（对话气泡拟人）/ blob_face（圆胖 blob 软体）/ orbit_ball（圆球+轨道环）/ dual_bubble（双气泡陪伴），键与词库 `categories` 一致，各 desc 尾拼 `_FLAT_SOCIAL_CAGE` |
| 960 | `_FLAT_SOCIAL_CATEGORY_ROTATION` — 4 母题轮换表 `["bubble_face","blob_face","orbit_ball","dual_bubble"]` |
| 962 | `_FLAT_SOCIAL_VARIATION_MATRIX` — flat_social 变体矩阵（main_color/bg_style/eye_style/bubble_tail/composition/text_typography/text_backdrop），走通用 `_assign_combo`（非 cartoon 协调采样） |
| 1333 | `_beauty_branch(category)` → "anime" / "silhouette" |
| 1338 | `_beauty_matrix_for(category)` → 按分支返回 anime/silhouette 矩阵 |
| 1344 | `_beauty_rules_for(category)` → 按分支返回 anime/silhouette 渲染规则 |
| 1350 | `_beauty_quality_rules_for(category, combo)` → silhouette 用无布料质量约束 |
| 1602 | `_fruit_branch(category)` → "playful" / "suggestive" |
| 1607 | `_fruit_rules_for(category)` → 按类别返回 sensual/mascot/pop 规则 |
| 1615 | `_fruit_matrix_for(category)` → 按分支返回 sensual/playful 矩阵 |
| 1619 | `_WORD_CATEGORY_DESCS` — **word 主题全为 kawaii 泡泡风**，6 个圆润子风格：chunky_bubble（胖气球体）/puffy_sticker（贴纸鼓包）/squishy_soft（软糖挤压）/balloon_round（圆气球）/jelly_glossy（果冻高光）/marker_handdrawn（手写马克笔）。target_category 无论抽到哪个都是泡泡风变体，从源头堵死带偏电竞/科技/几何 |
| 1646 | `_WORD_CATEGORY_ROTATION` — 6 类轮换表（全 kawaii 子风格） |
| 1648 | `_WORD_VARIATION_MATRIX` — word kawaii 变体矩阵 **8 维**：letter_style（8 个：全圆胖系胖气球/圆角/软糖/手写/球形）/ **outline_system（8 个：图一最醒目特征，三层描边「白+黑+彩色底」重复 3 次提权 ≈40% / 双层黑描边+白内发光 / 彩色描边+白底 / 柔和双层 / 无描边仅 1 份 ≈12%）** / letter_treatment（6 个：大写/小写圆润/混排跳动/紧凑字距挤一起/字母重叠/不规则基线，**删斜体**）/ color_fill（12 个：全糖果色/渐变，删透明/金属）/ effect_style（6 个：糖果光泽/贴纸内阴影/渐变叠加/柔光晕/粉彩哑光/糖霜质感，**删 3D 挤出**）/ composition（4 个：居中对称/左对齐/轻微偏移/紧凑贴边）/ **decorative_accent**（11 个：装饰为主 ≈82%——爱心/星星各重复 2 次 + 字母 O 内嵌爱心/O 变眼睛/气泡水滴/彩虹弧/花叶 + 2 份 no decorative 留白 ≈18%）/ background_style（10 个：**统一模式=糖果渐变打底 + 一层克制装饰**（稀疏 sparkles/bokeh 光斑/云朵/软气泡/波浪缎带/星星/弧形），装饰稀疏、低对比、偏边缘，中心留给文字——既有层次又不像早期 starburst/radial burst 满屏发散抢戏） |
| 1737 | `_get_theme_config(theme)` → (category, matrix, ...)，**含 `flat_social` 分支**（返回 `_FLAT_SOCIAL_*` 三元组） |
| 1751 | `_assign_combo(used_hashes, variation_matrix)` — 通用采样去重（fruit/beauty/word/**flat_social**） |
| 1775 | `_CARTOON_COLOR_FAMILIES` / `_CARTOON_COLOR_FAMILY_ROTATION`（1842）— cartoon 五色系候选 + 暖色提权轮换表 |
| 1849 | `_cartoon_framing_pool(category)` — **按母题过滤 framing 候选**：full-body 取景值文本强制「头到脚 + 双臂张开 + 双腿蹬地」，只适合有自然身体的第 3 档生物母题；第 1 档（`_NO_LIMB_CATEGORIES`）**与第 2 档（`_NUB_LIMB_CATEGORIES`，星星/云/星球等几何抽象体）都剔除 2 个 full-body 取景值**（否则会给无身体母题强制长出四肢，如五角星长胳膊腿——limb clause 的「短圆 nub」是条件句压不过 full-body 强制句），过滤后为空则回退整池；第 3 档生物（chat_creature / magical_creature）用完整池含 full-body |
| 1863 | `_assign_cartoon_combo(used_hashes, category=None)` — cartoon 专属协调采样：先抽 color_family 再同系选 main_color/color_temp/background 防撞色，expression/decoration/gesture/social_prop/composition/face_style/ambient/text_typography/text_backdrop 独立抽（shape 维度已移除）；**framing 走 `_cartoon_framing_pool(category)` 按母题过滤**——故 category 必须先于 combo 确定（cmd_generate cartoon 分支已先定母题再采 combo） |
| 1906 | `_CARTOON_EXPRESSION_DETAIL` — expression→具象五官映射（11 值各定明确、互相区分的眼/嘴/腮红：winking 单眼闭 / surprised 瞪圆眼小圆嘴 / warm welcoming 闭口不露齿 / laughing 眯眼大张嘴 / confident beaming / delighted sparkling / gleeful cheering / hopeful bright-eyed / radiant proud 等乐观向上表情），防「不同表情都画成同一张大眼腮红开口笑脸」 |
| 1958 | `_cartoon_expression_for(combo)` — expressive 脸返回 `_CARTOON_EXPRESSION_DETAIL` 具象描述；极简脸下把含张嘴/腮红的 expression 降级为「仅用眼神传情」。两路径（llm+direct）统一调用 |
| 1985 | `_cartoon_social_prop_for(combo, category, app_name)` — 冲突协调：chat_bubble 类别去掉冗余气泡道具(A)；有 app_name 时剥掉气泡内 `saying "..."` 文字避免双文字(D)。两路径（llm+direct）统一调用 |
| 2005 | `_cartoon_decoration_for(combo, category)` — 冲突协调：ghost_blob/round_orb/cloud_puff（无动物特征）去掉 rounded ears(F)。两路径（llm+direct）统一调用 |
| 2029 | `_cartoon_gesture_for(combo, category)` — 冲突协调：第 1 档无四肢母题（`_NO_LIMB_CATEGORIES`）的 gesture 降为 none。gesture 独立采样时实测约 **54%** 的 chat_bubble 组合会同时出现「挥手的卡通软手」与「完全无手」两条矛盾指令；第 2 档短圆 nub 手可正常做手势。三处消费点（llm combo_lines / direct 子句 / `_cartoon_ambient_for` 的空画面判定）统一调用 |
| 2042 | `_cartoon_ambient_for(combo, category, app_name)` / `_CARTOON_AMBIENT_FALLBACKS`(2021) — **空画面保底**：ambient=none 且协调后 gesture/decoration/social_prop 也全 none 时（实测 7.2% 会撞此「四点缀全空」→ 光秃秃空画面），从 4 个背景点缀里**确定性**挑一个回填（seed=main_color+expression+background，不引随机、不影响 combo 去重）；有任一点缀或 ambient 已有值则保持原样。gesture 取协调后的值（`_cartoon_gesture_for`）。两路径（llm+direct）统一调用 |
| 2066 | `_FLAT_FACE_CATEGORIES` / `_cartoon_flat_face_clause(category)`（2069）— chat_bubble 扁平脸覆盖：强制扁平 2D 简化五官,禁大亮眼高光/立体渲染,压过 social cage 默认。两路径（llm 硬约束/direct）统一注入 |
| 2092 | `_NO_LIMB_CATEGORIES`（`{chat_bubble_character}`）/ `_NUB_LIMB_CATEGORIES`（2093，`{star_spark, cloud_puff, round_orb}`）/ `_cartoon_limb_clause(category)`（2096）— **四肢按母题三档**（取代旧的「全母题共用 cage 四肢规则 + 一句全局 `No full standing-body poses, no legs` 硬约束」）：① 第 1 档 chat_bubble → 「No hands, no arms, no legs, no feet — 只是气泡上的一张脸」，并由 `_cartoon_framing_pool` 禁分到 full-body framing（双保险）；② 第 2 档 star_spark/cloud_puff/round_orb（几何抽象体，无自然身体）→ 「只许小短圆 nub 四肢，禁修长/写实/正常比例四肢」，**且由 `_cartoon_framing_pool` 禁分到 full-body framing**（与第 1 档并列剔除——否则五角星等会被「头到脚 + 双臂双腿蹬地」强制长出四肢，nub 条件句压不过 full-body 强制句）；③ 第 3 档 chat_creature/magical_creature → **返回空串**沿用 cage 现有逻辑（关键：对它们不能无条件说 no legs，否则与 full-body framing 打架）。两路径（llm 硬约束/direct 子句）统一注入 |
| 2114 | `_cartoon_separation_clause(style)` — 按 style.keywords 含 no outline/no stroke 切换角色-背景分离方式（无描边风格用柔和投影 / 否则粗白描边），两路径（llm+direct）统一调用，解决 soft_matte 与硬编码白描边冲突 |
| 2130 | `_build_direct_combo_clause(style, combo, theme, category=None, app_name=None, cartoon_subject=None)` — **含 `flat_social` 分支**（Main color/Background/Eye style/Bubble tail/Composition/Text typography/Text backdrop 全扁平约束）；**cartoon 分支首位拼 `Subject: a/an {cartoon_subject}.`**（子项来自 `_pick_cartoon_subject`，写死主体防 direct 照抄 base 主体），为空则不拼；**尾部拼 `_cartoon_flat_face_clause` + `_cartoon_limb_clause`**（四肢分档） |
| 2186 | ↳ `subj_str`（`_build_direct_combo_clause` cartoon 分支内）：按首字母选 a/an 冠词，拼在 Main color 之前 |
| 2259 | `_build_app_name_instruction(app_name, theme, text_style="", text_typography="", text_backdrop="")` — word/beauty/**cartoon** 各有专属分支；cartoon 由 text_typography 正向指定字体样式（气泡/圆体/斜体/手写）、text_backdrop 指定衬底（none/贴纸徽章/页脚色带），取代旧的固定 sans-serif 硬约束 |
| 2669 | ↳ cartoon llm_prompt Step 2：`cartoon_subject` 非空 → 「Invent a brand-new {subject} character of this type — the subject is mandatory」；为空回退旧措辞「Invent a completely new character」（向后兼容） |
| 2703 | ↳ cartoon llm_prompt Hard constraints 尾部：无 app_name 时加「禁 app 名称文字」行 → 再按母题条件注入 `_cartoon_limb_clause(target_category)`（空串则整行不出现，第 3 档母题因此不再有「禁腿」与 full-body framing 的矛盾）→ 固定收尾 `- English only, 80-150 words` |
| 2307 | `_build_logo_prompt(..., target_category=None, product_theme=None, cartoon_subject=None)` — **含 `flat_social` 分支**（combo_lines 强制清单 + LLM 元提示扁平语系硬约束）。**word combo_lines（2456）kawaii 泡泡风 8 维**：letter_style / **outline_system（新增三层描边维度）** / letter_treatment / color_fill / effect_style / composition / decorative_accent / background_style。**word LLM 元提示扩充**：Step 1 加 kawaii 定性（「它示范 kawaii bubble lettering」）/ Hard constraints 新增 4 条核心约束（kawaii 总纲圆胖糖果色 / 禁瘦尖几何字形 / 强制渲染三层描边 / **背景有装饰层次(sparkles/bokeh/云朵/软形状)但保持次要、稀疏低对比偏边缘、中心留给文字**）+ 负向兜底 9 词（no esports/gaming/futuristic/metallic/sharp angular）。LLM 是主 prompt **唯一来源**：失败(重试耗尽)直接 `raise LLMGenerationError`，**不再降级到模板 fallback**(旧的堆料/撞色/自相矛盾模板已删除)。llm 模式线程池处捕获→打印失败原因→`sys.exit(1)` 中止，不静默出丑图。**主 prompt 调用 `max_tokens=4000`**（reasoning 模型 thinking token 吃预算，2000 在复杂组合下会截断丢 app name）。**返回前强制追加铺满保底 suffix**（edge-to-edge 无边框/无圆角/无 app-icon frame）——LLM 常漏抄元提示里的 no-rounded-corners 硬约束致成品带圆角/留白，此保底与 direct 模式的固定 suffix 对齐 |
| 2734 | `_distill_style_hints(style, prompts)` |
| 2750 | `_distill_splash_hints(style, splash_prompts)` |
| 2765 | `_SPLASH_WELCOME_STYLES` — Welcome 艺术字风格池（10 种：手写连笔/细衬线/圆润无衬线/泡泡/art-deco/柔光描边/几何/笔刷书法/手绘童趣/极简），`_build_splash_prompt` 每次随机抽一种 |
| 2719 | `_SPLASH_WELCOME_RULE` — 三变体复用的 Welcome 规则片段（`{welcome_style}` 占位，由 `_build_splash_prompt` 随机填充） |
| 2732 | `_SPLASH_VARIANTS` — 三个装饰档位 `clean_gradient`/`gradient_sparkle`/`soft_glow`（颜色仅从参考 logo 采样、轻点缀、顶部 ~30% 留白供叠 logo；**唯一允许的文字是 ~35% 高度居中的艺术字 "Welcome"**，风格从 `_SPLASH_WELCOME_STYLES` 随机、贴合调性、拼写正确，不画角色/mascot/logo/icon/其他文字） |
| 2766 | `_build_splash_prompt(...)` — 竖屏 1125×2436 背景 LLM 提示（参考 logo 仅取色、顶部 ~30% 留白、**唯一文字为 ~35% 高度居中艺术字 "Welcome"**、Welcome 字体风格每次从 `_SPLASH_WELCOME_STYLES` 随机、无角色/logo/UI/边框），静态兜底模板同为渐变背景 + 随机风格 Welcome 艺术字 |
| 2854 | `_SPLASH_CANVAS`(2854)=`(1125, 2436)` / `_SPLASH_LOGO_WIDTH_RATIO`(2855)=0.30 / `_SPLASH_LOGO_CENTER_Y_RATIO`(2856)=0.25 / `_SPLASH_LOGO_CORNER_RATIO`(2857)=0.18 / `_SPLASH_LOGO_SHADOW_BLUR`(2858)=24 / `_SPLASH_LOGO_SHADOW_OFFSET_Y`(2859)=12 / `_SPLASH_LOGO_SHADOW_OPACITY`(2860)=90 — splash 合成画布、logo 叠放与圆角+阴影参数 |
| 2865 | `_composite_logo_on_splash(bg_bytes, logo_bytes) -> bytes` — 背景 resize+center-crop 铺满 `_SPLASH_CANVAS`，logo 转 RGBA 等比缩放宽度到画布宽×0.30，**叠圆角遮罩（宽×0.18 半径）+ 柔和投影（先贴高斯模糊剪影再贴 logo）**，水平居中、中心 y=画布高×0.25 按 alpha paste，输出 PNG |

> beauty 主题双类型分流（仿 fruit）：**anime**（漫画/动漫风插画）走 `_BEAUTY_ANIME_VARIATION_MATRIX`（516）+ `_BEAUTY_ANIME_RULES`（654，明确「画出来的、非写实照片」）；**silhouette**（纯逆光剪影）走 `_BEAUTY_SIL_VARIATION_MATRIX`（581，无 outfit/face_angle/art_treatment）+ `_BEAUTY_SIL_RULES`（663，暗色块无五官无布料）。规则/矩阵由 `_beauty_rules_for` / `_beauty_matrix_for`（686、692）按 category 分派，未知类别回退 anime。类别 `_BEAUTY_CATEGORY_ROTATION`（435）= ["anime","silhouette"] 50/50 轮换；生成循环里 category 先于 combo 确定（与 fruit 同时序），base_prompt 按文本是否含 "silhouette" 分到两个一等类别桶，保证 base 文本与渲染 type 一致。剪影质量约束 `_beauty_quality_rules_for`（698）返回 `_BEAUTY_SIL_QUALITY_RULE`（674，无 `_BEAUTY_CLOTH_RULE` 布料要求，避免与剪影自相矛盾）。`art_treatment`（516 矩阵内）动漫/漫画占 5/7、写实（airbrushed/digital painting）降权各 1 份，满足「漫画风为主、写实保留但少」。旧的 `_BEAUTY_SIL_BIAS_CYCLE` base 偏置 hack 已删除。
> beauty 通用质量约束（anime 分支沿用）：`_beauty_quality_rules(combo)`（661）拼 `_BEAUTY_ANATOMY_RULE`（635）+ 手部规则 + `_BEAUTY_CLOTH_RULE`（650）；手部默认 `_BEAUTY_HANDS_EMPTY_RULE`（639），`pose_type` 命中 `_BEAUTY_PROP_RULES`（644）关键字时放行唯一道具（红酒杯姿势已从 `_BEAUTY_POSE_TYPES`(464) 移除，该放行规则目前无姿势命中，保留作登记示例）。姿势裁决句 `_BEAUTY_POSE_ARBITRATION`（657）：direct 模式 base_prompt 原样注入会与 combo Pose 冲突（多出第三只手），由 `_beauty_quality_rules_for`（722）在 anime/silhouette 两分支尾部统一追加，正向锁定「以指定 Pose 为唯一姿势、双手正好两只」。**自然协调句 `_BEAUTY_NATURAL_COHERENCE`**：combo 各维度（pose/framing/accessory/产品道具）各以最强措辞下发，生图模型逐条字面硬凑会产出真人不会摆的别扭姿势（如全身舞蹈 pose + 脸部特写 framing → 双手举脸旁摊开亮甲）。这条元规则要求把维度当「意图」而非「逐字清单」先协调成自然连贯姿势、framing 与 pose 冲突时以 framing 为准、手自然融入不为展示指甲/道具刻意举手。**direct 路径**在 beauty `neg` 段尾 `neg += _BEAUTY_NATURAL_COHERENCE`（anime/silhouette 两分支都拼）；**llm 路径**作为 Hard constraints 一条注入元提示。爱心禁令条件化：`_beauty_allow_hearts`（736）按 `background_type` 含 `hearts` 放行，`_beauty_hearts_ban`（741）据此返回 `_BEAUTY_HEARTS_BAN`（732）或空串。保守领口 `_BEAUTY_MODEST_NECKLINE` + `_beauty_modest_clause`：正向锁高领口全遮 + 明确负向禁乳沟/胸部裸露，**所有 anime 分支插画风格无条件注入**（early 只对 realistic_3d/gradient_glow，但 flat_illustration 等实测同样出乳沟，故放开到全部；silhouette 剪影走另一路径不注入）。direct 路径经 `_beauty_modest_clause(style)` 拼在规则尾，llm 路径以 `not _is_sil` 门控注入 Hard constraints。
> fruit 主题双分支调性：**暗示分支**（rear_lobes 等 6 类）注入 `_FRUIT_SENSUAL_RULES`（881）走 `_FRUIT_VARIATION_MATRIX`；**潮酷分支**（`cool_mascot`→`_FRUIT_MASCOT_RULES` 894 / `sparkle_pop`→`_FRUIT_POP_RULES` 902）共用 `_FRUIT_PLAYFUL_VARIATION_MATRIX`（846）。规则与矩阵分别由 `_fruit_rules_for` / `_fruit_matrix_for` 按 category 分派，未知类别回退暗示分支。`cmd_generate` 生成循环内 category 先于 combo 确定（fruit 专用时序），direct 模式规则统一由 neg 点注入（combo_clause 不再重复注入）。

### 会话落盘 / 飞书同步 / 回调
| 行 | 符号 |
|----|------|
| 2928 | `_sanitize_name(name)` — app_name → 合法文件名片段 |
| 2935 | `_finalize_logo_bytes(image_bytes)` — 关 alpha + 校正 1024² + PNG 无损 optimize |
| 2959 | `_flush_logo_to_session(r, session, session_dir, lock)` |
| 3001 | `_sync_approved_splashes_from_feishu(recent_n=5)` |
| 3197 | `_build_img2img_prompt()` |
| 3208 | `_pick_img2img_ref_images()` |
| 3231 | `_on_session_created(session, session_dir)` |
| 3262 | `_on_approved(session, approved_logos)` |
| 3267 | `_on_splash_created(session, splash_files, splash_meta, splash_session_dir)` |

### CLI 命令处理
| 行 | 符号 |
|----|------|
| 3296 | `cmd_generate(args, name_rows=None)` — 主生成命令；`name_rows` 注入预筛子集供 batch 复用，返回 session_id |
| 2307 | `_build_logo_prompt(...)` — 含 `product_theme` 形参：**beauty / cartoon** 且非空时拼 `product_section`「## Product theme」创作方向段（**方案A**：让 LLM 理解并自然融入产品主题，非硬拼），随 Step3 后喂给 LLM。其它主题 / 空主题不注入 |
| 2309 | ↳ `product_section` 按主题分流：2310 `theme == "beauty"`（道具进她手里/周围，保持她为焦点）/ 2318 `theme == "cartoon"`（吉祥物手持道具，或母题织入场景为环境元素，保持吉祥物为温暖友好社交焦点） |
| 2487 | ↳ beauty llm_prompt 引用 `{product_section}`（`{ref_section}` 后、app_name 指令前） |
| 2619 | ↳ cartoon llm_prompt 引用 `{product_section}`（同位置，与 beauty 接法对齐） |
| 3528 | ↳ name_rows 分配段：`meta["product_doc"] = name_row.get("product_doc", "")` 透传（主题无关，beauty/cartoon 产品文档用） |
| 3551 | ↳ **mode 分支之前统一处理**（direct/llm 共用，session 落盘后）：`theme in ("beauty", "cartoon")` 遍历 assignments 构造 `kept` 过滤列表——`product_doc` 空→保留走通用；非空→`_summarize_product_doc(url, cache, theme)` 成功存 `meta["product_theme"]` 保留，**取不到/提炼失败则剔除该行不生成**并打印跳过数（`product_doc_cache` 同 URL 复用） |
| 3746 | ↳ **direct** 注入：`product_clause` 初始化空串，`product_theme` 非空 → 构造该子句（主题道具/氛围/背景色强约束），拼接 `base + combo_clause + neg + product_clause + divergence + suffix`；3748 beauty 分支、3756 `elif theme == "cartoon"` 分支（吉祥物手持或母题织入场景） |
| —— | ↳ **llm** 注入：`build_prompt_task` 把 `meta["product_theme"]` 透传进 `_build_logo_prompt`（见 2307），由 `product_section` 融入 LLM 元提示（beauty / cartoon 双路径均已接线） |
| 3843 | `build_prompt_task(meta)`（嵌套，并发 prompt） |
| 3852 | `generate_image_task(meta)`（嵌套，并发生图） |
| 3920 | `cmd_batch(args)` — 新表多主题批量生成，按主题分组逐组复用 cmd_generate；**每组生图后紧接着调 `_run_splash_generation` 为本组全部非 failed 图标生成启动图**（不看审核状态，provider 固定 `openai_official`），汇总打印启动图张数 |
| 3965 | ↳ name_rows 构造项含 `"product_doc": r.get("product_doc", "")`（主题无关，beauty/cartoon 均可用） |
| 4005 | `cmd_approve(args)` — 含 `--sheet2` 开关切换 DAO |
| 4127 | `_run_splash_generation(session, session_dir, theme, provider, target_logos, splash_count=0) -> list[Path]` — **启动图生成共享核心**（cmd_splash 与 cmd_batch 共用）：按 logo_id 去重 → `generate_splash_task` 并发出图 → 写 `splash_session.json` → 调 `_on_splash_created` 回填飞书。只做生成，不含审核/good_splash_prompts 记录 |
| 4182 | `generate_splash_task(idx, logo)`（嵌套于 `_run_splash_generation`）— 生成纯背景（`size="1125x2436"`）后调 `_composite_logo_on_splash` 把参考 logo 合成到背景（居中偏上、宽约 30%）再落盘 |
| 4253 | `_record_approved_logo_splash_prompts(session_id, theme, approved_logo_ids)` — 把「已通过 LOGO」对应的启动图 prompt 追加到 `good_splash_prompts_{theme}.json`（按 `gsp_id` 去重幂等），由 cmd_splash 生成阶段调用，覆盖「先出图→后通过→重跑被去重跳过」的漏记场景。不含反馈词库/蒸馏（仍归 splash approve） |
| 4297 | `cmd_splash(args)` — 含 `--sheet2` 开关（`batch splash generate` 注入）切换 DAO；**每次都从飞书增量回读已通过 LOGO（以飞书为准、只增不减）**；**生成范围优先已通过 LOGO，一张都没通过时回退到全部非 failed 图标（不再报错退出）**；生成后对已通过 LOGO 调 `_record_approved_logo_splash_prompts` 沉淀 prompt |
| 4368 | `cmd_styles(args)` |
| 4431 | `cmd_splash_approve(args)` — 含 `--sheet2` 开关（`batch splash approve` 注入）切换 DAO |
| 4549 | `_parse_approved_nums_from_desc(desc)` |
| 4567 | `cmd_sync_good(args)` — 一次性核对全部 session，增量补齐 good_prompts；含 `--sheet2` |
| 4205 | `_run_splash_generation(session, session_dir, theme, provider, target_logos, splash_count=0, splash_output_dir=None, sync_feishu=True) -> list[Path]` — **新增两个可编程参数**：`splash_output_dir`（把启动图写到受控目录而非全局 `_SPLASH_DIR/session_id`）、`sync_feishu=False`（跳过 `_on_splash_created` 飞书回填）。CLI 走默认，行为不变；logo_bridge 传 `sync_feishu=False`+受控目录 |
| 4822 | `_build_programmatic_logo_prompt(*, theme, mode, app_name, description, logo_requirement, good_prompts, prompt_library, feedback_library, style, styles) -> (prompt, base_prompt)` — 无飞书可编程路径的单张 prompt 构建：img2img 固定 prompt / llm 委托 `_build_logo_prompt`（需网络；**description 注入为 product_theme，cartoon 另走子项加权先行定母题 + 兼容风格 + 协调 combo**）/ direct 从词库抽 base + 拼显式 logo_requirement/description/app_name 后缀 |
| 4900 | `generate_logo_programmatic(*, project_id, variant, app_name, theme, mode, work_dir, description="", logo_requirement="", provider="openai_official", size="1024x1024", generator=None) -> dict` — **无飞书可编程 Logo 生成入口**（供 logo_bridge）。复用词库/风格库/`ImageGenerator`/`_finalize_logo_bytes`，写受控 `work_dir`，不依赖全局 `_feishu`、不调飞书同步；返回含 logo path/prompt/theme/metadata 的可持久化字典 |
| 5048 | `generate_splash_programmatic(*, logo_result, theme, work_dir, provider=None, generator=None) -> Path\|None` — 无飞书可编程启动图入口，复用 `_run_splash_generation`（`sync_feishu=False`+`splash_output_dir=work_dir`）|
| 5005 | `main()` |

> **DAO 切换**：`logo_workflow.py:67` `_use_sheet2()` 把模块级 `_feishu` 引用从 `feishu_sync`（旧表）切到 `feishu_sync2`（新表）。batch 命令开头、`approve`/`sync-good` 带 `--sheet2` 时调用。生成/回填代码统一用 `_feishu`，不感知背后是哪张表（两 DAO 接口签名一致）。

> **logo_bridge.py（506 行，无飞书 JSON 文件协议 bridge）**：`python logo_bridge.py --request <abs> --events <abs> --result <abs>`。`_load_logo_workflow()`（按文件路径 spec 加载 `logo_workflow.py`，绕开同名空包 `logo_workflow/` 遮蔽）/ `validate_request()`（严格 schema）/ `resolve_work_dir()` + `_item_slug(project_id, variant)`（受控目录 + 稳定映射）/ `process_item()`（Logo→可选 splash，单项异常成结构化 error）/ `run()`（编排 + 事件流 + manifest）/ `EventWriter`。事件类型 job_started/item_started/stage/item_completed/job_completed/job_cancelled。测试见 `tests/test_logo_bridge.py`（mock 生图，不打模型/飞书，13 用例）。

> **cartoon 母题选择流程（子项加权先行）**：`cmd_generate` 生成循环 cartoon 分支（`logo_workflow.py:3573`）不用上游按 styles.json weight 的 style 预分配（预分配仍保留给其它主题），改为 ① `_pick_cartoon_subject()`（722）从 38 项子项池等概率抽一条 → 定 `meta["target_category"]` + `meta["cartoon_subject"]`；② `_pick_compatible_style(target_cat, styles)`（734）按 `_CARTOON_CATEGORY_STYLES` 白名单筛该母题兼容的启用风格、均匀选一个 → **覆盖** `meta["style"]`；③ 最后才 `_assign_cartoon_combo(_used_combos, target_cat)` 采 combo。母题概率 = 子项数占比（chat_creature ≈32%、magical_creature ≈26%，两者合占 ~58%），取代旧 `_pick_cartoon_category`「风格先行 + 母题均匀随机」（多 IP 母题被压到与 chat_bubble 同概率）。抽中的子项英文经 **direct**（`_build_direct_combo_clause` 的 `Subject:` 句，2186）与 **llm**（Step 2「Invent a brand-new {subject}」，2669）**双路径**注入，`build_prompt_task`（3843）透传 `cartoon_subject`。副作用（符合意图）：风格整体分布不再全局均匀，由母题兼容性决定。
>
> ⚠️ **母题必须先于 combo 确定**：上面的 ③ 顺序不可颠倒——`_assign_cartoon_combo` 要按 category 过滤 framing（无四肢母题禁 full-body 取景，见 `_cartoon_framing_pool` 1849）、`_cartoon_gesture_for` / `_cartoon_limb_clause` 也都按母题分档。若把 combo 采样挪回母题之前，framing 过滤会静默失效（拿到 `category=None` → 用完整池），chat_bubble 又会被分到 full-body 长出四肢。

> **产品文档定制（beauty + cartoon）**：新表 F 列（`feishu_sync2.read_doc_content` 取正文）→ `_summarize_product_doc`（`logo_workflow.py:453`，提炼措辞按 theme 分流）提炼一行英文主题摘要 → `cmd_generate` 在 mode 分支前统一存 `meta["product_theme"]`（`theme in ("beauty", "cartoon")`）。**beauty 与 cartoon 的 direct / llm 两条注入路径均已接线**（direct 拼 `product_clause`，llm 经 `_build_logo_prompt` 的 `product_section` 融入，且各自 llm_prompt 字符串都引用了 `{product_section}` 占位）。⚠️ 新增主题接注入时必须 **direct + llm 同时接、且别忘在该主题 llm_prompt 里插占位符**，否则 `--mode llm` 静默回退无报错。数据流详见 [architecture.md](architecture.md) 的「产品文档定制数据流」段。留空回退通用逻辑、填了链接但取不到正文则剔除该行不生成，fruit/word/flat_social 不受影响。`read_doc_content` 的成功/失败原因均走 `logger`（落 `logs/bot_*.log`，含「正文为空」分支）。

---

## store_listing_workflow.py（1930 行）

> 机模参考图 `_DEVICE_REF_FILE`（219）+ 机型锁定 clause `_DEVICE_REF_CLAUSE`（225）+ 界面元素禁令 `_NO_GOOGLE_CLAUSE`（235）位于常量区；机型一致性由参考图（`store_listing/device_reference.png`）保证，prompt 不含任何品牌词。

### 数据加载 / 辅助
| 行 | 符号 |
|----|------|
| 61 | `_load_json(path, default)` |
| 68 | `_save_json(path, data)` |
| 74 | `_call_llm_text(prompt, max_tokens=2000)` |
| 127 | `_detect_sparse_chat(screenshot_bytes)` |
| 271 | `_load_layouts()` |
| 275 | `_load_visual_vars()` |
| 279 | `_load_feature_layouts()` |
| 283 | `_load_feedback_library(path=_FEEDBACK_FILE)` |
| 287 | `_save_feedback_library(categories, path=_FEEDBACK_FILE)` |

### 组合分配 / 图像处理
| 行 | 符号 |
|----|------|
| 294 | `_combo_key(layout_id, bg_id, light_id, deco_id)` |
| 298 | `_combo_bucket(app_name)` |
| 303 | `_slug_dir_name(name)` — 原始截图文件夹名清洗为安全路径片段，用于 session_id 前缀保留来源目录名 |
| 309 | `_load_used_combinations(app_name)` |
| 314 | `_save_used_combinations(app_name, combos)` |
| 325 | `_assign_dimensions(...)` — 布局去重分配 |
| 389 | `_assign_feature_dimensions(visual_vars, feature_layouts)` |
| 400 | `_detect_mime(path)` |
| 409 | `_collect_screenshots(screenshots_dir)` |
| 423 | `_load_image_input(path)` |
| 427 | `_load_device_ref()` — 加载统一机模参考图 |
| 436 | `_resize_image_bytes(image_bytes, target_size)` |

> ⚠️ **已知重复定义**：`_resize_image`（443、456）与 `_align_size_to_16`（448、461）各定义两次，后者覆盖前者。改这两个函数时注意作用的是第二份。

### prompt 构建
| 行 | 符号 |
|----|------|
| 471 | `_generate_slogans(app_name, style_summary, count)` |
| 508 | `_strip_code_fence(text)` |
| 518 | `_build_listing_base(...)` |
| 561 | `_static_listing_base(app_name, style_summary, bg, light)` |
| 581 | `_compose_listing_prompt(base, assignment, slogan, app_name, chat_enhancement=None)` |
| 611 | `_compose_batch_listing_prompt(...)` |
| 654 | `_build_feature_prompt(...)` |
| 754 | `_static_feature_prompt(layout, bg, light, app_name, headline, style_summary, has_icon)` |
| 800 | `_analyze_style(screenshots)` |

### CLI 命令处理
| 行 | 符号 |
|----|------|
| 820 | `cmd_generate(args)` |
| 936 | `_generate_single_listing(idx, assignment, slogan, screenshot_file)`（嵌套，并发） |
| 1088 | `cmd_batch(args)` |
| 1167 | `cmd_approve(args)` |
| 1271 | `_maybe_distill_layout(layout_id, feedback_library, layouts_file)` |
| 1297 | `cmd_regenerate(args)` |
| 1417 | `_find_screenshot_for_idx(input_dir, idx)` — 按编号定位 screenshot_{idx}.* |
| 1426 | `_count_expected_listings(input_dir)` — 应有上架图数=非icon截图数 |
| 1436 | `_resolve_by_id(items, item_id, fallback)` — 按 id 取变体，取不到退回 fallback |
| 1442 | `_plan_listing_repair(...)` — 串行预分配补图组合/slogan（无竞态） |
| 1530 | `_run_listing_repair(...)` — 执行单张补图，加锁写回 meta（并发） |
| 1604 | `_repair_feature(...)` — 补商店图，沿用 meta 记录的 feature 维度 |
| 1670 | `cmd_repair(args)` — 扫描所有 session 补齐缺失上架图+商店图 |
| 1804 | `cmd_variants(args)` |
| 1859 | `_print_variants(kind, items, key="desc")` |
| 1872 | `build_parser()` |
| 1923 | `main()` |

---

## beauty_workflow.py（587 行）

| 行 | 符号 |
|----|------|
| 34 | `load_prompt_templates()` |
| 42 | `save_prompt_templates(data)` |
| 48 | `load_feedback_library()` |
| 56 | `save_feedback_library(data)` |
| 62 | `build_prompt(...)` |
| 110 | `generate_session_id()` |
| 115 | `cmd_generate(args)` |
| 247 | `cmd_generate_from_app(args)` |
| 393 | `cmd_approve(args)` |
| 447 | `cmd_list(args)` |
| 474 | `cmd_config(args)` |
| 517 | `main()` |

---

## core/

### core/workflow.py（426 行）
| 行 | 符号 |
|----|------|
| 130 | `class WorkflowResult` |
| 138 | `class WorkflowProgress` |
| 145 | `_merge_style_lines(descriptions)` |
| 156 | `_assign_style_blocks(descriptions, count)` |
| 187 | `_final_prompt(merged_descriptions_block, user_prompt)` |
| 196 | `class StyleWorkflow` |
| 197 | `  __init__(analyzer, generator)` |
| 201 | `  _expand_prompts(...)` |
| 274 | `  run(...)` — 完整工作流入口 |
| 422 | `create_workflow(...)` — 工厂 |

### core/image_generator.py（269 行）
| 行 | 符号 |
|----|------|
| 34 | `class ImageResult` |
| 43 | `  image_bytes` (property) |
| 47 | `class ImageGenerator` |
| 54 | `  __init__()` |
| 64 | `  generate(...)` — 生图入口（主供应商失败自动切换 `IMAGE_FALLBACK_PROVIDER`） |
| 181 | `  generate_to_bytesio(...)` |
| 205 | `  _parse_size(size_str)` |
| 218 | `  _best_standard_size(target_w, target_h)` |
| 235 | `  _resize_image(image_bytes, target_w, target_h)` |
| 244 | `  _center_crop(image_bytes, target_w, target_h)` |
| 256 | `  _round_up_to_multiple(value, multiple)` |
| 260 | `_merge_images(...)` — 模块级 |

### core/feishu_bot.py（1067 行）
| 行 | 符号 |
|----|------|
| 89 | `_build_help_text(providers, default)` |
| 110 | `class ParsedCommand` |
| 120 | `class FeishuBot` |
| 129 | `  __init__()` |
| 160 | `  start()` |
| 177 | `  start_async()` |
| 186 | `  _build_event_handler()` |
| 194 | `  _on_message_received(...)` — 消息总入口 |
| 345 | `  _parse_post_message(content)` |
| 372 | `  _strip_mention(text)` |
| 376 | `  _parse_command(...)` |
| 401 | `  _parse_size_prefix(raw)` |
| 432 | `  _parse_logo_command(text)` |
| 487 | `  _handle_logo_command(chat_id, cmd, caller_open_id=None)` |
| 505 | `  _run_workflow_with_progress(...)` |
| 544 | `  _handle_logo_generate(...)` |
| 589 | `  _handle_logo_approve(...)` |
| 631 | `  _handle_logo_sync_good(chat_id, cmd)` — 批量核对补齐 good_prompts |
| 611 | `  _handle_logo_status(...)` |
| 647 | `  _handle_splash_generate(...)` |
| 680 | `  _handle_splash_approve(...)` |
| 891 | `  _handle_batch_splash_generate(...)` — 调 `batch splash generate`，回写新表 J–M |
| 921 | `  _handle_batch_splash_approve(...)` — 调 `batch splash approve --from-feishu` |
| 706 | `  _handle_refresh(chat_id)` |
| 725 | `  _handle_image_request(...)` |
| 833 | `  _download_feishu_image(image_key)` |
| 876 | `  _download_message_resource(message_id, file_key)` |
| 905 | `  _upload_image(image_bio)` |
| 944 | `  _send_processing_message(chat_id)` |
| 970 | `  _send_image_message(chat_id, image_key)` |
| 997 | `  _send_text_message(...)` |
| 1057 | `_detect_media_type(image_bytes)` — 模块级 |

### core/style_analyzer.py（108 行）
| 行 | 符号 |
|----|------|
| 14 | `class StyleAnalyzer` |
| 15 | `  __init__(settings)` |
| 20 | `  analyze(...)` |
| 92 | `  _extract_text(data)` (staticmethod) |
| 105 | `get_style_analyzer(settings)` |

### core/app_scene_generator.py（175 行）
| 行 | 符号 |
|----|------|
| 44 | `class AppSceneGenerator` |
| 47 | `  __init__(settings)` |
| 52 | `  generate_scenes(...)` |
| 117 | `  pick_random_scene(...)` |
| 132 | `  _extract_text(data)` (staticmethod) |
| 145 | `  _parse_scenes(text)` (staticmethod) |
| 174 | `get_app_scene_generator(settings)` |

### core/auto_refresh.py（212 行）
| 行 | 符号 |
|----|------|
| 23 | `class AutoRefresh` |
| 26 | `  __init__(...)` |
| 45 | `  _init_driver()` |
| 66 | `  open_and_login()` |
| 109 | `  _perform_login()` |

### core/gemini_text.py（137 行）
| 行 | 符号 |
|----|------|
| 53 | `call_vertex_text(prompt, max_tokens=2000, max_retries=3)` — Vertex 文本后端（`LLM_TEXT_BACKEND=vertex` 时供 `_call_llm_text` 调用），走 `google-genai` SDK + 文本模型 `gemini-2.5-flash`。**关键**：`thinking_config=ThinkingConfig(thinking_budget=0)` 完全禁用思考，`max_output_tokens` 预算全留给正文——避免 thinking token 烧光预算致 `finish_reason=MAX_TOKENS` 截断（旧 bug：三次重试全触顶返回 None）。可重试错误（429/RESOURCE_EXHAUSTED/timeout/空正文/MAX_TOKENS）指数退避重试；缺依赖/缺配置/鉴权错误直接返回 None。**注意**：若改用 `gemini-2.5-pro`，其不支持 `thinking_budget=0`（最小 128），需换成小正数 |
| 128 | `_finish_reason(resp)` — 取第一个候选的 finish_reason 名称（STOP / MAX_TOKENS / ...），用于检测截断 |

---

## core/providers/

### 抽象与数据契约
| 文件:行 | 符号 |
|---------|------|
| `base.py:9` | `class ImageGenerationProvider(ABC)` — 抽象基类（name / supports_reference_images / generate_images） |
| `contracts.py:9` | `@dataclass ImageInput` |
| `contracts.py:17` | `@dataclass GenerateContext` |
| `__init__.py` | 导出 `GenerateContext`、`ImageInput`、`get_image_provider` |

### factory.py（162 行）
| 行 | 符号 |
|----|------|
| 39 | `_normalize(key)` — 别名 → 规范名 |
| 51 | `_build_provider(canonical, settings)` |
| 70 | `_provider_base(canonical, settings)` |
| 85 | `_provider_key(canonical, settings)` |
| 101 | `class ProviderRegistry` |
| 118 | `  __init__(settings)` — 预创建全部供应商 |
| 136 | `  default_name` (property) |
| 139 | `  get(name=None)` |
| 155 | `  names()` |
| 160 | `get_image_provider(settings)` |

### 供应商实现（统一接口：`name` / `supports_reference_images` / `generate_images`）
| 文件 | 类:行 | generate_images:行 | 备注 |
|------|-------|--------------------|------|
| `responses_provider.py` | `ResponsesImageProvider:21` | 33 | SSE 流式；含 `_parse_sse_to_response:140`、`_extract_images_from_response:206` 等私有解析函数 |
| `openai_images_provider.py` | `OpenAIImagesProvider:26` | 45 | 纯文生图 |
| `openai_images_edits_provider.py` | `OpenAIImagesEditsProvider:34` | 50 | multipart，支持参考图 |
| `openai_official_provider.py` | `OpenAIOfficialProvider:38` | 61 | 直连；`_generate_text_to_image:68`、`_generate_with_edits:100`、`_post_and_parse:135` |
| `gemini_provider.py` | `GeminiImageProvider:75` | 138 | Vertex AI 原生（google-genai）；惰性客户端 `_get_client:101`、单张生成 `_gen_one:196`；模块级 `_loosest_safety_settings:234`、`_extract_image:264`、`_diagnose_no_image:284` |

### 供应商公共工具
| 文件:行 | 符号 |
|---------|------|
| `openai_images_common.py:11` | `sanitize_images_response_for_log(data)` |
| `openai_images_common.py:22` | `parse_images_response_to_bytes(data)` |
| `http_utils.py:5` | `mask_bearer_token(token, *, prefix_len=8)` |

---

## feishu_sync.py（242 行，飞书表格 DAO）

| 行 | 符号 |
|----|------|
| 36 | `_get_token()` |
| 50 | `_headers()` |
| 56 | `read_all_rows()` |
| 84 | `get_approved_logos(session_id)` |
| 89 | `get_approved_splashes(session_id)` |
| 94 | `find_row_by_logo_id(session_id, logo_id)` |
| 102 | `get_pending_app_names()` |
| 119 | `write_image_to_cell(image_path, cell)` |
| 141 | `_write_range(range_str, values)` |
| 154 | `_append_row(values)` |
| 180 | `append_logo_row(logo, image_path, session_id, mode="")` |
| 198 | `fill_logo_row(row_num, logo, image_path, session_id, mode="")` |
| 217 | `update_splash_in_row(row_num, splash, image_path)` |

---

## feishu_sync2.py（360 行，新表 DAO「设计批量生产记录表2.0」）

> 接口签名与 `feishu_sync.py` 一致（鸭子类型），`logo_workflow._use_sheet2()` 运行时切换。列布局：A=logo说明 B=APPName **C=主题** D=logo图 E=状态 **F=产品文档** G=备注 H=mode I=session **J=启动图说明 K=启动图 L=启动图状态 M=启动图备注**（`COL_PRODUCT_DOC=5`，`COL_SPLASH_DESC..NOTE=9..12`，`_TOTAL_COLS=13`，读范围 `A1:M1000`；旧表无 C 主题列、图片写 C 列、splash 走 H–K）。已实现 `get_approved_splashes`（111）/ `update_splash_in_row`（333，回填 J:M + 图片写 K 列），承载 `batch splash` 流程。Sheet token/id 默认值实测可用，可被 `.env` 的 `FEISHU_SHEET2_TOKEN` / `FEISHU_SHEET2_ID` 覆盖。

| 行 | 符号 |
|----|------|
| 35 | `COL_PRODUCT_DOC = 5`（F 列产品文档）/ 38 `COL_SPLASH_DESC..NOTE = 9..12`（J–M 启动图列）/ 40 `_TOTAL_COLS = 13` |
| 74 | `read_all_rows()` — 读范围 `A1:M1000`，含 theme + `product_doc` + splash 四字段 |
| 106 | `get_approved_logos(session_id)` |
| 111 | `get_approved_splashes(session_id)` — 筛 `splash_status==已通过` |
| 116 | `find_row_by_logo_id(session_id, logo_id)` |
| 124 | `get_pending_app_rows()` — valid 项含 `{row_num,app_name,theme,product_doc}`；校验主题白名单 `_VALID_THEMES` |
| 158 | `read_doc_content(url)` — 拉飞书文档正文（docx raw_content / wiki get_node→docx 两路径）。开始/成功/失败原因均走 `logger`（落 `logs/bot_*.log`）：空 URL 静默返回 None；HTTP code≠0 / 异常 / 无法识别 / **正文为空** 均 `logger.warning` 并返回 None |
| 224 | `write_image_to_cell(image_path, cell)` — 图片写 D 列 |
| 284 | `append_logo_row(...)` — 写 D 列，含 theme，不触及 F(产品文档) 列 |
| 307 | `fill_logo_row(...)` — 回填 A/E/G:I，不覆盖 B(app_name)/C(主题)/F(产品文档) |
| 333 | `update_splash_in_row(row_num, splash, image_path)` — 回填 J:M 文字 + 图片写 K 列 |

---

## config/settings.py（287 行）

| 行 | 符号 |
|----|------|
| 30 | `class Settings(BaseSettings)` |
| 93 | `IMAGE_FALLBACK_PROVIDER`（主供应商失败自动切换的备用供应商名） |
| 157–201 | 四供应商凭证 property：`responses_*` / `openai_images_*` / `openai_images_edits_*` / `openai_official_*`（每组 key/base/model 三个） |
| 240 | `image_size` |
| 245 | `uses_openai_images_provider` |
| 251 | `uses_openai_images_edits_provider` |
| 263 | `style_analyzer_api_key` |
| 267–275 | `vision_detect_*`（key/base/model） |

---

## scripts/analyze_logos.py（450 行，离线工具，不被其他模块导入）

| 行 | 符号 |
|----|------|
| 176 | `_get_theme_config(theme)` |
| 188 | `_find_refer_dirs(theme)` |
| 202 | `_analyze_image(image_path, analysis_prompt)` |
| 249 | `_extract_text(data)` |
| 264 | `run_analyze(theme)` |
| 345 | `run_build_library(theme, prompts_file)` — **全量覆盖**词库 |
| 417 | `main()` |

## scripts/analyze_new_refer.py（离线工具，增量加图，复用 analyze_logos）

| 行 | 符号 |
|----|------|
| 25 | `analyze_dir(theme, new_dir, mid_file)` — 只分析新目录，断点续传 |
| 66 | `merge_into_library(theme, new_logos, dry_run)` — 按 source 去重**增量**并入，保留 _meta 人工字段 |
| 132 | `main()` — `--theme/--dir/--dry-run` |

---

## utils/logger.py

| 行 | 符号 |
|----|------|
| 6 | `setup_logger()` — loguru 配置 |
