// Unit tests for the pure decision logic. Build: see ../test.sh.

import Foundation

var failures = 0
var checks = 0

func expect(_ cond: Bool, _ what: String, line: Int = #line) {
    checks += 1
    if !cond { failures += 1; print("FAIL line \(line): \(what)") }
}

let ac = Sensors(onBattery: false, batteryPct: 80, thermal: 0)
let batt50 = Sensors(onBattery: true, batteryPct: 50, thermal: 0)
let batt5 = Sensors(onBattery: true, batteryPct: 5, thermal: 0)

func newCore() -> Core { Core(floor: 5, pingTimeout: 30, grace: 20) }

func lines(_ c: inout Core, now: Double) -> [String] {
    let r = c.out.map { o -> String in
        switch o {
        case .reply(let id), .push(let id): return "\(id):\(c.stateLine(id, now: now))"
        case .text(let id, let s): return "\(id):\(s)"
        }
    }
    c.out.removeAll()
    return r
}

func testSafetyStop() {
    expect(safetyStop(ac, floor: 5) == nil, "AC is fine")
    expect(safetyStop(Sensors(onBattery: false, batteryPct: 1, thermal: 0), floor: 5) == nil, "AC at 1% is fine")
    expect(safetyStop(Sensors(onBattery: false, batteryPct: nil, thermal: 0), floor: 5) == nil, "AC without battery is fine")
    expect(safetyStop(batt50, floor: 5) == nil, "battery 50% is fine")
    expect(safetyStop(Sensors(onBattery: true, batteryPct: 6, thermal: 0), floor: 5) == nil, "battery 6% is fine")
    expect(safetyStop(batt5, floor: 5) == Stop(reason: "battery", detail: "5% floor 5%"), "battery 5% stops")
    expect(safetyStop(Sensors(onBattery: true, batteryPct: nil, thermal: 0), floor: 5)?.reason == "battery", "unknown battery stops")
    expect(safetyStop(Sensors(onBattery: true, batteryPct: 50, thermal: 0), floor: 50)?.reason == "battery", "raised floor stops")
    expect(safetyStop(Sensors(onBattery: false, batteryPct: 80, thermal: 1), floor: 5) == nil, "thermal fair is fine")
    expect(safetyStop(Sensors(onBattery: false, batteryPct: 80, thermal: 2), floor: 5) == Stop(reason: "thermal", detail: "serious"), "serious stops")
    expect(safetyStop(Sensors(onBattery: false, batteryPct: 80, thermal: 3), floor: 5)?.reason == "thermal", "critical stops")
}

func testHoldAndRelease() {
    var c = newCore()
    c.open(3, now: 0)
    expect(!c.wantOn, "open alone is off")
    c.line(3, "ping", now: 1) { ac }
    expect(lines(&c, now: 1) == ["3:off idle"], "ping without hold says off idle")
    c.line(3, "hold", now: 1) { ac }
    expect(c.wantOn, "hold turns on")
    expect(lines(&c, now: 1) == ["3:on"], "hold answers on")
    c.line(3, "hold", now: 2) { batt5 }
    expect(c.wantOn && lines(&c, now: 2) == ["3:on"], "second hold on same conn is a ping")
    c.close(3)
    expect(!c.wantOn, "EOF turns off")
}

func testRefcount() {
    var c = newCore()
    c.open(3, now: 0); c.open(4, now: 0)
    c.line(3, "hold", now: 0) { ac }
    c.line(4, "hold", now: 0) { ac }
    expect(c.holders == 2, "two holders")
    c.close(3)
    expect(c.wantOn, "one left: still on")
    c.close(4)
    expect(!c.wantOn, "none left: off")
}

