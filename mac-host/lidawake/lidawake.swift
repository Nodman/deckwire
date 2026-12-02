// deckwire-lidawake: keeps a MacBook awake with the lid closed while a client holds it.
// Build (installed daemon): swiftc -O -parse-as-library lidawake.swift -o deckwire-lidawake
// Test build: add -D LIDAWAKE_TEST_HOOKS. That build refuses to run as root.

import Foundation
import IOKit
import IOKit.ps
import os

let BATTERY_FLOOR_PCT = 5
let DEFAULT_SOCKET = "/var/run/deckwire/lidawake.sock"
let LOG_SUBSYSTEM = "io.github.deckwire.lidawake"
let MAX_CONNS = 16
let MAX_LINE = 128
let MAX_ACCEPTS_PER_PASS = 32
let DEFAULT_TICK_S = 1.0
let DEFAULT_CHECK_S = 10.0
let DEFAULT_PING_TIMEOUT_S = 30.0
let DEFAULT_GRACE_S = 20.0
let COMMAND_TIMEOUT_S = 5.0
let READBACK_WAIT_S = 2.0
let DEFAULT_SLEEP_DELAY_S = 5.0
let DEFAULT_START_SLEEP_DELAY_S = 15.0
let DEFAULT_FOLLOWUP_DELAY_S = 30.0
let MAX_SLEEP_REQUESTS = 2

// MARK: - Pure decision logic

struct Stop: Equatable {
    var reason: String
    var detail: String = ""
    var text: String { detail.isEmpty ? reason : "\(reason) \(detail)" }
}

struct Sensors: Equatable {
    var onBattery: Bool
    var batteryPct: Int?
    var thermal: Int  // ProcessInfo.ThermalState raw value: 0 nominal, 1 fair, 2 serious, 3 critical
}

let thermalNames = ["nominal", "fair", "serious", "critical"]

func safetyStop(_ s: Sensors, floor: Int) -> Stop? {
    if s.thermal >= 2 {
        return Stop(reason: "thermal", detail: s.thermal < thermalNames.count ? thermalNames[s.thermal] : "\(s.thermal)")
    }
    // The floor applies on AC too: a weak charger reports AC while the battery drains.
    if let p = s.batteryPct {
        if p <= floor { return Stop(reason: "battery", detail: "\(p)% floor \(floor)%") }
    } else if s.onBattery {
        return Stop(reason: "battery", detail: "unknown")
    }
    return nil
}

struct Lid: Equatable {
    var closed: Bool
    var causesSleep: Bool
}

// Sampled at power on. causesSleep can read No on AC once the lid closed under our hold.
// Unreadable counts as not desk mode: the bag case matters more.
func deskMode(_ lid: Lid?) -> Bool {
    guard let lid else { return false }
    return lid.closed || !lid.causesSleep
}

// macOS does not re-check a closed lid when disablesleep goes back to 0.
// desk is the power-on sample; nil (start path) falls back to the live flag.
func shouldSleep(held: Bool, readback: Bool?, lid: Lid?, desk: Bool?) -> Bool {
    guard !held, readback == false, let lid, lid.closed else { return false }
    if let desk { return !desk }
    return lid.causesSleep
}

// nil exit code is normal only if the Mac slept while pmset ran.
func sleepnowResult(_ rc: Int32?, slept: Bool) -> (loud: Bool, text: String) {
    switch rc {
    case 0?: return (false, "pmset sleepnow done")
    case let c?: return (true, "pmset sleepnow failed (exit \(c))")
    case nil where slept: return (false, "pmset sleepnow returned after the Mac slept")
    case nil: return (true, "pmset sleepnow gave no exit code (spawn failed, killed or hung 5 s); Mac did not sleep")
    }
}

// Critical heat skips the grace.
func isUrgent(_ s: Sensors) -> Bool { s.thermal >= 3 }

enum ConnState: Equatable {
    case idle, refused(Stop), holding, dead(Stop)
    // A dead hold still blocks a new "on" until its connection closes.
    var blocks: Bool {
        switch self {
        case .holding, .dead: return true
        case .idle, .refused: return false
        }
    }
}

enum Phase: Equatable { case normal, grace(Stop, until: Double), stopped(Stop) }

enum Out: Equatable { case reply(Int32), push(Int32), text(Int32, String) }

struct Core {
    var floor: Int
    var pingTimeout: Double
    var grace: Double
    private(set) var conns: [Int32: ConnState] = [:]
    private var lastSeen: [Int32: Double] = [:]
    private(set) var phase: Phase = .normal
    var out: [Out] = []
    var toClose: [Int32] = []

