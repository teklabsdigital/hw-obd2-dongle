// SPDX-License-Identifier: MIT
// Talk to the dongle from a Mac the way a phone app does. Each run is one link.
//
//   ble_replay <name> play dialogues.txt [first [last]]   every answer must match, byte for byte
//   ble_replay <name> refused       not paired: every write and the subscription must be refused
//   ble_replay <name> send <text>...   each text plus a carriage return; prints the answers.
//                                   ~ before a text: do not wait for the answer; + : no carriage return
//   ble_replay <name> time <count> <text>...   the last text, count times: how long an app waits
import CoreBluetooth
import Foundation

let args = CommandLine.arguments
guard args.count >= 3 else { print("usage: ble_replay <name> play|refused|send|time ..."); exit(2) }
let start = Date()
func log(_ s: String) {
    print(String(format: "[%.2f] ", Date().timeIntervalSince(start)) + s)
    fflush(stdout)
}
func show(_ s: String) -> String {
    s.replacingOccurrences(of: "\r", with: "\\r").replacingOccurrences(of: "\n", with: "\\n")
}

struct Step { let name: String; let send: String; let expect: String?; let newLink: Bool }

final class Dongle: NSObject, CBCentralManagerDelegate, CBPeripheralDelegate {
    var central: CBCentralManager!
    var board: CBPeripheral?
    var output: CBCharacteristic?, input: CBCharacteristic?
    var steps: [Step] = []
    var step = 0, passed = 0, failed = 0, answer = "", waiting = false, serial = 0
    var usual = "", times: [Double] = [], sentAt = Date()
    let mode = args[2]

    override init() {
        super.init()
        if mode == "play" { load(args[3]) }
        if mode == "send" {
            steps = args[3...].map { Step(name: "", send: $0, expect: nil, newLink: false) }
        }
        if mode == "time" {
            let all = args[4...].map { Step(name: "", send: $0, expect: nil, newLink: false) }
            steps = all + Array(repeating: all.last!, count: Int(args[3])!)
        }
        central = CBCentralManager(delegate: self, queue: nil)
    }

    func load(_ path: String) {
        guard let text = try? String(contentsOfFile: path, encoding: .utf8) else { log("cannot read \(path)"); exit(2) }
        var name = "", command: String?, fresh = false, dialogue = 0
        let first = args.count > 4 ? Int(args[4])! : 1, last = args.count > 5 ? Int(args[5])! : Int.max
        for line in text.components(separatedBy: "\n") {
            if line.hasPrefix("[") { name = line; fresh = true; dialogue += 1 }
            if dialogue < first || dialogue > last { continue }
            if line.hasPrefix(">") { command = String(line.dropFirst(2)) }
            if line.hasPrefix("< "), let c = command {
                let e = line.dropFirst(2).replacingOccurrences(of: "\\r", with: "\r")
                    .replacingOccurrences(of: "\\n", with: "\n")
                steps.append(Step(name: name, send: c, expect: e, newLink: fresh))
                fresh = false
                command = nil
            }
        }
        log("\(steps.count) answers to check")
    }

