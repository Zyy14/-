//
//  KoDependencyContainer.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import Foundation

/// 依赖注入容器
public class KoDependencyContainer {
    
    // MARK: - Singleton
    public static let `default` = KoDependencyContainer()
    
    // MARK: - Core Services
    public lazy var ko_networkClient: KoNetworkClient = {
        return KoNetworkClient()
    }()
    
    // MARK: - Repositories
    public lazy var ko_userRepository: KoUserRepository = {
        return KoUserRepository()
    }()
    
    public lazy var ko_configRepository: KoConfigRepository = {
        return KoConfigRepository()
    }()
    
    // MARK: - Services
    public lazy var ko_authService: KoAuthService = {
        return KoAuthService()
    }()
    
    public lazy var ko_configService: KoConfigService = {
        return KoConfigService()
    }()
    
    public lazy var ko_analyticsService: KoAnalyticsManager = {
        return KoAnalyticsManager()
    }()
    
    public lazy var ko_languageService: KoLanguageManager = {
        return KoLanguageManager()
    }()
}
