import XCTest
@testable import KoAst

final class RegroupBucketAllocatorTests: XCTestCase {
  func testTargetsSumToTotalMethods() {
    var rng = KoSeededRNG(seed: 42)
    for total in [12, 30, 57, 100] {
      for bucketCount in [4, 8, 15] {
        let targets = KoRegroupBucketAllocator.normalLikeMethodTargets(
          bucketCount: bucketCount,
          totalMethods: total,
          rng: &rng
        )
        XCTAssertEqual(targets.count, bucketCount)
        XCTAssertEqual(targets.reduce(0, +), total, "total=\(total) buckets=\(bucketCount)")
      }
    }
  }

  func testAssignPreservesAllMethods() {
    let units = (0..<24).map { idx in
      [makeMethod("ko_m\(idx)")]
    }
    var rng = KoSeededRNG(seed: 77)
    let buckets = KoRegroupBucketAllocator.assign(units: units, bucketCount: 8, rng: &rng)
    XCTAssertEqual(buckets.count, 8)
    let names = Set(buckets.flatMap { $0 }.map(\.name))
    XCTAssertEqual(names.count, 24)
  }

  func testDistributionIsBellShapedNotUniform() {
    let units = (0..<80).map { idx in
      [makeMethod("ko_n\(idx)")]
    }
    var sizes: [Int] = []
    for seed in 1...60 {
      var rng = KoSeededRNG(seed: UInt64(seed))
      let buckets = KoRegroupBucketAllocator.assign(units: units, bucketCount: 10, rng: &rng)
      sizes.append(contentsOf: buckets.map(\.count))
    }

    let mean = Double(sizes.reduce(0, +)) / Double(sizes.count)
    let variance = sizes.map { pow(Double($0) - mean, 2) }.reduce(0, +) / Double(sizes.count)
    XCTAssertGreaterThan(variance, 0.45, "不应与 round-robin 一样完全均匀")

    let extreme = sizes.filter { abs(Double($0) - mean) > mean * 0.55 }.count
    XCTAssertLessThan(
      Double(extreme) / Double(sizes.count),
      0.12,
      "极端偏大/偏小的类占比应较低"
    )
  }

  private func makeMethod(_ name: String) -> KoRegroupExtractedMethod {
    KoRegroupExtractedMethod(
      name: name,
      uniqueKey: "\(name)@test",
      file: "Test.swift",
      sourceText: "",
      signatureText: "func \(name)()",
      bodyText: "",
      params: [],
      returnTypeText: nil,
      localNames: [],
      isProtocolRequirement: false,
      protocolName: nil,
      needsKernelInstance: false,
      hasObjcAttribute: false,
      availabilityAttributes: [],
      isOverride: false,
      extendedType: "KoKernel",
      inExtension: false
    )
  }
}
