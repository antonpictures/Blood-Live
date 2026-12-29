// screencap.swift — one window, continuous, straight into the stage panel.
//
// Same ScreenCaptureKit approach Imperial Daily uses for window capture
// (SCContentFilter(desktopIndependentWindow:), pointPixelScale, scalesToFit,
// ignoreShadowsSingleWindow, CGPreflightScreenCaptureAccess), but as a stream
// instead of one screenshot: Blood Live needs 30 fps, not one look per turn.
//
// Output: raw RGBA frames, exactly 800x520, on stdout — letterboxed by
// scalesToFit, so a 16:9 window fills the panel without distortion.
// Blood Live's game.blood reads that pipe; window_capture.py supervises this.
//
// Build:
//   swiftc -O screencap.swift -o bin/screencap \
//     -framework ScreenCaptureKit -framework CoreMedia -framework CoreVideo \
//     -framework Accelerate -framework Foundation
//
// Usage:
//   bin/screencap --app "Path of Exile 2" --fps 30 > /tmp/frames.raw
//   bin/screencap --title "Dell" --fps 15

import Accelerate
import AppKit
import CoreMedia
import CoreVideo
import Foundation
import ScreenCaptureKit

let OUT_W = 800
let OUT_H = 520
let OUT_BYTES = OUT_W * OUT_H * 4

func die(_ msg: String) -> Never {
    FileHandle.standardError.write((msg + "\n").data(using: .utf8)!)
    exit(2)
}

func note(_ msg: String) {
    FileHandle.standardError.write((msg + "\n").data(using: .utf8)!)
}

// MARK: - args

var appName = ""
var titleMatch = ""
var fps = 30
var listOnly = false
var mode = "auto"
var i = 1
var argv = CommandLine.arguments
while i < argv.count {
    switch argv[i] {
    case "--app": i += 1; if i < argv.count { appName = argv[i] }
    case "--title": i += 1; if i < argv.count { titleMatch = argv[i] }
    case "--fps": i += 1; if i < argv.count { fps = Int(argv[i]) ?? 30 }
    case "--list": listOnly = true
    case "--screens":
        // Display geometry in points (origin, size), main display first.
        var out: [String] = []
        for (i, sc) in NSScreen.screens.enumerated() {
            let f = sc.frame
            out.append("{\"i\":\(i),\"x\":\(Int(f.origin.x)),\"y\":\(Int(f.origin.y)),"
                       + "\"w\":\(Int(f.width)),\"h\":\(Int(f.height))}")
        }
        print("[" + out.joined(separator: ",") + "]")
        exit(0)
    case "--mode": i += 1; if i < argv.count { mode = argv[i] }
    default: break
    }
    i += 1
}
if appName.isEmpty && titleMatch.isEmpty && !listOnly {
    die("need --app NAME or --title TEXT")
}

// MARK: - output

final class Panel: NSObject, SCStreamOutput, SCStreamDelegate {
    private var canvas = [UInt8](repeating: 0, count: OUT_BYTES)
    private var permuted = [UInt8](repeating: 0, count: OUT_BYTES)
    private var wrote = 0
    private var started = Date()
    private let stdout = FileHandle.standardOutput

    func stream(_ stream: SCStream, didOutputSampleBuffer sample: CMSampleBuffer, of type: SCStreamOutputType) {
        guard type == .screen, sample.isValid else { return }
        guard let buffer = CMSampleBufferGetImageBuffer(sample) else { return }
        CVPixelBufferLockBaseAddress(buffer, .readOnly)
        defer { CVPixelBufferUnlockBaseAddress(buffer, .readOnly) }

        let w = CVPixelBufferGetWidth(buffer)
        let h = CVPixelBufferGetHeight(buffer)
        let stride = CVPixelBufferGetBytesPerRow(buffer)
        guard let base = CVPixelBufferGetBaseAddress(buffer), w == OUT_W, h == OUT_H else { return }

        var src = vImage_Buffer(data: base, height: vImagePixelCount(h),
                                width: vImagePixelCount(w), rowBytes: stride)

        // ScreenCaptureKit hands back BGRA; the stage wants RGBA. Buffers are
        // scoped so the pointers outlive the calls (no temporary-pointer aliasing).
        let map: [UInt8] = [2, 1, 0, 3]
        permuted.withUnsafeMutableBytes { midRaw in
            canvas.withUnsafeMutableBytes { dstRaw in
                var mid = vImage_Buffer(data: midRaw.baseAddress,
                                        height: vImagePixelCount(h),
                                        width: vImagePixelCount(w),
                                        rowBytes: OUT_W * 4)
                var dst = vImage_Buffer(data: dstRaw.baseAddress,
                                        height: vImagePixelCount(h),
                                        width: vImagePixelCount(w),
                                        rowBytes: OUT_W * 4)
                map.withUnsafeBufferPointer { p in
                    vImagePermuteChannels_ARGB8888(&src, &mid, p.baseAddress!, 0)
                }
                vImageCopyBuffer(&mid, &dst, 4, 0)
            }
        }

        canvas.withUnsafeBytes { raw in
            if let addr = raw.baseAddress {
                var left = OUT_BYTES
                var ptr = addr.advanced(by: 0)
                while left > 0 {
                    let n = write(STDOUT_FILENO, ptr, left)
                    if n <= 0 { exit(0) }   // reader gone
                    left -= n
                    ptr = ptr.advanced(by: n)
                }
            }
        }
        wrote += 1
        let dt = Date().timeIntervalSince(started)
        if wrote % 120 == 0 {
            note(String(format: "%d frames, %.1f fps", wrote, Double(wrote) / max(dt, 0.001)))
        }
    }

