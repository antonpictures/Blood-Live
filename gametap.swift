// gametap.swift — take one process's audio, leave the speakers alone.
//
// macOS can tap a single application's audio without touching any output
// device (CATapDescription + AudioHardwareCreateProcessTap + a private
// aggregate device). That means: George keeps hearing Path of Exile 2 in his
// headphones exactly as before, and Blood Live gets a clean copy for the
// stream. No BlackHole, no multi-output device, no echo of the station's own
// monitor back into itself.
//
// Output: 1600-sample mono s16le chunks (30 ms at 48 kHz) written to
// /tmp/blood-live-game-chunk.pcm — the same shape the mic bridge uses, so
// live.blood mixes it the same way.
//
// Build:
//   swiftc -O gametap.swift -o bin/gametap -framework CoreAudio -framework AppKit -framework Foundation
//
// Usage:
//   bin/gametap --app "Path of Exile 2"
//   bin/gametap --pid 1234 --gain 0.8 --out /tmp/blood-live-game-chunk.pcm
//   bin/gametap --list          # processes that can be tapped

import AppKit
import CoreAudio
import Foundation

let CHUNK = 1600              // samples per chunk (30 ms at 48 kHz)
let RATE: Double = 48000.0

func die(_ msg: String) -> Never {
    FileHandle.standardError.write((msg + "\n").data(using: .utf8)!)
    exit(2)
}

func note(_ msg: String) {
    FileHandle.standardError.write((msg + "\n").data(using: .utf8)!)
}

// MARK: - args

var appName = ""
var pid: pid_t = 0
var outPath = "/tmp/blood-live-game-chunk.pcm"
var gain: Float = 1.0
var streamPath = ""
var listOnly = false
var helperChoice: AudioObjectID? = nil
var i = 1
var argv = CommandLine.arguments
while i < argv.count {
    switch argv[i] {
    case "--app": i += 1; if i < argv.count { appName = argv[i] }
    case "--pid": i += 1; if i < argv.count { pid = pid_t(Int(argv[i]) ?? 0) }
    case "--out": i += 1; if i < argv.count { outPath = argv[i] }
    case "--gain": i += 1; if i < argv.count { gain = Float(argv[i]) ?? 1.0 }
    case "--stream": i += 1; if i < argv.count { streamPath = argv[i] }
    case "--list": listOnly = true
    default: break
    }
    i += 1
}

// MARK: - CoreAudio helpers

func addr(_ sel: AudioObjectPropertySelector,
          _ scope: AudioObjectPropertyScope = kAudioObjectPropertyScopeGlobal,
          _ elem: AudioObjectPropertyElement = kAudioObjectPropertyElementMain) -> AudioObjectPropertyAddress {
    AudioObjectPropertyAddress(mSelector: sel, mScope: scope, mElement: elem)
}

func processObject(for pid: pid_t) -> AudioObjectID? {
    var a = addr(kAudioHardwarePropertyTranslatePIDToProcessObject)
    var pidVar = pid
    var obj = AudioObjectID(kAudioObjectUnknown)
    var size = UInt32(MemoryLayout<AudioObjectID>.size)
    let st = AudioObjectGetPropertyData(AudioObjectID(kAudioObjectSystemObject), &a,
                                        UInt32(MemoryLayout<pid_t>.size), &pidVar, &size, &obj)
    return (st == noErr && obj != kAudioObjectUnknown) ? obj : nil
}

