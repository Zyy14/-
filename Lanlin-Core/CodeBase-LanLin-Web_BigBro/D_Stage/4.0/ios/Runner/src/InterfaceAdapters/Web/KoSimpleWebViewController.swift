//
//  KoSimpleWebViewController.swift
//  Swift-Web
//
//  Created by apple on 2025/7/28.
//

import UIKit
@preconcurrency import WebKit
import SnapKit

class KoSimpleWebViewController: KoBaseViewController {

    var ko_prefersNavigationBarHidden = false
    var ko_webView: WKWebView!
    var ko_url: URL?
    var ko_progressView: UIProgressView!

    private var ko_progressRhythm: KoLiteWebProgressRhythmMachine?

    override func viewDidLoad() {
        super.viewDidLoad()
        ko_installChromeShell()
        KoApp.default.ko_onSimpleWebShow?(true)
    }

    override func observeValue(forKeyPath keyPath: String?, of object: Any?, change: [NSKeyValueChangeKey: Any]?, context: UnsafeMutableRawPointer?) {
        if keyPath == "estimatedProgress" {
            ko_progressRhythm?.ko_mergeEngineProgress(Float(ko_webView.estimatedProgress))
        } else {
            super.observeValue(forKeyPath: keyPath, of: object, change: change, context: context)
        }
    }

    deinit {
        ko_progressRhythm?.ko_dismantle()
        ko_webView?.removeObserver(self, forKeyPath: "estimatedProgress")
        KoApp.default.ko_onSimpleWebShow?(false)
    }

    private func ko_installChromeShell() {
        navigationController?.setNavigationBarHidden(true, animated: false)

        let config = KoLiteWebSurfaceAssembler.ko_buildBridgedProcessConfiguration(listener: self)
        ko_webView = KoLiteWebSurfaceAssembler.ko_materializeInlineBrowseCanvas(configuration: config, seedURL: ko_url)
        ko_webView.navigationDelegate = self
        ko_webView.uiDelegate = self
        view.addSubview(ko_webView)

        if ko_prefersNavigationBarHidden {
            KoLiteWebChromeStackCoordinator.ko_stackCanvasFullBleed(ko_canvas: ko_webView, ko_hostRoot: view)
        } else {
            KoLiteWebChromeStackCoordinator.ko_stackCanvasUnderBackChevron(
                ko_canvas: ko_webView,
                ko_hostRoot: view,
                ko_popActor: self,
                ko_popAction: #selector(ko_onBack)
            )
        }

        KoLiteWebChromeStackCoordinator.ko_bindNavPopPrecedesCanvasPan(ko_canvas: ko_webView, ko_navigator: navigationController)
        ko_mountProgressLane()
    }

    private func ko_mountProgressLane() {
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

        let rhythm = KoLiteWebProgressRhythmMachine(progressBar: ko_progressView)
        ko_progressRhythm = rhythm
        rhythm.ko_beginSyntheticRamp()
        ko_webView.addObserver(self, forKeyPath: "estimatedProgress", options: [.new], context: nil)
    }

    @objc func ko_onBack() {
        navigationController?.popViewController(animated: true)
    }
}

extension KoSimpleWebViewController: WKNavigationDelegate, WKUIDelegate, WKScriptMessageHandler {

    func webView(_ webView: WKWebView, decidePolicyFor navigationAction: WKNavigationAction, decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        decisionHandler(.allow)
    }

    func webView(_ webView: WKWebView, didStartProvisionalNavigation navigation: WKNavigation!) {
        ko_progressRhythm?.ko_rewindForNewNavigation()
    }

    func webView(_ webView: WKWebView, decidePolicyFor navigationResponse: WKNavigationResponse, decisionHandler: @escaping (WKNavigationResponsePolicy) -> Void) {
        decisionHandler(.allow)
    }

    @available(iOS 15.0, *)
    func webView(_ webView: WKWebView, requestMediaCapturePermissionFor origin: WKSecurityOrigin, initiatedByFrame frame: WKFrameInfo, type: WKMediaCaptureType, decisionHandler: @escaping (WKPermissionDecision) -> Void) {
        decisionHandler(.grant)
    }

    func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {
        if message.name == KoLiteWebSurfaceAssembler.ko_scriptPortalCloseLabel {
            ko_onBack()
        }
    }
}
