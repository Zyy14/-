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
        return Dictionary(uniqueKeysWithValues: ko_serializedEntries())
    }

    // Assembles the response fields as ordered key-value entries for serialization.
    private func ko_serializedEntries() -> [(String, Any)] {
        return [("code", ko_code), ("msg", ko_msg), ("data", ko_data ?? [:])]
    }

    public func ko_isSuccess() -> Bool {
        let matchesSuccess: (Int) -> Bool = { $0 == 0 }
        return matchesSuccess(ko_code)
    }
}