    init(floor: Int, pingTimeout: Double, grace: Double) {
        self.floor = floor; self.pingTimeout = pingTimeout; self.grace = grace
    }

    var wantOn: Bool {
        if case .stopped = phase { return false }
        return conns.values.contains(.holding)
    }
    var holders: Int { conns.values.filter { $0 == .holding }.count }

    mutating func open(_ id: Int32, now: Double) {
        conns[id] = .idle
        lastSeen[id] = now
    }

    mutating func close(_ id: Int32) {
        conns[id] = nil
        lastSeen[id] = nil
        toClose.removeAll { $0 == id }
        settle()
    }

    mutating func line(_ id: Int32, _ text: String, now: Double, sensors: () -> Sensors) {
        guard let st = conns[id] else { return }
        switch text {
        case "ping":
            lastSeen[id] = now
        case "hold":
            lastSeen[id] = now
            if st == .idle || { if case .refused = st { return true }; return false }() {
                switch phase {
                case .grace(let s, _), .stopped(let s):
                    conns[id] = .refused(s)
                case .normal:
                    if let s = safetyStop(sensors(), floor: floor) { conns[id] = .refused(s) } else { conns[id] = .holding }
                }
            }
        default:
            out.append(.text(id, "refused bad-command"))
            return
        }
        out.append(.reply(id))
    }

    // sensors is nil when no check is due.
    mutating func tick(now: Double, sensors: Sensors?) {
        for (id, seen) in lastSeen where now - seen > pingTimeout && !toClose.contains(id) {
            conns[id] = .dead(Stop(reason: "timeout", detail: "no ping"))
            push(id)
            toClose.append(id)
        }
        if wantOn, let s = sensors, let stop = safetyStop(s, floor: floor) {
            if isUrgent(s) {
                stopNow(stop)
            } else if phase == .normal {
                phase = .grace(stop, until: now + grace)
                for (id, st) in conns where st == .holding { push(id) }
            }
        }
        if case .grace(let stop, let until) = phase, now >= until { stopNow(stop) }
        settle()
    }

    // Immediate stop without grace: power errors.
    mutating func fail(_ stop: Stop) {
        stopNow(stop)
        settle()
    }

    mutating func stopAll(_ stop: Stop) {
        for id in conns.keys { conns[id] = .dead(stop); push(id) }
        phase = .stopped(stop)
    }

    func stateLine(_ id: Int32, now: Double) -> String {
        switch conns[id] ?? .idle {
        case .idle: return "off idle"
        case .refused(let s): return "refused \(s.text)"
        case .dead(let s): return "off \(s.text)"
        case .holding:
            switch phase {
            case .normal: return "on"
            case .grace(let s, let until):
                let secs = max(0, Int((until - now).rounded(.up)))
                return "stopping \(s.reason) \(secs)" + (s.detail.isEmpty ? "" : " \(s.detail)")
            case .stopped(let s): return "off \(s.text)"
            }
        }
    }

    private mutating func push(_ id: Int32) {
        let pending = out.contains { $0 == .reply(id) || $0 == .push(id) }
        if !pending { out.append(.push(id)) }
    }

    private mutating func stopNow(_ stop: Stop) {
        phase = .stopped(stop)
        for (id, st) in conns where st == .holding { conns[id] = .dead(stop); push(id) }
    }

    // A stop ends only when no hold (live or dead) is left.
    private mutating func settle() {
        if phase != .normal && !conns.values.contains(where: { $0.blocks }) { phase = .normal }
    }
}

// MARK: - System access

func monotonicNow() -> Double { Double(clock_gettime_nsec_np(CLOCK_MONOTONIC)) / 1e9 }
func uptimeNow() -> Double { Double(clock_gettime_nsec_np(CLOCK_UPTIME_RAW)) / 1e9 }  // stops during sleep

let osLog = Logger(subsystem: LOG_SUBSYSTEM, category: "daemon")

// Plain write(2): FileHandle raises on a broken stderr.
func toStderr(_ s: String) {
    let b = Array(s.utf8)
    _ = b.withUnsafeBytes { Darwin.write(2, $0.baseAddress, $0.count) }
}

func note(_ s: String) {
    osLog.notice("\(s, privacy: .public)")
    toStderr("lidawake: \(s)\n")
}

func loud(_ s: String) {
    osLog.fault("\(s, privacy: .public)")
    toStderr("lidawake: ERROR \(s)\n")
}

