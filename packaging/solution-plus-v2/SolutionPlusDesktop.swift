import AppKit
import WebKit

private final class WeakPrintBridge: NSObject, WKScriptMessageHandler {
    weak var owner: Desktop?
    init(_ owner: Desktop) { self.owner = owner }
    func userContentController(_ controller: WKUserContentController, didReceive message: WKScriptMessage) {
        owner?.printFromPage(message)
    }
}

final class Desktop: NSObject, NSApplicationDelegate, WKNavigationDelegate, WKUIDelegate, WKDownloadDelegate, NSWindowDelegate {
    private var mainWindow: NSWindow?
    private var popupWindows: [ObjectIdentifier:NSWindow] = [:]
    private var mainWeb: WKWebView?
    private var backend: Process?
    private var pipe: Pipe?
    private var pending = Data()
    private var serverURL: URL?
    private var activity = ""
    private var loadingText: NSTextField?
    private var startupTimer: Timer?
    private var downloadTargets: [ObjectIdentifier:(temporary:URL,final:URL)] = [:]
    private var printing: Set<ObjectIdentifier> = []
    private let env = ProcessInfo.processInfo.environment

    func applicationDidFinishLaunching(_ notification: Notification) {
        NSApp.setActivationPolicy(.regular)
        if let iconURL = Bundle.main.url(forResource: "SolutionPlus", withExtension: "icns"),
           let icon = NSImage(contentsOf: iconURL) {
            NSApp.applicationIconImage = icon
        }
        makeMenu()
        let w = createWindow(title: "Solution Plus V2", width: 1360, height: 900)
        mainWindow = w
        let wrapper = NSView()
        let label = NSTextField(labelWithString: "Démarrage de Solution Plus…")
        label.font = .systemFont(ofSize: 17, weight: .medium)
        label.alignment = .center
        label.maximumNumberOfLines = 5
        label.translatesAutoresizingMaskIntoConstraints = false
        wrapper.addSubview(label)
        NSLayoutConstraint.activate([label.centerXAnchor.constraint(equalTo: wrapper.centerXAnchor),
            label.centerYAnchor.constraint(equalTo: wrapper.centerYAnchor),
            label.widthAnchor.constraint(lessThanOrEqualTo: wrapper.widthAnchor, multiplier: 0.8)])
        w.contentView = wrapper
        loadingText = label
        w.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
        startBackend()
    }

    private func createWindow(title: String, width: CGFloat, height: CGFloat) -> NSWindow {
        let bounds = NSScreen.main?.visibleFrame ?? NSRect(x:0,y:0,width:1280,height:800)
        let size = NSSize(width: min(width,bounds.width*0.94), height: min(height,bounds.height*0.94))
        let window = NSWindow(contentRect: NSRect(origin:.zero,size:size),
            styleMask:[.titled,.closable,.miniaturizable,.resizable], backing:.buffered, defer:false)
        window.title = title
        window.minSize = NSSize(width:640,height:440)
        window.isReleasedWhenClosed = false
        window.delegate = self
        window.center()
        return window
    }