func testPingTimeout() {
    var c = newCore()
    c.open(3, now: 0); c.open(4, now: 0)
    c.line(3, "hold", now: 0) { ac }
    c.line(4, "hold", now: 0) { ac }
    _ = lines(&c, now: 0)
    c.line(4, "ping", now: 25) { ac }
    _ = lines(&c, now: 25)
    c.tick(now: 30, sensors: nil)
    expect(c.toClose.isEmpty, "30 s is not yet a timeout")
    c.tick(now: 30.5, sensors: nil)
    expect(c.toClose == [3], "conn 3 times out")
    expect(lines(&c, now: 30.5) == ["3:off timeout no ping"], "timeout says off")
    expect(c.wantOn, "conn 4 still holds")
    c.close(3)
    c.tick(now: 56, sensors: nil)
    expect(c.toClose == [4] && !c.wantOn, "conn 4 times out too: off")
}

func testIdleConnTimesOut() {
    var c = newCore()
    c.open(3, now: 0)
    c.tick(now: 31, sensors: nil)
    expect(c.toClose == [3], "silent conn is closed")
}

func testRefusedAtHold() {
    var c = newCore()
    c.open(3, now: 0)
    c.line(3, "hold", now: 0) { batt5 }
    expect(!c.wantOn, "low battery never turns on")
    expect(lines(&c, now: 0) == ["3:refused battery 5% floor 5%"], "refused battery")
    c.line(3, "ping", now: 1) { batt5 }
    expect(lines(&c, now: 1) == ["3:refused battery 5% floor 5%"], "ping keeps the refusal")
    c.line(3, "hold", now: 2) { Sensors(onBattery: false, batteryPct: 80, thermal: 2) }
    expect(!c.wantOn && lines(&c, now: 2) == ["3:refused thermal serious"], "refused thermal")
    c.line(3, "hold", now: 3) { ac }
    expect(c.wantOn && lines(&c, now: 3) == ["3:on"], "retry on AC works")
}

func testStopWhileHeld() {
    var c = newCore()
    c.open(3, now: 0)
    c.line(3, "hold", now: 0) { batt50 }
    _ = lines(&c, now: 0)
    c.tick(now: 10, sensors: batt50)
    expect(c.wantOn && c.phase == .normal, "50% keeps going")
    c.tick(now: 20, sensors: batt5)
    expect(c.wantOn, "grace keeps it on")
    expect(lines(&c, now: 20) == ["3:stopping battery 20 5% floor 5%"], "stopping pushed")
    c.line(3, "ping", now: 25) { ac }
    expect(lines(&c, now: 25) == ["3:stopping battery 15 5% floor 5%"], "ping during grace counts down")
    c.tick(now: 39.9, sensors: ac)
    expect(c.wantOn, "still in grace, AC does not cancel")
    c.tick(now: 40, sensors: ac)
    expect(!c.wantOn, "off after grace")
    expect(lines(&c, now: 40) == ["3:off battery 5% floor 5%"], "off pushed")
    c.line(3, "hold", now: 41) { ac }
    expect(!c.wantOn && lines(&c, now: 41) == ["3:off battery 5% floor 5%"], "same conn cannot re-hold")
    c.open(4, now: 41)
    c.line(4, "hold", now: 41) { ac }
    expect(!c.wantOn && lines(&c, now: 41) == ["4:refused battery 5% floor 5%"], "new conn refused while a dead hold lives")
    c.close(3)
    expect(c.phase == .normal, "stop ends when the dead hold is gone")
    c.line(4, "hold", now: 42) { ac }
    expect(c.wantOn && lines(&c, now: 42) == ["4:on"], "new hold after all gone turns on")
}

func testHoldDuringGraceRefused() {
    var c = newCore()
    c.open(3, now: 0); c.open(4, now: 0)
    c.line(3, "hold", now: 0) { ac }
    c.tick(now: 10, sensors: Sensors(onBattery: false, batteryPct: 80, thermal: 3))
    _ = lines(&c, now: 10)
    c.line(4, "hold", now: 11) { ac }
    expect(lines(&c, now: 11) == ["4:refused thermal critical"], "hold during grace refused")
    c.tick(now: 30, sensors: nil)
    expect(!c.wantOn, "off after grace")
}

