import Foundation

enum KoParamNamePool {
    private static let rawNames: [String] = [
        "action", "active", "adapter", "amount", "anchor", "angle", "animation", "app", "args", "array",
        "attribute", "auth", "axis", "background", "batch", "block", "body", "border", "bounds", "buffer",
        "bundle", "button", "byte", "cache", "callback", "capacity", "category", "center", "channel", "charset",
        "chunk", "className", "client", "clip", "code", "coefficient", "color", "column", "command", "component",
        "config", "connection", "constraint", "container", "content", "context", "controller", "cookie", "count", "credential",
        "cursor", "data", "database", "date", "debug", "decimal", "delay", "delegate", "delta", "depth",
        "desc", "description", "destination", "detail", "device", "dictionary", "dimension", "direction", "distance", "document",
        "domain", "duration", "element", "email", "enabled", "encoder", "endpoint", "entity", "entry", "enumType",
        "error", "event", "exception", "factor", "feature", "field", "file", "filter", "flag", "floatValue",
        "font", "footer", "form", "format", "frame", "fromValue", "function", "gateway", "gradient", "group",
        "handle", "handler", "hash", "header", "height", "host", "icon", "identifier", "image",
        "index", "info", "input", "instance", "integer", "interval", "item", "json", "key", "kind",
        "label", "language", "layer", "layout", "left", "length", "level", "limit", "line", "link",
        "list", "loader", "locale", "location", "log", "logic", "manager", "map", "margin", "marker",
        "mask", "max", "media", "memory", "menu", "message", "meta", "method", "metric", "min",
        "mode", "model", "module", "name", "network", "node", "nonce", "note", "notice", "number",
        "object", "offset", "oldValue", "opacity", "operation", "option", "options", "order", "origin", "output",
        "owner", "package", "page", "pair", "param", "parameter", "parent", "parser", "path", "pattern",
        "payload", "permission", "phase", "pixel", "placeholder", "platform", "point", "policy", "pool", "port",
        "position", "predicate", "preference", "prefix", "priority", "process", "progress", "project", "property", "provider",
        "proxy", "query", "queue", "radius", "range", "rate", "ratio", "raw", "reader", "reason",
        "record", "rect", "ref", "reference", "region", "registry", "relation", "request", "resource",
        "response", "result", "retry", "right", "role", "root", "route", "row", "rule", "runtime",
        "sample", "scale", "scene", "schema", "scope", "score", "script", "search", "section", "segment",
        "sequence", "server", "service", "session", "setting", "shape", "shared", "sheet", "shift",
        "shortValue", "signal", "size", "snapshot", "socket", "sort", "source", "space", "span", "spec",
        "speed", "sql", "src", "stack", "stage", "start", "state", "status", "step", "storage",
        "store", "strategy", "stream", "stringValue", "style", "subject", "suffix", "suite", "summary", "symbol",
        "sync", "system", "tab", "table", "tag", "target", "task", "template", "text", "theme",
        "thread", "threshold", "timeout", "timestamp", "title", "token", "toolbar", "topic", "total",
        "trace", "tracker", "transaction", "transform", "transition", "tree", "trigger", "tuple", "typeName", "unit",
        "url", "user", "username", "uuid", "value", "values", "variable", "variant", "vector", "version",
        "vertex", "view", "visible", "volume", "warning", "weight", "widget", "width", "window", "word",
        "worker", "wrapper", "writer", "axisX", "axisY", "axisZ", "zone",
    ]

    static let names: [String] = rawNames.filter { isValidName($0) }

