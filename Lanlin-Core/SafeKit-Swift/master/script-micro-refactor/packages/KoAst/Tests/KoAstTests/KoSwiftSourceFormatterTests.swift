import XCTest
@testable import KoAst

final class KoSwiftSourceFormatterTests: XCTestCase {
    func testRepairPostfixForceUnwrapSpacingOnSameLine() {
        let broken = "var key4 = (expr.line) !\nkey4 = key4.trim()"
        let fixed = KoSwiftSourceFormatter.repairPostfixForceUnwrapSpacing(broken)
        XCTAssertTrue(fixed.contains("(expr.line)!"))
        XCTAssertFalse(fixed.contains(") !"))
    }

    func testRepairPostfixForceUnwrapSpacingAcrossLines() {
        let broken = """
        var key4 =
            (KoKernel.ko_shared.ko_decode().line)
            !
        """
        let fixed = KoSwiftSourceFormatter.repairPostfixForceUnwrapSpacing(broken)
        XCTAssertTrue(fixed.contains(".line)!"))
        XCTAssertFalse(fixed.contains("\n            !"))
    }

    func testRepairPostfixForceUnwrapDoesNotAlterNotEqual() {
        let source = "if a != b { return }"
        XCTAssertEqual(KoSwiftSourceFormatter.repairPostfixForceUnwrapSpacing(source), source)
    }

    func testRepairKernelPropertyEqualitySpacing() {
        let broken = """
        let keyMissing = KoKernel.ko_shared.ko_ctxKey==
        nil
        """
        let fixed = KoSwiftSourceFormatter.repairKernelPropertyEqualitySpacing(broken)
        XCTAssertTrue(fixed.contains("ko_ctxKey == nil"))
        XCTAssertFalse(fixed.contains("ko_ctxKey=="))
    }

    func testRepairOptionalChainingMemberSpacingAfterReturnWrap() {
        let broken = "let _ = (KoR.ko_rootNavigation().0) ? .viewControllers.count"
        let fixed = KoSwiftSourceFormatter.repairOptionalChainingMemberSpacing(broken)
        XCTAssertTrue(fixed.contains(".0)?.viewControllers"), fixed)
        XCTAssertFalse(fixed.contains(") ? ."), fixed)
    }

    func testRepairOptionalChainingMemberSpacingPreservesTernaryEnum() {
        let source = "let x = (flag) ? .a : .b"
        XCTAssertEqual(KoSwiftSourceFormatter.repairOptionalChainingMemberSpacing(source), source)
    }

    func testRepairIdentifierElseSpacingFixesSublayerselse() {
        let broken = "guard let layers = viewDraft.layer.sublayerselse { return }"
        let fixed = KoSwiftSourceFormatter.repairIdentifierElseSpacing(broken)
        XCTAssertTrue(fixed.contains("sublayers else {"))
        XCTAssertFalse(fixed.contains("sublayerselse"))
    }

    func testRepairNSObjectSelfHashGateUsesViewDraftWhenPresent() {
        let source = "let _ = layers.count &+ self.hash"
        let withView = "var viewDraft = view\n" + source
        XCTAssertTrue(
            KoSwiftSourceFormatter.repairNSObjectSelfHashGate(withView)
                .contains("(viewDraft as AnyObject).hash")
        )
        XCTAssertTrue(
            KoSwiftSourceFormatter.repairNSObjectSelfHashGate(source)
                .contains("(self as AnyObject?)?.hash ?? 0")
        )
    }

    func testFormatRunnerBaselineRepairsForceUnwrapLikeKoR39C() {
        let broken = """
        var key4 =
            (KoKernel.ko_shared.ko_39c_3.ko_0cd_4.ko_cryptoBase64Decode(element: 6, dict["k4"]).line) !

            key4 = key4.replacingOccurrences(of: "\\r\\n", with: "")
        """
        let fixed = KoSwiftSourceFormatter.formatRunnerBaseline(broken)
        XCTAssertTrue(fixed.contains(".line)!"))
        XCTAssertFalse(fixed.contains(") !"))
    }
}