func audioProcessObject(bundlePrefix: String) -> AudioObjectID? {
    var listAddr = addr(kAudioHardwarePropertyProcessObjectList)
    var size: UInt32 = 0
    guard AudioObjectGetPropertyDataSize(AudioObjectID(kAudioObjectSystemObject), &listAddr, 0, nil, &size) == noErr, size > 0 else { return nil }
    let n = Int(size) / MemoryLayout<AudioObjectID>.size
    var objs = [AudioObjectID](repeating: 0, count: n)
    guard AudioObjectGetPropertyData(AudioObjectID(kAudioObjectSystemObject), &listAddr, 0, nil, &size, &objs) == noErr else { return nil }
    var fallback: AudioObjectID? = nil
    for o in objs {
        var ba = addr(kAudioProcessPropertyBundleID)
        var cf: CFString = "" as CFString
        var bsz = UInt32(MemoryLayout<CFString>.size)
        let st = withUnsafeMutablePointer(to: &cf) { AudioObjectGetPropertyData(o, &ba, 0, nil, &bsz, $0) }
        if st != noErr { continue }
        let bid = cf as String
        if bid == bundlePrefix || bid.hasPrefix(bundlePrefix + ".") {
            var oa = addr(kAudioProcessPropertyIsRunningOutput)
            var running: UInt32 = 0
            var rsz = UInt32(MemoryLayout<UInt32>.size)
            _ = withUnsafeMutablePointer(to: &running) { AudioObjectGetPropertyData(o, &oa, 0, nil, &rsz, $0) }
            if running != 0 { return o }
            if fallback == nil { fallback = o }
        }
    }
    return fallback
}

func tapFormat(_ tap: AudioObjectID) -> AudioStreamBasicDescription? {
    var a = addr(kAudioTapPropertyFormat)
    var asbd = AudioStreamBasicDescription()
    var size = UInt32(MemoryLayout<AudioStreamBasicDescription>.size)
    let st = AudioObjectGetPropertyData(tap, &a, 0, nil, &size, &asbd)
    return st == noErr ? asbd : nil
}

// MARK: - the tap

_ = NSApplication.shared
_ = CGMainDisplayID()

if listOnly {
    for app in NSWorkspace.shared.runningApplications where app.activationPolicy == .regular {
        let name = app.localizedName ?? "?"
        if let obj = processObject(for: app.processIdentifier) {
            note("\(name) pid=\(app.processIdentifier) tapObject=\(obj)")
        }
    }
    exit(0)
}

if pid == 0 {
    guard !appName.isEmpty else { die("need --app NAME or --pid N") }
    let match = NSWorkspace.shared.runningApplications.first {
        ($0.localizedName ?? "").caseInsensitiveCompare(appName) == .orderedSame
            || ($0.bundleIdentifier ?? "") == appName
    }
    guard let app = match else { die("no running process named \(appName)") }
    pid = app.processIdentifier
    // Browsers play audio from a helper process. Find the process that is
    // actually sending output (Chrome: audio.mojom.AudioService helper).
    let ps = Process()
    ps.executableURL = URL(fileURLWithPath: "/bin/ps")
    ps.arguments = ["-axo", "pid=,command="]
    let pipe = Pipe()
    ps.standardOutput = pipe
    try? ps.run()
    let psData = pipe.fileHandleForReading.readDataToEndOfFile()
    let psOut = String(data: psData, encoding: .utf8) ?? ""
    let appToken = appName
    for line in psOut.split(separator: "\n") {
        let text = String(line)
        if !text.contains("--utility-sub-type=audio.mojom.AudioService") { continue }
        if !appToken.isEmpty && !text.lowercased().contains(appToken.lowercased()) { continue }
        let parts = text.trimmingCharacters(in: .whitespaces).split(separator: " ", maxSplits: 1)
        guard let first = parts.first, let hp = pid_t(first) else { continue }
        guard let o = processObject(for: hp) else { continue }
        var oa = addr(kAudioProcessPropertyIsRunningOutput)
        var ro: UInt32 = 0
        var rsz = UInt32(MemoryLayout<UInt32>.size)
        _ = withUnsafeMutablePointer(to: &ro) { AudioObjectGetPropertyData(o, &oa, 0, nil, &rsz, $0) }
        if ro != 0 { helperChoice = o; note("routing tap to audio helper pid \(hp) obj \(o) for \(appName)"); break }
        if helperChoice == nil { helperChoice = o }
    }
    if let hc = helperChoice { note("audio helper selected obj \(hc) for \(appName)") }
}



guard let obj = helperChoice ?? processObject(for: pid) else {
    die("process \(pid) exposes no audio object (is it playing audio yet?)")
}
note("tapping pid \(pid) (audio object \(obj)) -> \(outPath)")

