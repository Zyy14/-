//
//  KoMessageCenter.swift
//  Runner
//

import WebKit

class KoWeakScriptMessageHandler: NSObject, WKScriptMessageHandler {

    weak var ko_delegate: WKScriptMessageHandler?

    init(delegate: WKScriptMessageHandler) {
        self.ko_delegate = delegate
        super.init()
    }

    func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {
        ko_delegate?.userContentController(userContentController, didReceive: message)
    }
}
