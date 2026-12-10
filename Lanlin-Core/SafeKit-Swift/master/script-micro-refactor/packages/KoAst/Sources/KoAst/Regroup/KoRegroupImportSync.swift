import Foundation

/// Ensure generated Core files import modules required by types referenced in source text.
enum KoRegroupImportSync {
    static func sync(source: String) -> String {
        let tokens = Set(
            source.split { !$0.isLetter && !$0.isNumber && $0 != "_" }.map(String.init)
        )
        let imports = KoRegroupImportMap.imports(for: tokens)
        guard !imports.isEmpty else { return source }
        return KoRegroupFileMerger.mergeImports(into: source, imports: Array(imports).sorted())
    }
}