let desc = CATapDescription(stereoMixdownOfProcesses: [obj])
desc.uuid = UUID()
desc.muteBehavior = .unmuted      // keep hearing the game
desc.isPrivate = true
desc.name = "Blood Game Tap"

var tapID = AudioObjectID(kAudioObjectUnknown)
var st = AudioHardwareCreateProcessTap(desc, &tapID)
guard st == noErr else { die("AudioHardwareCreateProcessTap failed: \(st)") }

let fmt = tapFormat(tapID)
note("tap format: \(fmt.map { String(format: "%.0f Hz, %u ch, %u bits", $0.mSampleRate, $0.mChannelsPerFrame, $0.mBitsPerChannel) } ?? "unknown")")

let aggUID = UUID().uuidString
let aggDesc: [String: Any] = [
    kAudioAggregateDeviceNameKey: "Blood Game Tap",
    kAudioAggregateDeviceUIDKey: aggUID,
    kAudioAggregateDeviceIsPrivateKey: 1,
    kAudioAggregateDeviceIsStackedKey: 0,
    kAudioAggregateDeviceTapListKey: [[
        kAudioSubTapUIDKey: desc.uuid.uuidString,
        kAudioSubTapDriftCompensationKey: 1,
    ]],
]
var aggID = AudioObjectID(kAudioObjectUnknown)
st = AudioHardwareCreateAggregateDevice(aggDesc as CFDictionary, &aggID)
guard st == noErr else { die("AudioHardwareCreateAggregateDevice failed: \(st)") }

// MARK: - read it out

var pending: [Int16] = []
pending.reserveCapacity(CHUNK * 2)
var peak: Float = 0
var chunkCount = 0

let streamHandle: FileHandle? = streamPath.isEmpty ? nil : FileHandle(forWritingAtPath: streamPath)

func flushChunk(_ samples: [Int16]) {
    guard samples.count >= CHUNK else { return }
    var data = Data(capacity: CHUNK * 2)
    for s in samples.prefix(CHUNK) {
        var le = s.littleEndian
        withUnsafeBytes(of: &le) { data.append(contentsOf: $0) }
    }
    if let h = streamHandle {
        h.seekToEndOfFile()
        h.write(data)
        h.synchronizeFile()
    }
    do {
        try data.write(to: URL(fileURLWithPath: outPath))
    } catch {
        note("write failed: \(error.localizedDescription)")
    }
}

var procID: AudioDeviceIOProcID?
st = AudioDeviceCreateIOProcIDWithBlock(&procID, aggID, nil) { _, inData, _, _, _ in
    let bufs = UnsafeMutableAudioBufferListPointer(UnsafeMutablePointer(mutating: inData))
    for buf in bufs {
        guard let raw = buf.mData else { continue }
        let frames = Int(buf.mDataByteSize) / MemoryLayout<Float>.size
        let f = raw.assumingMemoryBound(to: Float.self)
        var n = 0
        while n < frames {
            // stereo mixdown; a mono tap still works (same value twice)
            let l = f[n]
            let r = frames > 1 ? f[min(n + 1, frames - 1)] : l
            let mono = (l + r) * 0.5 * gain
            peak = max(peak, abs(mono))
            let clamped = max(-1.0, min(1.0, mono))
            pending.append(Int16(clamped * 32767.0))
            n += 2
        }
    }
    while pending.count >= CHUNK {
        let chunk = Array(pending.prefix(CHUNK))
        pending.removeFirst(CHUNK)
        flushChunk(chunk)
        chunkCount += 1
    }
}
guard st == noErr, let proc = procID else { die("could not create the audio callback: \(st)") }

st = AudioDeviceStart(aggID, proc)
guard st == noErr else { die("could not start the tap: \(st)") }
note("tap running")

let timer = Timer(timeInterval: 2.0, repeats: true) { _ in
    note(String(format: "chunks=%d peak=%.3f", chunkCount, peak))
    peak = 0
}
RunLoop.main.add(timer, forMode: .common)

signal(SIGTERM) { _ in exit(0) }
signal(SIGINT) { _ in exit(0) }
RunLoop.main.run()
