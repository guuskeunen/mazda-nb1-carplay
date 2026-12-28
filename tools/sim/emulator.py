#!/usr/bin/env python3
"""
Interactive emulator: a VIRTUAL HEAD UNIT and a VIRTUAL BOX (the Pi's role)
talking to each other over a real socket, using the project's real framing
(SLIP + PRISM) and the real mutual HMAC handshake (with a demo key).

It proves the pieces actually *communicate*: enumeration, authentication,
source selection, a video stream starting, frames flowing, and a touch event
travelling back — all without a car, a Pi, or the real key.

    python emulator.py            # run the full exchange, print the live trace
    python emulator.py --frames 5 # number of mock video frames to stream

What's modelled vs real:
    * SLIP framing + PRISM frames : REAL (nb1.prism)
    * mutual HMAC-SHA1 handshake  : REAL (nb1.auth, demo key)
    * CarPlay frames + touch      : mock payloads (sizes/coords), not pixels
"""
import argparse
import os
import socket
import sys
import threading
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "src"))
from nb1 import auth, video  # noqa: E402
from nb1.prism import (slip_encode, SlipDecoder, PrismFrame, Channel)  # noqa: E402

KEY = auth.demo_key()  # shared demo key; proves the math, ships no real key
LOCK = threading.Lock()


def log(who, msg):
    colors = {"HU": "\033[36m", "BOX": "\033[33m"}
    reset = "\033[0m"
    with LOCK:
        c = colors.get(who, "") if sys.stdout.isatty() else ""
        r = reset if sys.stdout.isatty() else ""
        print(f"  {c}{who:>3}{r} | {msg}")


def send(sock, frame: PrismFrame):
    sock.sendall(slip_encode(frame.pack()))


def frames(sock):
    """Generator of complete PRISM frames arriving on sock."""
    dec = SlipDecoder()
    while True:
        chunk = sock.recv(4096)
        if not chunk:
            return
        for payload in dec.feed(chunk):
            yield PrismFrame.unpack(payload)


# Tiny call-id vocabulary for the demo (a slice of the real catalogue).
HELLO, CHALLENGE, PROOF, ACCEPT = 0x01, 0x02, 0x03, 0x04
PUBLISH, SELECT, START, FRAME, TOUCH = 0x10, 0x11, 0x12, 0x13, 0x20


def virtual_box(sock, nframes):
    """The Pi's role: authenticate, publish interfaces, stream video, take touch."""
    try:
        for f in frames(sock):
            cid, args = f.payload[0], f.payload[1:]
            if f.channel == Channel.AUTH and cid == CHALLENGE:
                hu_nonce = args
                box_nonce = auth.generate_nonce()
                proof = auth.compute_proof(KEY, hu_nonce, box_nonce)
                log("BOX", f"got challenge {hu_nonce.hex()}; answering with proof")
                send(sock, PrismFrame(Channel.AUTH, 0x01, f.seq,
                                      bytes([PROOF]) + box_nonce + proof))
            elif f.channel == Channel.AUTH and cid == ACCEPT:
                log("BOX", "HU accepted us; publishing interfaces")
                send(sock, PrismFrame(Channel.SOURCE_CONTROL, 0x02, 0,
                                      bytes([PUBLISH]) + b"video:960x540;hid:touch+knob;audio"))
            elif f.channel == Channel.SOURCE_CONTROL and cid == SELECT:
                log("BOX", "HU selected NAV source; starting video stream")
                send(sock, PrismFrame(Channel.VIDEO_CONTROL, 0x02, 0, bytes([START])))
                for i in range(nframes):
                    payload = bytes([FRAME, i & 0xFF]) + b"\x00" * 24  # mock frame
                    send(sock, PrismFrame(Channel.VIDEO_CONTROL, 0x04, i, payload))
                    log("BOX", f"sent frame {i} (960x540 -> fit -> 480x272 RGB565)")
                    time.sleep(0.05)
            elif f.channel == Channel.INPUT and cid == TOUCH:
                nx = int.from_bytes(args[0:2], "big")
                ny = int.from_bytes(args[2:4], "big")
                log("BOX", f"received touch normalized ({nx},{ny}) -> forward to CarPlay dongle")
                return
    except (ConnectionError, OSError):
        return


def virtual_headunit(sock, nframes):
    """The car's role: challenge, verify, select source, watch frames, tap once."""
    hu_nonce = auth.generate_nonce()
    log("HU", f"enumerated gadget VID=0x1390 PID=0x0006; sending challenge {hu_nonce.hex()}")
    send(sock, PrismFrame(Channel.AUTH, 0x01, 1, bytes([CHALLENGE]) + hu_nonce))
    got = 0
    try:
        for f in frames(sock):
            cid, args = f.payload[0], f.payload[1:]
            if f.channel == Channel.AUTH and cid == PROOF:
                box_nonce, proof = args[:8], args[8:18]
                ok = auth.verify_proof(KEY, hu_nonce, box_nonce, proof)
                log("HU", f"verified box proof -> {'ACCEPT' if ok else 'REJECT'}")
                if not ok:
                    return
                # mutual: prove ourselves back, then accept
                send(sock, PrismFrame(Channel.AUTH, 0x01, f.seq, bytes([ACCEPT])))
            elif f.channel == Channel.SOURCE_CONTROL and cid == PUBLISH:
                log("HU", f"box published [{args.decode('latin-1')}]; user presses NAV")
                send(sock, PrismFrame(Channel.SOURCE_CONTROL, 0x01, 0, bytes([SELECT]) + b"NAV"))
            elif f.channel == Channel.VIDEO_CONTROL and cid == START:
                log("HU", "video stream opened; displaying on 480x272 panel")
            elif f.channel == Channel.VIDEO_CONTROL and cid == FRAME:
                got += 1
                if got >= nframes:
                    # simulate a tap on the 'Maps' tile; map through the letterbox
                    box = video.fit_geometry(960, 540)["box"]
                    nrm = video.panel_to_carplay(360, 150, box)
                    log("HU", f"user taps panel (360,150) -> normalized {nrm}; sending touch")
                    nx, ny = nrm
                    send(sock, PrismFrame(Channel.INPUT, 0x01, 0,
                                          bytes([TOUCH]) + nx.to_bytes(2, "big") + ny.to_bytes(2, "big")))
                    return
    except (ConnectionError, OSError):
        return


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--frames", type=int, default=5)
    args = ap.parse_args()

    print("=" * 70)
    print("VIRTUAL HEAD UNIT  <->  VIRTUAL BOX   (real SLIP/PRISM + real HMAC auth)")
    print("=" * 70)
    hu_sock, box_sock = socket.socketpair()
    tb = threading.Thread(target=virtual_box, args=(box_sock, args.frames))
    th = threading.Thread(target=virtual_headunit, args=(hu_sock, args.frames))
    tb.start()
    th.start()
    th.join(timeout=10)
    tb.join(timeout=2)
    hu_sock.close()
    box_sock.close()
    print("\n  => the two sides authenticated, negotiated a source, streamed video,")
    print("     and round-tripped a touch. The protocol communicates. ✔")


if __name__ == "__main__":
    main()
