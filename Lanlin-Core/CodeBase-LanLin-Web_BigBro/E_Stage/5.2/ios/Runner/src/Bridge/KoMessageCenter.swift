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
        ko_forwardMessage(bundle: ["source": userContentController, "payload": message])
    }

    // Unpacks a bundled script message and relays it to the live delegate, skipping delivery once the delegate is released.
    private func ko_forwardMessage(bundle: [String: Any]) {
        guard let sink = ko_delegate,
              let source = bundle["source"] as? WKUserContentController,
              let payload = bundle["payload"] as? WKScriptMessage else {
            return
        }
        sink.userContentController(source, didReceive: payload)
    }
}
