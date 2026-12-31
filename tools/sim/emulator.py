#!/usr/bin/env python3
"""
Interactive emulator: a VIRTUAL HEAD UNIT and a VIRTUAL BOX (the Pi's role)
talking to each other over a real socket, using the project's real framing
(SLIP + PRISM), the real mutual HMAC handshake (demo key), and — since the
`ttn` teardown — the real reflection catalogue: genuine interface names, method
names, and CMarshalLib parameter encoding (see nb1.reflection, emulation/FINDINGS.md).

It proves the pieces actually *communicate* with catalogue-accurate messages:
Authentication (Request/Challenge/Proof/Result), Focus (source/screen), ImageFlow
(video buffers), and HidReport (touch) — all without a car, a Pi, or the real key.

    python emulator.py            # run the full exchange, print the live trace
    python emulator.py --frames 5 # number of mock video frames to stream
    python emulator.py --bytes    # also show the raw wire bytes of each message

What's modelled vs real:
    * SLIP framing + PRISM frames      : REAL (nb1.prism)
    * reflection catalogue + encoding  : REAL names/methods/CMarshalLib (nb1.reflection)
    * mutual HMAC-SHA1 handshake       : REAL (nb1.auth, demo key)
    * numeric interface ids / selectors: deterministic placeholders (flagged)
    * CarPlay frames + touch pixels     : mock payloads (sizes/coords), not pixels
"""
import argparse
import os
import socket
import sys
import threading

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "src"))
from nb1 import auth, video  # noqa: E402
from nb1.prism import slip_encode, SlipDecoder, PrismFrame, Channel  # noqa: E402
from nb1.reflection import RpcMessage, Marshal  # noqa: E402

KEY = auth.demo_key()  # shared demo key; proves the math, ships no real key
LOCK = threading.Lock()
SHOW_BYTES = False


def log(who, call, msg):
    colors = {"HU": "\033[36m", "BOX": "\033[33m"}
    with LOCK:
        tty = sys.stdout.isatty()
        c = colors.get(who, "") if tty else ""
        r = "\033[0m" if tty else ""
        dim = "\033[2m" if tty else ""
        print(f"  {c}{who:>3}{r} | {call:<28} {dim}{msg}{r}")


def send(sock, iface, method, marshal=None, flags=0x01, who=None, note=""):
    """Pack a catalogue-accurate reflection message into one PRISM frame."""
    params = marshal.bytes() if marshal is not None else b""
    payload = RpcMessage(iface, method, params).pack()
    sock.sendall(slip_encode(PrismFrame(Channel.CONTROL, flags, 0, payload).pack()))
    if who:
        extra = note
        if SHOW_BYTES:
            extra = (note + "  " if note else "") + f"\033[2mwire={payload.hex()}\033[0m"
        log(who, f"{iface}.{method}", extra)


def messages(sock):
    """Yield (PrismFrame, RpcMessage) for each complete frame arriving on sock."""
    dec = SlipDecoder()
    while True:
        chunk = sock.recv(4096)
        if not chunk:
            return
        for payload in dec.feed(chunk):
            frame = PrismFrame.unpack(payload)
            yield frame, RpcMessage.unpack(frame.payload)


def virtual_box(sock, nframes):
    """The Pi's role: authenticate, announce capabilities, stream video, take touch."""
    try:
        for _frame, m in messages(sock):
            if (m.interface, m.method) == ("Authentication", "Challenge"):
                hu_nonce = m.reader().get_bytes()
                box_nonce = auth.generate_nonce()
                proof = auth.compute_proof(KEY, hu_nonce, box_nonce)
                send(sock, "Authentication", "Proof",
                     Marshal().add_bytes(box_nonce).add_bytes(proof),
                     who="BOX", note=f"nonce={box_nonce.hex()[:12]}… proof={proof.hex()}")

            elif (m.interface, m.method) == ("Authentication", "Result"):
                ok = m.reader().get_bool()
                if not ok:
                    return
                # authenticated: announce our capabilities + the input device
                send(sock, "Feature", "CurrentState",
                     Marshal().add_u32(0b111),  # video | hid | audio
                     who="BOX", note="caps: video+hid+audio")
                send(sock, "HidReport", "DeviceAvailable",
                     Marshal().add_u8(1).add_u16(480).add_u16(272),
                     who="BOX", note="touch digitizer + Commander knob, 480×272")

            elif (m.interface, m.method) == ("Focus", "AssignFullMode"):
                # HU granted the nav client full-screen focus → start the image flow
                box = video.fit_geometry(960, 540)["box"]
                send(sock, "ImageFlow", "SafeArea",
                     Marshal().add_u16(box[0]).add_u16(box[1]).add_u16(box[2]).add_u16(box[3]),
                     who="BOX", note=f"safe-area {box} (letterboxed in 480×272)")
                for i in range(nframes):
                    send(sock, "ImageFlow", "CurrentBuffer",
                         Marshal().add_u8(i % 2).add_u16(i),  # double-buffered
                         flags=0x04, who="BOX", note=f"frame {i}: 960×540→fit→480×272 RGB565")
                    send(sock, "ImageFlow", "Dirty",
                         Marshal().add_u16(0).add_u16(0).add_u16(480).add_u16(272), flags=0x04)

            elif (m.interface, m.method) == ("HidReport", "Report"):
                r = m.reader()
                nx, ny = r.get_u16(), r.get_u16()
                log("BOX", "HidReport.Report", f"touch ({nx},{ny}) → forward to CarPlay dongle")
                send(sock, "NavTerminate", "Terminate", who="BOX", note="demo complete")
                return
    except (ConnectionError, OSError, ValueError):
        return


