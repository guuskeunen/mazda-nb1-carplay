#!/usr/bin/env python3
"""
nb1.prism — the control channel the nav box and head unit talk over.

Transport stack (bottom to top):

    CDC-ACM serial  (/dev/ttyGS0 on the Pi gadget side, 115200 8N1)
      └── SLIP framing            <-- fully implemented below
            └── PRISM channels     <-- framed messages, multiplexed by channel id
                  └── reflection RPC  <-- remote method calls / property get/set
                        └── services: Authentication, SourceControl, VideoControl, ...

SLIP and the channel framing are deterministic and implemented here. The
reflection-RPC *method catalogue* (which service exposes which calls, exact
argument encodings) is reconstructed from the firmware and is the part that
still needs validation against a real head unit — those spots are marked TODO.

Nothing here contains the key; authentication is delegated to nb1.auth, which
loads the user's own key at runtime.
"""
from __future__ import annotations
from dataclasses import dataclass

# ---------------------------------------------------------------- SLIP framing
END = 0xC0
ESC = 0xDB
ESC_END = 0xDC
ESC_ESC = 0xDD


def slip_encode(payload: bytes) -> bytes:
    out = bytearray([END])
    for b in payload:
        if b == END:
            out += bytes([ESC, ESC_END])
        elif b == ESC:
            out += bytes([ESC, ESC_ESC])
        else:
            out.append(b)
    out.append(END)
    return bytes(out)


class SlipDecoder:
    """Feed bytes; yields complete de-framed payloads."""

    def __init__(self):
        self._buf = bytearray()
        self._esc = False

    def feed(self, chunk: bytes):
        for b in chunk:
            if self._esc:
                self._buf.append(END if b == ESC_END else ESC if b == ESC_ESC else b)
                self._esc = False
            elif b == ESC:
                self._esc = True
            elif b == END:
                if self._buf:
                    yield bytes(self._buf)
                    self._buf.clear()
            else:
                self._buf.append(b)


# ------------------------------------------------------------- PRISM channels
# A PRISM frame (inside one SLIP packet) carries a small header then a payload.
# Layout reconstructed from the firmware; verify byte order on real hardware.
#   u8  channel      - logical channel / service id
#   u8  flags        - request/response/event bits
#   u16 seq          - sequence number (big-endian)
#   u16 length       - payload length (big-endian)
#   ... payload ...

@dataclass
class PrismFrame:
    channel: int
    flags: int
    seq: int
    payload: bytes

    def pack(self) -> bytes:
        n = len(self.payload)
        return bytes([self.channel & 0xFF, self.flags & 0xFF,
                      (self.seq >> 8) & 0xFF, self.seq & 0xFF,
                      (n >> 8) & 0xFF, n & 0xFF]) + self.payload

    @classmethod
    def unpack(cls, data: bytes) -> "PrismFrame":
        if len(data) < 6:
            raise ValueError("short PRISM frame")
        channel, flags = data[0], data[1]
        seq = (data[2] << 8) | data[3]
        length = (data[4] << 8) | data[5]
        return cls(channel, flags, seq, data[6:6 + length])


# Channel ids (service multiplexing). TODO: confirm numeric ids on hardware.
class Channel:
    AUTH = 0x01
    SOURCE_CONTROL = 0x02
    VIDEO_CONTROL = 0x03
    INPUT = 0x04          # touch + Commander knob events
    AUDIO_CONTROL = 0x05


# ------------------------------------------------------- reflection RPC (scaffold)
class ReflectionRPC:
    """Skeleton for the property/method layer the services ride on.

    The wire is understood (frames above); what remains is the method catalogue:
    each service's call ids and argument encodings. Fill these in while watching
    a real head unit's responses — the emulator (tools/sim/emulator.py) exercises
    this same class against a mock HU so the plumbing is testable now.
    """

    def __init__(self, write_frame):
        self._write = write_frame          # callable(PrismFrame)
        self._seq = 0
        self._handlers = {}                # (channel, call_id) -> fn(args) -> reply

    def _next_seq(self) -> int:
        self._seq = (self._seq + 1) & 0xFFFF
        return self._seq

    def call(self, channel: int, call_id: int, args: bytes = b"") -> int:
        seq = self._next_seq()
        self._write(PrismFrame(channel, flags=0x01, seq=seq,
                               payload=bytes([call_id]) + args))
        return seq

    def register(self, channel: int, call_id: int, handler):
        self._handlers[(channel, call_id)] = handler

    def dispatch(self, frame: PrismFrame):
        if not frame.payload:
            return
        call_id, args = frame.payload[0], frame.payload[1:]
        handler = self._handlers.get((frame.channel, call_id))
        if handler:
            handler(args)
        # else: TODO log unknown call for firmware-trace comparison
