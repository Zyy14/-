import Foundation

enum KoNetworkAction {
    case request(url: String, parameters: [String: Any]?, completion: (KoResponseModel) -> Void)
    case response(model: KoResponseModel)

    // Wraps a response model into a network action
    static func ko_response(model: KoResponseModel) -> KoNetworkAction {
        return .response(model: model)
    }

    // Reports whether this action carries an outbound request
    func ko_isRequest() -> Bool {
        switch self {
        case .request(_, _, _):
            return true
        case .response(model: _):
            return false
        }
    }

    // Surfaces the request URL, or nil for a response action
    var ko_url: String? {
        switch self {
        case .request(let path, _, _):
            return path
        case .response:
            return nil
        }
    }

    // Surfaces the request parameters, or nil for a response action
    var ko_parameters: [String: Any]? {
        if case .request(_, let params, _) = self {
            return params
        }
        return nil
    }

    // Surfaces the completion handler, or nil for a response action
    var ko_completion: ((KoResponseModel) -> Void)? {
        var handler: ((KoResponseModel) -> Void)?
        if case let .request(_, _, callback) = self {
            handler = callback
        }
        return handler
    }
}