    func stream(_ stream: SCStream, didStopWithError error: Error) {
        note("stream stopped: \(error.localizedDescription)")
        exit(3)
    }
}

// MARK: - run

// A plain CLI process has no window server connection yet; ScreenCaptureKit
// asserts (CGS_REQUIRE_INIT) without one.
_ = NSApplication.shared
_ = CGMainDisplayID()

Task {
    guard CGPreflightScreenCaptureAccess() else {
        die("Screen Recording is not allowed for this terminal — System Settings > Privacy & Security > Screen Recording")
    }
    let content: SCShareableContent
    do {
        content = try await SCShareableContent.excludingDesktopWindows(false, onScreenWindowsOnly: true)
    } catch {
        die("could not list windows: \(error.localizedDescription)")
    }

    if listOnly {
        for w in content.windows where w.frame.width > 100 && w.frame.height > 60 {
            let app = w.owningApplication?.applicationName ?? "?"
            note("\(app) :: \(w.title ?? "") :: \(Int(w.frame.width))x\(Int(w.frame.height))")
        }
        exit(0)
    }

    var chosen: SCWindow? = nil
    if !appName.isEmpty {
        // Games open several helper windows; take the biggest real one.
        let mine = content.windows.filter {
            ($0.owningApplication?.applicationName ?? "").caseInsensitiveCompare(appName) == .orderedSame
                && $0.frame.width > 200 && $0.frame.height > 120
        }
        chosen = mine.max { a, b in
            (a.frame.width * a.frame.height) < (b.frame.width * b.frame.height)
        }
    }
    if chosen == nil && !titleMatch.isEmpty {
        chosen = content.windows.first {
            ($0.title ?? "").localizedCaseInsensitiveContains(titleMatch) && $0.frame.width > 100
        }
    }
    guard let win = chosen else {
        die("no capturable window for \(appName.isEmpty ? titleMatch : appName)")
    }
    note("capturing \"\(win.title ?? "")\" (\(win.owningApplication?.applicationName ?? "?"))")

    // A fullscreen game window cannot be streamed as a window ("application
    // connection interrupted"), so capture the display and crop to the window
    // rect instead — same picture, and it keeps working in exclusive fullscreen.
    let display = content.displays.first { $0.frame.intersects(win.frame) } ?? content.displays.first
    var useDisplay = (mode == "display")
    if mode == "auto", let d = display {
        let winArea = win.frame.width * win.frame.height
        let dispArea = d.frame.width * d.frame.height
        if dispArea > 0 && winArea / dispArea >= 0.8 { useDisplay = true }
    }

    let filter: SCContentFilter
    let conf = SCStreamConfiguration()
    if useDisplay, let d = display {
        note("mode: display crop \(Int(win.frame.width))x\(Int(win.frame.height)) inside \(d.width)x\(d.height)")
        filter = SCContentFilter(display: d, excludingWindows: [])
        conf.sourceRect = CGRect(x: win.frame.minX - d.frame.minX,
                                 y: win.frame.minY - d.frame.minY,
                                 width: win.frame.width,
                                 height: win.frame.height)
    } else {
        note("mode: window")
        filter = SCContentFilter(desktopIndependentWindow: win)
    }
    conf.width = OUT_W
    conf.height = OUT_H
    conf.scalesToFit = true
    conf.showsCursor = false
    conf.ignoreShadowsSingleWindow = true
    conf.pixelFormat = kCVPixelFormatType_32BGRA
    conf.minimumFrameInterval = CMTime(value: 1, timescale: CMTimeScale(max(1, fps)))
    conf.queueDepth = 4

    let panel = Panel()
    let stream = SCStream(filter: filter, configuration: conf, delegate: panel)
    do {
        try stream.addStreamOutput(panel, type: .screen, sampleHandlerQueue: DispatchQueue(label: "blood.panel"))
        try await stream.startCapture()
    } catch {
        die("could not start capture: \(error.localizedDescription)")
    }
    note("streaming \(OUT_W)x\(OUT_H) at \(fps) fps")
}
RunLoop.main.run()
