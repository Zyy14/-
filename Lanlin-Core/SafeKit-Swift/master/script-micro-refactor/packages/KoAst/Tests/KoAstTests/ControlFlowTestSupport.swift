import SwiftParser
import XCTest
@testable import KoAst

/// Control-flow 单测共享：fixture、rewrite/apply、分支体保留断言。
enum ControlFlowTestSupport {
    static let flagName = "_cf_unit0"
    static let cfg = KoControlFlowTransformConfig.fallback

    static let header = """
    import UIKit
    class KoKernel {}
    """

    static func wrap(_ body: String, method: String = "ko_test") -> String {
        """
        \(header)
        extension KoKernel {
            func \(method)() {
                \(body)
            }
        }
        """
    }

    static func collect(_ source: String, path: String = "KoUnit.swift") -> [KoControlFlowSite] {
        KoControlFlowSiteCollector.collect(from: KoSourceFile(
            url: URL(fileURLWithPath: "/tmp/\(path)"),
            relativePath: path,
            text: source
        ))
    }

    static func sentinels(for pattern: KoControlFlowPatternID, site: KoControlFlowSite) -> [String] {
        let count = KoControlFlowPatternApply.sentinelCount(pattern: pattern, site: site)
        switch pattern {
        case .gd01, .gd03:
            return ["pass", "fail"]
        default:
            return (0..<count).map { "s\($0)" }
        }
    }

    static func carrier(
        for pattern: KoControlFlowPatternID,
        site: KoControlFlowSite,
        override: KoControlFlowCarrierKind? = nil
    ) -> KoControlFlowCarrierKind {
        if let override { return override }
        return KoControlFlowCarrierRegistry.eligible(for: pattern, site: site).first ?? .string
    }

    static func plan(
        pattern: KoControlFlowPatternID,
        site: KoControlFlowSite,
        carrierOverride: KoControlFlowCarrierKind? = nil
    ) -> KoControlFlowPlan {
        KoControlFlowPlan(
            site: site,
            patternID: pattern,
            flagName: flagName,
            sentinels: sentinels(for: pattern, site: site),
            carrierKind: carrier(for: pattern, site: site, override: carrierOverride)
        )
    }

    static func rewriteSource(
        pattern: KoControlFlowPatternID,
        site: KoControlFlowSite,
        carrierOverride: KoControlFlowCarrierKind? = nil
    ) -> String {
        guard let text = KoControlFlowPatternApply.rewriteSource(
            plan: plan(pattern: pattern, site: site, carrierOverride: carrierOverride)
        ) else {
            XCTFail("rewriteSource nil: \(pattern.rawValue)")
            return ""
        }
        return text
    }

    @discardableResult
    static func apply(
        pattern: KoControlFlowPatternID,
        source: String,
        site: KoControlFlowSite,
        carrierOverride: KoControlFlowCarrierKind? = nil,
        path: String = "KoUnit.swift"
    ) -> String? {
        let file = KoSourceFile(
            url: URL(fileURLWithPath: "/tmp/\(path)"),
            relativePath: path,
            text: source
        )
        let p = plan(pattern: pattern, site: site, carrierOverride: carrierOverride)
        guard KoControlFlowPatternApply.rewrite(plan: p) != nil else {
            XCTFail("rewrite nil: \(pattern.rawValue)")
            return nil
        }
        return KoControlFlowApplicator.apply(file: file, plans: [p])
    }

    static func assertParses(_ source: String, _ label: String = "") {
        XCTAssertFalse(Parser.parse(source: source).hasError, label)
    }

    static func assertContainsAll(_ text: String, _ needles: [String], file: StaticString = #file, line: UInt = #line) {
        for needle in needles where !needle.isEmpty {
            XCTAssertTrue(text.contains(needle), "missing `\(needle)`", file: file, line: line)
        }
    }

    static func assertContainsNone(_ text: String, _ needles: [String], file: StaticString = #file, line: UInt = #line) {
        for needle in needles where !needle.isEmpty {
            XCTAssertFalse(text.contains(needle), "unexpected `\(needle)`", file: file, line: line)
        }
    }

  /// 分支体 / guard tail（GD02/GD04）中每条有效语句必须出现在改写结果里。
    static func assertPreservesBodies(
        site: KoControlFlowSite,
        pattern: KoControlFlowPatternID,
        in text: String,
        includeGuardTail: Bool? = nil,
        file: StaticString = #file,
        line: UInt = #line
    ) {
        let tailPatterns: Set<KoControlFlowPatternID> = [.gd02, .gd04]
        let withTail = includeGuardTail ?? tailPatterns.contains(pattern)
        var lines: [String] = []
        for branch in site.branches {
            lines.append(contentsOf: meaningfulLines(branch.bodySource, isSwitch: site.construct.isSwitch))
        }
        if withTail, case .guardStmt(_, let tail, _) = site.construct {
            for piece in tail {
                lines.append(contentsOf: meaningfulLines(piece, isSwitch: false))
            }
        }
        for lost in Set(lines) {
            XCTAssertTrue(text.contains(lost), "body lost `\(lost)` [\(pattern.rawValue)]", file: file, line: line)
        }
    }

    private static func meaningfulLines(_ source: String, isSwitch: Bool) -> [String] {
        source.components(separatedBy: "\n")
            .map { $0.trimmingCharacters(in: .whitespaces) }
            .filter { line in
                guard !line.isEmpty, line != "{", line != "}" else { return false }
                if isSwitch && line == "break" { return false }
                return line.contains("(") || line.contains("=") || line.hasPrefix("return")
            }
    }

    // MARK: - Canonical sources

    static let simpleIf = wrap("if ready { ko_work() }")
    static let ifElse = wrap("""
        if mode == "a" {
            ko_a()
        } else {
            ko_b()
        }
        """)
    static let ifElseIf = wrap("""
        if scene == "login" {
            ko_login()
        } else if scene == "web" {
            ko_web()
        } else {
            ko_simple()
        }
        """)
    static let pipeIf = wrap("if ko_ready(), ko_hasWork() { ko_pipe() }")
    static let letAssignIfElse = wrap("""
        let url: String
        if path.hasPrefix("http") {
            url = path
        } else {
            url = "https://x/" + path
        }
        ko_send(url)
        """, method: "ko_post")
    static let guardBool = wrap("""
        guard ko_flag else { return }
        ko_after()
        """)
    static let guardBinding = wrap("""
        guard let vc = ko_vc() else { return }
        ko_use(vc)
        """)
    static let guardBindingTailReturn = wrap("""
        guard let vc = ko_vc() else { return }
        if ko_review() { return }
        ko_use(vc)
        """)
    static let switchABDefault = wrap("""
        switch name {
        case "A":
            ko_a()
        case "B":
            ko_b()
        default:
            ko_def()
        }
        """, method: "ko_dispatch")
    static let switchADefault = wrap("""
        switch name {
        case "A":
            ko_a()
        default:
            ko_def()
        }
        """, method: "ko_dispatch")
}

private extension KoControlFlowConstruct {
    var isSwitch: Bool {
        if case .switchExpr = self { return true }
        return false
    }
}
