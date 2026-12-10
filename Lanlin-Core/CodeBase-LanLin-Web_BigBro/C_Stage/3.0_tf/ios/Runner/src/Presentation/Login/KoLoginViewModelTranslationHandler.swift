//
//  KoLoginViewModelTranslationHandler.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import Foundation

/// 登录ViewModel翻译处理辅助类
class KoLoginViewModelTranslationHandler {
    weak var viewModel: KoLoginViewModel?
    
    init(viewModel: KoLoginViewModel) {
        self.viewModel = viewModel
    }
    
    /// Google 翻译
    func ko_googleTranslate(_ content: String, completion: @escaping (String?) -> Void) {
        guard let vm = viewModel else {
            completion(nil)
            return
        }
        
        guard ko_validateTranslateKey() else {
            completion(nil)
            return
        }
        
        guard let url = ko_buildTranslateURL(content, viewModel: vm) else {
            completion(nil)
            return
        }
        
        let request = ko_createTranslateRequest(url)
        ko_executeTranslateTask(request, completion)
    }
    
    /// 验证翻译密钥
    private func ko_validateTranslateKey() -> Bool {
        let key = KoApp.default.ko_googleKey
        let minLength = 1
        return key.count >= minLength
    }
    
    /// 构建翻译URL
    private func ko_buildTranslateURL(_ text: String, viewModel: KoLoginViewModel) -> URL? {
        let baseURL = "https://translation.googleapis.com/language/translate/v2"
        let targetLang = viewModel.ko_languageService.ko_getCurrentLanguageCode()
        let apiKey = KoApp.default.ko_googleKey
        
        var components = URLComponents(string: baseURL)
        let queryItems: [(String, String)] = [
            ("key", apiKey),
            ("target", targetLang),
            ("q", text),
            ("format", "text")
        ]
        components?.queryItems = queryItems.map { URLQueryItem(name: $0.0, value: $0.1) }
        
        return components?.url
    }
    
    /// 创建翻译请求
    private func ko_createTranslateRequest(_ url: URL) -> URLRequest {
        var req = URLRequest(url: url)
        let method = "GET"
        let timeout = 5.0
        req.httpMethod = method
        req.timeoutInterval = timeout
        return req
    }
    
    /// 执行翻译任务
    private func ko_executeTranslateTask(_ request: URLRequest, _ handler: @escaping (String?) -> Void) {
        let task = URLSession.shared.dataTask(with: request) { [weak self] data, response, error in
            guard let strongSelf = self else {
                DispatchQueue.main.async { handler(nil) }
                return
            }
            
            let hasError = error != nil
            guard !hasError else {
                DispatchQueue.main.async { handler(nil) }
                return
            }
            
            guard let responseData = data else {
                DispatchQueue.main.async { handler(nil) }
                return
            }
            
            let result = strongSelf.ko_parseTranslateResponse(responseData)
            DispatchQueue.main.async { handler(result) }
        }
        task.resume()
    }
    
    /// 解析翻译响应
    private func ko_parseTranslateResponse(_ data: Data) -> String? {
        guard let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else {
            return nil
        }
        
        let dataKey = "data"
        let translationsKey = "translations"
        let textKey = "translatedText"
        
        guard let dataDict = json[dataKey] as? [String: Any],
              let translationsArray = dataDict[translationsKey] as? [[String: Any]] else {
            return nil
        }
        
        let texts = translationsArray.compactMap { $0[textKey] as? String }
        let firstText = texts.first
        
        guard let result = firstText, !result.isEmpty else {
            return nil
        }
        
        return result
    }
}
