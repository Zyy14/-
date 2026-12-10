import Foundation

/// 按 KoAst 子命令分类的运行时配置（见 Resources/ko_ast_config.json）。
/// 调用点/参数改写 V2 开关（见 Docs/PARAM_CALLSITE_V2.md）。
struct KoAstCallSiteV2Config: Equatable {
    /// 跳过 regroup 全文正则改调用（`KoRegroupCallSiteRewriter` 等），改由 AST sync-calls 负责。
    let useAstOnlyCallRewrite: Bool
    /// 禁止 `KoParamUseStorageChannel` 用正则给模板行注入 `ko_get`/`ko_set` 额外标签。
    let disableRegexParamUseChannel: Bool
    /// sync 时无法映射的调用是否失败退出（Phase 1）。
    let failOnUnmappedCall: Bool
    /// mapper 失败时不回退 `KoParamCallArgumentBuilder` 启发式改写。
    let disableLegacyCallFallback: Bool

    static let fallback = KoAstCallSiteV2Config(
        useAstOnlyCallRewrite: true,
        disableRegexParamUseChannel: true,
        failOnUnmappedCall: true,
        disableLegacyCallFallback: true
    )

    /// sync-calls 使用整树 `KoCallSiteV2Rewriter`（非 UTF-8 偏移贴片）。
    var useSyntaxCallSync: Bool {
        useAstOnlyCallRewrite || disableLegacyCallFallback
    }
}

struct KoAstConfig: Equatable {
    let callSiteV2: KoAstCallSiteV2Config
    let transformParams: KoAstTransformParamsConfig
    let transformRegroup: KoAstTransformRegroupConfig
    let transformSplit: KoSplitTransformConfig
    let transformControlFlow: KoControlFlowTransformConfig
    let transformReturnWrap: KoReturnWrapTransformConfig
    let transformVoidMerge: KoVoidMergeTransformConfig
    let transformCallChain: KoCallChainTransformConfig

    static let shared: KoAstConfig = (try? KoAstConfigLoader.loadDefault()) ?? .fallback

    static let fallback = KoAstConfig(
        callSiteV2: .fallback,
        transformParams: .fallback,
        transformRegroup: .fallback,
        transformSplit: .fallback,
        transformControlFlow: .fallback,
        transformReturnWrap: .fallback,
        transformVoidMerge: .fallback,
        transformCallChain: .fallback
    )
}

struct KoAstParamUseConfig: Equatable {
    /// 每种模板组（T01、T02…）单次 transform 运行最多使用次数。
    let maxPerTemplateGroup: Int
    /// 有 synthetic 参数时插入模板代码的概率（0–100）。
    let insertProbabilityPercent: Int

    static let fallback = KoAstParamUseConfig(
        maxPerTemplateGroup: 15,
        insertProbabilityPercent: 40
    )
}

struct KoAstParamBatchConfig: Equatable {
    /// 有参方法中优先走「不变/增参/包装」批处理的比例下限（%）。
    let minSelectPercent: Int
    /// 优先批处理比例上限（%）。
    let maxSelectPercent: Int
    /// 单次运行优先批中至少安排几个「参数包装」（在可包装方法足够时保证 ≥1）。
    let minWrapPerRun: Int

    static let fallback = KoAstParamBatchConfig(
        minSelectPercent: 25,
        maxSelectPercent: 55,
        minWrapPerRun: 5
    )
}

struct KoAstParamRenameBatchConfig: Equatable {
    let minSelectPercent: Int
    let maxSelectPercent: Int
    /// 单次 rename 至少改名几个方法（有可改名方法时保证 ≥1，且不超过池大小）。
    let minRenamePerRun: Int

    static let fallback = KoAstParamRenameBatchConfig(
        minSelectPercent: 25,
        maxSelectPercent: 55,
        minRenamePerRun: 10
    )
}

struct KoAstParamAugmentBatchConfig: Equatable {
    /// 可增参方法中本次随机抽取比例下限（%）。
    let minSelectPercent: Int
    /// 抽取比例上限（%）。
    let maxSelectPercent: Int
    /// 单次 augment 至少增参几个方法（有可增参方法时保证 ≥1）。
    let minAugmentPerRun: Int

