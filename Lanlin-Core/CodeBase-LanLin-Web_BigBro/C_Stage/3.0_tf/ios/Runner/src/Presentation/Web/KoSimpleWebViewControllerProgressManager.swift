//
//  KoSimpleWebViewControllerProgressManager.swift
//  Swift-Web
//
//  Created by Refactor on 2026/01/16.
//

import UIKit
import WebKit

/// 简单WebView进度管理辅助类
class KoSimpleWebViewControllerProgressManager {
    weak var viewController: KoSimpleWebViewController?
    private var ko_progressTimer: Timer?
    private var ko_initialProgressStartTime: Date?
    private var ko_hasPassedInitialPhase = false
    private var ko_hideProgressWorkItem: DispatchWorkItem?
    
    init(viewController: KoSimpleWebViewController) {
        self.viewController = viewController
    }
    
    /// 设置进度条
    func ko_setupProgressView() {
        guard let vc = viewController else { return }
        ko_createProgressBar(vc: vc)
        ko_layoutProgressBar(vc: vc)
        ko_startInitialProgress()
        ko_registerProgressObserver(vc: vc)
    }
    
    /// 创建进度条
    private func ko_createProgressBar(vc: KoSimpleWebViewController) {
        let style = UIProgressView.Style.bar
        vc.ko_progressView = UIProgressView(progressViewStyle: style)
        
        let progressColor = UIColor.systemBlue
        let trackColor = UIColor.clear
        let initialProgress: Float = 0.0
        
        vc.ko_progressView.progressTintColor = progressColor
        vc.ko_progressView.trackTintColor = trackColor
        vc.ko_progressView.progress = initialProgress
    }
    
    /// 布局进度条
    private func ko_layoutProgressBar(vc: KoSimpleWebViewController) {
        vc.view.addSubview(vc.ko_progressView)
        vc.view.bringSubviewToFront(vc.ko_progressView)
        
        let barHeight = 2
        vc.ko_progressView.snp.makeConstraints { make in
            make.top.equalTo(vc.ko_webView)
            make.leading.trailing.equalToSuperview()
            make.height.equalTo(barHeight)
        }
    }
    
    /// 注册进度观察者
    private func ko_registerProgressObserver(vc: KoSimpleWebViewController) {
        let keyPath = "estimatedProgress"
        let options: NSKeyValueObservingOptions = [.new]
        let ctx: UnsafeMutableRawPointer? = nil
        vc.ko_webView.addObserver(vc, forKeyPath: keyPath, options: options, context: ctx)
    }
    
    /// 开始前1秒的初始进度动画（0-20%）
    func ko_startInitialProgress() {
        ko_resetProgressState()
        ko_scheduleProgressTimer()
    }
    
    /// 重置进度状态
    private func ko_resetProgressState() {
        ko_progressTimer?.invalidate()
        ko_progressTimer = nil
        
        ko_initialProgressStartTime = Date()
        ko_hasPassedInitialPhase = false
        
        guard let vc = viewController else { return }
        let initialProgress: Float = 0.0
        vc.ko_progressView.progress = initialProgress
    }
    
    /// 调度进度计时器
    private func ko_scheduleProgressTimer() {
        let interval = 0.1
        let repeats = true
        
        ko_progressTimer = Timer.scheduledTimer(withTimeInterval: interval, repeats: repeats) { [weak self] timer in
            guard let strongSelf = self else {
                timer.invalidate()
                return
            }
            
            strongSelf.ko_handleProgressTick(timer)
        }
    }
    
    /// 处理进度更新
    private func ko_handleProgressTick(_ timer: Timer) {
        guard let startTime = ko_initialProgressStartTime else {
            timer.invalidate()
            return
        }
        
        let elapsed = Date().timeIntervalSince(startTime)
        let phaseDuration = 1.0
        let phaseCompleted = elapsed >= phaseDuration
        
        if phaseCompleted {
            ko_completeInitialPhase(timer)
        } else {
            ko_updateInitialPhaseProgress(elapsed, phaseDuration)
        }
    }
    
    /// 完成初始阶段
    private func ko_completeInitialPhase(_ timer: Timer) {
        guard let vc = viewController else { return }
        let targetProgress: Float = 0.2
        let currentProgress = vc.ko_progressView.progress
        
        if currentProgress < targetProgress {
            let animated = true
            vc.ko_progressView.setProgress(targetProgress, animated: animated)
        }
        
        ko_hasPassedInitialPhase = true
        timer.invalidate()
        ko_progressTimer = nil
    }
    
    /// 更新初始阶段进度
    private func ko_updateInitialPhaseProgress(_ elapsed: TimeInterval, _ duration: TimeInterval) {
        guard let vc = viewController else { return }
        let maxProgress: Float = 0.2
        let ratio = Float(elapsed / duration)
        let progress = ratio * maxProgress
        
        let currentProgress = vc.ko_progressView.progress
        let shouldUpdate = currentProgress < progress
        
        if shouldUpdate {
            let animated = false
            vc.ko_progressView.setProgress(progress, animated: animated)
        }
    }
    
    /// 更新进度（只在当前进度小于新进度时更新）
    func ko_updateProgress(_ newProgress: Float) {
        guard let vc = viewController else { return }
        let currentProgress = vc.ko_progressView.progress
        let shouldUpdate = currentProgress < newProgress
        
        if shouldUpdate {
            let animated = true
            vc.ko_progressView.setProgress(newProgress, animated: animated)
        }
    }
    
    /// 处理进度变化
    func ko_handleProgressChange() {
        guard let vc = viewController else { return }
        let progress = Float(vc.ko_webView.estimatedProgress)
        let completeThreshold: Float = 1.0
        let isComplete = progress >= completeThreshold
        
        if isComplete {
            ko_handleProgressComplete()
        } else {
            ko_handleProgressUpdate(progress)
        }
    }
    
    /// 处理进度完成
    private func ko_handleProgressComplete() {
        guard let vc = viewController else { return }
        ko_hideProgressWorkItem?.cancel()
        
        let finalProgress: Float = 1.0
        let animated = false
        vc.ko_progressView.setProgress(finalProgress, animated: animated)
        
        let hideDelay = 0.3
        let workItem = DispatchWorkItem { [weak self] in
            guard let strongSelf = self, let vc = strongSelf.viewController else { return }
            vc.ko_progressView.isHidden = true
        }
        ko_hideProgressWorkItem = workItem
        DispatchQueue.main.asyncAfter(deadline: .now() + hideDelay, execute: workItem)
    }
    
    /// 处理进度更新
    private func ko_handleProgressUpdate(_ progress: Float) {
        if ko_hasPassedInitialPhase {
            ko_updateProgress(progress)
        } else {
            let maxInitialProgress: Float = 0.3
            let limitedProgress = min(progress, maxInitialProgress)
            ko_updateProgress(limitedProgress)
        }
    }
    
    /// 取消待处理的隐藏任务
    func ko_cancelPendingHide() {
        ko_hideProgressWorkItem?.cancel()
        ko_hideProgressWorkItem = nil
    }
    
    /// 重置进度显示
    func ko_resetProgressDisplay() {
        guard let vc = viewController else { return }
        let visible = false
        let initialProgress: Float = 0.0
        vc.ko_progressView.isHidden = visible
        vc.ko_progressView.progress = initialProgress
    }
    
    deinit {
        ko_progressTimer?.invalidate()
        ko_progressTimer = nil
        ko_hideProgressWorkItem?.cancel()
        ko_hideProgressWorkItem = nil
    }
}