// Runs a command with a hard timeout. Returns the exit code, or nil on spawn failure, signal or timeout.
func runCommand(_ path: String, _ args: [String], timeout: Double) -> Int32? {
    var pid: pid_t = 0
    let argv: [UnsafeMutablePointer<CChar>?] = ([path] + args).map { strdup($0) } + [nil]
    defer { argv.forEach { free($0) } }
    // Child gets only stdin/out/err, default signal actions and an empty mask.
    var attr: posix_spawnattr_t?
    var fa: posix_spawn_file_actions_t?
    posix_spawnattr_init(&attr)
    posix_spawn_file_actions_init(&fa)
    defer { posix_spawnattr_destroy(&attr); posix_spawn_file_actions_destroy(&fa) }
    var all: sigset_t = ~0
    var none: sigset_t = 0
    posix_spawnattr_setsigdefault(&attr, &all)
    posix_spawnattr_setsigmask(&attr, &none)
    posix_spawnattr_setflags(&attr, Int16(POSIX_SPAWN_CLOEXEC_DEFAULT | POSIX_SPAWN_SETSIGDEF | POSIX_SPAWN_SETSIGMASK))
    for fd: Int32 in 0...2 { posix_spawn_file_actions_addinherit_np(&fa, fd) }
    guard posix_spawn(&pid, path, &fa, &attr, argv, environ) == 0 else { return nil }
    var status: Int32 = 0
    func reap(within: Double) -> Bool {
        let end = monotonicNow() + within
        while true {
            let r = waitpid(pid, &status, WNOHANG)
            if r == pid { return true }
            if r < 0 && errno != EINTR { return false }
            if monotonicNow() > end { return false }
            usleep(10_000)
        }
    }
    if reap(within: timeout) { return (status & 0x7f) == 0 ? (status >> 8) & 0xff : nil }
    kill(pid, SIGKILL)
    // A child stuck in the kernel may ignore SIGKILL; do not block the loop on it.
    if !reap(within: 1) { loud("child \(pid) did not exit after SIGKILL; leaving it") }
    return nil
}

func readRootDomainBool(_ key: String) -> Bool? {
    let svc = IOServiceGetMatchingService(kIOMainPortDefault, IOServiceMatching("IOPMrootDomain"))
    guard svc != 0 else { return nil }
    defer { IOObjectRelease(svc) }
    guard let v = IORegistryEntryCreateCFProperty(svc, key as CFString, kCFAllocatorDefault, 0)?
        .takeRetainedValue() else { return nil }
    return (v as? NSNumber)?.boolValue
}

func readSleepDisabledIORegistry() -> Bool? { readRootDomainBool("SleepDisabled") }

func readLidIORegistry() -> Lid? {
    guard let closed = readRootDomainBool("AppleClamshellState"),
          let causes = readRootDomainBool("AppleClamshellCausesSleep") else { return nil }
    return Lid(closed: closed, causesSleep: causes)
}

func readSystemSensors() -> Sensors {
    let thermal = ProcessInfo.processInfo.thermalState.rawValue
    guard let snap = IOPSCopyPowerSourcesInfo()?.takeRetainedValue() else {
        return Sensors(onBattery: true, batteryPct: nil, thermal: thermal)
    }
    let type = IOPSGetProvidingPowerSourceType(snap)?.takeUnretainedValue() as String?
    var pct: Int?
    if let list = IOPSCopyPowerSourcesList(snap)?.takeRetainedValue() as? [CFTypeRef] {
        for ps in list {
            guard let d = IOPSGetPowerSourceDescription(snap, ps)?.takeUnretainedValue() as? [String: Any],
                  d[kIOPSTypeKey] as? String == kIOPSInternalBatteryType,
                  let cur = d[kIOPSCurrentCapacityKey] as? Int,
                  let max = d[kIOPSMaxCapacityKey] as? Int, max > 0 else { continue }
            pct = cur * 100 / max
        }
    }
    return Sensors(onBattery: type != kIOPSACPowerValue, batteryPct: pct, thermal: thermal)
}

struct Config {
    var uid: uid_t = 0
    var socketPath = DEFAULT_SOCKET
    var floor = BATTERY_FLOOR_PCT
    var tick = DEFAULT_TICK_S
    var check = DEFAULT_CHECK_S
    var pingTimeout = DEFAULT_PING_TIMEOUT_S
    var grace = DEFAULT_GRACE_S
    var pmset = "/usr/bin/pmset"
    var testStateFile: String?
    var testSensorsFile: String?
    var testLidFile: String?
    var testSleptFile: String?
    var followUpDelay = DEFAULT_FOLLOWUP_DELAY_S
    var sleepDelay = DEFAULT_SLEEP_DELAY_S
    var startSleepDelay = DEFAULT_START_SLEEP_DELAY_S
}

