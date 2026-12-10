import XCTest
@testable import Runner

/// 登录页 UI + 真实网络：启动页 Start → 登录 → 进度条 → Web 页。
final class KoLoginFlowTests: XCTestCase {
    private let kernel = KoKernel.ko_shared

    override func setUp() {
        super.setUp()
        KoTestSupport.clearPersistedLogin(kernel)
        KoTestSupport.presentLoginRoot(kernel)
        KoTestSupport.configureDevice(kernel)
    }

    func testLaunchStartLoginProgressThenWeb() {
        ko_waitUntil(timeout: 15) {
            guard let loginVc = KoTestSupport.loginViewController(kernel: self.kernel) else {
                return false
            }
            let launch = KoTestSupport.launchView(on: loginVc, kernel: self.kernel)
            let start = KoTestSupport.startButton(on: loginVc, kernel: self.kernel)
            return launch?.superview != nil
                && start?.isHidden == false
                && start?.title(for: .normal) == "Start"
        }

        guard let loginVc = KoTestSupport.loginViewController(kernel: kernel),
              let startBtn = KoTestSupport.startButton(on: loginVc, kernel: kernel) else {
            return XCTFail("login screen or Start button missing")
        }

        KoTestSupport.tapStartButton(startBtn, kernel: kernel)

        ko_waitUntil(timeout: 60) {
            KoTestSupport.webViewController(kernel: self.kernel) != nil
        }

        guard let webVc = KoTestSupport.webViewController(kernel: kernel) else {
            return XCTFail("web screen not shown after login")
        }

        ko_waitUntil(timeout: 20) {
            let progress = self.kernel.ko_getHost(webVc, "progress")
            let launch = self.kernel.ko_getHost(webVc, "launch")
            return progress != nil && launch?.superview != nil
                || self.kernel.ko_webView(webVc) != nil && launch == nil
        }

        ko_waitUntil(timeout: 90) {
            guard let web = self.kernel.ko_webView(webVc) else { return false }
            return self.kernel.ko_getHost(webVc, "launch") == nil && web.superview != nil
        }
    }
}