    static let fallback = KoAstParamAugmentBatchConfig(
        minSelectPercent: 25,
        maxSelectPercent: 55,
        minAugmentPerRun: 5
    )
}

struct KoAstParamShuffleBatchConfig: Equatable {
    let minSelectPercent: Int
    let maxSelectPercent: Int
    let minShufflePerRun: Int

    static let fallback = KoAstParamShuffleBatchConfig(
        minSelectPercent: 25,
        maxSelectPercent: 55,
        minShufflePerRun: 5
    )
}

struct KoAstTransformParamsConfig: Equatable {
    let paramUse: KoAstParamUseConfig
    let maxSyntheticParamCountPerMethod: Int
    let priorityBatch: KoAstParamBatchConfig
    let renameBatch: KoAstParamRenameBatchConfig
    let augmentBatch: KoAstParamAugmentBatchConfig
    let shuffleBatch: KoAstParamShuffleBatchConfig

    static let fallback = KoAstTransformParamsConfig(
        paramUse: .fallback,
        maxSyntheticParamCountPerMethod: 4,
        priorityBatch: .fallback,
        renameBatch: .fallback,
        augmentBatch: .fallback,
        shuffleBatch: .fallback
    )
}

struct KoAstTransformRegroupConfig: Equatable {
    let paramUse: KoAstParamUseConfig
    let wrapBatch: KoAstRegroupWrapBatchConfig
    let instanceStatic: KoAstRegroupWrapBatchConfig
    let inheritSuperclass: KoAstRegroupInheritSuperclassConfig
    let protocolHolder: KoAstRegroupProtocolHolderConfig

    static let fallback = KoAstTransformRegroupConfig(
        paramUse: .fallback,
        wrapBatch: .fallback,
        instanceStatic: KoAstRegroupWrapBatchConfig(minSelectPercent: 15, maxSelectPercent: 35),
        inheritSuperclass: .fallback,
        protocolHolder: .fallback
    )
}

/// regroup：L1 instance holder 在 KoKernel 上用协议类型声明的比例。
struct KoAstRegroupProtocolHolderConfig: Equatable {
    let minSelectPercent: Int
    let maxSelectPercent: Int

    static let fallback = KoAstRegroupProtocolHolderConfig(minSelectPercent: 10, maxSelectPercent: 60)
}

/// regroup：部分 KoR* `class` 随机继承系统父类（见 `KoRegroupSystemSuperclass.catalog`）。
struct KoAstRegroupInheritSuperclassConfig: Equatable {
    let minSelectPercent: Int
    let maxSelectPercent: Int

    static let fallback = KoAstRegroupInheritSuperclassConfig(minSelectPercent: 15, maxSelectPercent: 30)
}

/// regroup phase=wrap：`ko_xNew` 包装比例（占 eligible 方法百分比，含上下限）。
struct KoAstRegroupWrapBatchConfig: Equatable {
    let minSelectPercent: Int
    let maxSelectPercent: Int

    static let fallback = KoAstRegroupWrapBatchConfig(minSelectPercent: 5, maxSelectPercent: 15)
}

enum KoAstConfigLoader {
    private static let resourceName = "ko_ast_config"

    static func loadDefault() throws -> KoAstConfig {
        guard let url = Bundle.module.url(forResource: resourceName, withExtension: "json") else {
            return .fallback
        }
        return try load(from: url)
    }

