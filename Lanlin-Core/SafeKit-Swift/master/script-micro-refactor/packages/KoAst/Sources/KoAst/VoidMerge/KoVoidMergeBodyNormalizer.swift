import Foundation

enum KoVoidMergeBodyNormalizer {
  static func significantLines(_ text: String) -> [String] {
    text.split(separator: "\n", omittingEmptySubsequences: false)
      .map { String($0).trimmingCharacters(in: .whitespaces) }
      .filter { !$0.isEmpty }
  }

  static func normalized(_ text: String) -> String {
    significantLines(text).joined(separator: "\n")
  }
}