struct Power {
    let cfg: Config

    func read() -> Bool? {
        #if LIDAWAKE_TEST_HOOKS
        if let f = cfg.testStateFile {
            let s = (try? String(contentsOfFile: f, encoding: .utf8))?.trimmingCharacters(in: .whitespacesAndNewlines)
            return s == "1" ? true : s == "0" ? false : nil
        }
        #endif
        return readSleepDisabledIORegistry()
    }

    func lid() -> Lid? {
        #if LIDAWAKE_TEST_HOOKS
        if let f = cfg.testLidFile {
            let p = ((try? String(contentsOfFile: f, encoding: .utf8)) ?? "").split(whereSeparator: \.isWhitespace)
            guard p.count == 2 else { return nil }
            return Lid(closed: p[0] == "1", causesSleep: p[1] == "1")
        }
        #endif
        return readLidIORegistry()
    }

    // True only when the command succeeded and the state reads back as wanted.
    func set(_ on: Bool) -> Bool {
        let rc = runCommand(cfg.pmset, ["-a", "disablesleep", on ? "1" : "0"], timeout: COMMAND_TIMEOUT_S)
        guard rc == 0 else {
            loud("pmset disablesleep \(on ? 1 : 0) failed (exit \(rc.map(String.init) ?? "none"))")
            return false
        }
        let deadline = monotonicNow() + READBACK_WAIT_S
        var r = read()
        while r != on && monotonicNow() < deadline {
            usleep(50_000)
            r = read()
        }
        if r == on { return true }
        if r == nil && !on {
            loud("cannot read SleepDisabled back; pmset said 0")
            return true
        }
        loud("SleepDisabled reads \(r.map { $0 ? "1" : "0" } ?? "unknown") after setting \(on ? 1 : 0)")
        return false
    }
}

// MARK: - Daemon

final class Daemon {
    let cfg: Config
    let power: Power
    var core: Core
    var applied: Bool?  // last state set and verified; nil = unknown, forces a new "off"
    var listenFD: Int32 = -1
    var kq: Int32 = -1
    var bufs: [Int32: [UInt8]] = [:]
    var nextCheck = 0.0
    var sleepDue: (at: Double, why: String, desk: Bool?)?
    var desk: Bool?  // sampled at power on, used by the next off

    init(cfg: Config) {
        self.cfg = cfg
        power = Power(cfg: cfg)
        core = Core(floor: cfg.floor, pingTimeout: cfg.pingTimeout, grace: cfg.grace)
    }

    func sensors() -> Sensors {
        #if LIDAWAKE_TEST_HOOKS
        if let f = cfg.testSensorsFile {
            let parts = ((try? String(contentsOfFile: f, encoding: .utf8)) ?? "").split(whereSeparator: \.isWhitespace)
            guard parts.count == 3, let pct = Int(parts[1]), let th = Int(parts[2]) else {
                return Sensors(onBattery: true, batteryPct: nil, thermal: 0)
            }
            return Sensors(onBattery: parts[0] != "ac", batteryPct: pct, thermal: th)
        }
        #endif
        return readSystemSensors()
    }

    func run() -> Never {
        note("start uid=\(cfg.uid) socket=\(cfg.socketPath) floor=\(cfg.floor)%")
        setUpSignals()
        // Unreadable counts as on: a crash may have left it on.
        startWasOn = power.read() != false
        if power.set(false) { offDone("start") } else { loud("power off at start failed; retrying") }
        do { try listen() } catch { fatal("listen: \(error)") }
        nextCheck = monotonicNow() + cfg.check
        while true { loopOnce() }
    }

    func setUpSignals() {
        // Ctrl-Z on a foreground run must not freeze a held state.
        for s in [SIGPIPE, SIGTSTP, SIGTTIN, SIGTTOU] { signal(s, SIG_IGN) }
        kq = kqueue()
        guard kq >= 0 else { fatal("kqueue errno \(errno)") }
        _ = fcntl(kq, F_SETFD, FD_CLOEXEC)
        for s in [SIGTERM, SIGINT, SIGHUP] {
            signal(s, SIG_IGN)
            var ev = kevent(ident: UInt(s), filter: Int16(EVFILT_SIGNAL), flags: UInt16(EV_ADD), fflags: 0, data: 0, udata: nil)
            guard kevent(kq, &ev, 1, nil, 0, nil) == 0 else { fatal("kevent errno \(errno)") }
        }
    }

