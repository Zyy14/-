import Cocoa
import Foundation

struct MatchedItem: Decodable {
    let name: String?
    let stock: Int?
    let url: String?
    let watched: Bool?
}

struct MonitorStatus: Decodable {
    let paused: Bool?
    let polling: Bool?
    let last_error: String?
    let target: String?
    let watch_summary: String?
    let matched: [MatchedItem]?
}

final class MenuBar: NSObject {
    private let port: Int
    private let item = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
    private var timer: Timer?
    private var paused = false
    private var buyURL = "https://gmailbuy.com/"
    private var summary = "连接中"
    private var hotCount = 0

    init(port: Int) {
        self.port = port
        super.init()
        NSApp.setActivationPolicy(.accessory)
        item.button?.image = NSImage(systemSymbolName: "dot.radiowaves.left.and.right", accessibilityDescription: "邮箱补货")
        item.button?.image?.isTemplate = true
        item.button?.toolTip = "邮箱补货看板"
        rebuildMenu()
        refresh()
        timer = Timer.scheduledTimer(withTimeInterval: 3, repeats: true) { [weak self] _ in
            self?.refresh()
        }
        if let timer { RunLoop.main.add(timer, forMode: .common) }
    }

    private var dashboard: URL { URL(string: "http://127.0.0.1:\(port)/")! }

    private func rebuildMenu() {
        let menu = NSMenu()
        let status = NSMenuItem(title: summary, action: nil, keyEquivalent: "")
        status.isEnabled = false
        menu.addItem(status)
        menu.addItem(.separator())
        menu.addItem(NSMenuItem(title: "打开看板", action: #selector(openDashboard), keyEquivalent: "o"))
        menu.addItem(NSMenuItem(title: "去官网核实", action: #selector(openSite), keyEquivalent: "g"))
        menu.addItem(NSMenuItem(title: "立即看一次", action: #selector(pollNow), keyEquivalent: "r"))
        menu.addItem(NSMenuItem(title: paused ? "继续监控" : "暂停监控", action: #selector(togglePause), keyEquivalent: "p"))
        menu.addItem(.separator())
        menu.addItem(NSMenuItem(title: "退出菜单栏", action: #selector(quit), keyEquivalent: "q"))
        menu.items.forEach { $0.target = self }
        item.menu = menu
    }

    private func tint(_ color: NSColor) {
        item.button?.contentTintColor = color
        item.button?.title = hotCount > 0 ? " \(hotCount)" : ""
    }

    private func refresh() {
        let url = URL(string: "http://127.0.0.1:\(port)/api/status")!
        URLSession.shared.dataTask(with: url) { [weak self] data, _, _ in
            guard let self, let data,
                  let snap = try? JSONDecoder().decode(MonitorStatus.self, from: data) else {
                DispatchQueue.main.async {
                    self?.summary = "看板连不上"
                    self?.tint(.systemRed)
                    self?.rebuildMenu()
                }
                return
            }
            let items = snap.matched ?? []
            let watched = items.filter { $0.watched ?? true }
            let hot = watched.filter { ($0.stock ?? 0) > 0 }
            DispatchQueue.main.async {
                self.paused = snap.paused ?? false
                self.buyURL = hot.first?.url ?? snap.target ?? "https://gmailbuy.com/"
                self.hotCount = hot.count
                if let err = snap.last_error, !err.isEmpty {
                    self.summary = "失败：\(err)"
                    self.tint(.systemRed)
                } else if self.paused {
                    self.summary = "已暂停"
                    self.tint(.systemYellow)
                } else if snap.polling == true {
                    self.summary = "正在看官网"
                    self.tint(.systemCyan)
                } else if !hot.isEmpty {
                    self.summary = hot.map { "\($0.name ?? "商品") \($0.stock ?? 0)" }.joined(separator: " · ")
                    self.tint(NSColor.systemGreen)
                } else {
                    self.summary = snap.watch_summary ?? "还没货"
                    self.tint(NSColor(calibratedRed: 0.42, green: 0.88, blue: 1, alpha: 1))
                }
                self.rebuildMenu()
            }
        }.resume()
    }

    private func post(_ path: String, body: [String: Any] = [:]) {
        var req = URLRequest(url: URL(string: "http://127.0.0.1:\(port)\(path)")!)
        req.httpMethod = "POST"
        req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        req.httpBody = try? JSONSerialization.data(withJSONObject: body)
        URLSession.shared.dataTask(with: req) { [weak self] _, _, _ in
            DispatchQueue.main.async { self?.refresh() }
        }.resume()
    }

    @objc private func openDashboard() {
        NSWorkspace.shared.open(dashboard)
    }

    @objc private func openSite() {
        if let url = URL(string: buyURL) { NSWorkspace.shared.open(url) }
    }

    @objc private func pollNow() {
        post("/api/poll-now")
    }

    @objc private func togglePause() {
        post("/api/config", body: ["paused": !paused])
    }

    @objc private func quit() {
        NSApp.terminate(nil)
    }
}

let port = Int(CommandLine.arguments.dropFirst().first ?? "8765") ?? 8765
let app = NSApplication.shared
let bar = MenuBar(port: port)
_ = bar
app.run()
