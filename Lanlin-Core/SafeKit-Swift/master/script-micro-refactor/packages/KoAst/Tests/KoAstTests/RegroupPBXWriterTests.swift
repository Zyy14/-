import XCTest
@testable import KoAst

final class RegroupPBXWriterTests: XCTestCase {
    private let samplePBX = """
    /* Begin PBXBuildFile section */
    \t\t18F1A01D2F70000100000007 /* KoKernel.swift in Sources */ = {isa = PBXBuildFile; fileRef = 18F1A01C2F70000100000007 /* KoKernel.swift */; };
    \t\t18F1AC4339D2F70000100000000 /* KoR355_21.swift in Sources */ = {isa = PBXBuildFile; fileRef = 18F1A10577B72F70000100000000 /* KoR355_21.swift */; };
    /* End PBXBuildFile section */
    /* Begin PBXFileReference section */
    \t\t18F1A01C2F70000100000007 /* KoKernel.swift */ = {isa = PBXFileReference; lastKnownFileType = sourcecode.swift; path = KoKernel.swift; sourceTree = "<group>"; };
    \t\t18F1A10577B72F70000100000000 /* KoR355_21.swift */ = {isa = PBXFileReference; lastKnownFileType = sourcecode.swift; path = KoR355_21.swift; sourceTree = "<group>"; };
    /* End PBXFileReference section */
    \t\t18F1A0202F70000100000009 /* Core */ = {
    \t\t\tisa = PBXGroup;
    \t\t\tchildren = (
    \t\t\t\t18F1A01C2F70000100000007 /* KoKernel.swift */,
    \t\t\t\t18F1A10577B72F70000100000000 /* KoR355_21.swift */,
    \t\t\t);
    \t\t\tpath = Core;
    \t\t\tsourceTree = "<group>";
    \t\t};
    \t\t331C807F294A63A400263BE5 /* Sources */ = {
    \t\t\tisa = PBXSourcesBuildPhase;
    \t\t\tbuildActionMask = 2147483647;
    \t\t\tfiles = (
    \t\t\t\t18RT00042F80000100000004 /* KoPostTests.swift in Sources */,
    \t\t\t\t18F1AC4339D2F70000100000000 /* KoR355_21.swift in Sources */,
    \t\t\t);
    \t\t\trunOnlyForDeploymentPostprocessing = 0;
    \t\t};
    \t\t97C146EA1CF9000F007C117D /* Sources */ = {
    \t\t\tisa = PBXSourcesBuildPhase;
    \t\t\tbuildActionMask = 2147483647;
    \t\t\tfiles = (
    \t\t\t\t18F1A01D2F70000100000007 /* KoKernel.swift in Sources */,
    \t\t\t);
    \t\t\trunOnlyForDeploymentPostprocessing = 0;
    \t\t};
    """

    func testSyncCoreSwiftFilesMovesKoRFromTestsToRunnerTarget() throws {
        let dir = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        let core = dir.appendingPathComponent("Core")
        try FileManager.default.createDirectory(at: core, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: dir) }

        try "class KoKernel {}".write(to: core.appendingPathComponent("KoKernel.swift"), atomically: true, encoding: .utf8)
        try "class KoR355_21 {}".write(to: core.appendingPathComponent("KoR355_21.swift"), atomically: true, encoding: .utf8)
        let pbx = dir.appendingPathComponent("project.pbxproj")
        try samplePBX.write(to: pbx, atomically: true, encoding: .utf8)

        let repaired = try KoRegroupPBXWriter.syncCoreSwiftFilesToRunnerTarget(
            in: core,
            projectPath: pbx,
            seed: 42
        )
        XCTAssertTrue(repaired.contains("KoR355_21.swift"))