    func listen() throws {
        let path = cfg.socketPath
        let dir = (path as NSString).deletingLastPathComponent
        #if LIDAWAKE_TEST_HOOKS
        let dirOwner = getuid(), dirMode: mode_t = 0o700
        #else
        let dirOwner: uid_t = 0, dirMode: mode_t = 0o755
        #endif
        if mkdir(dir, dirMode) != 0 && errno != EEXIST { throw Err("mkdir \(dir) errno \(errno)") }
        var st = stat()
        guard lstat(dir, &st) == 0, (st.st_mode & S_IFMT) == S_IFDIR, st.st_uid == dirOwner else {
            throw Err("\(dir) is not a directory owned by uid \(dirOwner)")
        }
        #if !LIDAWAKE_TEST_HOOKS
        guard lchmod(dir, dirMode) == 0 else { throw Err("chmod \(dir) errno \(errno)") }
        #endif
        if lstat(path, &st) == 0 {
            guard (st.st_mode & S_IFMT) == S_IFSOCK else { throw Err("\(path) exists and is not a socket") }
            unlink(path)
        }
        var addr = sockaddr_un()
        let bytes = Array(path.utf8)
        guard bytes.count < MemoryLayout.size(ofValue: addr.sun_path) else { throw Err("socket path too long") }
        addr.sun_family = sa_family_t(AF_UNIX)
        addr.sun_len = UInt8(MemoryLayout<sockaddr_un>.size)
        withUnsafeMutableBytes(of: &addr.sun_path) { buf in
            buf.copyBytes(from: bytes)
            buf[bytes.count] = 0
        }
        let fd = socket(AF_UNIX, SOCK_STREAM, 0)
        guard fd >= 0 else { throw Err("socket errno \(errno)") }
        setFlags(fd)
        let old = umask(0o077)
        let rc = withUnsafePointer(to: &addr) {
            $0.withMemoryRebound(to: sockaddr.self, capacity: 1) { bind(fd, $0, socklen_t(MemoryLayout<sockaddr_un>.size)) }
        }
        umask(old)
        guard rc == 0 else { throw Err("bind errno \(errno)") }
        guard lchown(path, cfg.uid, gid_t.max) == 0, lchmod(path, 0o600) == 0 else { throw Err("chown/chmod socket errno \(errno)") }
        guard Darwin.listen(fd, 32) == 0 else { throw Err("listen errno \(errno)") }
        listenFD = fd
    }

    func setFlags(_ fd: Int32) {
        _ = fcntl(fd, F_SETFD, FD_CLOEXEC)
        _ = fcntl(fd, F_SETFL, fcntl(fd, F_GETFL) | O_NONBLOCK)
        var one: Int32 = 1
        _ = setsockopt(fd, SOL_SOCKET, SO_NOSIGPIPE, &one, socklen_t(MemoryLayout<Int32>.size))
    }

    func loopOnce() {
        // After EMFILE/ENFILE the listener stays readable; skip it for a while instead of spinning.
        let acceptFD = monotonicNow() < acceptPausedUntil ? -1 : listenFD
        var fds = [pollfd(fd: kq, events: Int16(POLLIN), revents: 0), pollfd(fd: acceptFD, events: Int16(POLLIN), revents: 0)]
        fds += core.conns.keys.map { pollfd(fd: $0, events: Int16(POLLIN), revents: 0) }
        let n = poll(&fds, nfds_t(fds.count), Int32(cfg.tick * 1000))
        if n < 0 && errno != EINTR { fatal("poll errno \(errno)") }
        let now = monotonicNow()
        if fds[0].revents != 0 { checkSignals() }
        for p in fds.dropFirst(2) where p.revents != 0 { readClient(p.fd, now: now) }
        if fds[1].revents != 0 { acceptAll(now: now) }
        var s: Sensors?
        let checkDue = now >= nextCheck
        if checkDue {
            nextCheck = now + cfg.check
            if core.wantOn { s = sensors() }
            verify()
        }
        core.tick(now: now, sensors: s)
        sync()
        lidSleep()
        sleepFollowUp()
    }

    func checkSignals() {
        var ev = kevent()
        var zero = timespec(tv_sec: 0, tv_nsec: 0)
        if kevent(kq, nil, 0, &ev, 1, &zero) > 0 { shutdown(Stop(reason: "shutdown"), why: "signal \(ev.ident)", code: 0) }
    }

    var acceptPausedUntil = 0.0
    var lastAcceptFault = -1e9

