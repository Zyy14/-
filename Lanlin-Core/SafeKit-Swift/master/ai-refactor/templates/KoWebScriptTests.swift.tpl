import XCTest
import WebKit
@testable import Runner

/// P1 · JS handler 注册与消息路由（KoWebSetup / KoWebScript / KoDelegateLogic）
final class KoWebScriptTests: XCTestCase {
    private let kernel = KoKernel.ko_shared

    func testScriptRegisterStoresHandlerNames() {
        let vc = UIViewController()
        kernel.ko_attachHost(vc)
        let ucc = WKUserContentController()
        kernel.ko_set("webMessageHandlers", "pay,close,share")
        let result = kernel.ko_webUserContentHandlers(ucc, vc)
        let names = kernel.ko_getHost(vc, "scriptHandlers") as? [String]
        XCTAssertNotNil(names)
        for expected in ["pay", "close", "share"] {
            XCTAssertTrue(names?.contains(expected) == true, "missing handler \(expected)")
        }
        #if DEBUG
        XCTAssertTrue(names?.contains("consoleLog") == true)
        #endif
        kernel.ko_scriptUnregister(vc, from: result)
    }

    func testWebMessageHandlersParsesCommaList() {
        kernel.ko_set("webMessageHandlers", " a , b , c ")
        let list = kernel.ko_webMessageHandlers()
        XCTAssertEqual(list, ["a", "b", "c"])
    }
}
