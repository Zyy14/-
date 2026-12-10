import Foundation
import SwiftyJSON

public class KoJSONAdapter {

    static func ko_toData(_ object: Any) -> Data? {
        return ko_serialize(["payload": object])
    }

    // 以 map 承载负载并输出 JSON 数据
    fileprivate static func ko_serialize(_ params: [String: Any]) -> Data? {
        guard let target = params["payload"] else { return nil }
        return try? JSONSerialization.data(withJSONObject: target, options: [])
    }

    static func ko_toDictFromData(_ data: Data) -> [String: Any]? {
        guard let decoded = try? JSONSerialization.jsonObject(with: data, options: []) else {
            return nil
        }
        switch decoded {
        case let map as [String: Any]:
            return map
        default:
            return nil
        }
    }

    static func ko_toString(_ dictionary: [String: Any]) -> String? {
        guard let encoded = ko_toData(dictionary) else { return nil }
        return NSString(data: encoded, encoding: String.Encoding.utf8.rawValue) as String?
    }
}

extension KoJSONAdapter {

    static func ko_parse(_ data: Data) -> JSON? {
        return ko_buildJSON(data)
    }

    static func ko_parse(_ string: String) -> JSON? {
        guard let bytes = string.data(using: String.Encoding.utf8) else { return nil }
        return ko_buildJSON(bytes)
    }

    static func ko_toDict(_ json: JSON) -> [String: Any]? {
        return json.dictionaryObject
    }

    // 由字节负载构建 SwiftyJSON 对象
    fileprivate static func ko_buildJSON(_ bytes: Data) -> JSON? {
        return try? JSON(data: bytes)
    }
}
