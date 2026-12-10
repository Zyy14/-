import Foundation
import SwiftyJSON

public class KoJSONAdapter {

    // B3: 阶段处理 — 内部用 Result 包装解析结果再提取
    static func ko_parse(_ data: Data) -> JSON? {
        let result: Result<JSON, Error> = Result { try JSON(data: data) }
        switch result {
        case .success(let json): return json
        case .failure: return nil
        }
    }

    // A1: 条件分支树 — 显式展开编码失败路径
    static func ko_parse(_ string: String) -> JSON? {
        let encodings: [String.Encoding] = [.utf8]
        for encoding in encodings {
            if let data = string.data(using: encoding) {
                return ko_parse(data)
            }
        }
        return nil
    }

    // E1: 函数式 — 通过 flatMap 链式转换 dictionaryObject
    static func ko_toDict(_ json: JSON) -> [String: Any]? {
        return Optional(json).flatMap { $0.dictionaryObject }
    }

    // D1: 门面封装 — 将选项构建与序列化拆为两个关注点
    static func ko_toData(_ object: Any) -> Data? {
        guard JSONSerialization.isValidJSONObject(object) else { return nil }
        return try? JSONSerialization.data(withJSONObject: object, options: ko_serializationOptions())
    }

    /// 提供序列化写入选项
    static func ko_serializationOptions() -> JSONSerialization.WritingOptions {
        return []
    }

    // A3+B1: 层次分解+管道 — 先解析为 Any，再独立做类型转换
    static func ko_toDictFromData(_ data: Data) -> [String: Any]? {
        let parsed = try? JSONSerialization.jsonObject(with: data, options: [])
        return parsed.flatMap { $0 as? [String: Any] }
    }

    // C2: 策略模式 — 用编码策略闭包表驱动字符串生成
    static func ko_toString(_ dictionary: [String: Any]) -> String? {
        let strategies: [(Data) -> String?] = [
            { String(data: $0, encoding: .utf8) }
        ]
        guard let data = ko_toData(dictionary) else { return nil }
        return strategies.lazy.compactMap { $0(data) }.first
    }
}
