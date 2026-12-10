import XCTest
@testable import KoAst

/// 对 Core 目录做 eligibility 归因统计（只读诊断）。
final class ControlFlowEligibilityAuditTests: XCTestCase {
    func testCoreEligibilityBreakdown() throws {
        let coreURL = URL(fileURLWithPath: #filePath)
            .deletingLastPathComponent() // KoAstTests
            .deletingLastPathComponent() // Tests
            .deletingLastPathComponent() // KoAst
            .deletingLastPathComponent() // tools
            .deletingLastPathComponent() // ios
            .appendingPathComponent("Runner/src/Core", isDirectory: true)

        guard FileManager.default.fileExists(atPath: coreURL.path) else {
            throw XCTSkip("Core directory not present at \(coreURL.path)")
        }

        let cfg = KoAstConfig.shared.transformControlFlow
        var collected = 0
        var eligible = 0
        var reasons: [String: Int] = [:]

        let files = try FileManager.default.contentsOfDirectory(at: coreURL, includingPropertiesForKeys: nil)
            .filter { $0.pathExtension == "swift" }
            .sorted { $0.lastPathComponent < $1.lastPathComponent }

        guard !files.isEmpty else {
            throw XCTSkip("No Swift files under \(coreURL.path)")
        }

        for url in files {
            let text = try String(contentsOf: url, encoding: .utf8)
            let file = KoSourceFile(url: url, relativePath: url.lastPathComponent, text: text)
            let sites = KoControlFlowSiteCollector.collect(from: file)
            collected += sites.count
            for site in sites {
                if KoControlFlowEligibility.isEligibleSite(site, config: cfg) {
                    eligible += 1
                } else if let reason = ineligibleReason(site: site, config: cfg) {
                    reasons[reason, default: 0] += 1
                }
            }
        }

        print("=== Control Flow Eligibility Audit (Core) ===")
        print("files=\(files.count) collected_sites=\(collected) eligible=\(eligible)")
        for (reason, count) in reasons.sorted(by: { $0.value > $1.value }) {
            print("  \(reason): \(count)")
        }
        XCTAssertGreaterThan(collected, 0)
    }

    private func ineligibleReason(site: KoControlFlowSite, config: KoControlFlowTransformConfig) -> String? {
        if site.methodName.hasPrefix("ko_objc_") { return "objc_method" }
        if site.depth > KoControlFlowEligibility.maxSiteDepth { return "depth_too_deep" }
        if site.branches.isEmpty { return "empty_branches" }

        for branch in site.branches {
            if let cond = branch.conditionText,
               let conditions = KoControlFlowSyntaxAnalysis.parseConditionList(cond),
               KoControlFlowSyntaxAnalysis.conditionsRequireExclusion(conditions)
            {
                return "condition_exclusion_weak_ifconfig"
            }
        }
        if site.branches.contains(where: { KoControlFlowSyntaxAnalysis.containsKoSplitMarker(inBodySource: $0.bodySource) }) {
            return "ko_split_in_branch"
        }
        if site.branches.contains(where: { KoControlFlowSyntaxAnalysis.containsDispatchQueueOrTask(inBodySource: $0.bodySource) }) {
            return "dispatch_or_task_in_branch"
        }

        switch site.construct {
        case .ifChain:
            if KoControlFlowIfAnalysis.losesBindingScope(branches: site.branches) { return "if_binding_scope_leak" }
            for branch in site.branches {
                if branch.bodyLineCount > config.maxElseBodyLines { return "branch_body_too_long" }
                if KoControlFlowSafety.isTransformedSource(branch.bodySource) { return "already_transformed_branch" }
            }
        case .guardStmt(_, let tailSources, _):
            for branch in site.branches where branch.bodyLineCount > config.maxElseBodyLines {
                return "guard_branch_too_long"
            }
            if tailSources.contains(where: { KoControlFlowSafety.isTransformedSource($0) }) { return "transformed_guard_tail" }
            if case .guardBinding = site.kind {
                if !config.allowGuardBindings { return "guard_binding_disabled" }
                let totalLines = tailSources.joined(separator: "\n")
                    .components(separatedBy: "\n")
                    .filter { !$0.trimmingCharacters(in: .whitespaces).isEmpty }
                    .count
                if totalLines > config.maxElseBodyLines { return "guard_tail_too_long" }
            }
        case .switchExpr:
            let caseCount = site.branches.filter { !$0.isDefaultCase }.count
            if caseCount < 2 { return "switch_too_few_cases" }
            if caseCount > config.maxSwitchCases { return "switch_too_many_cases" }
            for branch in site.branches {
                if branch.bodyLineCount > config.maxElseBodyLines { return "switch_case_too_long" }
                if KoControlFlowSafety.isTransformedSource(branch.bodySource) { return "already_transformed_switch_case" }
            }
        }
        return "unknown"
    }
}