    static func load(from url: URL) throws -> KoAstConfig {
        let data = try Data(contentsOf: url)
        let root = try JSONSerialization.jsonObject(with: data) as? [String: Any] ?? [:]
        let v2Section = root["call_site_v2"] as? [String: Any] ?? [:]
        let paramsSection = root["transform_params"] as? [String: Any] ?? [:]
        let regroupSection = root["transform_regroup"] as? [String: Any] ?? [:]
        let splitSection = root["transform_split"] as? [String: Any] ?? [:]
        let controlFlowSection = root["transform_control_flow"] as? [String: Any] ?? [:]
        let returnWrapSection = root["transform_return_wrap"] as? [String: Any] ?? [:]
        let voidMergeSection = root["transform_void_merge"] as? [String: Any] ?? [:]
        let callChainSection = root["transform_call_chain"] as? [String: Any] ?? [:]
        let paramsParamUse = paramsSection["param_use"] as? [String: Any] ?? [:]
        let regroupParamUse = regroupSection["param_use"] as? [String: Any] ?? [:]
        let regroupWrapBatch = regroupSection["wrap_batch"] as? [String: Any] ?? [:]
        let regroupInstanceStatic = regroupSection["instance_static"] as? [String: Any] ?? [:]
        let regroupInherit = regroupSection["inherit_superclass"] as? [String: Any] ?? [:]
        let regroupProtocolHolder = regroupSection["protocol_holder"] as? [String: Any] ?? [:]
        let syntheticSection = paramsSection["synthetic_params"] as? [String: Any] ?? [:]
        let batchSection = paramsSection["priority_batch"] as? [String: Any] ?? [:]
        let renameBatchSection = paramsSection["rename_batch"] as? [String: Any] ?? [:]
        let augmentBatchSection = paramsSection["augment_batch"] as? [String: Any] ?? [:]
        let shuffleBatchSection = paramsSection["shuffle_batch"] as? [String: Any] ?? [:]

        return KoAstConfig(
            callSiteV2: KoAstCallSiteV2Config(
                useAstOnlyCallRewrite: parseBool(
                    v2Section["use_ast_only_call_rewrite"],
                    default: KoAstCallSiteV2Config.fallback.useAstOnlyCallRewrite
                ),
                disableRegexParamUseChannel: parseBool(
                    v2Section["disable_regex_param_use_channel"],
                    default: KoAstCallSiteV2Config.fallback.disableRegexParamUseChannel
                ),
                failOnUnmappedCall: parseBool(
                    v2Section["fail_on_unmapped_call"],
                    default: KoAstCallSiteV2Config.fallback.failOnUnmappedCall
                ),
                disableLegacyCallFallback: parseBool(
                    v2Section["disable_legacy_call_fallback"],
                    default: KoAstCallSiteV2Config.fallback.disableLegacyCallFallback
                )
            ),
            transformParams: KoAstTransformParamsConfig(
                paramUse: parseParamUse(paramsParamUse, fallback: .fallback),
                maxSyntheticParamCountPerMethod: parseInt(
                    syntheticSection["max_count_per_method"],
                    default: KoAstTransformParamsConfig.fallback.maxSyntheticParamCountPerMethod
                ),
                priorityBatch: KoAstParamBatchConfig(
                    minSelectPercent: parseInt(
                        batchSection["min_select_percent"],
                        default: KoAstParamBatchConfig.fallback.minSelectPercent
                    ),
                    maxSelectPercent: parseInt(
                        batchSection["max_select_percent"],
                        default: KoAstParamBatchConfig.fallback.maxSelectPercent
                    ),
                    minWrapPerRun: parseInt(
                        batchSection["min_wrap_per_run"],
                        default: KoAstParamBatchConfig.fallback.minWrapPerRun
                    )
                ),
                renameBatch: KoAstParamRenameBatchConfig(
                    minSelectPercent: parseInt(
                        renameBatchSection["min_select_percent"],
                        default: KoAstParamRenameBatchConfig.fallback.minSelectPercent
                    ),
                    maxSelectPercent: parseInt(
                        renameBatchSection["max_select_percent"],
                        default: KoAstParamRenameBatchConfig.fallback.maxSelectPercent
                    ),
                    minRenamePerRun: parseInt(
                        renameBatchSection["min_rename_per_run"],
                        default: KoAstParamRenameBatchConfig.fallback.minRenamePerRun
                    )
                ),
                augmentBatch: KoAstParamAugmentBatchConfig(
                    minSelectPercent: parseInt(
                        augmentBatchSection["min_select_percent"],
                        default: KoAstParamAugmentBatchConfig.fallback.minSelectPercent
                    ),
                    maxSelectPercent: parseInt(
                        augmentBatchSection["max_select_percent"],
                        default: KoAstParamAugmentBatchConfig.fallback.maxSelectPercent
                    ),
                    minAugmentPerRun: parseInt(
                        augmentBatchSection["min_augment_per_run"],
                        default: KoAstParamAugmentBatchConfig.fallback.minAugmentPerRun
                    )
                ),
                shuffleBatch: KoAstParamShuffleBatchConfig(
                    minSelectPercent: parseInt(
                        shuffleBatchSection["min_select_percent"],
                        default: KoAstParamShuffleBatchConfig.fallback.minSelectPercent
                    ),
                    maxSelectPercent: parseInt(
                        shuffleBatchSection["max_select_percent"],
                        default: KoAstParamShuffleBatchConfig.fallback.maxSelectPercent
                    ),
                    minShufflePerRun: parseInt(
                        shuffleBatchSection["min_shuffle_per_run"],
                        default: KoAstParamShuffleBatchConfig.fallback.minShufflePerRun
                    )
                )
            ),
            transformRegroup: KoAstTransformRegroupConfig(
                paramUse: parseParamUse(regroupParamUse, fallback: .fallback),
                wrapBatch: KoAstRegroupWrapBatchConfig(
                    minSelectPercent: parseInt(
                        regroupWrapBatch["min_select_percent"],
                        default: KoAstRegroupWrapBatchConfig.fallback.minSelectPercent
                    ),
                    maxSelectPercent: parseInt(
                        regroupWrapBatch["max_select_percent"],
                        default: KoAstRegroupWrapBatchConfig.fallback.maxSelectPercent
                    )
                ),
                instanceStatic: KoAstRegroupWrapBatchConfig(
                    minSelectPercent: parseInt(
                        regroupInstanceStatic["min_select_percent"],
                        default: KoAstRegroupWrapBatchConfig(minSelectPercent: 15, maxSelectPercent: 35).minSelectPercent
                    ),
                    maxSelectPercent: parseInt(
                        regroupInstanceStatic["max_select_percent"],
                        default: KoAstRegroupWrapBatchConfig(minSelectPercent: 15, maxSelectPercent: 35).maxSelectPercent
                    )
                ),
                inheritSuperclass: KoAstRegroupInheritSuperclassConfig(
                    minSelectPercent: parseInt(
                        regroupInherit["min_select_percent"],
                        default: KoAstRegroupInheritSuperclassConfig.fallback.minSelectPercent
                    ),
                    maxSelectPercent: parseInt(
                        regroupInherit["max_select_percent"],
                        default: KoAstRegroupInheritSuperclassConfig.fallback.maxSelectPercent
                    )
                ),
                protocolHolder: KoAstRegroupProtocolHolderConfig(
                    minSelectPercent: parseInt(
                        regroupProtocolHolder["min_select_percent"],
                        default: KoAstRegroupProtocolHolderConfig.fallback.minSelectPercent
                    ),
                    maxSelectPercent: parseInt(
                        regroupProtocolHolder["max_select_percent"],
                        default: KoAstRegroupProtocolHolderConfig.fallback.maxSelectPercent
                    )
                )
            ),
            transformSplit: KoSplitTransformConfig(
                minSelectPercent: parseInt(
                    splitSection["min_select_percent"],
                    default: KoSplitTransformConfig.fallback.minSelectPercent
                ),
                maxSelectPercent: parseInt(
                    splitSection["max_select_percent"],
                    default: KoSplitTransformConfig.fallback.maxSelectPercent
                ),
                maxClosurePercent: parseInt(
                    splitSection["max_closure_percent"],
                    default: KoSplitTransformConfig.fallback.maxClosurePercent
                ),
                extraClosureParamProbabilityPercent: parseInt(
                    splitSection["extra_closure_param_probability_percent"],
                    default: KoSplitTransformConfig.fallback.extraClosureParamProbabilityPercent
                ),
                closureExtraParamUse: parseParamUse(
                    splitSection["closure_extra_param_use"] as? [String: Any] ?? [:],
                    fallback: KoSplitTransformConfig.fallback.closureExtraParamUse
                )
            ),
            transformControlFlow: parseControlFlow(controlFlowSection),
            transformReturnWrap: parseReturnWrap(returnWrapSection),
            transformVoidMerge: parseVoidMerge(voidMergeSection),
            transformCallChain: parseCallChain(callChainSection)
        )
    }

