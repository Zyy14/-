import Foundation
import SwiftyJSON

public class KoJSONAdapter {

    static func ko_parse(_ data: Data) -> JSON? {
        guard let object = try? JSONSerialization.jsonObject(with: data, options: []) else {
            return nil
        }
        return JSON(object)
    }

    static func ko_parse(_ string: String) -> JSON? {
        return ko_parse(Data(string.utf8))
    }

    static func ko_toDict(_ json: JSON) -> [String: Any]? {
        guard let pairs = json.dictionary else { return nil }
        var result = [String: Any]()
        for (key, value) in pairs {
            result[key] = value.object
        }
        return result
    }
}

extension KoJSONAdapter {

    static func ko_toData(_ object: Any) -> Data? {
        guard JSONSerialization.isValidJSONObject(object) else { return nil }
        return try? JSONSerialization.data(withJSONObject: object, options: [])
    }

    static func ko_toDictFromData(_ data: Data) -> [String: Any]? {
        let parsed = try? JSONSerialization.jsonObject(with: data, options: [])
        guard let table = parsed as? NSDictionary else { return nil }
        return table as? [String: Any]
    }

    static func ko_toString(_ dictionary: [String: Any]) -> String? {
        guard let payload = ko_toData(dictionary) else { return nil }
        return String(bytes: payload, encoding: .utf8)
    }
}
