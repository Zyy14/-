//
//  KoNetworkClient.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import Foundation

/// 请求阶段上下文容器
private class KoRequestPipeline: NSObject {
    var ko_url: String = ""
    var ko_secret: String = ""
    var ko_payload: [String: Any] = [:]
    var ko_headers: [String: String] = [:]
    var ko_urlRequest: URLRequest?
    var ko_attemptsLeft: Int = 0
    var ko_callback: ((KoNetworkResponse) -> Void)?
}

/// 响应解析结果包装
private class KoDecodedEnvelope: NSObject {
    var ko_rawInvalid: Bool = false
    var ko_code: Int?
    var ko_msg: String = ""
    var ko_data: Any?

    /// 从字典填充
    func ko_populate(from map: [String: Any]) {
        ko_rawInvalid = (map["_raw_invalid"] as? Bool == true)
        ko_code = map["code"] as? Int
        ko_msg = (map["msg"] as? String) ?? ""
        ko_data = map["data"]
    }
}

/// 网络请求客户端
public class KoNetworkClient: NSObject {
    
    // MARK: - Properties
    private lazy var ko_encryption: KoEncryption = {
        return KoDependencyContainer.default.ko_encryption
    }()
    private var ko_maxAttempts: Int { return 3 }
    
    // MARK: - Initialization
    public override init() {
        super.init()
    }
    
    // MARK: - Public Methods
    
    /// 执行POST请求
    public func ko_post(url: String, parameters: [String: Any]?, completion: @escaping (KoNetworkResponse) -> Void) {
        let pipeline = KoRequestPipeline()
        pipeline.ko_attemptsLeft = ko_maxAttempts
        pipeline.ko_callback = completion
        pipeline.ko_payload = parameters ?? [String: Any]()

        ko_fillEndpoint(pipeline: pipeline, raw: url)
        pipeline.ko_headers = ko_buildHeaders()
        pipeline.ko_payload["http_headers"] = pipeline.ko_headers

        ko_dispatchPipeline(pipeline)
    }
    
    /// 构建HTTP请求头
    public func ko_buildHeaders() -> [String: String] {
        var sink: [String: String] = [:]
        let app = KoApp.default

        ko_writeDeviceSlice(into: &sink)
        ko_writeLocaleSlice(into: &sink, app: app)

        sink["is_anchor"] = "false"
        sink["platform"] = "iOS"
        sink["ver"] = Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? ""
        sink["pkg"] = app.ko_pkg
        sink["time_zone"] = TimeZone.current.identifier
        sink["platform_ver"] = UIDevice.current.systemVersion
        sink["system_language"] = Locale.current.identifier
        sink["sec_ver"] = "0"

        let authPairs = ko_collectAuthPairs()
        authPairs.forEach { sink[$0.0] = $0.1 }

        let attrPairs = ko_collectAttributionPairs()
        attrPairs.forEach { sink[$0.0] = $0.1 }

        let areaCode = app.ko_rc_area_code
        if !areaCode.isEmpty {
            sink["rc_type"] = areaCode
        }

        return sink
    }
    
    /// 构建风控参数
    public func ko_buildRiskParameters() -> [String: Any] {
        var bag: [String: Any] = [:]
        let app = KoApp.default
        bag["platform"] = "iOS"
        bag["pkg"] = app.ko_pkg

        bag["ver"] = Bundle.main.infoDictionary!["CFBundleShortVersionString"] as? String ?? ""
        bag["platform_ver"] = UIDevice.current.systemVersion
        bag["model"] = ko_readMachineIdentifier()

        ko_mergeUserContext(into: &bag, app: app)
        return bag
    }
    
    // MARK: - Private Methods
    
    /// 解析请求地址和加密密钥
    private func ko_resolveEndpoint(context: [String: Any]) -> [String: Any] {
        let rawURL = context["raw_url"] as? String ?? ""
        let needsBase = !rawURL.hasPrefix("http")
        let assembled: String = {
            guard needsBase else { return rawURL }
            let domainSelector = rawURL.contains(KoApp.default.ko_logLiveChat)
            let chosen = domainSelector ? KoApp.default.ko_log : KoApp.default.ko_app
            return chosen + rawURL
        }()

        let derivedKey: String = {
            guard rawURL.contains(KoApp.default.ko_getConfig) else {
                return KoApp.default.ko_encKey
            }
            return URL(string: assembled)?.host ?? ""
        }()

        return ["url": assembled, "key": derivedKey]
    }
    
