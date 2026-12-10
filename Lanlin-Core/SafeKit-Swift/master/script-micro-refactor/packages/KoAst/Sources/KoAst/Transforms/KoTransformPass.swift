import Foundation
import SwiftSyntax

protocol KoTransformPass {
    var name: String { get }
    func transform(file: KoSourceFile, tree: SourceFileSyntax) throws -> String
}