    func acceptAll(now: Double) {
        for _ in 0..<MAX_ACCEPTS_PER_PASS {
            let fd = accept(listenFD, nil, nil)
            if fd < 0 {
                let e = errno
                if e == EAGAIN || e == EWOULDBLOCK || e == EINTR { return }
                if e == EMFILE || e == ENFILE { acceptPausedUntil = now + 1 }
                if now - lastAcceptFault >= 10 {
                    lastAcceptFault = now
                    loud("accept errno \(e)")
                }
                return
            }
            setFlags(fd)
            var uid: uid_t = 0, gid: gid_t = 0
            guard getpeereid(fd, &uid, &gid) == 0, uid == cfg.uid || uid == 0 else {
                note("refused peer uid \(uid)")
                send(fd, "refused not-allowed")
                close(fd)
                continue
            }
            guard core.conns.count < MAX_CONNS else {
                send(fd, "refused busy")
                close(fd)
                continue
            }
            core.open(fd, now: now)
            bufs[fd] = []
        }
    }

    func readClient(_ fd: Int32, now: Double) {
        guard core.conns[fd] != nil else { return }
        var chunk = [UInt8](repeating: 0, count: 512)
        let n = read(fd, &chunk, chunk.count)
        if n < 0 && (errno == EAGAIN || errno == EINTR) { return }
        if n <= 0 { drop(fd, why: n == 0 ? "closed" : "read errno \(errno)"); return }
        var buf = bufs[fd, default: []] + chunk[0..<n]
        while let nl = buf.firstIndex(of: 10) {
            if nl > MAX_LINE { drop(fd, why: "line too long"); return }
            let text = String(decoding: buf[..<nl], as: UTF8.self).trimmingCharacters(in: .whitespacesAndNewlines).lowercased()
            buf.removeSubrange(...nl)
            if text.isEmpty { continue }
            let before = core.conns[fd]
            core.line(fd, text, now: now, sensors: sensors)
            logChange(fd, from: before)
        }
        if buf.count > MAX_LINE { drop(fd, why: "line too long"); return }
        bufs[fd] = buf
    }

    func logChange(_ fd: Int32, from: ConnState?) {
        guard let to = core.conns[fd], to != from else { return }
        switch to {
        case .holding: note("hold fd=\(fd) holders=\(core.holders)")
        case .refused(let s): note("refused fd=\(fd): \(s.text)")
        default: break
        }
    }

    func drop(_ fd: Int32, why: String) {
        let was = core.conns[fd]
        close(fd)
        bufs[fd] = nil
        core.close(fd)
        if was == .holding { note("hold gone fd=\(fd) (\(why)) holders=\(core.holders)") }
    }

    func verify() {
        let r = power.read()
        if applied == true && r != true {
            loud("SleepDisabled reads \(r.map { $0 ? "1" : "0" } ?? "unknown") while on; stopping")
            core.fail(Stop(reason: "error", detail: "readback"))
            applied = nil
        } else if applied == false && r == true {
            loud("SleepDisabled reads 1 while off; setting 0 again")
            applied = nil
        }
    }

    // Applies the wanted power state, then sends state lines. "on" is only sent after a verified set.
    func sync() {
        applyPower()
        flush()
        applyPower()  // a failed write may have dropped the last holder
        logPhase(core.phase)
    }

    func applyPower() {
        if core.wantOn && applied != true {
            if let due = sleepDue {
                // Re-hold inside the delay: the lid may have closed under the last hold, so keep its value.
                desk = due.desk ?? false
                note("desk mode \(desk!) at power on (kept from the pending lid check)")
            } else if followUp != nil {
                desk = false  // a sleep was requested, so it was not desk mode
                note("desk mode false at power on (kept from the pending sleep follow-up)")
            } else {
                let lid = power.lid()
                desk = deskMode(lid)
                note("desk mode \(desk!) at power on (lid \(lid.map { "closed=\($0.closed) causesSleep=\($0.causesSleep)" } ?? "unreadable"))")
            }
            startWasOn = nil  // the next off is an ordinary off
            followUp = nil
            if power.set(true) {
                applied = true
                note("power on holders=\(core.holders)")
            } else {
                applied = nil
                core.fail(Stop(reason: "error", detail: "power-on-failed"))
            }
        }
        if !core.wantOn && applied != false {
            if power.set(false) {
                if case .stopped(let s) = core.phase { offDone(s.text) } else { offDone("no hold") }
            } else {
                applied = nil
                loud("POWER OFF FAILED; will retry")
            }
        }
    }