    /// 读取设备机型标识
    private func ko_readMachineIdentifier() -> String {
        var sysinfo = utsname()
        uname(&sysinfo)
        return withUnsafeBytes(of: &sysinfo.machine) {
            String(cString: $0.bindMemory(to: CChar.self).baseAddress!)
        }
    }
    
    /// 追加鉴权相关头信息
    private func ko_appendAuthHeaders(into pairs: inout [(String, String)]) {
        let token = KoApp.default.ko_token
        guard !token.isEmpty else { return }
        pairs.append(("Authorization", "Bearer " + token))
        pairs.append(("user_id", KoApp.default.ko_userId))
    }
    
    /// 追加归因SDK头信息
    private func ko_appendAttributionHeaders(into pairs: inout [(String, String)]) {
        let sdkFlag = KoApp.default.ko_attribution_sdk
        let isAF = (sdkFlag == "AF")
        let sdkName = isAF ? "AF" : "AJ"
        let sdkVer = isAF ? (KoApp.default.ko_afVersion ?? "") : (KoApp.default.ko_ajVersion ?? "")
        pairs.append(("attribution_sdk", sdkName))
        pairs.append(("attribution_sdk_ver", sdkVer))
    }
    
    /// 执行实际的网络请求
    private func ko_executeRequest(url: String, parameters: [String: Any], encryptionKey: String, retryRemaining: Int, completion: @escaping (KoNetworkResponse) -> Void) {
        let pipeline = KoRequestPipeline()
        pipeline.ko_url = url
        pipeline.ko_secret = encryptionKey
        pipeline.ko_payload = parameters
        pipeline.ko_attemptsLeft = retryRemaining
        pipeline.ko_callback = completion

        guard ko_buildURLRequest(into: pipeline) else {
            let failResp = KoNetworkResponse(code: KoNetworkError.ko_encryptError, msg: "encrypt error", data: nil)
            DispatchQueue.main.async { completion(failResp) }
            return
        }

        let task = URLSession.shared.dataTask(with: pipeline.ko_urlRequest!) { [weak self] data, _, error in
            guard let self = self else { return }
            self.ko_handleDataTaskResult(pipeline: pipeline, data: data, error: error)
        }
        task.resume()
    }
    
    /// 加密参数并构建URLRequest
    private func ko_prepareRequest(spec: [String: String], payload: [String: Any]) -> [String: Any] {
        let url = spec["url"] ?? ""
        let key = spec["key"] ?? ""
        guard let encData = ko_encryption.ko_aesEncryptToBase64Data(dictionary: payload, key: key) else {
            return [:]
        }
        guard let bodyText = String(data: encData, encoding: .utf8) else {
            return [:]
        }
        guard let endpoint = URL(string: url) else {
            return [:]
        }
        var req = URLRequest(url: endpoint)
        ko_configurePostRequest(request: &req, body: bodyText)
        return ["request": req]
    }
    
    /// 解密并解析响应数据
    private func ko_decodeResponse(data: Data?, key: String) -> [String: Any] {
        let textResult = ko_extractResponseText(from: data)
        guard let text = textResult else {
            return ["_raw_invalid": true, "code": KoNetworkError.ko_responseError, "msg": "response error"]
        }
        guard let json = ko_encryption.ko_aesDecryptToJSON(string: text, key: key) else {
            return ["code": KoNetworkError.ko_decryptError, "msg": ""]
        }
        return json
    }

    // MARK: - Pipeline Helpers

    /// 填充管线的目标地址和密钥
    private func ko_fillEndpoint(pipeline: KoRequestPipeline, raw: String) {
        let resolved = ko_resolveEndpoint(context: ["raw_url": raw])
        pipeline.ko_url = resolved["url"] as? String ?? raw
        pipeline.ko_secret = resolved["key"] as? String ?? ""
    }

    /// 通过管线发起请求
    private func ko_dispatchPipeline(_ pipeline: KoRequestPipeline) {
        guard let cb = pipeline.ko_callback else { return }
        ko_executeRequest(url: pipeline.ko_url,
                          parameters: pipeline.ko_payload,
                          encryptionKey: pipeline.ko_secret,
                          retryRemaining: pipeline.ko_attemptsLeft,
                          completion: cb)
    }

