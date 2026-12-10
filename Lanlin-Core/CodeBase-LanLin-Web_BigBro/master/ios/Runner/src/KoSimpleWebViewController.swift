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
    
    override func viewDidLoad() {
        super.viewDidLoad()
        ko_setupViews()
        if let call = KoApp.default.ko_onSimpleWebShow {
            call(true)
        }
    }
    
    /// 设置简单WebView页面视图
    /// 功能：配置WebView和导航栏，设置约束和手势识别
    /// 重构检查重点：WebView配置的复用性，布局逻辑，手势处理
    func ko_setupViews() {
        navigationController?.setNavigationBarHidden(true, animated: false)
        
        let config = KoWebConfiguration.ko_config()

        let userContentController = WKUserContentController()
        userContentController.add(KoWeakScriptMessageHandler(delegate: self), name: "newTppClose")
        config.userContentController = userContentController
        
        ko_webView = WKWebView(frame: .zero, configuration: config)
        ko_webView.layer.shouldRasterize = false
        ko_webView.navigationDelegate = self
        ko_webView.uiDelegate = self
        ko_webView.scrollView.delaysContentTouches = false
        ko_webView.scrollView.isScrollEnabled = true
        ko_webView.scrollView.keyboardDismissMode = .none
        ko_webView.allowsBackForwardNavigationGestures = false
        if let url = ko_url {
            ko_webView.load(URLRequest(url: url))
        }
        view.addSubview(ko_webView)
        if ko_prefersNavigationBarHidden {
            view.backgroundColor = .black
            ko_webView.snp.makeConstraints { make in
                make.top.equalTo(view.snp_topMargin)
                make.leading.trailing.bottom.equalToSuperview()
            }
        } else {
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
        
        ko_webView.scrollView.panGestureRecognizer.require(toFail: self.navigationController!.interactivePopGestureRecognizer!)
    }
    
    /// 处理返回按钮点击
    /// 功能：弹出当前视图控制器，返回上一个页面
    /// 重构检查重点：导航控制器的安全性，页面销毁时的清理工作
    @objc func ko_onBack() {
        navigationController?.popViewController(animated: true)
    }
    
    deinit {
        if let call = KoApp.default.ko_onSimpleWebShow {
            call(false)
        }
    }
}

extension KoSimpleWebViewController: WKNavigationDelegate, WKUIDelegate, WKScriptMessageHandler {
    public func webView(_ webView: WKWebView, decidePolicyFor navigationAction: WKNavigationAction, decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        decisionHandler(.allow)
    }
    
    public func webView(_ webView: WKWebView, decidePolicyFor navigationResponse: WKNavigationResponse, decisionHandler: @escaping (WKNavigationResponsePolicy) -> Void) {
        decisionHandler(.allow)
    }
    
    @available(iOS 15.0, *)
    public func webView(_ webView: WKWebView, requestMediaCapturePermissionFor origin: WKSecurityOrigin, initiatedByFrame frame: WKFrameInfo, type: WKMediaCaptureType, decisionHandler: @escaping (WKPermissionDecision) -> Void) {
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
    /// 功能：配置WebView的基础参数，包括JavaScript、媒体播放等
    /// 重构检查重点：配置项的合理性，版本兼容性，安全性设置
    static func ko_config() -> WKWebViewConfiguration {
        let config = WKWebViewConfiguration()
        config.processPool = WKProcessPool()
        config.websiteDataStore = WKWebsiteDataStore.default()
        if #available(iOS 14.0, *) {
            let webpagePreferences = WKWebpagePreferences()
            webpagePreferences.allowsContentJavaScript = true
            config.defaultWebpagePreferences = webpagePreferences
        } else {
            let preferences = WKPreferences()
            preferences.javaScriptEnabled = true
            config.preferences = preferences
        }
        config.allowsInlineMediaPlayback = true
        config.mediaTypesRequiringUserActionForPlayback = []
        config.suppressesIncrementalRendering = false
        config.preferences.javaScriptCanOpenWindowsAutomatically = true
        return config
    }
}