    func flush() {
        let now = monotonicNow()
        let out = core.out
        core.out.removeAll()
        for o in out {
            switch o {
            case .reply(let fd), .push(let fd):
                if core.conns[fd] != nil && !send(fd, core.stateLine(fd, now: now)) { drop(fd, why: "write failed") }
            case .text(let fd, let s):
                if core.conns[fd] != nil && !send(fd, s) { drop(fd, why: "write failed") }
            }
        }
        for fd in core.toClose where core.conns[fd] != nil {
            note("timeout fd=\(fd)")
            drop(fd, why: "timeout")
        }
        core.toClose.removeAll()
    }

    var startWasOn: Bool?  // set at start; the first off after start uses it

    func offDone(_ why: String) {
        let sample = desk
        desk = nil
        followUp = nil
        applied = false
        note("power off (\(why))")
        if let wasOn = startWasOn {
            startWasOn = nil
            // Only when a crash left it on, and later than the host's reconnect.
            sleepDue = wasOn ? (monotonicNow() + cfg.startSleepDelay, "start, was on", nil) : nil
            return
        }
        sleepDue = (monotonicNow() + cfg.sleepDelay, why, sample)
    }

    // Delayed, so a quick reconnect cancels it.
    func lidSleep() {
        guard let due = sleepDue, monotonicNow() >= due.at else { return }
        sleepDue = nil
        let held = core.wantOn || applied != false
        if held { note("no sleep request: a hold is active again"); return }
        guard let lid = power.lid() else { loud("lid state unreadable; no sleep request"); return }
        let rb = power.read()
        let vals = "deskMode=\(due.desk.map(String.init) ?? "none") causesSleep=\(lid.causesSleep)"
        guard shouldSleep(held: held, readback: rb, lid: lid, desk: due.desk) else {
            if lid.closed {
                let msg = "lid closed, no sleep request: \(vals) readback=\(rb.map { $0 ? "1" : "0" } ?? "unknown")"
                // Start path on AC: the Mac stays awake with the lid closed.
                if rb == nil || (due.desk == nil && !lid.causesSleep) { loud(msg) } else { note(msg) }
            }
            return
        }
        note("lid closed: requesting sleep (power off: \(due.why); \(vals))")
        requestSleep(attempt: 1)
    }

    // Monotonic minus uptime; grows only while the Mac sleeps.
    func sleepGap() -> Double {
        var g = monotonicNow() - uptimeNow()
        #if LIDAWAKE_TEST_HOOKS
        if let f = cfg.testSleptFile, let t = try? String(contentsOfFile: f, encoding: .utf8),
           let add = Double(t.trimmingCharacters(in: .whitespacesAndNewlines)) { g += add }
        #endif
        return g
    }

    var followUp: (at: Double, attempt: Int, gap0: Double)?

    func requestSleep(attempt: Int) {
        let g0 = sleepGap()
        let rc = runCommand(cfg.pmset, ["sleepnow"], timeout: COMMAND_TIMEOUT_S)
        let r = sleepnowResult(rc, slept: sleepGap() - g0 > 1)
        if r.loud { loud(r.text) } else if rc != 0 { note(r.text) }
        // pmset may accept and macOS still not sleep; check once it had time.
        if rc == 0 || rc == nil { followUp = (monotonicNow() + cfg.followUpDelay, attempt, g0) }
    }

    func sleepFollowUp() {
        guard let f = followUp, monotonicNow() >= f.at else { return }
        followUp = nil
        if core.wantOn || applied != false { return }
        if sleepGap() - f.gap0 > 1 { return }
        guard let lid = power.lid() else { loud("lid state unreadable; no sleep follow-up"); return }
        guard lid.closed else { return }
        guard f.attempt < MAX_SLEEP_REQUESTS else {
            loud("sleepnow accepted but the Mac did not sleep; no more requests")
            return
        }
        let rb = power.read()
        guard shouldSleep(held: false, readback: rb, lid: lid, desk: false) else {
            loud("sleepnow accepted but the Mac did not sleep; no retry: readback=\(rb.map { $0 ? "1" : "0" } ?? "unknown")")
            return
        }
        loud("sleepnow accepted but the Mac did not sleep; requesting once more")
        requestSleep(attempt: f.attempt + 1)
    }

    var lastPhase: Phase = .normal
    func logPhase(_ p: Phase) {
        guard p != lastPhase else { return }
        lastPhase = p
        switch p {
        case .normal: note("phase normal")
        case .grace(let s, _): note("stopping in \(Int(cfg.grace.rounded(.up)))s: \(s.text)")
        case .stopped(let s): note("stopped: \(s.text)")
        }
    }

