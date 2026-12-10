//
//  KoWebShellInlineScriptCourier.swift
//  Runner
//
//  H5 脚本投递与主线程约束集中处理，与 VC 内联 `evaluateJavaScript` 形态拉开差异。
//

import WebKit

final class KoWebShellInlineScriptCourier {

    private init() {}
    
    static func ko_run(on web: WKWebView?, script: String, completion: (() -> Void)?) {
        guard let web = web else {
            return
        }
        let selectorString = "evaluateJavaScript:completionHandler:"
        let selector = NSSelectorFromString(selectorString)
        if web.responds(to: selector), let imp = web.method(for: selector) {
            typealias FuncType = @convention(c) (AnyObject, Selector, String, @escaping (Any?, Error?) -> Void) -> Void
            let function = unsafeBitCast(imp, to: FuncType.self)
            function(web, selector, script) { _, _ in
                completion?()
            }
        }
    }
}