    private static func parseCallChain(_ json: [String: Any]) -> KoCallChainTransformConfig {
        let fallback = KoCallChainTransformConfig.fallback
        return KoCallChainTransformConfig(
            minSelectPercent: parseInt(json["min_select_percent"], default: fallback.minSelectPercent),
            maxSelectPercent: parseInt(json["max_select_percent"], default: fallback.maxSelectPercent),
            minChainLength: parseInt(json["min_chain_length"], default: fallback.minChainLength)
        )
    }

    private static func parseVoidMerge(_ json: [String: Any]) -> KoVoidMergeTransformConfig {
        let fallback = KoVoidMergeTransformConfig.fallback
        return KoVoidMergeTransformConfig(
            minSelectPercent: parseInt(json["min_select_percent"], default: fallback.minSelectPercent),
            maxSelectPercent: parseInt(json["max_select_percent"], default: fallback.maxSelectPercent),
            maxBranchesPerMethod: parseInt(json["max_branches_per_method"], default: fallback.maxBranchesPerMethod)
        )
    }

    private static func parseReturnWrap(_ json: [String: Any]) -> KoReturnWrapTransformConfig {
        let fallback = KoReturnWrapTransformConfig.fallback
        return KoReturnWrapTransformConfig(
            minSelectPercent: parseInt(json["min_select_percent"], default: fallback.minSelectPercent),
            maxSelectPercent: parseInt(json["max_select_percent"], default: fallback.maxSelectPercent),
            valueCollectionWeight: parseInt(json["value_collection_weight"], default: fallback.valueCollectionWeight),
            valueCarrierWeight: parseInt(json["value_carrier_weight"], default: fallback.valueCarrierWeight)
        )
    }

