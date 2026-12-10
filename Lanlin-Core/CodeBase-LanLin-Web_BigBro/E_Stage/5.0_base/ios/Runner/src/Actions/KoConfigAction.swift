import Foundation

enum KoConfigAction {
    case getConfig(completion: (Bool) -> Void)
    case getStrategy(completion: ([String: Any]) -> Void)
    case configLoaded(config: [String: Any], encConfig: [String: String], encKey: String)
    case strategyLoaded(strategy: [String: Any])
    case configFailed
    case updateLanguage(code: String)
}