    /// Swift + Objective-C + common C keywords/tokens that must not be used as parameter names or labels.
    private static let reserved: Set<String> = [
        // Swift keywords
        "associatedtype", "any", "as", "actor", "async", "await", "break", "case", "catch", "class",
        "continue", "default", "defer", "deinit", "didSet", "do", "dynamic", "else", "enum", "extension",
        "fallthrough", "false", "fileprivate", "final", "for", "func", "get", "guard", "if", "import",
        "in", "indirect", "infix", "init", "inout", "internal", "is", "lazy", "let", "macro",
        "mutating", "nil", "nonisolated", "open", "operator", "optional", "override", "postfix", "precedence",
        "prefix", "private", "protocol", "public", "repeat", "rethrows", "return", "self", "Self", "set",
        "some", "static", "struct", "subscript", "super", "switch", "throw", "throws", "true", "try",
        "typealias", "unowned", "var", "weak", "where", "while", "willSet", "isolated", "distributed",
        // Objective-C / ObjC runtime
        "id", "instancetype", "SEL", "Class", "IMP", "BOOL", "YES", "NO", "Nil", "NULL",
        "interface", "implementation", "end", "property", "synthesize", "dynamic", "encode", "selector",
        "nonatomic", "assign", "retain", "copy", "strong", "readonly", "writeonly", "readwrite",
        "IBOutlet", "IBAction", "nullable", "nonnull", "null_resettable", "typeof", "__typeof",
        "autoreleasepool", "synchronized", "defs", "undef", "defined", "pragma",
        // C / C++ keywords often seen in ObjC headers
        "auto", "char", "const", "double", "extern", "float", "goto", "inline", "int", "long",
        "register", "short", "signed", "sizeof", "static", "struct", "typedef", "union", "unsigned",
        "void", "volatile", "atomic", "bool", "true", "false", "new", "delete", "typename", "template",
        "namespace", "using", "virtual", "explicit", "friend", "mutable", "operator", "this",
        // Common collision-prone tokens in Apple SDKs / generated code
        "description", "hash", "debug", "new", "class", "type", "from", "to", "id", "selector",
        "object", "string", "number", "function", "protocol", "extension", "import", "default",
        // Swift stdlib globals that shadow when used as parameter names
        "max", "min", "abs", "print", "assert", "precondition", "fatalError", "zip", "stride",
    ]

    static func pickLabel(used: inout Set<String>, forbidden: Set<String> = [], rng: inout KoSeededRNG) -> String {
        let candidates = names.filter { isValidLabel($0) && !used.contains($0) && !forbidden.contains($0) }
        if candidates.isEmpty {
            let fallback = nextFallback(prefix: "arg", used: &used, forbidden: forbidden)
            return fallback
        }
        let picked = candidates[rng.nextInt(upperBound: candidates.count)]
        used.insert(picked)
        return picked
    }

    static func pickInternalName(used: inout Set<String>, forbidden: Set<String> = [], rng: inout KoSeededRNG) -> String {
        let candidates = names.filter { isValidName($0) && !used.contains($0) && !forbidden.contains($0) }
        if candidates.isEmpty {
            let fallback = nextFallback(prefix: "param", used: &used, forbidden: forbidden)
            return fallback
        }
        let picked = candidates[rng.nextInt(upperBound: candidates.count)]
        used.insert(picked)
        return picked
    }

    private static func nextFallback(prefix: String, used: inout Set<String>, forbidden: Set<String>) -> String {
        var index = used.count + 1
        while true {
            let candidate = "\(prefix)\(index)"
            index += 1
            guard !used.contains(candidate), !forbidden.contains(candidate) else { continue }
            used.insert(candidate)
            return candidate
        }
    }

    /// 外部 label（含包装参数 label）：禁止 `ko` 前缀与 `_` 前缀（`_` 仅表示无 label）。
    static func isAllowedParameterLabel(_ label: String) -> Bool {
        if label == "_" { return true }
        if label.hasPrefix("_") { return false }
        if label.lowercased().hasPrefix("ko") { return false }
        return isValidLabel(label)
    }

    private static func isValidLabel(_ name: String) -> Bool {
        isValidName(name)
    }

    private static func isValidName(_ name: String) -> Bool {
        guard !name.isEmpty, !name.hasPrefix("ko_") else { return false }
        guard !name.lowercased().hasPrefix("ko") else { return false }
        guard !reserved.contains(name) else { return false }
        guard let first = name.unicodeScalars.first, CharacterSet.letters.contains(first) else { return false }
        return name.allSatisfy { $0.isLetter || $0.isNumber || $0 == "_" }
    }

    static func needsBackticks(_ name: String) -> Bool {
        name == "type" ? false : reserved.contains(name)
    }
}
