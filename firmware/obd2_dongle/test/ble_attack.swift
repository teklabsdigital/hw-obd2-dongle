// SPDX-License-Identifier: MIT
// Try to crash, hang or confuse the dongle over Bluetooth, from a Mac that is paired with it.
//
//   ble_attack [seed]
//
// Only for the test build, on the bench: it makes up commands, and a car must never see them.
// After each attack the dongle must still be linked, and ATZ and ATI must answer as always. A link
// that ends without our asking is a failure: a restart looks like that from here.
import CoreBluetooth
import Foundation

let NAME = "OBD BENCH"
let args = CommandLine.arguments
let start = Date()
func log(_ s: String) {
    print(String(format: "[%.1f] ", Date().timeIntervalSince(start)) + s)
    fflush(stdout)
}
func fail(_ s: String) -> Never { log("FAIL  " + s); exit(1) }

struct Random {  // the same attack for the same seed
    var x: UInt64
    mutating func next(_ n: Int) -> Int {
        x ^= x << 13; x ^= x >> 7; x ^= x << 17
        return Int(x >> 1) % n
    }
    mutating func pick<T>(_ a: [T]) -> T { a[next(a.count)] }
}
let seed = args.count > 1 ? UInt64(args[1]) ?? 1 : 1
var random = Random(x: max(seed, 1) &* 0x9E3779B97F4A7C15)

final class Link: NSObject, CBCentralManagerDelegate, CBPeripheralDelegate {
    let queue = DispatchQueue(label: "ble"), lock = NSLock()
    var central: CBCentralManager!
    var board: CBPeripheral?, output: CBCharacteristic?, input: CBCharacteristic?
    private var text = [UInt8](), up = false, asked = false
    let ready = DispatchSemaphore(value: 0), down = DispatchSemaphore(value: 0)
    let wrote = DispatchSemaphore(value: 0), room = DispatchSemaphore(value: 0)

    override init() { super.init(); central = CBCentralManager(delegate: self, queue: queue) }

    // ---- For the attacks ----
    func connect() {
        queue.sync { asked = false; if central.state == .poweredOn { look() } }
        if ready.wait(timeout: .now() + 20) == .timedOut { fail("no link in 20 s: not there, not paired, or dead") }
    }
    func disconnect() {
        queue.sync { asked = true; if let b = board { central.cancelPeripheralConnection(b) } }
        if down.wait(timeout: .now() + 10) == .timedOut { fail("the link does not end") }
    }
    func subscribe(_ on: Bool) { queue.sync { board!.setNotifyValue(on, for: output!) } }
    var alive: Bool { queue.sync { up } }
    var largest: Int { queue.sync { board!.maximumWriteValueLength(for: .withoutResponse) } }
    func take() -> String {
        lock.lock(); defer { lock.unlock() }
        let s = String(decoding: text, as: UTF8.self); text = []; return s
    }
    func write(_ bytes: [UInt8], answer: Bool = false) {
        guard alive else { fail("the dongle ended the link") }
        if answer {
            queue.sync { board!.writeValue(Data(bytes), for: input!, type: .withResponse) }
            if wrote.wait(timeout: .now() + 10) == .timedOut { fail("a write was never confirmed") }
        } else {
            while !queue.sync(execute: { board!.canSendWriteWithoutResponse }) {
                if room.wait(timeout: .now() + 10) == .timedOut { fail("the dongle takes no more writes") }
            }
            queue.sync { board!.writeValue(Data(bytes), for: input!, type: .withoutResponse) }
        }
    }
    func write(_ s: String) { write(Array(s.utf8)) }
    func ask(_ s: String, _ seconds: Double) -> String? {  // up to the prompt; nil: none came
        _ = take()
        write(s + "\r")
        var got = ""
        let end = Date() + seconds
        while Date() < end {
            usleep(10000)
            got += take()
            if got.hasSuffix(">") { return got }
        }
        return nil
    }

