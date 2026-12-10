import Foundation
import SwiftSyntax

/// `ko_set` / `ko_setHost` 的 value 形参禁止生成 `nil`（会删键）；仅允许源码手写 teardown 清除。
enum KoStorageCallLiteralPolicy {
    static let storageMethods: Set<String> = ["ko_set", "ko_setHost"]

    /// regroup 增参后的存储/门面 API；sync 时为尾部装饰形参补稳定字面量。
    static let storageSyncMethods: Set<String> = [
        "ko_get", "ko_set", "ko_getHost", "ko_setHost",
        "ko_flag", "ko_flagHost", "ko_dict", "ko_attachHost",
    ]

    static func isStorageMethod(_ methodName: String) -> Bool {
        storageMethods.contains(methodName)
    }

    static func isStorageSyncMethod(_ methodName: String) -> Bool {
        storageSyncMethods.contains(methodName)
    }

    /// `ko_get("k")` 仅传 key 时，为 `user`/`label`/`feature` 等装饰形参生成实参（非 value 位）。
    static func isStoragePaddingParameter(
        methodName: String,
        spec: KoParamSpec,
        declarationParams: [KoParamSpec]
    ) -> Bool {
        if isStorageValueParameter(methodName: methodName, spec: spec, declarationParams: declarationParams) {
            return false
        }
        guard isStorageSyncMethod(methodName) else { return false }
        let regular = declarationParams.filter { !$0.isClosure }
        guard let index = regular.firstIndex(where: { $0.name == spec.name }) else { return false }
        switch methodName {
        case "ko_get", "ko_flag":
            return index >= 1
        case "ko_set":
            return index >= 2
        case "ko_getHost", "ko_flagHost", "ko_dict", "ko_attachHost":
            return index >= 2
        case "ko_setHost":
            return index >= 3
        default:
            return false
        }
    }

    /// 是否为存储 API 的 value 实参位（按声明顺序，不含 trailing closure）。
    static func isStorageValueParameter(
        methodName: String,
        spec: KoParamSpec,
        declarationParams: [KoParamSpec]
    ) -> Bool {
        guard isStorageMethod(methodName) else { return false }
        let regular = declarationParams.filter { !$0.isClosure }
        guard let index = regular.firstIndex(where: { $0.name == spec.name }) else { return false }
        switch methodName {
        case "ko_set":
            return index == 1
        case "ko_setHost":
            return index == 2
        default:
            return false
        }
    }

    /// 生成调用实参用的字面量；**永不返回** `nil`（删键语义）。
    static func generatedLiteral(for spec: KoParamSpec) -> String {
        if spec.isClosure || spec.typeText.contains("->") {
            return "{ _ in }"
        }
        if let text = spec.defaultValue, text != "nil" {
            return text
        }
        if let text = KoParamLiteralDefaults.literal(forTypeText: spec.typeText, permitNil: false) {
            return text
        }
        return KoParamLiteralDefaults.literalOrZero(forTypeText: spec.typeText)
    }

    static func generatedExpression(for spec: KoParamSpec) -> ExprSyntax {
        KoParamSyntaxFactory.parseExpr(generatedLiteral(for: spec))
    }
}
