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
        ko_relayEnvelope(["controller": userContentController, "payload": message])
    }

    // 解包转发信封，把校验后的消息交给仍然存活的接收者
    private func ko_relayEnvelope(_ envelope: [String: Any]) {
        guard let receiver = ko_liveReceiver() else { return }
        guard let controller = envelope["controller"] as? WKUserContentController,
              let payload = envelope["payload"] as? WKScriptMessage else { return }
        receiver.userContentController(controller, didReceive: payload)
    }

    // 把弱引用代理折叠进集合，代理释放后自然解析为 nil
    private func ko_liveReceiver() -> WKScriptMessageHandler? {
        return [ko_delegate].compactMap({ $0 }).first
    }
}
