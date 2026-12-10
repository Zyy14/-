import XCTest
@testable import Runner

/// P0 · 启动进度条不被 launch 遮罩挡住（KoWebSetup.swift）
final class KoWebUILayoutTests: XCTestCase {
    private let kernel = KoKernel.ko_shared

    func testProgressViewAboveLaunchOverlay() {
        let vc = kernel.ko_makeWebHost()
        vc.loadViewIfNeeded()
        kernel.ko_installContent(vc)
        let host = kernel.ko_hostView(vc)

        // 与 ko_webSetupUI 相同子步骤顺序：launch → progress（不加载 WebView）
        kernel.ko_attachLaunchOverlay(host, vc)
        kernel.ko_webSetupUIProgress(host, vc)

        guard let launch = kernel.ko_getHost(vc, "launch") as? UIView,
              let progress = kernel.ko_getHost(vc, "progress") as? UIView else {
            return XCTFail("missing launch or progress")
        }
        XCTAssertEqual(launch.superview, host)
        XCTAssertEqual(progress.superview, host)
        guard let launchIdx = host.subviews.firstIndex(of: launch),
              let progressIdx = host.subviews.firstIndex(of: progress) else {
            return XCTFail("subviews not in host")
        }
        XCTAssertGreaterThan(progressIdx, launchIdx, "progress must be above launch overlay")
    }
}
