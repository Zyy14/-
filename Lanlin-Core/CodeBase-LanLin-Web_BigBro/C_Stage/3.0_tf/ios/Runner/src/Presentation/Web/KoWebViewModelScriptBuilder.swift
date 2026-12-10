//
//  KoWebViewModelScriptBuilder.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import UIKit
import WebKit

/// WebViewModel脚本构建辅助类
class KoWebViewModelScriptBuilder {
    weak var viewModel: KoWebViewModel?
    
    init(viewModel: KoWebViewModel) {
        self.viewModel = viewModel
    }
    
    /// 构建Native动作回调的JavaScript脚本
    func ko_buildNativeActionResult(action: String, code: Int, actionId: String, extraData: [String: Any]? = nil) -> String? {
        var resultDict: [String: Any] = [:]
        let codeKey = "code"
        let actionIdKey = "actionId"
        resultDict[codeKey] = code
        resultDict[actionIdKey] = actionId
        
        let hasExtra = (extraData != nil)
        if hasExtra {
            let extra = extraData!
            let keys = Array(extra.keys)
            var keyIndex = 0
            let keyCount = keys.count
            while keyIndex < keyCount {
                let key = keys[keyIndex]
                let value = extra[key]
                resultDict[key] = value
                keyIndex = keyIndex + 1
            }
        }
        
        var callbackDict: [String: Any] = [:]
        let actionKey = "action"
        let resultKey = "result"
        callbackDict[actionKey] = action
        callbackDict[resultKey] = resultDict
        
        let options: JSONSerialization.WritingOptions = []
        let jsonData = try? JSONSerialization.data(withJSONObject: callbackDict, options: options)
        
        guard let data = jsonData else { return nil }
        
        let encoding = String.Encoding.utf8
        let jsonString = String(data: data, encoding: encoding)
        
        guard let json = jsonString else { return nil }
        
        let backslash = "\\"
        let doubleBackslash = "\\\\"
        var safeString = json.replacingOccurrences(of: backslash, with: doubleBackslash)
        
        let doubleQuote = "\""
        let backslashQuote = "\\"
        let escapedDoubleQuote = backslashQuote + doubleQuote
        safeString = safeString.replacingOccurrences(of: doubleQuote, with: escapedDoubleQuote)
        
        let singleQuote = "'"
        let escapedSingleQuote = "\\'"
        safeString = safeString.replacingOccurrences(of: singleQuote, with: escapedSingleQuote)
        
        let newline = "\n"
        let escapedNewline = "\\n"
        safeString = safeString.replacingOccurrences(of: newline, with: escapedNewline)
        
        let functionName = "onNativeActionResult"
        let openParen = "("
        let quote = "\""
        let closeParen = ")"
        let semicolon = ";"
        
        var script = functionName
        script += openParen
        script += quote
        script += safeString
        script += quote
        script += closeParen
        script += semicolon
        
        return script
    }
    
    /// 构建IAP日志回调的JavaScript脚本
    func ko_buildIapLogScript(json: String) -> String {
        let backslash = "\\"
        let doubleBackslash = "\\\\"
        var escaped = json.replacingOccurrences(of: backslash, with: doubleBackslash)
        
        let doubleQuote = "\""
        let backslashQuote = "\\"
        let escapedQuote = backslashQuote + doubleQuote
        escaped = escaped.replacingOccurrences(of: doubleQuote, with: escapedQuote)
        
        let functionName = "iapLog"
        let openParen = "("
        let quote = "\""
        let closeParen = ")"
        let semicolon = ";"
        
        var script = functionName
        script += openParen
        script += quote
        script += escaped
        script += quote
        script += closeParen
        script += semicolon
        
        return script
    }
    
    /// 构建应用生命周期事件的JavaScript脚本
    func ko_buildAppLifecycleScript(state: String) -> String {
        let part1 = "window.dispatchEvent(new CustomEvent('AppLifecycleState', { detail: {result: '"
        let part2 = state
        let part3 = "'}}));"
        
        var script = part1
        script += part2
        script += part3
        
        return script
    }
    
    /// 构建截屏事件的JavaScript脚本
    func ko_buildScreenshotScript() -> String {
        let script = "window.dispatchEvent( new CustomEvent( 'onScreenShot', { detail: JSON.stringify({ data: true }) } ) );"
        return script
    }
    
    /// 构建屏幕录制事件的JavaScript脚本
    func ko_buildScreenRecordingScript(isRecording: Bool) -> String {
        let recordingValue = String(describing: isRecording)
        
        let part1 = "window.dispatchEvent( new CustomEvent( 'onCapture', { detail: JSON.stringify({ data: "
        let part2 = recordingValue
        let part3 = " }) } ) )"
        
        var script = part1
        script += part2
        script += part3
        
        return script
    }
    
    /// 构建键盘高度变化的JavaScript脚本
    func ko_buildKeyboardInsetScript(height: CGFloat, duration: Double) -> String {
        let heightValue = String(describing: height)
        
        let zero: CGFloat = 0
        let isZero = (height == zero)
        let zeroDuration: Double = 0
        let durationValue = isZero ? zeroDuration : duration
        let durationString = String(describing: durationValue)
        
        let part1 = "window.dispatchEvent(new CustomEvent('KeyboardInset', { detail: { height: "
        let part2 = heightValue
        let part3 = ", duration: "
        let part4 = durationString
        let part5 = " } }));"
        
        var script = part1
        script += part2
        script += part3
        script += part4
        script += part5
        
        return script
    }
}