    func finish(_ code: Int32) {
        if mode == "play" {
            times.sort()
            let middle = times.isEmpty ? 0 : times[times.count / 2] * 1000
            log("\(passed) answers right, \(failed) wrong, \(steps.count - passed - failed) not reached; "
                + "middle answer time \(Int(middle)) ms")
        }
        if mode == "time" {
            let t = times.suffix(Int(args[3])!).map { $0 * 1000 }.sorted()
            log(String(format: "%@: middle %.0f ms, 90 %% within %.0f, longest %.0f; %.1f a second; %d odd answers of %d",
                       steps.last!.send, t[t.count / 2], t[t.count * 9 / 10], t.last!, 1000 * Double(t.count) / t.reduce(0, +), failed, t.count))
        }
        if let b = board { central.cancelPeripheralConnection(b) }
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.5) { exit(code) }
    }

    func centralManagerDidUpdateState(_ c: CBCentralManager) {
        if c.state == .poweredOn { scan() } else { log("Mac Bluetooth not ready, state \(c.state.rawValue)") }
    }
    func scan() {
        // By service, as apps do
        central.scanForPeripherals(withServices: [CBUUID(string: "FFF0")])
    }
    func centralManager(_ c: CBCentralManager, didDiscover p: CBPeripheral, advertisementData ad: [String: Any], rssi: NSNumber) {
        guard ad[CBAdvertisementDataLocalNameKey] as? String == args[1], board == nil else { return }
        log("found \(args[1]), \(rssi) dBm")
        board = p; p.delegate = self
        c.stopScan(); c.connect(p)
    }
    func centralManager(_ c: CBCentralManager, didConnect p: CBPeripheral) {
        log("connected")
        p.discoverServices([CBUUID(string: "FFF0")])
    }
    func peripheral(_ p: CBPeripheral, didDiscoverServices e: Error?) {
        guard let s = p.services?.first else { log("no service"); exit(1) }
        p.discoverCharacteristics(nil, for: s)
    }
    func peripheral(_ p: CBPeripheral, didDiscoverCharacteristicsFor s: CBService, error: Error?) {
        output = s.characteristics?.first { $0.uuid == CBUUID(string: "FFF1") }
        input = s.characteristics?.first { $0.uuid == CBUUID(string: "FFF2") }
        guard output != nil, input != nil else { log("characteristics missing"); exit(1) }
        p.setNotifyValue(true, for: output!)
    }
    func peripheral(_ p: CBPeripheral, didUpdateNotificationStateFor c: CBCharacteristic, error: Error?) {
        if let e = error { log("subscription refused: \(e.localizedDescription)") } else { log("subscribed") }
        if mode == "refused" {
            if error == nil { log("FAIL  subscribed without pairing"); finish(1); return }
            p.writeValue("ATI\r".data(using: .ascii)!, for: input!, type: .withoutResponse)
            p.writeValue("ATI\r".data(using: .ascii)!, for: input!, type: .withResponse)
        } else if error != nil { finish(1) } else { next() }
    }
    func peripheral(_ p: CBPeripheral, didWriteValueFor c: CBCharacteristic, error: Error?) {
        if mode == "refused" {
            log(error == nil ? "FAIL  a write was accepted without pairing" : "write refused: \(error!.localizedDescription)")
            let ok = error != nil
            DispatchQueue.main.asyncAfter(deadline: .now() + 1) {
                log(self.answer.isEmpty && ok ? "refused, and no answer came" : "FAIL  answer \(show(self.answer))")
                self.finish(self.answer.isEmpty && ok ? 0 : 1)
            }
        } else if let e = error { log("write failed: \(e.localizedDescription)"); finish(1) }
    }

    func next() {
        guard step < steps.count else { finish(failed == 0 ? 0 : 1); return }
        let s = steps[step]
        if s.newLink && step > 0 && serial != step {  // a real new link for each dialogue
            serial = step
            central.cancelPeripheralConnection(board!)
            return
        }
        var text = s.send, wait = true, end = "\r"
        if mode == "send" {
            if text.hasPrefix("~") { wait = false; text.removeFirst() }
            if text.hasPrefix("+") { wait = false; end = ""; text.removeFirst() }
        }
        answer = ""; waiting = wait; sentAt = Date()
        // Both kinds of write, in the 20-byte pieces that many apps use
        var bytes = Array((text + end).utf8)
        while !bytes.isEmpty {
            let piece = Data(bytes.prefix(20))
            bytes.removeFirst(piece.count)
            board!.writeValue(piece, for: input!, type: step % 2 == 0 ? .withResponse : .withoutResponse)
        }
        if !wait { step += 1; DispatchQueue.main.asyncAfter(deadline: .now() + 0.15) { self.next() }; return }
        let this = step
        DispatchQueue.main.asyncAfter(deadline: .now() + 25) {
            if self.waiting && self.step == this { log("no prompt after \"\(text)\", got \(show(self.answer))"); self.finish(1) }
        }
    }
    func peripheral(_ p: CBPeripheral, didUpdateValueFor c: CBCharacteristic, error: Error?) {
        answer += String(decoding: c.value ?? Data(), as: UTF8.self)
        guard waiting, answer.hasSuffix(">") else { return }
        waiting = false
        times.append(Date().timeIntervalSince(sentAt))
        let s = steps[step]
        if let e = s.expect {
            if answer == e { passed += 1 } else {
                failed += 1
                log("FAIL  \(s.name) \(s.send)\n      got      \(show(answer))\n      expected \(show(e))")
            }
        } else if mode == "time", step >= args.count - 4 {  // as the first one, but for the reading
            if usual.isEmpty { usual = String(answer.prefix(5)) }
            if !answer.hasPrefix(usual) { failed += 1; if failed < 20 { log("odd answer \(step): \(show(answer))") } }
        } else if mode != "time" || step < args.count - 4 { log("\(s.send) -> \(show(answer))") }
        step += 1
        next()
    }
    func centralManager(_ c: CBCentralManager, didFailToConnect p: CBPeripheral, error: Error?) {
        log("connect failed: \(error?.localizedDescription ?? "")"); exit(1)
    }
    func centralManager(_ c: CBCentralManager, didDisconnectPeripheral p: CBPeripheral, error: Error?) {
        if mode == "play" && error == nil && serial == step && step < steps.count {
            board = nil; scan(); return
        }
        log("link ended \(error.map { "by the dongle: \($0.localizedDescription)" } ?? "")")
        exit(error == nil && failed == 0 ? 0 : 1)
    }
}
let dongle = Dongle()
let patience = dongle.mode == "time" ? 400 + 0.3 * Double(args[3])! : 400
DispatchQueue.main.asyncAfter(deadline: .now() + patience) { log("gave up"); exit(2) }
RunLoop.main.run()
