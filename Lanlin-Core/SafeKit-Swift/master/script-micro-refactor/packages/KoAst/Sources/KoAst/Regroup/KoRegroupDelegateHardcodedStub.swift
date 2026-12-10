import Foundation

/// regroup delegate 中不转发 logic、固定 stub 实现的 WKWebView 等回调。
enum KoRegroupDelegateHardcodedStub {
    static func matches(methodName: String, signatureText: String, sourceText: String) -> Bool {
        guard methodName == "webView" else { return false }
        let haystack = signatureText + sourceText
        return haystack.contains("requestMediaCapturePermissionFor")
            || haystack.contains("decidePolicyFor navigationAction")
            || haystack.contains("decidePolicyFor navigationResponse")
    }

    static func matches(_ item: KoRegroupExtractedMethod) -> Bool {
        matches(methodName: item.name, signatureText: item.signatureText, sourceText: item.sourceText)
    }

    static func matches(_ method: KoRegroupDelegateMethodPlan) -> Bool {
        matches(
            methodName: method.methodName,
            signatureText: method.signatureText,
            sourceText: method.sourceText
        )
    }

    static func bodyLines(signatureText: String, sourceText: String) -> [String]? {
        let haystack = signatureText + sourceText
        if haystack.contains("requestMediaCapturePermissionFor") {
            return ["decisionHandler(.grant)"]
        }
        if haystack.contains("decidePolicyFor navigationAction")
            || haystack.contains("decidePolicyFor navigationResponse")
        {
            return ["decisionHandler(.allow)"]
        }
        return nil
    }
}
