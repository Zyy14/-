import Foundation
import SwiftyJSON

public class KoJSONAdapter {

    static func ko_parse(_ data: Data) -> JSON? {
        do {
            return try JSON(data: data)
        } catch {
            return nil
        }
    }

    static func ko_parse(_ string: String) -> JSON? {
        return string.data(using: .utf8).flatMap { ko_parse($0) }
    }

    static func ko_toDict(_ json: JSON) -> [String: Any]? {
        return json.dictionaryObject
    }

    static func ko_toData(_ object: Any) -> Data? {
        guard JSONSerialization.isValidJSONObject(object) else { return nil }
        do {
            return try JSONSerialization.data(withJSONObject: object, options: [])
        } catch {
            return nil
        }
    }

    static func ko_toDictFromData(_ data: Data) -> [String: Any]? {
        return try? JSONSerialization.jsonObject(with: data, options: []) as? [String: Any]
    }

    static func ko_toString(_ dictionary: [String: Any]) -> String? {
        guard JSONSerialization.isValidJSONObject(dictionary) else { return nil }
        guard let encoded = try? JSONSerialization.data(withJSONObject: dictionary, options: []) else { return nil }
        return String(data: encoded, encoding: .utf8)
    }
}
