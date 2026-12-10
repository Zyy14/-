import Foundation

public class KoResponseModel {

    public var ko_code: Int = 0
    public var ko_msg: String = ""
    public var ko_data: Any?

    public init(code: Int, msg: String, data: Any?) {
        self.ko_code = code
        self.ko_msg = msg
        self.ko_data = data
    }

    public func ko_toJson() -> [String: Any] {
        let fields: [(String, Any)] = [
            ("code", ko_code),
            ("msg", ko_msg),
            ("data", ko_resolvedPayload())
        ]
        return fields.reduce(into: [String: Any]()) { dict, pair in
            dict[pair.0] = pair.1
        }
    }

    public func ko_isSuccess() -> Bool {
        guard ko_code != 0 else { return true }
        return false
    }

    /// 解析数据载荷
    private func ko_resolvedPayload() -> Any {
        if let existing = ko_data {
            return existing
        }
        return [String: Any]()
    }
}
