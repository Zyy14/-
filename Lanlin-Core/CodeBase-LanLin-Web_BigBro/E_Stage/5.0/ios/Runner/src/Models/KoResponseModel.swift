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
        var result: [String: Any] = [:]
        result["code"] = ko_code
        result["msg"] = ko_msg
        if let d = ko_data {
            result["data"] = d
        } else {
            result["data"] = [String: Any]()
        }
        return result
    }

    public func ko_isSuccess() -> Bool {
        let successCodes: Set<Int> = [0]
        return successCodes.contains(ko_code)
    }
}
