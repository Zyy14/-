import XCTest
@testable import Runner

final class KoPostTests: XCTestCase {
    private let kernel = KoKernel.ko_shared

    override func setUp() {
        super.setUp()
        KoTestSupport.bootstrapAPI(kernel)
        KoTestSupport.configureDevice(kernel)
        kernel.ko_set("token", "")
        kernel.ko_set("encKey", nil)
        kernel.ko_set("config", nil)
    }

    /// 真实请求：先拉配置，再登录；两者均 code == 0 即通过。
    func testConfigThenLoginSuccess() {
        let configPath = (kernel.ko_get("path_getAppConfigPostV2") as? String) ?? ""
        let loginPath = (kernel.ko_get("path_securityOauth") as? String) ?? ""
        XCTAssertFalse(configPath.isEmpty)
        XCTAssertFalse(loginPath.isEmpty)

        var configRes: KoResponseModel?
        var loginRes: KoResponseModel?

        ko_waitForAsync(timeout: 30) { done in
            self.kernel.ko_post(configPath, parameters: ["ver": 0]) { res in
                configRes = res
                guard res.ko_code == 0 else {
                    print("[KoPostTests] config failed — code: \(res.ko_code ?? -1), msg: \(res.ko_msg ?? "")")
                    done()
                    return
                }
                guard self.applyConfig(from: res) else {
                    print("[KoPostTests] config parse failed — code: \(res.ko_code ?? -1), msg: \(res.ko_msg ?? "")")
                    done()
                    return
                }
                self.kernel.ko_post(loginPath, parameters: self.kernel.ko_manualLoginParameters()) { res in
                    loginRes = res
                    guard res.ko_code == 0 else {
                        print("[KoPostTests] login failed — code: \(res.ko_code ?? -1), msg: \(res.ko_msg ?? "")")
                        done()
                        return
                    }
                    done()
                }
            }
        }

        XCTAssertEqual(configRes?.ko_code, 0, "config should return code 0")
        XCTAssertNotNil(kernel.ko_get("encKey") as? String)
        XCTAssertNotNil(kernel.ko_get("config"))
        XCTAssertEqual(loginRes?.ko_code, 0, "login should return code 0")

        if loginRes?.ko_code == 0,
           let data = loginRes?.ko_data as? [String: Any],
           let userInfo = data["userInfo"] as? [String: Any] {
            print("[KoPostTests] userId: \(userInfo["userId"] ?? "nil")")
        }
    }

    private func applyConfig(from res: KoResponseModel) -> Bool {
        guard let dict = res.ko_data as? [String: String],
              let prepared = kernel.ko_getConfigPrepareKeys(dict),
              let json = kernel.ko_cryptoDecryptJSON(prepared.encrypted, key: prepared.key) else {
            return false
        }
        kernel.ko_set("encKey", prepared.key)
        kernel.ko_set("encConfig", dict)
        kernel.ko_set("config", json)
        kernel.ko_getConfigApplyItems(json)
        return true
    }
}
