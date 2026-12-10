import XCTest
@testable import Runner

/// 验证 ko_* 方法产出的请求参数格式（无尾部脏字符、长度/正则）。
final class KoRequestParamsTests: XCTestCase {
    private let kernel = KoKernel.ko_shared

    override func setUp() {
        super.setUp()
        KoTestSupport.bootstrapAPI(kernel)
        KoTestSupport.configureDevice(kernel)
        kernel.ko_set("config", [
            "riskControlInfoConfig": ["k_factor": "1234567890123456"],
        ])
    }

    func testModelIdentifierHasNoTrailingGarbage() {
        let model = kernel.ko_modelIdentifier()
        KoRequestParamChecks.assertCleanString(model, field: "ko_modelIdentifier()")
        KoRequestParamChecks.validateString(
            model,
            field: "ko_modelIdentifier()",
            spec: KoRequestParamChecks.headerSpecs["model"]!
        )
    }

    func testBaseHeadersFieldFormats() {
        _ = KoRequestParamChecks.validateMap(
            kernel.ko_baseHeaders(),
            specs: KoRequestParamChecks.headerSpecs,
            group: "http_headers"
        )
    }

    func testManualLoginParametersFieldFormats() {
        let login = kernel.ko_manualLoginParameters()
        var specs = KoRequestParamChecks.loginSpecs
        if login["info"] == nil { specs.removeValue(forKey: "info") }
        _ = KoRequestParamChecks.validateMap(login, specs: specs, group: "login")
    }
}
