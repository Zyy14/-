import AppKit
import WebKit
import Darwin

// Borderless windows still need to accept keyboard input in the editor.
final class StudioWindow: NSWindow {
    override var canBecomeKey: Bool { true }
    override var canBecomeMain: Bool { true }
}

final class StudioWebView: WKWebView {
    // Floating borderless windows must accept the activating click as an edit
    // click; otherwise the first click can leave the textarea without a caret.
    override func acceptsFirstMouse(for event: NSEvent?) -> Bool { true }
}

/// AppKit owns the desktop lifecycle; the bundled page owns the editor and preview.
final class AppDelegate: NSObject, NSApplicationDelegate, NSWindowDelegate, WKScriptMessageHandler, WKNavigationDelegate, WKUIDelegate {
    private var window: NSWindow!
    private var webView: WKWebView!
    private var statusItem: NSStatusItem?
    private var pinItems: [NSMenuItem] = []
    private var miniItems: [NSMenuItem] = []
    private var mini = false
    private var changingFrame = false
    private var normalFrame = NSRect.zero
    private var miniFrame = NSRect.zero
    private var dragMonitor: Any?
    private var zoomRestoreFrame: NSRect?
    private var entryURL: URL!
    private var initialNavigation = true
    private var ready = false
    private var selfTestStarted = false
    private var terminating = false
    private var terminationReplied = false
    private let selfTesting = CommandLine.arguments.contains("--self-test")
    private var automated: Bool { selfTesting || screenshotPath != nil }
    private var screenshotPath: String? {
        guard let index = CommandLine.arguments.firstIndex(of: "--screenshot"),
              CommandLine.arguments.indices.contains(index + 1) else { return nil }
        return CommandLine.arguments[index + 1]
    }
    private var draftURL: URL {
        FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0]
            .appendingPathComponent("VueStyleStudio", isDirectory: true)
            .appendingPathComponent("draft.json")
    }

    func applicationDidFinishLaunching(_ notification: Notification) {
        NSApp.setActivationPolicy(selfTesting ? .accessory : .regular)
        NSApp.appearance = NSAppearance(named: .darkAqua)
        // Set the running Dock icon explicitly: macOS may retain an earlier
        // bundle icon when an application is replaced at the same path.
        if let iconURL = Bundle.main.url(forResource: "StudioLogo", withExtension: "icns"),
           let icon = NSImage(contentsOf: iconURL) {
            NSApp.applicationIconImage = icon
        }
        makeMenus()
        makeWindow()
        if !selfTesting {
            makeStatusItem()
            showWindow(nil)
        }
        guard let resourceDirectory = Bundle.main.resourceURL else {
            failLaunch("Application resources are missing.")
            return
        }
        let webDirectory = resourceDirectory.appendingPathComponent("web", isDirectory: true)
        entryURL = webDirectory.appendingPathComponent("index.html").standardizedFileURL
        guard FileManager.default.fileExists(atPath: entryURL.path) else {
            failLaunch("Bundled web/index.html is missing.")
            return
        }
        webView.loadFileURL(entryURL, allowingReadAccessTo: webDirectory)
        if selfTesting || screenshotPath != nil {
            DispatchQueue.main.asyncAfter(deadline: .now() + 30) { [weak self] in
                self?.finishSelfTest(["passed": false, "error": "Automation timed out after 30 seconds."])
            }
        }
    }

    private func makeWindow() {
        changingFrame = true
        let configuration = WKWebViewConfiguration()
        configuration.userContentController.add(self, name: "native")
        webView = StudioWebView(frame: NSRect(x: 0, y: 0, width: 850, height: 822), configuration: configuration)
        webView.navigationDelegate = self
        webView.uiDelegate = self
        webView.setValue(false, forKey: "drawsBackground")
        webView.setAccessibilityLabel("Vue 样式编辑器和预览")
        window = StudioWindow(contentRect: NSRect(x: 0, y: 0, width: 850, height: 850),
                          styleMask: [.borderless, .miniaturizable, .resizable],
                          backing: .buffered, defer: false)
        window.title = "vie"
        window.minSize = NSSize(width: 280, height: 260)
        window.isOpaque = false
        window.backgroundColor = .clear
        window.isReleasedWhenClosed = false
        window.hasShadow = true
        window.delegate = self
        window.contentView = webView
        webView.wantsLayer = true
        webView.layer?.cornerRadius = 12
        webView.layer?.masksToBounds = true
        dragMonitor = NSEvent.addLocalMonitorForEvents(matching: .leftMouseDown) { [weak self] event in
            guard let self = self, event.window === self.window else { return event }
            if !self.selfTesting {
                NSApp.activate(ignoringOtherApps: true)
                self.window.makeKeyAndOrderFront(nil)
            }
            let point = self.webView.convert(event.locationInWindow, from: nil)
            let top = self.webView.isFlipped ? point.y : self.webView.bounds.height - point.y
            let controlsWidth: CGFloat = self.mini ? 190 : 390
            // Restrict drag handling to the toolbar's empty area. Never swallow
            // a click in the editor, its line numbers, or preview after a resize.
            if top >= 0 && top < 32 && point.x >= 0 && point.x < self.webView.bounds.width - controlsWidth {
                self.window.performDrag(with: event)
                return nil
            }
            return event
        }
        window.center()
        if !automated {
            if let frame = UserDefaults.standard.string(forKey: "VueStyleStudio.NormalFrame") {
                let saved = NSRectFromString(frame)
                if saved.width >= 280 && saved.height >= 260 { window.setFrame(visibleFrame(saved), display: false) }
            } else {
                window.setFrameUsingName("VueStyleStudio.MainWindow")
            }
        }
        normalFrame = window.frame
        miniFrame = NSRect(x: normalFrame.minX, y: normalFrame.maxY - 322, width: 360, height: 322)
        if !automated, let frame = UserDefaults.standard.string(forKey: "VueStyleStudio.MiniFrame") {
            let saved = NSRectFromString(frame)
            if saved.width >= 280 && saved.height >= 220 { miniFrame = saved }
        }
        let startMini = CommandLine.arguments.contains("--mini") || (!automated && UserDefaults.standard.bool(forKey: "VueStyleStudio.Mini"))
        setMini(startMini)
        if let index = CommandLine.arguments.firstIndex(of: "--window-size"), CommandLine.arguments.indices.contains(index + 1) {
            let parts = CommandLine.arguments[index + 1].split(separator: "x").compactMap { Double($0) }
            if parts.count == 2 { window.setContentSize(NSSize(width: max(280, parts[0]), height: max(mini ? 198 : 238, parts[1]))) }
        }
    }

    private func visibleFrame(_ proposed: NSRect) -> NSRect {
        let screen = window.screen ?? NSScreen.main
        guard let area = screen?.visibleFrame else { return proposed }
        var result = proposed
        result.size.width = min(result.width, area.width)
        result.size.height = min(result.height, area.height)
        result.origin.x = min(max(area.minX, result.minX), area.maxX - result.width)
        result.origin.y = min(max(area.minY, result.minY), area.maxY - result.height)
        return result
    }

    private func rememberFrame() {
        guard !changingFrame else { return }
        if mini { miniFrame = window.frame } else { normalFrame = window.frame }
        guard !automated else { return }
        UserDefaults.standard.set(NSStringFromRect(normalFrame), forKey: "VueStyleStudio.NormalFrame")
        UserDefaults.standard.set(NSStringFromRect(miniFrame), forKey: "VueStyleStudio.MiniFrame")
        UserDefaults.standard.set(mini, forKey: "VueStyleStudio.Mini")
    }

    private func setMini(_ enabled: Bool) {
        if !normalFrame.isEmpty {
            if mini { miniFrame = window.frame } else { normalFrame = window.frame }
        }
        changingFrame = true
        mini = enabled
        window.minSize = NSSize(width: 280, height: mini ? 220 : 260)
        window.setFrame(visibleFrame(mini ? miniFrame : normalFrame), display: true)
        changingFrame = false
        miniItems.forEach { $0.state = mini ? .on : .off }
        if ready { webView.evaluateJavaScript("window.studio.setMini(\(mini ? "true" : "false"))", completionHandler: nil) }
        rememberFrame()
    }

    @objc private func toggleMini(_ sender: Any?) { setMini(!mini) }
    func windowDidResize(_ notification: Notification) { rememberFrame() }
    func windowDidMove(_ notification: Notification) { rememberFrame() }

    private func item(_ title: String, _ action: Selector, _ key: String = "", modifiers: NSEvent.ModifierFlags = [.command]) -> NSMenuItem {
        let result = NSMenuItem(title: title, action: action, keyEquivalent: key)
        result.keyEquivalentModifierMask = modifiers
        result.target = self
        return result
    }

    private func makeMenus() {
        let bar = NSMenu()
        let application = NSMenu()
        application.addItem(item("显示 vie", #selector(showWindow(_:))))
        application.addItem(.separator())
        let hide = NSMenuItem(title: "隐藏 vie", action: #selector(NSApplication.hide(_:)), keyEquivalent: "h")
        application.addItem(hide)
        application.addItem(.separator())
        application.addItem(NSMenuItem(title: "退出 vie", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q"))
        let appRoot = NSMenuItem(); appRoot.submenu = application; bar.addItem(appRoot)

        let file = NSMenu(title: "文件")
        file.addItem(item("运行预览", #selector(runPreview(_:)), "\r"))
        file.addItem(item("保存草稿", #selector(saveDraft(_:)), "s"))
        file.addItem(item("导出 HTML…", #selector(exportHTML(_:)), "e", modifiers: [.command, .shift]))
        file.addItem(.separator())
        file.addItem(item("关闭窗口", #selector(hideWindow(_:)), "w"))
        let fileRoot = NSMenuItem(title: "文件", action: nil, keyEquivalent: ""); fileRoot.submenu = file; bar.addItem(fileRoot)

        let edit = NSMenu(title: "编辑")
        edit.addItem(item("撤销", #selector(undoEditor(_:)), "z"))
        edit.addItem(item("重做", #selector(redoEditor(_:)), "z", modifiers: [.command, .shift]))
        edit.addItem(.separator())
        // A nil target lets AppKit route editing to WKWebView's current first responder.
        for (title, action, key, modifiers) in [
            ("剪切", "cut:", "x", NSEvent.ModifierFlags.command),
            ("复制", "copy:", "c", .command),
            ("粘贴", "paste:", "v", .command),
            ("全选", "selectAll:", "a", .command)
        ] {
            let command = NSMenuItem(title: title, action: NSSelectorFromString(action), keyEquivalent: key)
            command.keyEquivalentModifierMask = modifiers
            edit.addItem(command)
        }
        let editRoot = NSMenuItem(title: "编辑", action: nil, keyEquivalent: ""); editRoot.submenu = edit; bar.addItem(editRoot)

        let view = NSMenu(title: "窗口")
        view.addItem(item("显示窗口", #selector(showWindow(_:)), "0"))
        let miniItem = item("迷你窗口", #selector(toggleMini(_:)), "m", modifiers: [.command, .shift])
        miniItems.append(miniItem); view.addItem(miniItem)
        let pin = item("窗口置顶", #selector(togglePin(_:)))
        pinItems.append(pin); view.addItem(pin)
        let viewRoot = NSMenuItem(title: "窗口", action: nil, keyEquivalent: ""); viewRoot.submenu = view; bar.addItem(viewRoot)
        NSApp.mainMenu = bar
        NSApp.windowsMenu = view
    }

    private func makeStatusItem() {
        let status = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
        status.button?.title = "</>"
        status.button?.setAccessibilityLabel("vie")
        let menu = NSMenu()
        menu.addItem(item("显示 vie", #selector(showWindow(_:))))
        let miniItem = item("迷你窗口", #selector(toggleMini(_:)))
        miniItems.append(miniItem); menu.addItem(miniItem)
        miniItem.state = mini ? .on : .off
        let pin = item("窗口置顶", #selector(togglePin(_:)))
        pinItems.append(pin); menu.addItem(pin)
        menu.addItem(.separator())
        menu.addItem(NSMenuItem(title: "退出 vie", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q"))
        status.menu = menu
        statusItem = status
    }

    @objc private func showWindow(_ sender: Any?) {
        guard !selfTesting else { return }
        NSApp.activate(ignoringOtherApps: true)
        if window.isMiniaturized { window.deminiaturize(nil) }
        window.makeKeyAndOrderFront(nil)
        window.makeFirstResponder(webView)
    }

    @objc private func hideWindow(_ sender: Any?) { window.orderOut(nil) }
    @objc private func togglePin(_ sender: Any?) {
        if !selfTesting {
            NSApp.activate(ignoringOtherApps: true)
            window.makeKeyAndOrderFront(nil)
        }
        let pinned = window.level != .floating
        window.level = pinned ? .floating : .normal
        pinItems.forEach { $0.state = pinned ? .on : .off }
        if ready { webView.evaluateJavaScript("window.studio.setPinned(\(pinned ? "true" : "false"))", completionHandler: nil) }
    }
    @objc private func runPreview(_ sender: Any?) { callStudio("run") }
    @objc private func saveDraft(_ sender: Any?) { callStudio("save") }
    @objc private func exportHTML(_ sender: Any?) { callStudio("exportHTML") }
    @objc private func undoEditor(_ sender: Any?) { performHistory("undo") }
    @objc private func redoEditor(_ sender: Any?) { performHistory("redo") }
    private func performHistory(_ method: String) {
        guard ready else { return }
        webView.evaluateJavaScript("(() => { const a=document.activeElement; if(a && a.id!=='code' && (a.tagName==='INPUT' || a.tagName==='TEXTAREA' || a.isContentEditable)) { document.execCommand('\(method)'); } else { window.studio.\(method)(); } return true; })()", completionHandler: nil)
    }
    private func callStudio(_ method: String) {
        guard ready else { return }
        webView.evaluateJavaScript("window.studio.\(method)()", completionHandler: nil)
    }

    func windowShouldClose(_ sender: NSWindow) -> Bool {
        callStudio("save")
        sender.orderOut(nil)
        return false
    }
    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { false }
    func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows flag: Bool) -> Bool {
        showWindow(nil)
        return true
    }
    func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply {
        guard !selfTesting, ready else { return .terminateNow }
        if terminating { return .terminateLater }
        terminating = true
        webView.evaluateJavaScript("window.studio.save()") { [weak self] _, _ in
            // Allow the posted native save message to drain before ending the process.
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.15) { self?.replyToTermination() }
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + 1) { [weak self] in self?.replyToTermination() }
        return .terminateLater
    }
    private func replyToTermination() {
        guard !terminationReplied else { return }
        terminationReplied = true
        NSApp.reply(toApplicationShouldTerminate: true)
    }

    func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {
        guard message.name == "native", message.frameInfo.isMainFrame,
              message.frameInfo.request.url?.standardizedFileURL == entryURL,
              let body = message.body as? [String: Any], let action = body["action"] as? String else { return }
        switch action {
        case "ready":
            guard !ready else { return }
            ready = true
            restoreDraft()
        case "save":
            guard ready, let value = body["value"] as? String else { return }
            save(value)
        case "export":
            guard ready, !selfTesting, let value = body["value"] as? String else { return }
            export(value)
        case "toggleMini":
            guard ready else { return }
            setMini(!mini)
        case "setMini":
            guard ready, let enabled = body["value"] as? Bool else { return }
            setMini(enabled)
        case "togglePin":
            guard ready else { return }
            togglePin(nil)
        case "windowMinimize":
            guard ready else { return }
            window.miniaturize(nil)
        case "windowMaximize":
            guard ready else { return }
            if let area = (window.screen ?? NSScreen.main)?.visibleFrame {
                if window.frame == area, let previous = zoomRestoreFrame {
                    window.setFrame(visibleFrame(previous), display: true)
                    zoomRestoreFrame = nil
                } else {
                    zoomRestoreFrame = window.frame
                    window.setFrame(area, display: true)
                }
            }
        case "windowClose":
            guard ready else { return }
            callStudio("save")
            hideWindow(nil)
        default: break
        }
    }

    private func restoreDraft() {
        var draft: Any = NSNull()
        if !selfTesting, let data = try? Data(contentsOf: draftURL),
           let decoded = try? JSONSerialization.jsonObject(with: data), decoded is [String: Any] {
            draft = decoded
        }
        // JSON arguments avoid interpolating editor text into executable JavaScript.
        webView.callAsyncJavaScript("window.studio.restore(draft); return true;", arguments: ["draft": draft], in: nil, in: .page) { [weak self] result in
            guard let self = self else { return }
            switch result {
            case .success:
                self.webView.evaluateJavaScript("window.studio.setMini(\(self.mini ? "true" : "false"))", completionHandler: nil)
                self.webView.evaluateJavaScript("window.studio.setPinned(\(self.window.level == .floating ? "true" : "false"))", completionHandler: nil)
                if CommandLine.arguments.contains("--mini-edit"), self.mini {
                    self.webView.evaluateJavaScript("window.studio.focusEditor()", completionHandler: nil)
                }
                if self.selfTesting { self.startSelfTest() }
                else if let path = self.screenshotPath {
                    DispatchQueue.main.asyncAfter(deadline: .now() + 1) { self.captureScreenshot(path) }
                }
            case .failure(let error): self.failLaunch(error.localizedDescription)
            }
        }
    }

    private func save(_ value: String) {
        var succeeded = false
        if selfTesting {
            // Tests exercise the bridge without touching the user's working draft.
            succeeded = true
        } else if let data = value.data(using: .utf8),
                  let decoded = try? JSONSerialization.jsonObject(with: data), decoded is [String: Any] {
            do {
                try FileManager.default.createDirectory(at: draftURL.deletingLastPathComponent(), withIntermediateDirectories: true, attributes: nil)
                try data.write(to: draftURL, options: .atomic)
                succeeded = true
            } catch { succeeded = false }
        }
        webView.evaluateJavaScript("window.studio.saved(\(succeeded ? "true" : "false"))", completionHandler: nil)
    }

    private func export(_ html: String) {
        let panel = NSSavePanel()
        panel.title = "导出 HTML"
        panel.nameFieldStringValue = "vue-style-preview.html"
        panel.allowedFileTypes = ["html"]
        panel.canCreateDirectories = true
        panel.beginSheetModal(for: window) { [weak self] response in
            guard response == .OK, let url = panel.url else { return }
            do { try html.write(to: url, atomically: true, encoding: .utf8) }
            catch { self?.showError("无法导出 HTML", error.localizedDescription) }
        }
    }

    private func startSelfTest() {
        guard !selfTestStarted else { return }
        selfTestStarted = true
        let originalWebView = webView
        let originalMode = mini
        let originalFrame = window.frame
        setMini(!originalMode)
        let miniMinimum = window.minSize
        setMini(originalMode)
        let nativeChecks: [[String: Any]] = [
            ["name": "原生窗口支持小尺寸", "passed": window.minSize.width <= 280 && window.minSize.height <= 260],
            ["name": "迷你窗口最小尺寸", "passed": miniMinimum.width <= 280 && miniMinimum.height <= 260],
            ["name": "原生切换复用同一 WebView", "passed": webView === originalWebView],
            ["name": "展开恢复普通窗口尺寸", "passed": window.frame == originalFrame],
            ["name": "普通与迷你窗口均无系统标题栏", "passed": !window.styleMask.contains(.titled)],
            ["name": "无边框编辑窗口可接收键盘", "passed": window.canBecomeKey]
        ]
        webView.callAsyncJavaScript("return await window.studio.selfTest();", arguments: [:], in: nil, in: .page) { [weak self] result in
            switch result {
            case .success(let value):
                var output = value as? [String: Any] ?? ["passed": false, "error": "Invalid self-test response."]
                output["checks"] = (output["checks"] as? [[String: Any]] ?? []) + nativeChecks
                output["passed"] = output["passed"] as? Bool == true && nativeChecks.allSatisfy { $0["passed"] as? Bool == true }
                self?.runNativeEditingTest(output)
            case .failure(let error): self?.finishSelfTest(["passed": false, "error": error.localizedDescription])
            }
        }
    }

    private func runNativeEditingTest(_ initial: [String: Any]) {
        var output = initial
        setMini(true)
        NSApp.activate(ignoringOtherApps: true)
        window.makeKeyAndOrderFront(nil)
        webView.callAsyncJavaScript("window.__nativeEditBefore=document.getElementById('code').value;window.studio.focusEditor();const r=document.getElementById('code').getBoundingClientRect();return {x:r.x+18,y:r.y+10};", arguments: [:], in: nil, in: .page) { [weak self] result in
            guard let self = self else { return }
            guard case .success(let data) = result, let location = data as? [String: Any],
                  let x = location["x"] as? Double, let y = location["y"] as? Double else {
                output["passed"] = false
                output["error"] = "Unable to locate mini editor for native input test."
                self.finishSelfTest(output)
                return
            }
            let point = self.webView.convert(NSPoint(x: x, y: self.webView.isFlipped ? y : self.webView.bounds.height - y), to: nil)
            for type in [NSEvent.EventType.leftMouseDown, .leftMouseUp] {
                if let event = NSEvent.mouseEvent(with: type, location: point, modifierFlags: [], timestamp: ProcessInfo.processInfo.systemUptime, windowNumber: self.window.windowNumber, context: nil, eventNumber: 1, clickCount: 1, pressure: 1) {
                    NSApp.sendEvent(event)
                }
            }
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.15) {
                for type in [NSEvent.EventType.keyDown, .keyUp] {
                    if let event = NSEvent.keyEvent(with: type, location: .zero, modifierFlags: [], timestamp: ProcessInfo.processInfo.systemUptime, windowNumber: self.window.windowNumber, context: nil, characters: "q", charactersIgnoringModifiers: "q", isARepeat: false, keyCode: 12) {
                        self.window.sendEvent(event)
                    }
                }
                self.webView.callAsyncJavaScript("await new Promise(r=>setTimeout(r,450));const e=document.getElementById('code');const edited=e.value!==window.__nativeEditBefore;const focused=document.activeElement===e;const undone=window.studio.undo()&&e.value===window.__nativeEditBefore;const redone=window.studio.redo()&&e.value!==window.__nativeEditBefore;return {edited,focused,undone,redone};", arguments: [:], in: nil, in: .page) { final in
                    var checks = output["checks"] as? [[String: Any]] ?? []
                    if case .success(let value) = final, let values = value as? [String: Any] {
                        for (key, name) in [("edited", "Mac 迷你窗口原生鼠标点击与键盘输入"), ("focused", "Mac 编辑后预览刷新保持焦点"), ("undone", "Mac 原生输入可撤销"), ("redone", "Mac 原生输入可重做")] {
                            checks.append(["name": name, "passed": values[key] as? Bool == true])
                        }
                    } else { checks.append(["name": "Mac 原生编辑输入验证", "passed": false]) }
                    output["checks"] = checks
                    output["passed"] = output["passed"] as? Bool == true && checks.allSatisfy { $0["passed"] as? Bool == true }
                    self.finishSelfTest(output)
                }
            }
        }
    }

    private func captureScreenshot(_ path: String) {
        guard (path as NSString).isAbsolutePath else {
            finishSelfTest(["passed": false, "error": "--screenshot requires an absolute PNG path."])
            return
        }
        let configuration = WKSnapshotConfiguration()
        configuration.afterScreenUpdates = true
        webView.takeSnapshot(with: configuration) { [weak self] image, error in
            guard let self = self else { return }
            guard let tiff = image?.tiffRepresentation,
                  let bitmap = NSBitmapImageRep(data: tiff),
                  let png = bitmap.representation(using: .png, properties: [:]) else {
                self.finishSelfTest(["passed": false, "error": error?.localizedDescription ?? "Screenshot encoding failed."])
                return
            }
            do {
                try png.write(to: URL(fileURLWithPath: path), options: .atomic)
                self.finishSelfTest(["passed": true, "screenshot": path])
            } catch { self.finishSelfTest(["passed": false, "error": error.localizedDescription]) }
        }
    }

    private func finishSelfTest(_ result: [String: Any]) {
        let passed = result["passed"] as? Bool == true
        let data = (try? JSONSerialization.data(withJSONObject: result, options: [.sortedKeys]))
            ?? Data("{\"passed\":false,\"error\":\"Result is not JSON serializable\"}".utf8)
        FileHandle.standardOutput.write(data)
        FileHandle.standardOutput.write(Data("\n".utf8))
        Darwin.exit(passed ? 0 : 1)
    }

    private func failLaunch(_ message: String) {
        if selfTesting || screenshotPath != nil { finishSelfTest(["passed": false, "error": message]); return }
        showError("无法打开 vie", message)
    }
    private func showError(_ title: String, _ message: String) {
        let alert = NSAlert(); alert.messageText = title; alert.informativeText = message
        alert.beginSheetModal(for: window, completionHandler: nil)
    }

    func webView(_ webView: WKWebView, decidePolicyFor navigationAction: WKNavigationAction, decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        guard navigationAction.targetFrame?.isMainFrame != false else { decisionHandler(.allow); return }
        let url = navigationAction.request.url
        if initialNavigation, url?.standardizedFileURL == entryURL {
            initialNavigation = false
            decisionHandler(.allow)
            return
        }
        if navigationAction.navigationType == .linkActivated, let url = url, url.scheme?.lowercased() == "https", !selfTesting {
            NSWorkspace.shared.open(url)
        }
        decisionHandler(.cancel)
    }
    func webView(_ webView: WKWebView, createWebViewWith configuration: WKWebViewConfiguration, for navigationAction: WKNavigationAction, windowFeatures: WKWindowFeatures) -> WKWebView? {
        if let url = navigationAction.request.url, url.scheme?.lowercased() == "https", !selfTesting {
            NSWorkspace.shared.open(url)
        }
        return nil
    }
    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
        failLaunch(error.localizedDescription)
    }
    func webView(_ webView: WKWebView, didFail navigation: WKNavigation!, withError error: Error) {
        failLaunch(error.localizedDescription)
    }
    func webViewWebContentProcessDidTerminate(_ webView: WKWebView) {
        failLaunch("The web content process stopped. Please reopen the application.")
    }
    func webView(_ webView: WKWebView, runJavaScriptAlertPanelWithMessage message: String, initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping () -> Void) {
        guard frame.isMainFrame, !selfTesting else { completionHandler(); return }
        let alert = NSAlert(); alert.messageText = "vie"; alert.informativeText = message
        alert.beginSheetModal(for: window) { _ in completionHandler() }
    }
    func webView(_ webView: WKWebView, runJavaScriptConfirmPanelWithMessage message: String, initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping (Bool) -> Void) {
        guard frame.isMainFrame, !selfTesting else { completionHandler(false); return }
        let alert = NSAlert(); alert.messageText = "vie"; alert.informativeText = message
        alert.addButton(withTitle: "确定"); alert.addButton(withTitle: "取消")
        alert.beginSheetModal(for: window) { completionHandler($0 == .alertFirstButtonReturn) }
    }
}

let app = NSApplication.shared
let delegate = AppDelegate()
app.delegate = delegate
app.run()
