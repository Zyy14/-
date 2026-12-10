import XCTest
@testable import Runner

/// P0 · 请求加解密（KoData.swift）
/// 生成后请补 golden 向量：在 baseline 分支跑 encrypt 固化 EXPECTED 字符串。
final class KoCryptoTests: XCTestCase {
    private let kernel = KoKernel.ko_shared

    override func setUp() {
        super.setUp()
    }

    func testEncryptDecryptRoundTrip() {
        let key = "01234567890123456789012345678901"
        let plain: [String: Any] = ["userId": "123", "action": "login"]
        guard let enc = kernel.ko_cryptoEncryptDict(plain, key: key),
              let encStr = String(data: enc, encoding: .utf8),
              let dec = kernel.ko_cryptoDecryptJSON(encStr, key: key) else {
            return XCTFail("encrypt/decrypt failed")
        }
        XCTAssertEqual(dec["userId"] as? String, "123")
        XCTAssertEqual(dec["action"] as? String, "login")
    }

    // TODO(golden): 从 baseline 分支固化输出，重构后必须一致
    func testEncryptGoldenVector() throws {
        throw XCTSkip("运行 post-refactor-tests --capture-golden 后填入 EXPECTED")
    }
}
