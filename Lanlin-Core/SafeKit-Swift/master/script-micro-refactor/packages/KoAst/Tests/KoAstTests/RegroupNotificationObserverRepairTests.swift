import XCTest
@testable import KoAst

final class RegroupNotificationObserverRepairTests: XCTestCase {
    private func plan(target: String) -> KoRegroupPlan {
        KoRegroupPlan(
            seedLabel: "test",
            seedValue: 0,
            layer: 1,
            classCount: 1,
            classes: [],
            methodRouting: [:],
            objcMethodRouting: [
                "ko_objc_webOnNotification": KoRegroupObjcRoute(
                    methodName: "ko_objc_webOnNotification",
                    className: "KoRADA_4",
                    selectorType: "KoRADA_4",
                    targetAccessPath: target
                ),
            ],
            delegateClasses: [],
            anchorMethods: [],
            containerPatches: [],
            hostFacadePatches: []
        )
    }

    func testRepairsUsingObjcRouteTarget() {
        let input = """
        if handler == 6 {
            NotificationCenter.default.removeObserver(kernel)
        }
        """
        let output = KoRegroupNotificationObserverRepair.repair(input, regroupPlan: plan(target: "KoRADA_4.ko_current"))
        XCTAssertTrue(output.contains("removeObserver(KoRADA_4.ko_current)"), output)
        XCTAssertFalse(output.contains("KoKernel.ko_shared"), output)
    }

    func testRepairsSelfUsingObjcRouteTarget() {
        let input = "NotificationCenter.default.removeObserver(self)"
        let output = KoRegroupNotificationObserverRepair.repair(
            input,
            regroupPlan: plan(target: "KoKernel.ko_shared.ko_ada_4")
        )
        XCTAssertEqual(output, "NotificationCenter.default.removeObserver(KoKernel.ko_shared.ko_ada_4)")
    }

    func testInfersTargetFromAddObserverInSameText() {
        let input = """
        nc.addObserver(
            KoRADA_4.ko_current, selector: #selector(KoRADA_4.ko_objc_webOnNotification), name: name, object: nil)
        NotificationCenter.default.removeObserver(self)
        """
        let output = KoRegroupNotificationObserverRepair.repair(input)
        XCTAssertTrue(output.contains("removeObserver(KoRADA_4.ko_current)"), output)
    }

    func testNoOpWhenTargetUnknown() {
        let input = "NotificationCenter.default.removeObserver(self)"
        XCTAssertEqual(KoRegroupNotificationObserverRepair.repair(input), input)
    }

    func testObjcSelectorRewriterAlsoFixesRemoveObserver() {
        let source = """
        func ko_teardown() {
            NotificationCenter.default.removeObserver(self)
        }
        """
        let out = KoRegroupObjcSelectorRewriter.rewrite(source, plan: plan(target: "KoRADA_4.ko_current"))
        XCTAssertTrue(out.contains("removeObserver(KoRADA_4.ko_current)"), out)
    }
}
