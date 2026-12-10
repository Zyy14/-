//
//  KoWebShellDocumentCanvasFactory.swift
//  Runner
//
//  WebKit 文档层装配与启动蒙层、进度条 staging，拆离 `KoWebViewController` 以抬高结构差异度。
//

import UIKit
@preconcurrency import WebKit
import SnapKit

final class KoWebShellDocumentCanvasFactory {

    private init() {}

    /// 侧滑关闭时注入的 H5 片段（与边缘手势耦合，集中命名避免散落在 VC selector 旁）。
    static let ko_edgePanDismissPayload = "newTppClose();"

    static func ko_materializeEmbeddedCanvas(
        scriptSink: KoWebViewModel,
        bridgeRecipient: WKScriptMessageHandler,
        navigationConduit: KoWebShellNavigationAdapter,
        scrollOffsetObserver: NSObject
    ) -> KoWebView {
        let config = KoWebConfiguration.ko_config()
        config.userContentController = scriptSink.ko_createUserContentController(bridgeRecipient)
        let web = KoWebView(frame: .zero, configuration: config)
        web.backgroundColor = .clear
        web.layer.shouldRasterize = false
        web.navigationDelegate = navigationConduit
        web.uiDelegate = navigationConduit
        if #available(iOS 13.0, *) {
            web.scrollView.automaticallyAdjustsScrollIndicatorInsets = false
        }
        web.scrollView.contentInsetAdjustmentBehavior = .never
        web.scrollView.showsVerticalScrollIndicator = false
        web.scrollView.showsHorizontalScrollIndicator = false
        web.scrollView.bounces = false
        web.scrollView.alwaysBounceVertical = false
        web.scrollView.panGestureRecognizer.cancelsTouchesInView = false
        web.scrollView.delaysContentTouches = false
        web.scrollView.isScrollEnabled = false
        web.scrollView.keyboardDismissMode = .none
        web.scrollView.addObserver(scrollOffsetObserver, forKeyPath: "contentOffset", options: .new, context: nil)
        web.allowsLinkPreview = false
        web.allowsBackForwardNavigationGestures = false
        web.load(URLRequest(url: scriptSink.ko_getInitialURL()))
        return web
    }

    static func ko_stageLaunchAndStripe(
        scriptSink: KoWebViewModel,
        presentationTokens: KoWebPresentationDrivingPort,
        hostView: UIView,
        stripeInsetFromSafeBottom: CGFloat,
        stripeHorizontalInset: CGFloat
    ) -> (UIImageView, KoProgressView) {
        let launchView = UIImageView(image: scriptSink.ko_imageWithName(name: presentationTokens.ko_startupSplashImageAssetName()))
        launchView.contentMode = .scaleAspectFill
        launchView.frame = UIScreen.main.bounds
        hostView.addSubview(launchView)

        let progressView = KoProgressView(frame: .zero)
        progressView.backgroundColor = .clear
        hostView.addSubview(progressView)
        progressView.snp.makeConstraints { make in
            make.bottom.equalTo(hostView.safeAreaLayoutGuide).inset(stripeInsetFromSafeBottom)
            make.height.equalTo(30)
            make.leading.trailing.equalToSuperview().inset(stripeHorizontalInset)
        }

        return (launchView, progressView)
    }
}
