//
//  KoSimpleWebViewController.swift
//  Swift-Web
//
//  Created by apple on 2025/7/28.
//

import UIKit
@preconcurrency import WebKit

class KoSimpleWebViewController: KoBaseViewController {
    var ko_prefersNavigationBarHidden = false
    var ko_webView: WKWebView!
    var ko_url: URL?
    var ko_progressView: UIProgressView!
    private var ko_progressTimer: Timer?
    private var ko_initialProgressStartTime: Date?
    private var ko_hasPassedInitialPhase = false
    private var ko_hideProgressWorkItem: DispatchWorkItem?
    
    override func viewDidLoad() {
        super.viewDidLoad()
        ko_setupViews()
        if let call = KoApp.default.ko_onSimpleWebShow {
            call(true)
        }
    }
    
    /// 设置简单WebView页面视图
    func ko_setupViews() {
        navigationController?.setNavigationBarHidden(true, animated: false)
        let config = KoWebConfiguration.ko_config()
        let userContentController = WKUserContentController()
        userContentController.add(KoWeakScriptMessageHandler(delegate: self), name: "newTppClose")
        config.userContentController = userContentController
        ko_buildWebViewAndAddToView(config: config)
        ko_layoutWebViewAndOptionalBackBar(barHidden: ko_prefersNavigationBarHidden)
        ko_webView.scrollView.panGestureRecognizer.require(toFail: self.navigationController!.interactivePopGestureRecognizer!)
        ko_setupProgressView()
    }
    
    private func ko_buildWebViewAndAddToView(config: WKWebViewConfiguration) {
        ko_webView = WKWebView(frame: .zero, configuration: config)
        ko_webView.allowsBackForwardNavigationGestures = false
        ko_webView.scrollView.keyboardDismissMode = .none
        ko_webView.scrollView.isScrollEnabled = true
        ko_webView.scrollView.delaysContentTouches = false
        ko_webView.uiDelegate = self
        ko_webView.navigationDelegate = self
        ko_webView.layer.shouldRasterize = false
        if ko_url != nil {
            ko_webView.load(URLRequest(url: ko_url!))
        }
        view.addSubview(ko_webView)
    }
    
    private func ko_layoutWebViewAndOptionalBackBar(barHidden: Bool) {
        let mode = barHidden ? 1 : 0
        switch mode {
        case 1:
            view.backgroundColor = .black
            ko_webView.snp.makeConstraints { make in
                make.top.equalTo(view.snp_topMargin)
                make.leading.trailing.bottom.equalToSuperview()
            }
        default:
            view.backgroundColor = .white
            let backBtn = UIButton(type: .custom)
            backBtn.setTitle(" ← ", for: .normal)
            backBtn.setTitleColor(.black, for: .normal)
            backBtn.titleLabel?.font = .systemFont(ofSize: 24, weight: .medium)
            backBtn.addTarget(self, action: #selector(ko_onBack), for: .touchUpInside)
            view.addSubview(backBtn)
            backBtn.snp.makeConstraints { make in
                make.left.equalTo(8)
                make.top.equalTo(view.snp.topMargin)
                make.height.equalTo(44)
            }
            ko_webView.snp.makeConstraints { make in
                make.top.equalTo(backBtn.snp.bottom)
                make.leading.trailing.bottom.equalToSuperview()
            }
        }
    }
    
    /// 设置进度条
    func ko_setupProgressView() {
        ko_installProgressBar()
    }
    
    private func ko_installProgressBar() {
        ko_progressView = UIProgressView(progressViewStyle: .bar)
        ko_progressView.progressTintColor = .systemBlue
        ko_progressView.trackTintColor = .clear
        ko_progressView.progress = 0.0
        view.addSubview(ko_progressView)
        view.bringSubviewToFront(ko_progressView)
        ko_progressView.snp.makeConstraints { make in
            make.top.equalTo(ko_webView)
            make.leading.trailing.equalToSuperview()
            make.height.equalTo(2)
        }
        ko_startInitialProgress()
        var opts = NSKeyValueObservingOptions()
        opts.insert(.new)
        ko_webView.addObserver(self, forKeyPath: "estimatedProgress", options: opts, context: nil)
    }
    
    /// 开始前1秒的初始进度动画（0-20%）
    func ko_startInitialProgress() {
        ko_progressTimer?.invalidate()
        ko_progressTimer = nil
        ko_initialProgressStartTime = Date()
        ko_hasPassedInitialPhase = false
        ko_progressView.progress = 0.0
        ko_progressTimer = Timer.scheduledTimer(withTimeInterval: 0.1, repeats: true) { [weak self] timer in
            self?.ko_initialProgressTick(timer: timer)
        }
    }
    
    private func ko_initialProgressTick(timer: Timer) {
        guard let startTime = ko_initialProgressStartTime else {
            timer.invalidate()
            return
        }
        let elapsed = Date().timeIntervalSince(startTime)
        let phase = elapsed >= 1.0 ? 1 : 0
        switch phase {
        case 1:
            if ko_progressView.progress < 0.2 {
                ko_progressView.setProgress(0.2, animated: true)
            }
            ko_hasPassedInitialPhase = true
            timer.invalidate()
            ko_progressTimer = nil
        default:
            let progress = Float(elapsed / 1.0) * 0.2
            if ko_progressView.progress < progress {
                ko_progressView.setProgress(progress, animated: false)
            }
        }
    }
    
    /// 更新进度（只在当前进度小于新进度时更新）
    func ko_updateProgress(_ newProgress: Float) {
        if ko_shouldUpdateProgress(current: ko_progressView.progress, new: newProgress) {
            ko_progressView.setProgress(newProgress, animated: true)
        }
    }
    
    private func ko_shouldUpdateProgress(current: Float, new: Float) -> Bool {
        return current < new
    }
    
    override func observeValue(forKeyPath keyPath: String?, of object: Any?, change: [NSKeyValueChangeKey : Any]?, context: UnsafeMutableRawPointer?) {
        let isEstimatedProgress = (keyPath == "estimatedProgress")
        if !isEstimatedProgress {
            super.observeValue(forKeyPath: keyPath, of: object, change: change, context: context)
            return
        }
        let progress = Float(ko_webView.estimatedProgress)
        let completed = (progress >= 1.0)
        if completed {
            ko_hideProgressWorkItem?.cancel()
            ko_progressView.setProgress(1.0, animated: false)
            let workItem = DispatchWorkItem { [weak self] in
                self?.ko_progressView.isHidden = true
            }
            ko_hideProgressWorkItem = workItem
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.3, execute: workItem)
        } else {
            let limited = ko_hasPassedInitialPhase ? progress : min(progress, 0.3)
            ko_updateProgress(limited)
        }
    }
    