    // Writes one line; a client that does not read is dropped.
    @discardableResult
    func send(_ fd: Int32, _ line: String) -> Bool {
        let data = Array((line + "\n").utf8)
        let n = data.withUnsafeBytes { Darwin.write(fd, $0.baseAddress, $0.count) }
        return n == data.count
    }

    func shutdown(_ stop: Stop, why: String, code: Int32) -> Never {
        note("shutdown: \(why)")
        var ok = false
        for attempt in 1...5 {
            if power.set(false) { ok = true; break }
            loud("power off at shutdown failed (attempt \(attempt))")
            sleep(1)
        }
        if ok { note("power off (shutdown)") }
        core.stopAll(stop)
        let now = monotonicNow()
        for fd in core.conns.keys {
            send(fd, core.stateLine(fd, now: now))
            close(fd)
        }
        if listenFD >= 0 { close(listenFD); unlink(cfg.socketPath) }
        exit(code)
    }

    func fatal(_ msg: String) -> Never {
        loud("fatal: \(msg)")
        shutdown(Stop(reason: "error", detail: "internal"), why: msg, code: 1)
    }
}

struct Err: Error, CustomStringConvertible {
    let description: String
    init(_ s: String) { description = s }
}

func parseConfig(_ args: [String]) -> Config? {
    var cfg = Config()
    var uidSet = false
    var i = 1
    while i < args.count {
        let a = args[i]
        guard i + 1 < args.count else { return nil }
        let v = args[i + 1]
        switch a {
        case "--uid":
            guard let u = uid_t(v) else { return nil }
            cfg.uid = u; uidSet = true
        case "--socket":
            // Test only: the release daemon chmods the socket's directory as root.
            #if LIDAWAKE_TEST_HOOKS
            cfg.socketPath = v
            #else
            return nil
            #endif
        case "--battery-floor":
            // Can only raise the floor.
            guard let f = Int(v) else { return nil }
            cfg.floor = max(BATTERY_FLOOR_PCT, min(100, f))
        default:
            return nil
        }
        i += 2
    }
    #if LIDAWAKE_TEST_HOOKS
    if !uidSet { cfg.uid = getuid() }
    let env = ProcessInfo.processInfo.environment
    guard let pm = env["LIDAWAKE_TEST_PMSET"] else { return nil }
    cfg.pmset = pm
    cfg.testStateFile = env["LIDAWAKE_TEST_STATE_FILE"]
    cfg.testSensorsFile = env["LIDAWAKE_TEST_SENSORS"]
    func ms(_ k: String, _ d: Double) -> Double { env[k].flatMap(Double.init).map { $0 / 1000 } ?? d }
    cfg.tick = ms("LIDAWAKE_TEST_TICK_MS", cfg.tick)
    cfg.check = ms("LIDAWAKE_TEST_CHECK_MS", cfg.check)
    cfg.pingTimeout = ms("LIDAWAKE_TEST_PING_TIMEOUT_MS", cfg.pingTimeout)
    cfg.grace = ms("LIDAWAKE_TEST_GRACE_MS", cfg.grace)
    cfg.sleepDelay = ms("LIDAWAKE_TEST_SLEEP_DELAY_MS", cfg.sleepDelay)
    cfg.startSleepDelay = ms("LIDAWAKE_TEST_START_SLEEP_DELAY_MS", cfg.startSleepDelay)
    cfg.followUpDelay = ms("LIDAWAKE_TEST_FOLLOWUP_MS", cfg.followUpDelay)
    cfg.testSleptFile = env["LIDAWAKE_TEST_SLEPT_FILE"]
    cfg.testLidFile = env["LIDAWAKE_TEST_LID"]
    #else
    if !uidSet { return nil }
    #endif
    return cfg
}

#if !LIDAWAKE_UNIT
@main
enum Main {
    static func main() {
        #if LIDAWAKE_TEST_HOOKS
        if geteuid() == 0 { loud("test build refuses to run as root"); exit(1) }
        let usage = "usage: LIDAWAKE_TEST_PMSET=<fake> deckwire-lidawake [--socket path] [--battery-floor pct]"
        #else
        if geteuid() != 0 { loud("must run as root (installed as a LaunchDaemon)"); exit(1) }
        let usage = "usage: deckwire-lidawake --uid <uid> [--battery-floor pct]"
        #endif
        guard let cfg = parseConfig(CommandLine.arguments) else {
            toStderr(usage + "\n")
            #if !LIDAWAKE_TEST_HOOKS
            // Bad arguments must not skip the start-time reset.
            if !Power(cfg: Config()).set(false) { loud("power off failed") }
            #endif
            exit(2)
        }
        Daemon(cfg: cfg).run()
    }
}
#endif
