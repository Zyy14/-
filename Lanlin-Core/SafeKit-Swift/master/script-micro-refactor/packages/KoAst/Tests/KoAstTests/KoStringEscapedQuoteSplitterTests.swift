import SwiftParser
import SwiftSyntax
import XCTest
@testable import KoAst

final class KoStringEscapedQuoteSplitterTests: XCTestCase {
    // MARK: - splitParts / needsSplit

    func testSplitPartsSeparatesEmbeddedQuotes() {
        XCTAssertEqual(
            KoStringEscapedQuoteSplitter.splitParts(#"sss""#),
            ["sss", "\""]
        )
        XCTAssertEqual(
            KoStringEscapedQuoteSplitter.splitParts(#"getProductPriceResult("");"#),
            ["getProductPriceResult(", "\"", "\"", ");"]
        )
        XCTAssertEqual(
            KoStringEscapedQuoteSplitter.splitParts(#"iapLog(""#),
            ["iapLog(", "\""]
        )
        XCTAssertEqual(
            KoStringEscapedQuoteSplitter.splitParts(#"\");"#),
            ["\\", "\"", ");"],
            "suffix literal"
        )
        XCTAssertEqual(
            KoStringEscapedQuoteSplitter.splitParts(#"\""#),
            ["\\", "\""],
            "backslash then quote"
        )
        XCTAssertEqual(
            KoStringEscapedQuoteSplitter.splitParts(#"iapLog("%@");"#),
            ["iapLog(", "\"", "%@", "\"", ");"]
        )
    }

    func testNeedsSplitContentMatrix() {
        XCTAssertFalse(KoStringEscapedQuoteSplitter.needsSplit("\""))
        XCTAssertFalse(KoStringEscapedQuoteSplitter.needsSplit("plain text"))
        XCTAssertFalse(KoStringEscapedQuoteSplitter.needsSplit("device-id"))
        XCTAssertFalse(KoStringEscapedQuoteSplitter.needsSplit("\\\\"))
        XCTAssertTrue(KoStringEscapedQuoteSplitter.needsSplit(#"sss""#))
        XCTAssertTrue(KoStringEscapedQuoteSplitter.needsSplit(#"getProductPriceResult("");"#))
        XCTAssertFalse(KoStringEscapedQuoteSplitter.needsSplit(#"\""#))
        XCTAssertTrue(KoStringEscapedQuoteSplitter.needsSplit(#"iapLog("%@");"#))
    }

    func testDecodedContentUsesRepresentedLiteralValue() {
        let source = #"let x = "getProductPriceResult(\"\");""#
        guard let literal = firstStringLiteral(in: source) else {
            return XCTFail("missing literal")
        }
        XCTAssertEqual(
            KoStringEscapedQuoteSplitter.decodedContent(of: literal),
            #"getProductPriceResult("");"#
        )
    }

    func testMakeStringLiteralExprRoundTrip() {
        let open = KoStringEscapedQuoteSplitter.makeStringLiteralExpr("iapLog(")
        XCTAssertEqual(open.description, #""iapLog(""#)
        let quote = KoStringEscapedQuoteSplitter.makeStringLiteralExpr("\"")
        XCTAssertEqual(quote.description, #""\"""#)
        let backslash = KoStringEscapedQuoteSplitter.makeStringLiteralExpr("\\")
        XCTAssertEqual(backslash.description, #""\\""#)
        let suffix = KoStringEscapedQuoteSplitter.makeStringLiteralExpr(");")
        XCTAssertEqual(suffix.description, #"");""#)
    }

    // MARK: - no-op / skip

    func testDoesNotAlterPlainStringLiterals() {
        let source = """
        func ko_example() {
            ko_set("iapLog") { _ in }
            let path = "device-id"
            let empty = ""
            let backslashes = "\\\\"
        }
        """
        XCTAssertEqual(KoStringEscapedQuoteSplitter.rewrite(source), source)
    }

    func testDoesNotAlterSourceWithoutEscapedQuotes() {
        let source = """
        func ko_example() {
            scriptParts.append("backgroundLoginSuccess('")
            scriptParts.append("');")
        }
        """
        XCTAssertEqual(KoStringEscapedQuoteSplitter.rewrite(source), source)
    }

    func testStandaloneQuoteLiteralNeedsNoSplit() {
        let lit = KoStringEscapedQuoteSplitter.makeStringLiteralExpr("\"")
        XCTAssertEqual(KoStringEscapedQuoteSplitter.decodedContent(of: lit), "\"")
        XCTAssertFalse(KoStringEscapedQuoteSplitter.needsSplit(lit))
        let source = #"""
        let x = "iapLog("
        + "\""
        """#
        XCTAssertEqual(KoStringEscapedQuoteSplitter.embeddedQuoteLiterals(in: source), [])
        XCTAssertEqual(KoStringEscapedQuoteSplitter.quoteLiteralLineViolations(in: source), [])
    }

    func testReflowsMixedAddChainWithQuoteLiterals() {
        let source = """
        func ko_example(_ jsonStr: String) -> String {
            return "getProductPriceResult("
        + "\\"" + ko_jsEscape(jsonStr) + "\\""
        + ");"
        }
        """
        let output = KoStringEscapedQuoteSplitter.rewrite(source)
        assertRewritesCleanly(output)
        XCTAssertTrue(output.contains("+ \"\\\"\""), output)
        XCTAssertTrue(output.contains("+ ko_jsEscape(jsonStr)"), output)
        XCTAssertFalse(output.contains(")+"), output)
    }

    func testReflowsGluedQuoteLiteralOnSameLineAsExpression() {
        let source = """
        func ko_example(_ json: String, vc: UIViewController) {
            KoR1F6_0.ko_webEval(vc, toolbar: "iapLog("
            + "\\""+ KoKernel.ko_shared.ko_jsEscape(flag: json) + "\\""
            + ");", region: nil)
        }
        """
        XCTAssertFalse(KoStringEscapedQuoteSplitter.quoteLiteralLineViolations(in: source).isEmpty)
        let output = KoStringEscapedQuoteSplitter.rewrite(source)
        assertRewritesCleanly(output)
        XCTAssertFalse(output.contains("\"\"+"), output)
    }

    func testRepairsMissingPlusAfterSplitPrefixLiteral() {
        let broken = """
        func ko_example(_ json: String, vc: UIViewController) {
            KoRE2C_20.ko_webEval(vc, "iapLog("
            "\\""
            + KoR4D2_1.ko_jsEscape(json).0
            + "\\""
            + ");", completion: nil)
        }
        """
        let output = KoStringEscapedQuoteSplitter.repairMissingPlusInAddChains(in: broken)
        assertRewritesCleanly(output)
        XCTAssertTrue(output.contains("+ \"\\\"\""), output)
        XCTAssertFalse(output.contains("\"iapLog(\"\n            \"\\\"\""), output)
    }

    func testDetectsQuoteLiteralSharingLineWithOtherStrings() {
        let bad = #"""
        let x = "iapLog(" + "\""
        """#
        XCTAssertEqual(KoStringEscapedQuoteSplitter.embeddedQuoteLiterals(in: bad), [])
        XCTAssertFalse(KoStringEscapedQuoteSplitter.quoteLiteralLineViolations(in: bad).isEmpty)
    }

    func testSkipsStringInterpolation() {
        let source = """
        func ko_example(_ name: String) {
            let script = "iapLog(\\"\\(name)\\");"
            let mixed = "prefix\\(value)suffix\\"tail"
        }
        """
        XCTAssertEqual(KoStringEscapedQuoteSplitter.rewrite(source), source)
    }

    func testSkipsRawStringLiterals() {
        let source = #"""
        func ko_example() {
            let raw = #"iapLog("quoted")"#
        }
        """#
        XCTAssertEqual(KoStringEscapedQuoteSplitter.rewrite(source), source)
    }

    func testSkipsMultilineStringLiterals() {
        let source = """
        func ko_example() {
            let multiline = \"\"\"
            iapLog("\\"broken\\")
            \"\"\"
        }
        """
        XCTAssertEqual(KoStringEscapedQuoteSplitter.rewrite(source), source)
    }

    // MARK: - return / assignment

    func testRewritesEmbeddedQuoteReturnLiteral() {
        let output = KoStringEscapedQuoteSplitter.rewrite(
            """
            func ko_example() -> String {
                return "getProductPriceResult(\\"\\");"
            }
            """
        )
        assertRewritesCleanly(output)
        XCTAssertTrue(output.contains("\"getProductPriceResult(\""), output)
        XCTAssertTrue(output.contains("+ \"\\\"\""), output)
        XCTAssertTrue(output.contains("+ \");\""), output)
    }

    func testRewritesFormatTokenVariable() {
        let output = KoStringEscapedQuoteSplitter.rewrite(
            """
            func ko_example() {
                let formatToken = "iapLog(\\"%@\\");"
                scriptQueue.append(String(format: formatToken, escaped))
            }
            """
        )
        assertRewritesCleanly(output)
        XCTAssertTrue(output.contains("let formatToken = \"iapLog(\""), output)
        XCTAssertTrue(output.contains("+ \"\\\"\""), output)
        XCTAssertTrue(output.contains("+ \"%@\""), output)
    }

    func testRewritesStringFormatLiteral() {
        let output = KoStringEscapedQuoteSplitter.rewrite(
            """
            func ko_example(_ escaped: String) -> String {
                return String(format: "getProductPriceResult(\\"%@\\");", escaped)
            }
            """
        )
        assertRewritesCleanly(output)
        XCTAssertTrue(output.contains("String(format:"), output)
        XCTAssertTrue(output.contains("\"getProductPriceResult(\""), output)
        XCTAssertTrue(output.contains("+ \"\\\"\""), output)
    }

    // MARK: - append / array build (batch shapes)

    func testRewritesEvalPartsAppendPrefixAndSuffix() {
        let output = KoStringEscapedQuoteSplitter.rewrite(
            """
            func ko_example() {
                var evalParts: [String] = []
                evalParts.append("iapLog(\\"")
                evalParts.append("\\");")
            }
            """
        )
        assertRewritesCleanly(output)
        XCTAssertTrue(output.contains("append(\"iapLog(\""), output)
        XCTAssertTrue(output.contains("+ \"\\\"\""), output)
        XCTAssertTrue(output.contains("append(\"\\\"\""), output)
        XCTAssertTrue(output.contains("+ \");\""), output)
    }

    func testRewritesScriptPartsBackgroundLoginSuccess() {
        let output = KoStringEscapedQuoteSplitter.rewrite(
            """
            func ko_example() {
                var scriptParts: [String] = []
                scriptParts.append("backgroundLoginSuccess(\\"")
                scriptParts.append("\\");")
            }
            """
        )
        assertRewritesCleanly(output)
        XCTAssertTrue(output.contains("append(\"backgroundLoginSuccess(\""), output)
        XCTAssertTrue(output.contains("+ \"\\\"\""), output)
    }

    func testDoesNotRewriteBufferEscapeAppendPattern() {
        let source = """
        func ko_escape(_ unit: String, buffer: inout String) {
            if unit == "\\\\" {
                buffer += "\\\\\\\\"
            } else if unit == "\\"" {
                buffer += "\\\\\\""
            }
        }
        """
        XCTAssertEqual(KoStringEscapedQuoteSplitter.rewrite(source), source)
    }

    func testDoesNotSplitBackslashQuoteEscapeReplacement() {
        let output = KoStringEscapedQuoteSplitter.rewrite(
            """
            func ko_jsEscape(_ s: String) -> String {
                return s.replacingOccurrences(of: "\\\\", with: "\\\\\\\\").replacingOccurrences(of: "\\"", with: "\\\\\\"")
            }
            """
        )
        XCTAssertEqual(output.contains("with: \"\\\\\\\"\""), true, output)
        XCTAssertFalse(output.contains("with: (\"\\\\\""), output)
    }

    func testDoesNotSplitBackslashQuoteEscapeReplacementInTuple() {
        let source = """
        static func ko_jsEscape(_ s: String) -> (String, String, CGFloat) {
            return (
                s.replacingOccurrences(of: "\\\\", with: "\\\\\\\\").replacingOccurrences(
                    of: "\\"",
                    with: "\\\\\\""
                ), "58", 7.80
            )
        }
        """
        XCTAssertEqual(KoStringEscapedQuoteSplitter.rewrite(source), source)
    }

    // MARK: - dictionary / initializer / nested

    func testRewritesDictionaryLiteralValue() {
        let output = KoStringEscapedQuoteSplitter.rewrite(
            """
            func ko_example() -> [String: String] {
                return ["ko_v0": "getProductPriceResult(\\"\\");", "ko_e0": "C6"]
            }
            """
        )
        assertRewritesCleanly(output)
        XCTAssertTrue(output.contains("\"getProductPriceResult(\""), output)
        XCTAssertTrue(output.contains("+ \"\\\"\""), output)
        XCTAssertTrue(output.contains("\"ko_e0\": \"C6\""), output)
    }

    func testRewritesDictionaryWithStringFormatValue() {
        assertRewritesCleanly(
            KoStringEscapedQuoteSplitter.rewrite(
                """
                func ko_price(_ escaped: String) -> [String: String] {
                    return ["ko_v0": String(format: "getProductPriceResult(\\"%@\\");", escaped), "ko_e0": "34"]
                }
                """
            )
        )
    }

    func testRewritesDelegateInitializerArgument() {
        assertRewritesCleanly(
            KoStringEscapedQuoteSplitter.rewrite(
                """
                func ko_example(_ escaped: String) {
                    var retWrap = KoRRet_3D49(delegate: "getProductPriceResult(\\"\\");")
                    var priced = KoRRet_3D49(delegate: String(format: "getProductPriceResult(\\"%@\\");", escaped))
                }
                """
            )
        )
    }

    func testRewritesMultipleLiteralsInOneFunction() {
        let source = """
        func ko_example() {
            evalParts.append("iapLog(\\"")
            evalParts.append("\\");")
            let token = "getProductPriceResult(\\"\\");"
            return String(format: "getProductPriceResult(\\"%@\\");", escaped)
        }
        """
        let output = KoStringEscapedQuoteSplitter.rewrite(source)
        XCTAssertEqual(KoStringEscapedQuoteSplitter.embeddedQuoteLiterals(in: output), [], output)
        assertParses(output)
        XCTAssertEqual(countStandaloneQuoteLiterals(in: output), 6, output)
    }

    // MARK: - idempotency / pass

    func testIdempotentOnAlreadySplitConcat() {
        let source = #"""
        func ko_example() {
            let token = "iapLog(" + "\""
            let tail = "\"" + ");"
        }
        """#
        let once = KoStringEscapedQuoteSplitter.rewrite(source)
        let twice = KoStringEscapedQuoteSplitter.rewrite(once)
        XCTAssertEqual(once, twice)
        assertRewritesCleanly(twice)
    }

    func testRewritePreservesConcatenatedSemanticValue() {
        let output = KoStringEscapedQuoteSplitter.rewrite(
            """
            func ko_example() -> String {
                return "getProductPriceResult(\\"\\");"
            }
            """
        )
        assertRewritesCleanly(output)
        XCTAssertTrue(output.contains("\"getProductPriceResult(\""), output)
        XCTAssertTrue(output.contains("+ \"\\\"\""), output)
    }

    func testDoesNotAlterBackslashOnlyStringLiterals() {
        let source = """
        func ko_escape(_ unit: String, buffer: inout String) {
            let one = "\\\\"
            let two = "\\\\\\\\"
            let three = "\\\\\\\\\\\\"
            let four = "\\\\\\\\\\\\\\\\"
            if unit == "\\\\" {
                buffer += "\\\\\\\\"
            }
            _ = s.replacingOccurrences(of: "\\\\", with: "\\\\\\\\")
        }
        """
        XCTAssertEqual(KoStringEscapedQuoteSplitter.rewrite(source), source)
        XCTAssertTrue(KoStringEscapedQuoteSplitter.isBackslashOnlyContent("\\"))
        XCTAssertTrue(KoStringEscapedQuoteSplitter.isBackslashOnlyContent("\\\\"))
        XCTAssertTrue(KoStringEscapedQuoteSplitter.isBackslashOnlyContent("\\\\\\"))
        XCTAssertFalse(KoStringEscapedQuoteSplitter.needsSplit("\\"))
        XCTAssertFalse(KoStringEscapedQuoteSplitter.needsSplit("\\\\"))
        XCTAssertTrue(KoStringEscapedQuoteSplitter.isBackslashOnlySourceText(#""\\""#))
        XCTAssertTrue(KoStringEscapedQuoteSplitter.isBackslashOnlySourceText(#""\\\\""#))
        let mixed = KoStringEscapedQuoteSplitter.makeStringLiteralExpr("\\\"")
        XCTAssertFalse(KoStringEscapedQuoteSplitter.isBackslashOnlyLiteral(mixed))
    }

    func testDoesNotRewriteFileContainingOnlyBackslashEscapes() {
        let source = """
        func ko_escape(_ unit: String, buffer: inout String) {
            if unit == "\\\\" {
                buffer += "\\\\\\\\"
            }
        }
        """
        XCTAssertEqual(KoStringEscapedQuoteSplitter.rewrite(source), source)
        XCTAssertEqual(KoStringEscapedQuoteSplitter.embeddedQuoteLiterals(in: source), [])
    }

    func testNoOpWhenSourceHasNoEscapedQuoteSequence() {
        let source = """
        func ko_example() {
            let a = "plain"
            let b = "still \\plain backslash only"
        }
        """
        XCTAssertEqual(KoStringEscapedQuoteSplitter.rewrite(source), source)
    }

    func testRewritesQuoteOnlyAtBeginningOfLiteral() {
        let output = KoStringEscapedQuoteSplitter.rewrite(
            #"""
            func ko_example() {
                let tail = "\");"
            }
            """#
        )
        assertRewritesCleanly(output)
        XCTAssertTrue(output.contains("let tail = \"\\\"\""), output)
        XCTAssertTrue(output.contains("+ \");\""), output)
    }

    // MARK: - pass integration

    func testFixStringQuotesPassRewritesFile() throws {
        let dir = FileManager.default.temporaryDirectory
            .appendingPathComponent("ko-string-quote-split-\(UUID().uuidString)", isDirectory: true)
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: dir) }

        let fileURL = dir.appendingPathComponent("Sample.swift")
        let source = """
        func ko_sample() -> String {
            return "getProductPriceResult(\\"\\");"
        }
        """
        try source.write(to: fileURL, atomically: true, encoding: .utf8)

        let result = try FixStringQuotesPass().run(paths: [dir])
        XCTAssertEqual(result.modifiedFiles, 1)
        XCTAssertEqual(result.writtenFiles, 1)

        let written = try String(contentsOf: fileURL, encoding: .utf8)
        assertRewritesCleanly(written)
    }

    // MARK: - helpers

    private func assertRewritesCleanly(
        _ output: String,
        file: StaticString = #filePath,
        line: UInt = #line
    ) {
        XCTAssertEqual(
            KoStringEscapedQuoteSplitter.embeddedQuoteLiterals(in: output),
            [],
            "embedded quote literals remain:\n\(output)",
            file: file,
            line: line
        )
        XCTAssertEqual(
            KoStringEscapedQuoteSplitter.quoteLiteralLineViolations(in: output),
            [],
            "quote literal not isolated on its own line:\n\(output)",
            file: file,
            line: line
        )
        assertParses(output, file: file, line: line)
    }

    private func firstStringLiteral(in source: String) -> StringLiteralExprSyntax? {
        let tree = Parser.parse(source: source)
        final class V: SyntaxVisitor {
            var literal: StringLiteralExprSyntax?
            override func visit(_ node: StringLiteralExprSyntax) -> SyntaxVisitorContinueKind {
                literal = node
                return .skipChildren
            }
        }
        let visitor = V(viewMode: .sourceAccurate)
        visitor.walk(tree)
        return visitor.literal
    }

    private func countStandaloneQuoteLiterals(in source: String) -> Int {
        let tree = Parser.parse(source: source)
        final class V: SyntaxVisitor {
            var count = 0
            override func visit(_ node: StringLiteralExprSyntax) -> SyntaxVisitorContinueKind {
                if node.representedLiteralValue == "\"",
                   node.trimmedDescription == #""\"""#
                {
                    count += 1
                }
                return .skipChildren
            }
        }
        let visitor = V(viewMode: .sourceAccurate)
        visitor.walk(tree)
        return visitor.count
    }

    private func assertParses(_ source: String, file: StaticString = #filePath, line: UInt = #line) {
        let tree = Parser.parse(source: source)
        XCTAssertFalse(tree.hasError, "parse errors in:\n\(source)", file: file, line: line)
    }
}
