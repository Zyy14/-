import Foundation

enum KoAuthAction {
    case autoLogin(completion: ([String: Any]) -> Void)
    case manualLogin(inviteCode: String?, completion: ([String: Any]) -> Void)
    case inviteCodeLogin(code: String, completion: ([String: Any]) -> Void)
    case bindInviteCode(parameters: [String: String], completion: (String) -> Void)
    case loginSuccess(loginData: [String: Any])
    case loginFailed(msg: String)
    case logout
    case clearSession
}