        let text = try String(contentsOf: pbx, encoding: .utf8)
        let runnerRange = sourcesPhaseBody(in: text, marker: "KoKernel.swift in Sources")
        let testRange = sourcesPhaseBody(in: text, marker: "KoPostTests.swift in Sources")
        XCTAssertNotNil(runnerRange)
        XCTAssertNotNil(testRange)
        XCTAssertTrue(runnerRange!.contains("KoR355_21.swift in Sources"))
        XCTAssertFalse(testRange!.contains("KoR355_21.swift in Sources"))
    }

    func testAddFilesInsertsIntoCoreGroupWhenNameFieldPresent() throws {
        let dir = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        let core = dir.appendingPathComponent("Core")
        try FileManager.default.createDirectory(at: core, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: dir) }

        try "class KoKernel {}".write(to: core.appendingPathComponent("KoKernel.swift"), atomically: true, encoding: .utf8)
        try "class KoRNEW_1 {}".write(to: core.appendingPathComponent("KoRNEW_1.swift"), atomically: true, encoding: .utf8)
        let pbx = dir.appendingPathComponent("project.pbxproj")
        let namedCorePBX = samplePBX.replacingOccurrences(
            of: "\t\t\tpath = Core;",
            with: "\t\t\tname = Core;\n\t\t\tpath = Core;"
        )
        try namedCorePBX.write(to: pbx, atomically: true, encoding: .utf8)

        try KoRegroupPBXWriter.addFiles(["KoRNEW_1.swift"], projectPath: pbx, seed: 7)
        let text = try String(contentsOf: pbx, encoding: .utf8)
        XCTAssertTrue(text.contains("KoRNEW_1.swift */,"), text)
        let coreChildren = coreGroupChildrenBody(in: text)
        XCTAssertNotNil(coreChildren)
        XCTAssertTrue(coreChildren!.contains("KoRNEW_1.swift"), coreChildren!)
    }

    func testSyncCoreSwiftFilesAddsMissingCoreGroupEntriesWhenNameFieldPresent() throws {
        let dir = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        let core = dir.appendingPathComponent("Core")
        try FileManager.default.createDirectory(at: core, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: dir) }

        try "class KoKernel {}".write(to: core.appendingPathComponent("KoKernel.swift"), atomically: true, encoding: .utf8)
        try "class KoR355_21 {}".write(to: core.appendingPathComponent("KoR355_21.swift"), atomically: true, encoding: .utf8)
        let pbx = dir.appendingPathComponent("project.pbxproj")
        var text = samplePBX.replacingOccurrences(
            of: "\t\t\t\t18F1A10577B72F70000100000000 /* KoR355_21.swift */,",
            with: ""
        )
        text = text.replacingOccurrences(
            of: "\t\t\tpath = Core;",
            with: "\t\t\tname = Core;\n\t\t\tpath = Core;"
        )
        try text.write(to: pbx, atomically: true, encoding: .utf8)

        let repaired = try KoRegroupPBXWriter.syncCoreSwiftFilesToRunnerTarget(
            in: core,
            projectPath: pbx,
            seed: 42
        )
        XCTAssertTrue(repaired.contains("KoR355_21.swift"))

        let updated = try String(contentsOf: pbx, encoding: .utf8)
        let coreChildren = coreGroupChildrenBody(in: updated)
        XCTAssertNotNil(coreChildren)
        XCTAssertTrue(coreChildren!.contains("KoR355_21.swift"), coreChildren!)
    }

    func testAddFilesInsertsIntoRunnerNotTestsTarget() throws {
        let dir = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        let core = dir.appendingPathComponent("Core")
        try FileManager.default.createDirectory(at: core, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: dir) }

        try "class KoKernel {}".write(to: core.appendingPathComponent("KoKernel.swift"), atomically: true, encoding: .utf8)
        try "class KoRNEW_1 {}".write(to: core.appendingPathComponent("KoRNEW_1.swift"), atomically: true, encoding: .utf8)
        let pbx = dir.appendingPathComponent("project.pbxproj")
        try samplePBX.replacingOccurrences(of: "KoR355_21", with: "KoRKEEP_1").write(
            to: pbx,
            atomically: true,
            encoding: .utf8
        )

        try KoRegroupPBXWriter.addFiles(["KoRNEW_1.swift"], projectPath: pbx, seed: 7)
        let text = try String(contentsOf: pbx, encoding: .utf8)
        let runnerRange = sourcesPhaseBody(in: text, marker: "KoKernel.swift in Sources")
        let testRange = sourcesPhaseBody(in: text, marker: "KoPostTests.swift in Sources")
        XCTAssertTrue(runnerRange?.contains("KoRNEW_1.swift in Sources") == true)
        XCTAssertFalse(testRange?.contains("KoRNEW_1.swift in Sources") == true)
    }

    func testAddFilesGeneratesUniquePBXObjectIDs() throws {
        let dir = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        let core = dir.appendingPathComponent("Core")
        try FileManager.default.createDirectory(at: core, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: dir) }

        try "class KoKernel {}".write(to: core.appendingPathComponent("KoKernel.swift"), atomically: true, encoding: .utf8)
        let pbx = dir.appendingPathComponent("project.pbxproj")
        try samplePBX.write(to: pbx, atomically: true, encoding: .utf8)

        let fileNames = (0..<25).map { "KoR\(String(format: "%03X", $0))_\( $0 ).swift" }
        for name in fileNames {
            try "class X {}".write(to: core.appendingPathComponent(name), atomically: true, encoding: .utf8)
        }

        // seed 2026070619004 previously collided PBX object IDs for stage-4 seed 2026-07-06-19-04
        try KoRegroupPBXWriter.addFiles(fileNames, projectPath: pbx, seed: 2_026_070_619_004)

        let text = try String(contentsOf: pbx, encoding: .utf8)
        let regex = try NSRegularExpression(pattern: #"\t\t(\w+) /\* .+ \*/ = \{isa = PBX"#)
        let ids = regex.matches(in: text, range: NSRange(text.startIndex..., in: text)).compactMap { match -> String? in
            guard match.numberOfRanges > 1, let range = Range(match.range(at: 1), in: text) else { return nil }
            return String(text[range])
        }
        XCTAssertEqual(ids.count, Set(ids).count, "PBX object IDs must be unique")
    }

    private func coreGroupChildrenBody(in text: String) -> String? {
        guard let regex = try? NSRegularExpression(
            pattern: #"\/\* Core \*\/ = \{\s*isa = PBXGroup;\s*children = \(([\s\S]*?)\);\s*(?:name = Core;\s*)?path = Core;"#
        ) else { return nil }
        guard let match = regex.firstMatch(in: text, options: [], range: NSRange(text.startIndex..., in: text)),
              match.numberOfRanges > 1,
              let range = Range(match.range(at: 1), in: text)
        else { return nil }
        return String(text[range])
    }

    private func sourcesPhaseBody(in text: String, marker: String) -> String? {
        guard let regex = try? NSRegularExpression(
            pattern: #"isa = PBXSourcesBuildPhase;\s*buildActionMask = \d+;\s*files = \(([\s\S]*?)\);\s*runOnlyForDeploymentPostprocessing = 0;"#
        ) else { return nil }
        for match in regex.matches(in: text, options: [], range: NSRange(text.startIndex..., in: text)) {
            guard match.numberOfRanges > 1, let range = Range(match.range(at: 1), in: text) else { continue }
            let body = String(text[range])
            if body.contains(marker) { return body }
        }
        return nil
    }
}
