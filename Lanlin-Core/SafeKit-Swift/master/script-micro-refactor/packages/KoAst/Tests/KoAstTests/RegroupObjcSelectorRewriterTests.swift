import XCTest
@testable import KoAst

final class RegroupObjcSelectorRewriterTests: XCTestCase {
    private func plan(routing: [String: KoRegroupObjcRoute]) -> KoRegroupPlan {
        KoRegroupPlan(
            seedLabel: "test",
            seedValue: 0,
            layer: 1,
            classCount: 1,
            classes: [],
            methodRouting: [:],
            objcMethodRouting: routing,
            delegateClasses: [],
            anchorMethods: [],
            containerPatches: [],
            hostFacadePatches: []
        )
    }

    private var notificationRoute: KoRegroupObjcRoute {
        KoRegroupObjcRoute(
            methodName: "ko_objc_webOnNotification",
            className: "KoR8FD_7",
            selectorType: "KoR8FD_7",
            targetAccessPath: "KoKernel.ko_shared.ko_8fd_7"
        )
    }

    func testRewritesLocalSelectorVariableAddObserver() {
        let source = """
        func ko_webSetupNotificationsRegister(_ names: [Notification.Name]) {
            let nc = NotificationCenter.default
            let selector = #selector(ko_objc_webOnNotification(_:))
            nc.addObserver(self, selector: selector, name: item, object: nil)
        }
        """
        let out = KoRegroupObjcSelectorRewriter.rewrite(
            source,
            plan: plan(routing: ["ko_objc_webOnNotification": notificationRoute])
        )
        XCTAssertTrue(out.contains("let selector = #selector(KoR8FD_7.ko_objc_webOnNotification(_:))"), out)
        XCTAssertTrue(
            out.contains("addObserver(KoKernel.ko_shared.ko_8fd_7, selector: selector,"),
            out
        )
        XCTAssertFalse(out.contains("addObserver(self, selector: selector,"), out)
    }

    func testRewritesInlineSelectorAddObserver() {
        let source = """
        nc.addObserver(self, selector: #selector(ko_objc_webOnNotification(_:)), name: name, object: nil)
        """
        let out = KoRegroupObjcSelectorRewriter.rewrite(
            source,
            plan: plan(routing: ["ko_objc_webOnNotification": notificationRoute])
        )
        XCTAssertTrue(
            out.contains("addObserver(KoKernel.ko_shared.ko_8fd_7, selector: #selector(KoR8FD_7.ko_objc_webOnNotification(_:)),"),
            out
        )
        XCTAssertFalse(out.contains("addObserver(self, selector:"), out)
    }

    func testSkipsLocalSelectorWhenNoCrossClassBinding() {
        let source = """
        let selector = #selector(sameClassHandler(_:))
        nc.addObserver(self, selector: selector, name: name, object: nil)
        """
        let out = KoRegroupObjcSelectorRewriter.rewrite(
            source,
            plan: plan(routing: ["ko_objc_webOnNotification": notificationRoute])
        )
        XCTAssertTrue(out.contains("addObserver(self, selector: selector,"), out)
    }

    func testMultipleLocalSelectorBindingsLastRouteWins() {
        let source = """
        func registerA() {
            let selector = #selector(ko_objc_handlerA(_:))
            nc.addObserver(self, selector: selector, name: a, object: nil)
        }
        func registerB() {
            let selector = #selector(ko_objc_handlerB(_:))
            nc.addObserver(self, selector: selector, name: b, object: nil)
        }
        """
        let routing: [String: KoRegroupObjcRoute] = [
            "ko_objc_handlerA": KoRegroupObjcRoute(
                methodName: "ko_objc_handlerA",
                className: "KoRA",
                selectorType: "KoRA",
                targetAccessPath: "KoRA.ko_a"
            ),
            "ko_objc_handlerB": KoRegroupObjcRoute(
                methodName: "ko_objc_handlerB",
                className: "KoRB",
                selectorType: "KoRB",
                targetAccessPath: "KoRB.ko_b"
            ),
        ]
        let out = KoRegroupObjcSelectorRewriter.rewrite(source, plan: plan(routing: routing))
        // Known limitation: file-level replace; last matching route overwrites all local-selector sites.
        XCTAssertFalse(out.contains("addObserver(self, selector: selector,"), out)
        XCTAssertEqual(
            out.components(separatedBy: "addObserver(KoRB.ko_b, selector: selector,").count - 1,
            2,
            out
        )
    }
}
