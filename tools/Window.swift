import AppKit
import ScreenCaptureKit
import Vision

// Only a single, unambiguous mini-program window is eligible. Never capture a display.
func readLines(_ image: CGImage) throws -> [String] {
    let request = VNRecognizeTextRequest()
    request.recognitionLevel = .accurate
    request.recognitionLanguages = ["zh-Hans", "en-US"]
    try VNImageRequestHandler(cgImage: image).perform([request])
    return (request.results ?? []).compactMap { $0.topCandidates(1).first?.string }
}

@main struct MiniWindow {
    static func main() async {
        do {
            if CommandLine.arguments.contains("--self-test") {
                let img = NSImage(size: NSSize(width: 500, height: 120))
                img.lockFocus()
                NSColor.white.setFill()
                NSRect(x: 0, y: 0, width: 500, height: 120).fill()
                ("客厅主灯" as NSString).draw(at: NSPoint(x: 30, y: 25),
                    withAttributes: [.font: NSFont.systemFont(ofSize: 52), .foregroundColor: NSColor.black])
                img.unlockFocus()
                guard let frame = img.cgImage(forProposedRect: nil, context: nil, hints: nil),
                      try readLines(frame).joined().contains("客厅主灯") else { exit(9) }
                print("OK")
                return
            }
            guard #available(macOS 14.0, *) else { exit(2) }
            guard CGPreflightScreenCaptureAccess() || CGRequestScreenCaptureAccess() else { exit(3) }
            let share = try await SCShareableContent.excludingDesktopWindows(true, onScreenWindowsOnly: true)
            let windows = share.windows.filter { win in
                guard let app = win.owningApplication, let title = win.title else { return false }
                let id = app.bundleIdentifier.lowercased()
                return (id == "com.tencent.xinwechat" || id.hasPrefix("com.tencent.xinwechat.") ||
                        id.hasPrefix("com.tencent.wechat.") || id == "com.tencent.wechat" ||
                        id.hasPrefix("com.tencent.wechatappex")) &&
                       ["全屋智控","全屋智控 - 微信","全屋智控 - 小程序","全屋智控 - WeChat"].contains(title)
            }
            guard windows.count == 1 else { exit(windows.isEmpty ? 4 : 5) }
            let filter = SCContentFilter(desktopIndependentWindow: windows[0])
            let cfg = SCStreamConfiguration()
            cfg.width = min(4096,Int(windows[0].frame.width * 2))
            cfg.height = min(4096,Int(windows[0].frame.height * 2))
            cfg.showsCursor = false
            let frame = try await SCScreenshotManager.captureImage(contentFilter: filter, configuration: cfg)
            let data = try JSONEncoder().encode(readLines(frame))
            FileHandle.standardOutput.write(data)
        } catch { exit(6) }
    }
}
