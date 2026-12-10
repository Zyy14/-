import XCTest
@testable import KoAst

final class KoRegroupFormattingFixerTests: XCTestCase {
    func testPreservesWeakSelfUnwrapGuard() {
        let source = """
        let routes: [String: () -> Void] = [
            "activate": { [weak self] in
                guard let self else { return }
                KoRHost.ko_activateHost(self)
            },
        ]
        """

        let repaired = KoRegroupFormattingFixer.repair(source)

        XCTAssertTrue(repaired.contains("[weak self]"), repaired)
        XCTAssertTrue(repaired.contains("guard let self else { return }"), repaired)
        XCTAssertTrue(repaired.contains("ko_activateHost(self)"), repaired)
    }
}