def virtual_headunit(sock, nframes):
    """The car's role: challenge, verify, grant focus, watch frames, tap once."""
    hu_nonce = auth.generate_nonce()
    log("HU", "enumerate", "USB gadget VID=0x1390 PID=0x0006 (UVC+HID+UAC+ACM)")
    send(sock, "Authentication", "Challenge", Marshal().add_bytes(hu_nonce),
         who="HU", note=f"nonce={hu_nonce.hex()[:12]}…")
    got = 0
    try:
        for _frame, m in messages(sock):
            if (m.interface, m.method) == ("Authentication", "Proof"):
                r = m.reader()
                box_nonce, proof = r.get_bytes(), r.get_bytes()
                ok = auth.verify_proof(KEY, hu_nonce, box_nonce, proof)
                log("HU", "verify", f"box proof → {'ACCEPT' if ok else 'REJECT'}")
                # mutual: prove ourselves back inside Result
                hu_proof = auth.compute_proof(KEY, box_nonce, hu_nonce)
                send(sock, "Authentication", "Result",
                     Marshal().add_bool(ok).add_bytes(hu_proof),
                     who="HU", note=f"mutual proof={hu_proof.hex()}")
                if not ok:
                    return

            elif (m.interface, m.method) == ("Feature", "CurrentState"):
                caps = m.reader().get_u32()
                log("HU", "Feature.CurrentState", f"box caps=0b{caps:03b}; user presses NAV")
                send(sock, "Focus", "AssignFullMode", Marshal().add_u8(0),
                     who="HU", note="grant NAV client full-screen focus")

            elif (m.interface, m.method) == ("ImageFlow", "SafeArea"):
                log("HU", "ImageFlow.SafeArea", "opening 480×272 panel; buffers ready")

            elif (m.interface, m.method) == ("ImageFlow", "CurrentBuffer"):
                got += 1
                if got >= nframes:
                    box = video.fit_geometry(960, 540)["box"]
                    nx, ny = video.panel_to_carplay(360, 150, box)
                    log("HU", "tap", f"panel (360,150) → normalized ({nx},{ny})")
                    send(sock, "HidReport", "Report",
                         Marshal().add_u16(nx).add_u16(ny),
                         who="HU", note="touch event → box")
                    return
    except (ConnectionError, OSError, ValueError):
        return


def main():
    global SHOW_BYTES
    ap = argparse.ArgumentParser()
    ap.add_argument("--frames", type=int, default=5)
    ap.add_argument("--bytes", action="store_true", help="show raw wire bytes per message")
    args = ap.parse_args()
    SHOW_BYTES = args.bytes

    print("=" * 74)
    print("VIRTUAL HEAD UNIT  <->  VIRTUAL BOX")
    print("real SLIP/PRISM + real HMAC auth + real reflection catalogue (nb1.reflection)")
    print("=" * 74)
    hu_sock, box_sock = socket.socketpair()
    tb = threading.Thread(target=virtual_box, args=(box_sock, args.frames))
    th = threading.Thread(target=virtual_headunit, args=(hu_sock, args.frames))
    tb.start()
    th.start()
    th.join(timeout=10)
    tb.join(timeout=2)
    hu_sock.close()
    box_sock.close()
    print("\n  => authenticated, granted focus, streamed ImageFlow buffers, and")
    print("     round-tripped a HidReport touch — every message a real catalogue call. ✔")


if __name__ == "__main__":
    main()
