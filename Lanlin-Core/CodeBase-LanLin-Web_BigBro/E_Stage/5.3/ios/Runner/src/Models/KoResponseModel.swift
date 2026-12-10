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

    /// 解析数据载荷
    private func ko_resolvedData() -> Any {
        guard let payload = ko_data else {
            return [:] as [String: Any]
        }
        return payload
    }

    public func ko_toJson() -> [String: Any] {
        var result: [String: Any] = [:]
        let assemblers: [(inout [String: Any]) -> Void] = [
            { dict in dict["code"] = self.ko_code },
            { dict in dict["msg"] = self.ko_msg },
            { dict in dict["data"] = self.ko_resolvedData() }
        ]
        for assembler in assemblers {
            assembler(&result)
        }
        return result
    }

    public func ko_isSuccess() -> Bool {
        return ko_code == 0
    }
}
