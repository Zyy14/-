import Foundation
import SwiftyJSON

public class KoJSONAdapter {

    static func ko_parse(_ data: Data) -> JSON? {
        let json = try? JSON(data: data)
        return json
    }

    static func ko_parse(_ string: String) -> JSON? {
        guard let data = string.data(using: .utf8) else { return nil }
        return ko_parse(data)
    }

    static func ko_toDict(_ json: JSON) -> [String: Any]? {
        return json.dictionaryObject
    }

    static func ko_toData(_ object: Any) -> Data? {
        return try? JSONSerialization.data(withJSONObject: object, options: [])
    }

    static func ko_toDictFromData(_ data: Data) -> [String: Any]? {
        return try? JSONSerialization.jsonObject(with: data, options: []) as? [String: Any]
    }

    static func ko_toString(_ dictionary: [String: Any]) -> String? {
        guard let data = ko_toData(dictionary) else { return nil }
        return String(data: data, encoding: .utf8)
    }
}
