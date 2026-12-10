import Foundation

enum KoSplitCommentParser {
    static func parseBlocks(in file: KoSourceFile, functions: [KoSplitFunctionSpan]) -> [KoSplitBlock] {
        let lines = file.text.components(separatedBy: "\n")
        var markers: [(id: String, name: String, inSig: String, outSig: String, resultBind: String?, closureNo: Bool, line: Int)] = []
        for (index, line) in lines.enumerated() {
            guard let parsed = parseStartLine(line) else { continue }
            markers.append((parsed.id, parsed.name, parsed.inSig, parsed.outSig, parsed.resultBind, parsed.closureNo, index + 1))
        }

        var blocks: [KoSplitBlock] = []
        for start in markers {
            guard let endLine = lines.enumerated().first(where: {
                $0.element.contains("ko-split:end \(start.id)")
            })?.offset else {
                continue
            }
            let endMarkerLine = endLine + 1
            let bodyStart = start.line + 1
            let bodyEnd = endLine
            guard bodyStart <= bodyEnd else { continue }

            let bodyLines = Array(lines[(bodyStart - 1)..<endLine])
            let codeLines = bodyLines.filter { line in
                let trimmed = line.trimmingCharacters(in: .whitespaces)
                return !trimmed.isEmpty && !trimmed.hasPrefix("//")
            }
            guard codeLines.count > 1 else { continue }

            guard let function = KoSplitFunctionIndex.enclosingFunction(
                in: functions,
                startMarkerLine: start.line,
                endMarkerLine: endMarkerLine
            ) else {
                continue
            }

            let bodyText = bodyLines.joined(separator: "\n")
            // 仅块末 return 视为“整段返回值”；guard else { return } 不算（避免 optional 块误生成 return helper()）
            let hasTopLevelReturn = codeLines.last.map { line in
                let t = line.trimmingCharacters(in: .whitespaces)
                return t.hasPrefix("return")
            } ?? false

            blocks.append(
                KoSplitBlock(
                    id: start.id,
                    methodName: function.name,
                    helperName: start.name,
                    filePath: file.relativePath,
                    startMarkerLine: start.line,
                    endMarkerLine: endMarkerLine,
                    bodyStartLine: bodyStart,
                    bodyEndLine: bodyEnd,
                    bodyText: bodyText,
                    codeLineCount: codeLines.count,
                    inSignature: start.inSig,
                    outSignature: start.outSig,
                    resultBind: start.resultBind,
                    closureAllowed: !start.closureNo,
                    hasTopLevelReturn: hasTopLevelReturn
                )
            )
        }
        return blocks
    }

    private static func parseStartLine(_ line: String) -> (
        id: String, name: String, inSig: String, outSig: String, resultBind: String?, closureNo: Bool
    )? {
        guard line.contains("ko-split:start") else { return nil }
        let trimmed = line.trimmingCharacters(in: .whitespaces)
        guard trimmed.hasPrefix("//") else { return nil }

        guard let idRange = trimmed.range(of: "ko-split:start ") else { return nil }
        var rest = String(trimmed[idRange.upperBound...])
        guard let nameMarker = rest.range(of: " name:") else { return nil }
        let id = String(rest[..<nameMarker.lowerBound]).trimmingCharacters(in: .whitespaces)
        rest = String(rest[nameMarker.upperBound...])

        guard let inMarker = rest.range(of: " in:(") else { return nil }
        let name = String(rest[..<inMarker.lowerBound]).trimmingCharacters(in: .whitespaces)
        rest = String(rest[inMarker.upperBound...])
        guard let inEnd = rest.firstIndex(of: ")") else { return nil }
        let inSig = String(rest[..<inEnd])
        rest = String(rest[rest.index(after: inEnd)...]).trimmingCharacters(in: .whitespaces)
        guard rest.hasPrefix("out:") else { return nil }
        rest = String(rest.dropFirst(4))

        guard let closureRange = rest.range(of: " closure:") else { return nil }
        var outPart = String(rest[..<closureRange.lowerBound]).trimmingCharacters(in: .whitespaces)
        var resultBind: String?
        if let bindRange = outPart.range(of: " bind:") {
            resultBind = String(outPart[bindRange.upperBound...]).trimmingCharacters(in: .whitespaces)
            outPart = String(outPart[..<bindRange.lowerBound]).trimmingCharacters(in: .whitespaces)
        }
        let closurePart = String(rest[closureRange.upperBound...])
        let closureToken = closurePart.split(separator: " ", maxSplits: 1).first.map(String.init) ?? ""
        let closureNo = closureToken == "no"
        guard !id.isEmpty, !name.isEmpty else { return nil }
        return (id, name, inSig, outPart, resultBind, closureNo)
    }
}