    private func makeMenu() {
        let menubar = NSMenu()
        func menu(_ title: String, _ items: [NSMenuItem]) {
            let item = NSMenuItem()
            let submenu = NSMenu(title:title)
            items.forEach(submenu.addItem)
            item.submenu = submenu
            menubar.addItem(item)
        }
        let quit = NSMenuItem(title:"Quitter Solution Plus", action:#selector(NSApplication.terminate(_:)), keyEquivalent:"q")
        let close = NSMenuItem(title:"Fermer la fenêtre", action:#selector(NSWindow.performClose(_:)), keyEquivalent:"w")
        let print = NSMenuItem(title:"Imprimer…", action:#selector(printCurrent(_:)), keyEquivalent:"p")
        print.target = self
        let refresh = NSMenuItem(title:"Actualiser", action:#selector(reload(_:)), keyEquivalent:"r")
        refresh.target = self
        let back = NSMenuItem(title:"Précédent", action:#selector(previous(_:)), keyEquivalent:"[")
        back.target = self
        let next = NSMenuItem(title:"Suivant", action:#selector(following(_:)), keyEquivalent:"]")
        next.target = self
        menu("Solution Plus",[quit])
        menu("Fichier",[close,print])
        menu("Édition",[
            NSMenuItem(title:"Annuler",action:Selector(("undo:")),keyEquivalent:"z"),
            NSMenuItem.separator(),
            NSMenuItem(title:"Couper",action:#selector(NSText.cut(_:)),keyEquivalent:"x"),
            NSMenuItem(title:"Copier",action:#selector(NSText.copy(_:)),keyEquivalent:"c"),
            NSMenuItem(title:"Coller",action:#selector(NSText.paste(_:)),keyEquivalent:"v"),
            NSMenuItem(title:"Tout sélectionner",action:#selector(NSText.selectAll(_:)),keyEquivalent:"a")])
        menu("Présentation",[refresh,back,next])
        NSApp.mainMenu = menubar
    }

    private func startBackend() {
        guard let executable = Bundle.main.resourceURL?.appendingPathComponent("lancer-serveur") else {
            startupFailure(); return
        }
        let launch = Process()
        launch.executableURL = executable
        var local = env
        local["SOLUTION_PLUS_NO_OPEN"] = "1"
        local["SOLUTION_PLUS_NATIVE"] = "1"
        launch.environment = local
        let output = Pipe()
        launch.standardOutput = output
        launch.standardError = output
        pipe = output
        backend = launch
        output.fileHandleForReading.readabilityHandler = { [weak self] handle in
            let data = handle.availableData
            if data.isEmpty { handle.readabilityHandler = nil; return }
            DispatchQueue.main.async { self?.consume(data) }
        }
        launch.terminationHandler = { [weak self] proc in
            DispatchQueue.main.asyncAfter(deadline:.now()+0.35) {
                guard let self, self.serverURL == nil, proc.terminationStatus != 0 else { return }
                self.startupFailure()
            }
        }
        do {
            try launch.run()
            startupTimer = Timer.scheduledTimer(withTimeInterval: 22, repeats:false) { [weak self] _ in
                guard let self, self.serverURL == nil else { return }
                self.startupFailure()
            }
        } catch {
            startupFailure()
        }
    }

    private func consume(_ data: Data) {
        pending.append(data)
        while let i = pending.firstIndex(of: 10) {
            let line = String(decoding:pending.prefix(upTo:i),as:UTF8.self)
            pending.removeSubrange(...i)
            let marker = "SOLUTION_PLUS_READY "
            if line.hasPrefix(marker), serverURL == nil,
                let url = URL(string:String(line.dropFirst(marker.count))),
                url.scheme == "http", url.host == "127.0.0.1", let port = url.port, (1...65535).contains(port) {
                startupTimer?.invalidate()
                showApp(url)
            } else if !line.isEmpty, !line.hasPrefix("Données :") {
                activity = String(line.prefix(500))
            }
        }
        if pending.count > 16_384 { pending.removeAll(keepingCapacity:true) }
    }

    private func startupFailure() {
        startupTimer?.invalidate()
        let missing = activity.contains("Python 3.10") ? "\nInstallez Python 3.10 ou plus récent puis rouvrez l’application." : ""
        loadingText?.stringValue = "Solution Plus ne peut pas se lancer.\nFermez puis rouvrez l’application." + missing
        logTest("startup-failed")
    }

    private func showApp(_ url: URL) {
        serverURL = url
        let config = WKWebViewConfiguration()
        config.preferences.javaScriptCanOpenWindowsAutomatically = false
        config.userContentController.add(WeakPrintBridge(self),name:"imprimerSolutionPlus")
        config.userContentController.addUserScript(WKUserScript(
            source:"window.print = function(){ window.webkit.messageHandlers.imprimerSolutionPlus.postMessage(null); };",
            injectionTime:.atDocumentStart,forMainFrameOnly:true))
        let web = makeWeb(config)
        mainWeb = web
        mainWindow?.contentView = web
        mainWindow?.makeFirstResponder(web)
        web.load(URLRequest(url:url))
    }

    private func makeWeb(_ config: WKWebViewConfiguration) -> WKWebView {
        let web = WKWebView(frame:.zero,configuration:config)
        web.allowsBackForwardNavigationGestures = true
        web.navigationDelegate = self
        web.uiDelegate = self
        return web
    }

    private func isLocal(_ url:URL) -> Bool {
        guard let base = serverURL else { return false }
        return url.scheme == base.scheme && url.host == base.host && url.port == base.port
    }
    private func internalURL(_ url:URL) -> Bool {
        if isLocal(url) || url.absoluteString == "about:blank" { return true }
        if url.scheme == "blob", let underlying = URL(string:String(url.absoluteString.dropFirst(5))) {
            return isLocal(underlying)
        }
        if url.scheme == "data" { return true }
        return false
    }

    func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction,
                 decisionHandler: @escaping (WKNavigationActionPolicy)->Void) {
        guard let url = action.request.url else { decisionHandler(.cancel); return }
        if internalURL(url) {
            if action.shouldPerformDownload { decisionHandler(.download) }
            else { decisionHandler(.allow) }
            return
        }
        decisionHandler(.cancel)
        if action.navigationType == .linkActivated, ["https","http","mailto"].contains(url.scheme ?? "") {
            NSWorkspace.shared.open(url)
        }
    }

    func webView(_ webView: WKWebView, decidePolicyFor response: WKNavigationResponse,
                 decisionHandler: @escaping (WKNavigationResponsePolicy)->Void) {
        guard let url = response.response.url, internalURL(url) else {
            decisionHandler(.cancel); return
        }
        if !response.canShowMIMEType {
            decisionHandler(.download); return
        }
        if let headers = response.response as? HTTPURLResponse,
           headers.value(forHTTPHeaderField:"Content-Disposition")?.lowercased().hasPrefix("attachment") == true {
            decisionHandler(.download); return
        }
        decisionHandler(.allow)
    }

    func webView(_ webView: WKWebView, createWebViewWith configuration: WKWebViewConfiguration,
                 for action: WKNavigationAction, windowFeatures: WKWindowFeatures) -> WKWebView? {
        guard action.targetFrame == nil, let url = action.request.url, internalURL(url) else { return nil }
        let view = makeWeb(configuration)
        let w = createWindow(title:"Solution Plus V2 · Vue détachée",
                             width:CGFloat(windowFeatures.width?.doubleValue ?? 1120),
                             height:CGFloat(windowFeatures.height?.doubleValue ?? 760))
        w.contentView = view
        popupWindows[ObjectIdentifier(view)] = w
        w.makeKeyAndOrderFront(nil)
        logTest("popup-window")
        return view
    }

    func webViewDidClose(_ webView: WKWebView) {
        popupWindows[ObjectIdentifier(webView)]?.close()
    }
    func windowWillClose(_ notification: Notification) {
        if let w = notification.object as? NSWindow, let view = w.contentView as? WKWebView {
            popupWindows.removeValue(forKey:ObjectIdentifier(view))
        }
    }

    func webView(_ webView: WKWebView, runOpenPanelWith parameters: WKOpenPanelParameters,
                 initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping ([URL]?)->Void) {
        guard let page = frame.request.url, isLocal(page), let window = webView.window else {
            completionHandler(nil); return
        }
        let panel = NSOpenPanel()
        panel.canChooseFiles = !parameters.allowsDirectories
        panel.canChooseDirectories = parameters.allowsDirectories
        panel.allowsMultipleSelection = parameters.allowsMultipleSelection
        panel.beginSheetModal(for: window) { response in
            completionHandler(response == .OK ? panel.urls : nil)
        }
    }

    func webView(_ webView: WKWebView, navigationAction: WKNavigationAction, didBecome download: WKDownload) {
        download.delegate = self
    }
    func webView(_ webView: WKWebView, navigationResponse: WKNavigationResponse, didBecome download: WKDownload) {
        download.delegate = self
    }
    func download(_ download: WKDownload, willPerformHTTPRedirection response: HTTPURLResponse,
                  newRequest request: URLRequest, decisionHandler: @escaping (WKDownload.RedirectPolicy)->Void) {
        decisionHandler(request.url.map(isLocal) == true ? .allow : .cancel)
    }
    func download(_ download: WKDownload, decideDestinationUsing response: URLResponse,
                  suggestedFilename: String, completionHandler: @escaping (URL?)->Void) {
        guard let url = response.url, internalURL(url) else { completionHandler(nil); return }
        let panel = NSSavePanel()
        let cleanName = (suggestedFilename as NSString).lastPathComponent
        panel.nameFieldStringValue = cleanName.isEmpty || cleanName == "." || cleanName == ".." ? "Document" : cleanName
        // WKDownload refuses an existing path; copy or atomically replace only after a successful download.
        func choose(_ result:NSApplication.ModalResponse) {
            guard result == .OK, let target = panel.url else { completionHandler(nil); return }
            let temp = target.deletingLastPathComponent().appendingPathComponent(".solution-plus-" + UUID().uuidString)
            self.downloadTargets[ObjectIdentifier(download)] = (temp,target)
            completionHandler(temp)
        }
        if let window = NSApp.keyWindow {
            panel.beginSheetModal(for:window,completionHandler:choose)
        } else {
            panel.begin(completionHandler:choose)
        }
    }
    func downloadDidFinish(_ download: WKDownload) {
        guard let paths = downloadTargets.removeValue(forKey:ObjectIdentifier(download)) else { return }
        let fm = FileManager.default
        do {
            if fm.fileExists(atPath:paths.final.path) {
                _ = try fm.replaceItemAt(paths.final,withItemAt:paths.temporary)
            } else { try fm.moveItem(at:paths.temporary,to:paths.final) }
        } catch {
            try? fm.removeItem(at:paths.temporary)
            showAlert("Impossible d’enregistrer ce fichier.")
        }
    }
    func download(_ download: WKDownload, didFailWithError error: Error, resumeData: Data?) {
        if let paths = downloadTargets.removeValue(forKey:ObjectIdentifier(download)) {
            try? FileManager.default.removeItem(at:paths.temporary)
        }
        guard (error as NSError).code != NSURLErrorCancelled else { return }
        showAlert("Le téléchargement n’a pas abouti.")
    }

    func webView(_ webView:WKWebView, runJavaScriptAlertPanelWithMessage message:String,
                 initiatedByFrame frame:WKFrameInfo,completionHandler:@escaping ()->Void) {
        if let page = frame.request.url, isLocal(page), let w = webView.window {
            let a = NSAlert(); a.messageText = message
            a.beginSheetModal(for:w) { _ in completionHandler() }
        } else { completionHandler() }
    }
    func webView(_ webView:WKWebView, runJavaScriptConfirmPanelWithMessage message:String,
                 initiatedByFrame frame:WKFrameInfo,completionHandler:@escaping (Bool)->Void) {
        guard let page = frame.request.url, isLocal(page), let w = webView.window else { completionHandler(false); return }
        let a = NSAlert(); a.messageText = message
        a.addButton(withTitle:"Confirmer"); a.addButton(withTitle:"Annuler")
        a.beginSheetModal(for:w) { completionHandler($0 == .alertFirstButtonReturn) }
    }
    func webView(_ webView:WKWebView, runJavaScriptTextInputPanelWithPrompt prompt:String,
                 defaultText:String?, initiatedByFrame frame:WKFrameInfo,completionHandler:@escaping (String?)->Void) {
        guard let page = frame.request.url, isLocal(page), let w = webView.window else { completionHandler(nil); return }
        let a = NSAlert(); a.messageText = prompt
        let input = NSTextField(frame:NSRect(x:0,y:0,width:360,height:25))
        input.stringValue = defaultText ?? ""; a.accessoryView = input
        a.addButton(withTitle:"Valider"); a.addButton(withTitle:"Annuler")
        a.beginSheetModal(for:w) { completionHandler($0 == .alertFirstButtonReturn ? input.stringValue : nil) }
    }
    private func showAlert(_ message:String) {
        guard let w = NSApp.keyWindow else { return }
        let a = NSAlert(); a.messageText = message
        a.beginSheetModal(for:w)
    }

    func printFromPage(_ message:WKScriptMessage) {
        guard message.frameInfo.isMainFrame, let url = message.frameInfo.request.url,
              isLocal(url), let web = message.webView else { return }
        print(web)
    }
    private func print(_ web:WKWebView) {
        let id = ObjectIdentifier(web)
        guard !printing.contains(id), let window = web.window else { return }
        let operation = web.printOperation(with:NSPrintInfo.shared)
        operation.showsPrintPanel = true
        operation.showsProgressPanel = true
        printing.insert(id)
        operation.runModal(for:window, delegate:self, didRun:#selector(printFinished(_:success:context:)), contextInfo:nil)
    }
    @objc private func printFinished(_ operation:NSPrintOperation, success:Bool, context:UnsafeMutableRawPointer?) {
        // Only one print sheet can be opened from a key window.
        let windows = [mainWeb].compactMap{$0} + popupWindows.values.compactMap{$0.contentView as? WKWebView}
        for web in windows where printing.remove(ObjectIdentifier(web)) != nil {
            web.evaluateJavaScript("window.dispatchEvent(new Event('afterprint'));")
        }
    }

    private var frontWeb: WKWebView? { (NSApp.keyWindow?.contentView as? WKWebView) ?? mainWeb }
    @objc private func printCurrent(_ sender: Any?) { if let web = frontWeb { print(web) } }
    @objc private func reload(_ sender: Any?) { frontWeb?.reload() }
    @objc private func previous(_ sender: Any?) { frontWeb?.goBack() }
    @objc private func following(_ sender: Any?) { frontWeb?.goForward() }

    func webView(_ webView:WKWebView,didFinish navigation:WKNavigation!) {
        guard let url = webView.url, isLocal(url) else { return }
        if let title = webView.title, !title.isEmpty {
            webView.window?.title = title
        }
        // Local opt-in diagnostics for builds; never reads any dossier records.
        if env["SOLUTION_PLUS_NATIVE_SMOKE"] != nil {
            webView.evaluateJavaScript("JSON.stringify({title:document.title, buttons: document.querySelectorAll('button').length})") { value,error in
                guard let fields = value as? String else { return }
                self.logTest("loaded visible=\(webView.window?.isVisible == true) "+fields)
            }
        }
    }

    private func logTest(_ value:String) {
        guard let file = env["SOLUTION_PLUS_NATIVE_SMOKE"], !file.isEmpty else { return }
        let url = URL(fileURLWithPath:file)
        if !FileManager.default.fileExists(atPath:file) { FileManager.default.createFile(atPath:file,contents:nil) }
        guard let fh = try? FileHandle(forWritingTo:url) else { return }
        defer { try? fh.close() }
        if (try? fh.seekToEnd()) != nil { try? fh.write(contentsOf:Data((value+"\n").utf8)) }
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender:NSApplication) -> Bool { true }
    func applicationWillTerminate(_ notification:Notification) {
        pipe?.fileHandleForReading.readabilityHandler = nil
        if let backend, backend.isRunning { backend.interrupt() }
    }
}

let app = NSApplication.shared
let desktop = Desktop()
app.delegate = desktop
app.run()
