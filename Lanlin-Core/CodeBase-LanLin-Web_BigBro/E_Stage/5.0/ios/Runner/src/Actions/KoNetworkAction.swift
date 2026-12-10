import Foundation

enum KoNetworkAction {
    case request(url: String, parameters: [String: Any]?, completion: (KoResponseModel) -> Void)
    case response(model: KoResponseModel)
}