    /// 将加密后的请求体写入管线的URLRequest
    private func ko_buildURLRequest(into pipeline: KoRequestPipeline) -> Bool {
        let packed = ko_prepareRequest(spec: ["url": pipeline.ko_url, "key": pipeline.ko_secret],
                                       payload: pipeline.ko_payload)
        guard let req = packed["request"] as? URLRequest else { return false }
        pipeline.ko_urlRequest = req
        return true
    }

    /// 处理URLSession回调，分发到重试或完成
    private func ko_handleDataTaskResult(pipeline: KoRequestPipeline, data: Data?, error: Error?) {
        guard let callback = pipeline.ko_callback else { return }
        let retryBlock: (KoNetworkResponse?) -> Void = { errorResp in
            if pipeline.ko_attemptsLeft > 1 {
                DispatchQueue.main.asyncAfter(deadline: .now() + 1) {
                    self.ko_executeRequest(url: pipeline.ko_url,
                                           parameters: pipeline.ko_payload,
                                           encryptionKey: pipeline.ko_secret,
                                           retryRemaining: pipeline.ko_attemptsLeft - 1,
                                           completion: callback)
                }
            } else if let resp = errorResp {
                DispatchQueue.main.async { callback(resp) }
            }
        }

        if let e = error {
            retryBlock(KoNetworkResponse(code: KoNetworkError.ko_networkError, msg: e.localizedDescription, data: nil))
            return
        }

        let envelope = KoDecodedEnvelope()
        envelope.ko_populate(from: ko_decodeResponse(data: data, key: pipeline.ko_secret))

        if envelope.ko_rawInvalid {
            DispatchQueue.main.async {
                callback(KoNetworkResponse(code: KoNetworkError.ko_responseError, msg: "response error", data: nil))
            }
            return
        }

        let succeeded = (envelope.ko_code == 0)
        if succeeded {
            let okResp = KoNetworkResponse(code: 0, msg: envelope.ko_msg, data: envelope.ko_data)
            DispatchQueue.main.async { callback(okResp) }
        } else {
            let fallbackCode = envelope.ko_code ?? KoNetworkError.ko_decryptError
            let fallbackResp = KoNetworkResponse(code: fallbackCode, msg: envelope.ko_msg, data: envelope.ko_data)
            retryBlock(fallbackResp)
        }
    }

    // MARK: - Header Construction Helpers

    /// 写入设备标识切片
    private func ko_writeDeviceSlice(into sink: inout [String: String]) {
        sink["device-id"] = KoApp.default.ko_uuid
        sink["model"] = ko_readMachineIdentifier()
    }

    /// 写入语言地区切片
    private func ko_writeLocaleSlice(into sink: inout [String: String], app: KoApp) {
        let lang = Locale.current.languageCode ?? "en"
        sink["lang"] = lang
        sink["sys_lan"] = lang
        sink["device_lang"] = lang
        sink["device_country"] = Locale.current.regionCode ?? "en"
    }

    /// 收集鉴权键值对
    private func ko_collectAuthPairs() -> [(String, String)] {
        let token = KoApp.default.ko_token
        guard !token.isEmpty else { return [] }
        return [("Authorization", "Bearer " + token),
                ("user_id", KoApp.default.ko_userId)]
    }

    /// 收集归因SDK键值对
    private func ko_collectAttributionPairs() -> [(String, String)] {
        let sdkFlag = KoApp.default.ko_attribution_sdk
        let isAF = (sdkFlag == "AF")
        let sdkName = isAF ? "AF" : "AJ"
        let sdkVer = isAF ? (KoApp.default.ko_afVersion ?? "") : (KoApp.default.ko_ajVersion ?? "")
        return [("attribution_sdk", sdkName),
                ("attribution_sdk_ver", sdkVer)]
    }

    /// 合并用户上下文到风控参数
    private func ko_mergeUserContext(into bag: inout [String: Any], app: KoApp) {
        bag["user_id"] = app.ko_userId
        bag["device_id"] = app.ko_uuid
        bag["system_language"] = Locale.current.identifier
        bag["time_zone"] = TimeZone.current.identifier
    }

    /// 配置POST请求的通用属性
    private func ko_configurePostRequest(request: inout URLRequest, body: String) {
        request.httpMethod = "POST"
        request.httpBody = body.data(using: .utf8)
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.timeoutInterval = 10
    }

    /// 从原始Data提取UTF8文本
    private func ko_extractResponseText(from data: Data?) -> String? {
        guard let raw = data else { return nil }
        return String(data: raw, encoding: .utf8)
    }
}
