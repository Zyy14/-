import Foundation
import SwiftSyntax

/// 整文件 `SyntaxRewriter` 写回（V2），替代 UTF-8 偏移贴片。
enum KoCallSiteSyntaxSyncApplier {
    struct Result {
        let text: String
        let failures: [KoArgumentMapper.Failure]
        let changed: Bool
    }

    static func apply(
        catalog: KoCallSitePlanCatalog,
        to source: String,
        file: KoSourceFile
    ) -> Result {
        let fileForParse = KoSourceFile(url: file.url, relativePath: file.relativePath, text: source)
        let tree = KoSyntaxParser.parse(file: fileForParse)
        let rewriter = KoCallSiteV2Rewriter(catalog: catalog)
        let rewritten = rewriter.visit(tree)
        let text = rewritten.description
        return Result(text: text, failures: rewriter.failures, changed: text != source)
    }
}
