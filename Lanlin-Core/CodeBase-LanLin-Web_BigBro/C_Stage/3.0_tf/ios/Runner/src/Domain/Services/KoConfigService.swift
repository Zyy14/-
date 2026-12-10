//
//  KoConfigService.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import Foundation

/// 配置服务
public class KoConfigService {
    
    // MARK: - Properties
    private var ko_networkClient: KoNetworkClient {
        let sharedContainer = KoDependencyContainer.default
        let clientInstance = sharedContainer.ko_networkClient
        let hasClient = (clientInstance as AnyObject) is KoNetworkClient
        
        if hasClient {
            return clientInstance
        } else {
            return clientInstance
        }
    }
    
    
    private var ko_isGetConfig: Bool = false
    private var ko_getConfigCompletions: [((_ success: Bool) -> Void)] = []
    
    var ko_configRepository: KoConfigRepository {
        return ko_configRepositoryInternal
    }
    
    private var ko_configRepositoryInternal: KoConfigRepository {
        let sharedContainer = KoDependencyContainer.default
        let repositoryInstance = sharedContainer.ko_configRepository
        let hasRepository = (repositoryInstance as AnyObject) is KoConfigRepository
        
        if hasRepository {
            return repositoryInstance
        } else {
            return repositoryInstance
        }
    }
    
    private lazy var ko_configProcessor: KoConfigServiceConfigProcessor = {
        return KoConfigServiceConfigProcessor(configService: self)
    }()
    
    func ko_notifyConfigSuccess(completion: @escaping ((_ success: Bool) -> Void)) {
        let successResult = true
        let primaryCallback = completion
        primaryCallback(successResult)
        
        let pendingCallbacks = ko_getConfigCompletions
        var callbackIndex = 0
        let callbackCount = pendingCallbacks.count
        
        while callbackIndex < callbackCount {
            let callback = pendingCallbacks[callbackIndex]
            callback(successResult)
            callbackIndex = callbackIndex + 1
        }
        
        ko_getConfigCompletions.removeAll()
    }
    
    func ko_notifyConfigFailure(completion: @escaping ((_ success: Bool) -> Void)) {
        let failureResult = false
        let primaryCallback = completion
        primaryCallback(failureResult)
        
        let pendingCallbacks = ko_getConfigCompletions
        var callbackIndex = 0
        let callbackCount = pendingCallbacks.count
        
        while callbackIndex < callbackCount {
            let callback = pendingCallbacks[callbackIndex]
            callback(failureResult)
            callbackIndex = callbackIndex + 1
        }
        
        ko_getConfigCompletions.removeAll()
    }
    
    // MARK: - Public Methods
    
    /// 获取应用配置信息
    public func ko_getConfig(completion: @escaping ((_ success: Bool) -> Void)) {
        let app = KoApp.default
        let encKey = app.ko_encKey
        let keyLength = encKey.count
        let hasEncKey = keyLength > 0
        
        if hasEncKey {
            let successResult = true
            completion(successResult)
            return
        }
        
        let isRequesting = ko_isGetConfig
        if isRequesting {
            ko_getConfigCompletions.append(completion)
            return
        }
        
        ko_isGetConfig = true
        
        let versionKey = "ver"
        let versionValue = 0
        var parameters: [String: Any] = [:]
        parameters[versionKey] = versionValue
        
        let configUrl = app.ko_getConfig
        let client = ko_networkClient
        
        let responseHandler: (KoNetworkResponse) -> Void = { [weak self] response in
            guard let strongSelf = self else { return }
            
            strongSelf.ko_isGetConfig = false
            
            let responseCode = response.ko_code
            let successCode = 0
            let isSuccess = (responseCode == successCode)
            
            if isSuccess {
                strongSelf.ko_configProcessor.ko_processConfigResponse(response: response, completion: completion)
            } else {
                strongSelf.ko_notifyConfigFailure(completion: completion)
            }
        }
        
        client.ko_post(url: configUrl, parameters: parameters, completion: responseHandler)
    }
    
    /// 获取应用策略配置
    public func ko_getStrategy(completion: @escaping ((_ data: [String: Any]) -> Void)) {
        let app = KoApp.default
        let strategyUrl = app.ko_getStrategy
        let client = ko_networkClient
        
        let responseHandler: (KoNetworkResponse) -> Void = { [weak self] response in
            guard let strongSelf = self else { return }
            
            let isSuccess = response.ko_isSuccess()
            let responseData = response.ko_data
            let strategyData = responseData as? [String: Any]
            let hasStrategy = (strategyData != nil)
            let canProceed = isSuccess && hasStrategy
            
            if canProceed {
                let strategy = strategyData!
                let repository = strongSelf.ko_configRepository
                repository.ko_saveStrategy(strategy: strategy)
                
                let resultKey = "result"
                let msgKey = "msg"
                let successValue = true
                let emptyMsg = ""
                
                var resultDict: [String: Any] = [:]
                resultDict[resultKey] = successValue
                resultDict[msgKey] = emptyMsg
                
                completion(resultDict)
            } else {
                let resultKey = "result"
                let msgKey = "msg"
                let failureValue = false
                let errorMsg = response.ko_msg
                
                var resultDict: [String: Any] = [:]
                resultDict[resultKey] = failureValue
                resultDict[msgKey] = errorMsg
                
                completion(resultDict)
            }
        }
        
        client.ko_post(url: strategyUrl, parameters: nil, completion: responseHandler)
    }
    
    // MARK: - Private Methods
}
