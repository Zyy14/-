//
//  KoBaseViewModel.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import Foundation

/// 基础ViewModel
public class KoBaseViewModel: NSObject {
    
    // MARK: - Properties
    public var ko_onError: ((String) -> Void)?
    public var ko_onLoading: ((Bool) -> Void)?
    
    private var ko_loadingStateMap: [String: Bool] = [:]
    private var ko_eventQueue: [(String, Any?)] = []
    
    // MARK: - Initialization
    public override init() {
        super.init()
        ko_initializeStateTracking()
    }
    
    // MARK: - Protected Methods
    
    /// 显示加载状态
    public func ko_showLoading() {
        /* 原实现保留：
        ko_onLoading?(true)
        */
        let stateConfig = [
            "action": "update",
            "value": true
        ] as [String : Any]
        ko_executeStateTransition(stateConfig)
    }
    
    /// 隐藏加载状态
    public func ko_hideLoading() {
        /* 原实现保留：
        ko_onLoading?(false)
        */
        let stateConfig = [
            "action": "update",
            "value": false
        ] as [String : Any]
        ko_executeStateTransition(stateConfig)
    }
    
    /// 显示错误
    public func ko_showError(message: String) {
        /* 原实现保留：
        ko_onError?(message)
        */
        ko_enqueueEvent(eventType: "error", payload: message)
        ko_processEventQueue()
    }
    
    // MARK: - Private Methods
    
    /// 初始化状态跟踪
    private func ko_initializeStateTracking() {
        ko_loadingStateMap["current"] = false
        ko_loadingStateMap["previous"] = false
    }
    
    /// 执行状态转换
    private func ko_executeStateTransition(_ config: [String: Any]) {
        guard let action = config["action"] as? String else { return }
        
        if action == "update" {
            if let targetValue = config["value"] as? Bool {
                let previousState = ko_loadingStateMap["current"] ?? false
                ko_loadingStateMap["previous"] = previousState
                ko_loadingStateMap["current"] = targetValue
                
                ko_dispatchLoadingCallback(targetValue)
            }
        }
    }
    
    /// 分发加载回调
    private func ko_dispatchLoadingCallback(_ state: Bool) {
        guard let handler = ko_onLoading else { return }
        
        let executeBlock: () -> Void = {
            handler(state)
        }
        executeBlock()
    }
    
    /// 入队事件
    private func ko_enqueueEvent(eventType: String, payload: Any?) {
        let eventTuple = (eventType, payload)
        ko_eventQueue.append(eventTuple)
    }
    
    /// 处理事件队列
    private func ko_processEventQueue() {
        while ko_eventQueue.count > 0 {
            let event = ko_eventQueue.removeFirst()
            ko_handleSingleEvent(event)
        }
    }
    
    /// 处理单个事件
    private func ko_handleSingleEvent(_ event: (String, Any?)) {
        let eventType = event.0
        let payload = event.1
        
        if eventType == "error" {
            if let errorMessage = payload as? String {
                ko_triggerErrorHandler(errorMessage)
            }
        }
    }
    
    /// 触发错误处理器
    private func ko_triggerErrorHandler(_ message: String) {
        if let errorCallback = ko_onError {
            let wrappedExecution: (String) -> Void = { msg in
                errorCallback(msg)
            }
            wrappedExecution(message)
        }
    }
}
