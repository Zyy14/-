import Foundation

enum KoSplitApplier {
    static func apply(
        file: KoSourceFile,
        plans: [KoSplitPlan],
        functions: [KoSplitFunctionSpan]
    ) -> (text: String, helpersInserted: Int)? {
        guard !plans.isEmpty else { return nil }

        var lines = file.text.components(separatedBy: "\n")

        var helpersByInsertLine: [Int: [String]] = [:]
        for plan in plans where plan.style == .method {
            guard let function = KoSplitFunctionIndex.enclosingFunction(
                in: functions,
                startMarkerLine: plan.block.startMarkerLine,
                endMarkerLine: plan.block.endMarkerLine
            ),
                  let helperDecl = KoSplitCodegen.replacement(
                    for: plan,
                    indent: "    ",
                    downstreamText: downstreamText(
                        lines: lines,
                        afterLine: plan.block.endMarkerLine,
                        functionEnd: function.endLine
                    ),
                    parentReturnType: function.returnTypeText
                  ).helperDecl else {
                continue
            }
            let formatted = helperDecl
                .components(separatedBy: "\n")
                .flatMap { KoSplitFormat.formatLine($0) }
                .joined(separator: "\n")
            helpersByInsertLine[function.helperInsertLine, default: []].append(formatted)
        }
        for insertLine in helpersByInsertLine.keys.sorted(by: >) {
            let block = helpersByInsertLine[insertLine]!.joined(separator: "\n\n") + "\n"
            lines.insert(block, at: insertLine - 1)
        }

        let sortedPlans = plans.sorted { $0.block.startMarkerLine > $1.block.startMarkerLine }
        for plan in sortedPlans {
            let block = plan.block
            let function = KoSplitFunctionIndex.enclosingFunction(
                in: functions,
                startMarkerLine: block.startMarkerLine,
                endMarkerLine: block.endMarkerLine
            )
            let indent = leadingIndent(of: lines, line: block.startMarkerLine - 1)
            let downstream = function.map {
                downstreamText(lines: lines, afterLine: block.endMarkerLine, functionEnd: $0.endLine)
            } ?? ""
            let generated = KoSplitCodegen.replacement(
                for: plan,
                indent: indent,
                downstreamText: downstream,
                parentReturnType: function?.returnTypeText ?? "Void"
            )

            let replaceStart = block.startMarkerLine - 1
            let replaceEnd = block.endMarkerLine
            let replacement = KoSplitFormat.formatLines(generated.callLines) + [""]
            lines.replaceSubrange(replaceStart..<replaceEnd, with: replacement)
        }

        let helperCount = helpersByInsertLine.values.reduce(0) { $0 + $1.count }
        return (lines.joined(separator: "\n"), helperCount)
    }

    private static func leadingIndent(of lines: [String], line: Int) -> String {
        guard line >= 0, line < lines.count else { return "        " }
        let text = lines[line]
        var indent = ""
        for char in text {
            if char == " " || char == "\t" {
                indent.append(char)
            } else {
                break
            }
        }
        return indent.isEmpty ? "        " : indent
    }

    private static func downstreamText(lines: [String], afterLine: Int, functionEnd: Int) -> String {
        let start = min(max(afterLine, 0), lines.count)
        let end = min(max(functionEnd - 1, start), lines.count)
        guard start < end else { return "" }
        return lines[start..<end].joined(separator: "\n")
    }
}
