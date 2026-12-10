import XCTest
@testable import KoAst

/// Carrier 声明 / 赋值 / 比较表达式：每种载体独立单测。
final class ControlFlowCarrierUnitTests: XCTestCase {

    private func emitter(_ kind: KoControlFlowCarrierKind) -> KoControlFlowCarrierEmitter {
        KoControlFlowCarrierEmitter(kind: kind, name: "_cf_carrier")
    }

    func testCarrier_string_declareAndDispatch() {
        let c = emitter(.string)
        XCTAssertTrue(c.declareVar().contains("var _cf_carrier"))
        XCTAssertEqual(c.activateAssign(sentinel: "hit", at: 0), "_cf_carrier = \"hit\"")
        XCTAssertEqual(c.dispatchIfCondition(sentinel: "hit", at: 0), "_cf_carrier == \"hit\"")
        XCTAssertEqual(c.switchCaseLabel(sentinel: "hit", at: 0), "\"hit\"")
    }

    func testCarrier_int_declareAndDispatch() {
        let c = emitter(.int)
        XCTAssertTrue(c.declareVar().contains("Int"))
        XCTAssertEqual(c.activateAssign(sentinel: "x", at: 2), "_cf_carrier = 3")
        XCTAssertEqual(c.dispatchIfCondition(sentinel: "x", at: 2), "_cf_carrier == 3")
    }

    func testCarrier_bool_declareAndDispatch() {
        let c = emitter(.bool)
        XCTAssertEqual(c.activateAssign(sentinel: "t", at: 0), "_cf_carrier = true")
        XCTAssertEqual(c.deactivateAssign(sentinel: "f", at: 1), "_cf_carrier = false")
        XCTAssertEqual(c.dispatchIfCondition(sentinel: "t", at: 0), "_cf_carrier")
        XCTAssertEqual(c.switchCaseLabel(sentinel: "t", at: 0), "true")
    }

    func testCarrier_stringArray_declareAndDispatch() {
        let c = emitter(.stringArray)
        XCTAssertTrue(c.declareVar().contains("[String]"))
        XCTAssertEqual(c.activateAssign(sentinel: "k", at: 0), "_cf_carrier.append(\"k\")")
        XCTAssertEqual(c.dispatchIfCondition(sentinel: "k", at: 0), "_cf_carrier.contains(\"k\")")
    }

    func testCarrier_stringSet_declareAndDispatch() {
        let c = emitter(.stringSet)
        XCTAssertTrue(c.declareVar().contains("Set<String>"))
        XCTAssertEqual(c.activateAssign(sentinel: "k", at: 0), "_cf_carrier.insert(\"k\")")
    }

    func testCarrier_stringDictionary_declareAndDispatch() {
        let c = emitter(.stringDictionary)
        XCTAssertTrue(c.declareVar().contains("[String: Bool]"))
        XCTAssertEqual(c.activateAssign(sentinel: "k", at: 0), "_cf_carrier[\"k\"] = true")
        XCTAssertEqual(c.dispatchIfCondition(sentinel: "k", at: 0), "_cf_carrier[\"k\"] == true")
    }

    func testCarrierRegistry_boolRejectedForMultiBranch() {
        let site = ControlFlowTestSupport.collect(ControlFlowTestSupport.ifElse)[0]
        XCTAssertFalse(KoControlFlowCarrierRegistry.eligible(for: .fs07, site: site).contains(.bool))
        XCTAssertFalse(KoControlFlowCarrierRegistry.eligible(for: .fs17, site: site).contains(.bool))
    }

    func testCarrierRegistry_fs04_fs14_fs15_intOnly() {
        let site = ControlFlowTestSupport.collect(ControlFlowTestSupport.simpleIf)[0]
        XCTAssertEqual(KoControlFlowCarrierRegistry.eligible(for: .fs04, site: site), [.int])
        XCTAssertEqual(KoControlFlowCarrierRegistry.eligible(for: .fs14, site: site), [.int])
        XCTAssertEqual(KoControlFlowCarrierRegistry.eligible(for: .fs15, site: site), [.int])
    }
}