    /// 处理返回按钮点击
    @objc func ko_onBack() {
        navigationController?.popViewController(animated: true)
    }
    
    deinit {
        ko_progressTimer?.invalidate()
        ko_progressTimer = nil
        ko_hideProgressWorkItem?.cancel()
        ko_hideProgressWorkItem = nil
        ko_webView?.removeObserver(self, forKeyPath: "estimatedProgress")
        
        if let call = KoApp.default.ko_onSimpleWebShow {
            call(false)
        }
    }
}

extension KoSimpleWebViewController: WKNavigationDelegate, WKUIDelegate, WKScriptMessageHandler {
    public func webView(_ webView: WKWebView, decidePolicyFor navigationAction: WKNavigationAction, decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        decisionHandler(.allow)
    }
    
    public func webView(_ webView: WKWebView, didStartProvisionalNavigation navigation: WKNavigation!) {
        // 取消之前的隐藏任务
        ko_hideProgressWorkItem?.cancel()
        ko_hideProgressWorkItem = nil
        
        ko_progressView.isHidden = false
        ko_progressView.progress = 0.0
        ko_startInitialProgress()
    }
    
    public func webView(_ webView: WKWebView, decidePolicyFor navigationResponse: WKNavigationResponse, decisionHandler: @escaping (WKNavigationResponsePolicy) -> Void) {
        decisionHandler(.allow)
    }
    
    @available(iOS 15.0, *) public func webView(_ webView: WKWebView, requestMediaCapturePermissionFor origin: WKSecurityOrigin, initiatedByFrame frame: WKFrameInfo, type: WKMediaCaptureType, decisionHandler: @escaping (WKPermissionDecision) -> Void) {
        decisionHandler(.grant)
    }
    
    func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {
        if message.name == "newTppClose" {
            navigationController?.popViewController(animated: true)
        }
    }
}

class KoWebConfiguration {
    /// 创建WebView配置
    static func ko_config() -> WKWebViewConfiguration {
        let config = WKWebViewConfiguration()
        config.processPool = WKProcessPool()
        config.websiteDataStore = WKWebsiteDataStore.default()
        ko_applyVersionSpecificPreferences(config: config)
        config.allowsInlineMediaPlayback = true
        var emptyMedia = WKAudiovisualMediaTypes()
        config.mediaTypesRequiringUserActionForPlayback = emptyMedia
        config.suppressesIncrementalRendering = false
        config.preferences.javaScriptCanOpenWindowsAutomatically = true
        return config
    }
    
    private static func ko_applyVersionSpecificPreferences(config: WKWebViewConfiguration) {
        var step = 0
        if #available(iOS 14.0, *) { step = 1 }
        switch step {
        case 1:
            let webpagePreferences = WKWebpagePreferences()
            if #available(iOS 14.0, *) {
                webpagePreferences.allowsContentJavaScript = true
            }
            config.defaultWebpagePreferences = webpagePreferences
        default:
            let preferences = WKPreferences()
            preferences.javaScriptEnabled = true
            config.preferences = preferences
        }
    }
}
