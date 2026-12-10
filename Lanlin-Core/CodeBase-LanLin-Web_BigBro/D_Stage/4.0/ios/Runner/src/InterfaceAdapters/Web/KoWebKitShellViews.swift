//
//  KoWebKitShellViews.swift
//  Runner
//
//  Web 壳层专用 WKWebView 子类与弱引用 ScriptMessageHandler，供 `KoWebViewController` 装配。
//

import UIKit
@preconcurrency import WebKit

class KoWebView: WKWebView {
    override var inputAccessoryView: UIView? {
        return nil
    }
}

class KoWeakScriptMessageHandler: NSObject, WKScriptMessageHandler {
    weak var delegate: WKScriptMessageHandler?

    init(delegate: WKScriptMessageHandler) {
        self.delegate = delegate
    }

    func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {
        delegate?.userContentController(userContentController, didReceive: message)
    }
}