    // ---- CoreBluetooth ----
    private func look() { central.scanForPeripherals(withServices: [CBUUID(string: "FFF0")]) }
    func centralManagerDidUpdateState(_ c: CBCentralManager) { if c.state == .poweredOn { look() } }
    func centralManager(_ c: CBCentralManager, didDiscover p: CBPeripheral, advertisementData ad: [String: Any], rssi: NSNumber) {
        guard ad[CBAdvertisementDataLocalNameKey] as? String == NAME, board == nil else { return }
        board = p; p.delegate = self; c.stopScan(); c.connect(p)
    }
    func centralManager(_ c: CBCentralManager, didConnect p: CBPeripheral) { p.discoverServices([CBUUID(string: "FFF0")]) }
    func peripheral(_ p: CBPeripheral, didDiscoverServices e: Error?) {
        if let s = p.services?.first { p.discoverCharacteristics(nil, for: s) }
    }
    func peripheral(_ p: CBPeripheral, didDiscoverCharacteristicsFor s: CBService, error: Error?) {
        output = s.characteristics?.first { $0.uuid == CBUUID(string: "FFF1") }
        input = s.characteristics?.first { $0.uuid == CBUUID(string: "FFF2") }
        if output != nil && input != nil { p.setNotifyValue(true, for: output!) }
    }
    func peripheral(_ p: CBPeripheral, didUpdateNotificationStateFor c: CBCharacteristic, error: Error?) {
        if let e = error { fail("subscription refused: \(e.localizedDescription)") }
        if !up { up = true; ready.signal() }
    }
    func peripheral(_ p: CBPeripheral, didWriteValueFor c: CBCharacteristic, error: Error?) { wrote.signal() }
    func peripheralIsReady(toSendWriteWithoutResponse p: CBPeripheral) { room.signal() }
    func peripheral(_ p: CBPeripheral, didUpdateValueFor c: CBCharacteristic, error: Error?) {
        lock.lock(); text += c.value ?? Data(); lock.unlock()
    }
    func centralManager(_ c: CBCentralManager, didFailToConnect p: CBPeripheral, error: Error?) { board = nil; look() }
    func centralManager(_ c: CBCentralManager, didDisconnectPeripheral p: CBPeripheral, error: Error?) {
        up = false; board = nil
        if asked { down.signal() } else { fail("the dongle ended the link: \(error?.localizedDescription ?? "")") }
    }
}
let link = Link()

func check(_ attack: String) {
    // What is still running may swallow the first tries: any byte stops a request
    for _ in 0..<8 {
        if let z = link.ask("ATZ", 4), z.hasSuffix("\r\r\rELM327 v1.4b\r\r>"),
           link.ask("ATI", 2) == "ATI\rELM327 v1.4b\r\r>" {
            log("ok    " + attack)
            return
        }
        usleep(300000)
    }
    fail("no sane answer after: \(attack)")
}
func noise(_ n: Int, _ from: [UInt8]? = nil) -> [UInt8] {
    (0..<n).map { _ in from.map { random.pick($0) } ?? UInt8(random.next(256)) }
}
let words = ["ATZ", "ATE0", "ATE1", "ATH1", "ATH0", "ATS0", "ATS1", "ATL1", "ATCAF0", "ATCAF1", "ATD1", "ATR0", "ATCFC0",
             "ATSP0", "ATSP", "ATTP", "ATST", "ATAT", "ATSH", "ATCRA", "ATCF", "ATCM", "ATCP", "ATFCSH", "ATFCSD", "ATFCSM",
             "ATPC", "ATDPN", "ATRV", "ATAR", "AT!OBD", "AT!", "0100", "010C", "0902", "03", "010C1", "", "AT", " "]
func command() -> String {
    let digits = Array("0123456789ABCDEFabcdef GZ-%n".utf8)
    var s = random.pick(words)
    if random.next(2) == 0 { s += String(decoding: noise(random.next(20), digits), as: UTF8.self) }
    return s
}

link.connect()
log("linked, seed \(seed), largest write \(link.largest) bytes")
check("nothing yet")

for _ in 0..<300 { link.write(noise(1 + random.next(link.largest))) }
check("300 writes of random bytes")

for _ in 0..<300 { link.write(noise(1 + random.next(40), Array("AT0123456789ABCDEF \r\r\u{0}\u{1}\u{2}\n>?".utf8))) }
check("300 writes of near-commands, control bytes and our own marks")

for _ in 0..<40 { link.write([UInt8](repeating: 0x41, count: link.largest)) }
link.write("\r")
check("a line of many kilobytes")

for size in [1, 63, 64, 65, 127, 128, 244, 255, 256, 257, 511, 512] {
    link.write([UInt8](repeating: 0x30, count: size), answer: true)
    link.write([0x0D], answer: true)
}
check("long confirmed writes at every edge size")

for _ in 0..<500 { link.write("ATI\r") }
check("500 commands without waiting for one answer")

for _ in 0..<200 { link.write("\r") }
check("200 empty lines: repeat the last command")

_ = link.ask("AT!OBD", 3)
for _ in 0..<150 { link.write("0902\r"); usleep(UInt32(random.next(60000))) }
check("150 requests, each cut off by the next")

for _ in 0..<60 {
    link.write("0902\r"); link.subscribe(false); usleep(UInt32(random.next(40000))); link.subscribe(true)
}
usleep(500000)
check("stop listening in the middle of answers")

var got = 0
for _ in 0..<150 { if link.ask(command(), 12) != nil { got += 1 } else { fail("a command got no prompt") } }
check("150 made-up commands, \(got) prompts")

for i in 0..<20 {
    link.write(random.pick(["0902\r", "ATSP0\r0100\r", "010", "ATI\rATI\rATI\r", "\u{1}\r"]))
    usleep(UInt32(random.next(150000)))
    link.disconnect()
    _ = link.take()  // what came before the end was still for the last link
    link.connect()
    usleep(200000)
    let old = link.take()
    if !old.isEmpty { fail("an answer for the last link came on the new one: \(old.debugDescription)") }
    if i % 5 == 4 { check("\(i + 1) links ended in the middle of a request") }
}
log("the dongle survived, seed \(seed)")
