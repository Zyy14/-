import Foundation

struct KoRegroupInstanceStaticCandidate: Hashable {
    let fileName: String
    let typeName: String
    let methodName: String
}

struct KoRegroupInstanceStaticPlan: Hashable {
    let entries: Set<KoRegroupInstanceStaticCandidate>
}

struct KoRegroupInstanceStaticPlanResult {
    let plan: KoRegroupInstanceStaticPlan
    let picked: [KoRegroupInstanceStaticCandidate]
    let eligibleCount: Int
    let selectPercent: Int
    let holderPropertyTypes: [String: String]
    let kernelHostProperties: [String: String]
    let nestedHolderLinks: [KoRegroupInstanceStaticAnalyzer.NestedHolderLink]
}