func testAllLeaveDuringGrace() {
    var c = newCore()
    c.open(3, now: 0)
    c.line(3, "hold", now: 0) { ac }
    c.tick(now: 10, sensors: batt5)
    c.close(3)
    expect(!c.wantOn && c.phase == .normal, "leaving in grace: off and reset")
}

func testFailIsImmediate() {
    var c = newCore()
    c.open(3, now: 0)
    c.line(3, "hold", now: 0) { ac }
    c.fail(Stop(reason: "error", detail: "power-on-failed"))
    expect(!c.wantOn, "fail turns off at once")
    expect(lines(&c, now: 0) == ["3:off error power-on-failed"], "one line, no duplicate")
}

func testNoCheckWithoutSensors() {
    var c = newCore()
    c.open(3, now: 0)
    c.line(3, "hold", now: 0) { ac }
    c.line(3, "ping", now: 5) { ac }
    c.tick(now: 10, sensors: nil)
    expect(c.wantOn && c.phase == .normal, "no sensors: no stop decision")
}

func testBadCommand() {
    var c = newCore()
    c.open(3, now: 0)
    c.line(3, "hodl", now: 0) { ac }
    expect(lines(&c, now: 0) == ["3:refused bad-command"], "bad command")
    c.tick(now: 30.5, sensors: nil)
    expect(c.toClose == [3], "bad command is not a ping")
}

func testStopAll() {
    var c = newCore()
    c.open(3, now: 0); c.open(4, now: 0)
    c.line(3, "hold", now: 0) { ac }
    _ = lines(&c, now: 0)
    c.stopAll(Stop(reason: "shutdown"))
    expect(!c.wantOn, "shutdown is off")
    expect(Set(lines(&c, now: 0)) == ["3:off shutdown", "4:off shutdown"], "everyone told")
}

func testRealReads() {
    let r = readSleepDisabledIORegistry()
    expect(r != nil, "IORegistry SleepDisabled readable without root")
    let p = Process()
    p.executableURL = URL(fileURLWithPath: "/usr/sbin/ioreg")
    p.arguments = ["-n", "IOPMrootDomain", "-d1", "-r"]
    let pipe = Pipe()
    p.standardOutput = pipe
    try? p.run()
    let text = String(decoding: pipe.fileHandleForReading.readDataToEndOfFile(), as: UTF8.self)
    p.waitUntilExit()
    let ioregYes = text.contains("\"SleepDisabled\" = Yes")
    expect(r == ioregYes, "matches ioreg (\(ioregYes))")
    let s = readSystemSensors()
    expect((0...3).contains(s.thermal), "thermal in range")
    expect(s.onBattery == false || s.batteryPct != nil, "battery percent known on battery")
    print("info: SleepDisabled=\(r.map { $0 ? 1 : 0 } ?? -1) sensors=\(s)")
}

func testRunCommandTimeout() {
    let t0 = monotonicNow()
    expect(runCommand("/bin/sleep", ["5"], timeout: 0.3) == nil, "hung command is killed")
    expect(monotonicNow() - t0 < 2, "timeout is honoured")
    expect(runCommand("/usr/bin/true", [], timeout: 2) == 0, "exit 0")
    expect(runCommand("/usr/bin/false", [], timeout: 2) == 1, "exit 1")
    expect(runCommand("/nonexistent", [], timeout: 2) == nil, "missing command")
}

@main
enum Tests {
    static func main() {
        testSafetyStop()
        testHoldAndRelease()
        testRefcount()
        testPingTimeout()
        testIdleConnTimesOut()
        testRefusedAtHold()
        testStopWhileHeld()
        testHoldDuringGraceRefused()
        testAllLeaveDuringGrace()
        testFailIsImmediate()
        testNoCheckWithoutSensors()
        testBadCommand()
        testStopAll()
        testRealReads()
        testRunCommandTimeout()
        print("unit: \(checks - failures)/\(checks) passed")
        exit(failures == 0 ? 0 : 1)
    }
}