    private static func parseControlFlow(_ json: [String: Any]) -> KoControlFlowTransformConfig {
        let fallback = KoControlFlowTransformConfig.fallback
        let weightsJSON = json["family_weights"] as? [String: Any] ?? [:]
        var weights = fallback.familyWeights
        for (key, value) in weightsJSON {
            weights[key] = parseInt(value, default: weights[key] ?? 10)
        }

        let enabledRaw = json["enabled_pattern_ids"] as? [String]
        let enabled: Set<String>
        if let enabledRaw, !enabledRaw.isEmpty {
            enabled = Set(enabledRaw)
        } else {
            enabled = fallback.enabledPatternIDs
        }

        let sentinelRaw = json["sentinel_pool"] as? [String]
        let sentinelPool = (sentinelRaw?.isEmpty == false) ? sentinelRaw! : fallback.sentinelPool

        return KoControlFlowTransformConfig(
            minSelectPercent: parseInt(json["min_select_percent"], default: fallback.minSelectPercent),
            maxSelectPercent: parseInt(json["max_select_percent"], default: fallback.maxSelectPercent),
            maxPerMethod: parseInt(json["max_per_method"], default: fallback.maxPerMethod),
            maxElseBodyLines: parseInt(json["max_else_body_lines"], default: fallback.maxElseBodyLines),
            maxSwitchCases: parseInt(json["max_switch_cases"], default: fallback.maxSwitchCases),
            allowGuardBindings: parseBool(json["allow_guard_bindings"], default: fallback.allowGuardBindings),
            sentinelPool: sentinelPool,
            enabledPatternIDs: enabled,
            familyWeights: weights
        )
    }

    private static func parseParamUse(
        _ json: [String: Any],
        fallback: KoAstParamUseConfig
    ) -> KoAstParamUseConfig {
        KoAstParamUseConfig(
            maxPerTemplateGroup: parseInt(
                json["max_per_template_group"],
                default: fallback.maxPerTemplateGroup
            ),
            insertProbabilityPercent: parseInt(
                json["insert_probability_percent"],
                default: fallback.insertProbabilityPercent
            )
        )
    }

    private static func parseInt(_ value: Any?, default defaultValue: Int) -> Int {
        if let intValue = value as? Int { return intValue }
        if let number = value as? NSNumber { return number.intValue }
        if let string = value as? String, let parsed = Int(string) { return parsed }
        return defaultValue
    }

    private static func parseBool(_ value: Any?, default defaultValue: Bool) -> Bool {
        if let boolValue = value as? Bool { return boolValue }
        if let number = value as? NSNumber { return number.boolValue }
        if let string = value as? String {
            switch string.lowercased() {
            case "true", "1", "yes": return true
            case "false", "0", "no": return false
            default: break
            }
        }
        return defaultValue
    }
}
