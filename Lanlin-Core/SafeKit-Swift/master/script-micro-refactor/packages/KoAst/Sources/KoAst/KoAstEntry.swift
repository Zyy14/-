import Foundation

@main
struct KoAstMain {
    static func main() {
        do {
            try KoAstCLI().run()
        } catch {
            fputs("ko-ast error: \(error)\n", stderr)
            exit(1)
        }
    }
}
