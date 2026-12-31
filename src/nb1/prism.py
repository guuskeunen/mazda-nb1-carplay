#!/usr/bin/env python3
"""
nb1.prism — the control channel the nav box and head unit talk over.

Transport stack (bottom to top):

    CDC-ACM serial  (/dev/ttyGS0 on the Pi gadget side, 115200 8N1)
      └── SLIP framing            <-- fully implemented below
            └── PRISM channels     <-- framed messages, multiplexed by channel id
                  └── reflection RPC  <-- remote method calls / property get/set
                        └── interfaces: Authentication, Focus, ImageFlow,
                            HidReport, ...  (full catalogue in nb1.reflection)

SLIP and the channel framing are deterministic and implemented here. The
reflection-RPC catalogue (interfaces, methods, and the CMarshalLib parameter
encoding) was recovered from the `ttn` binary and lives in nb1.reflection; only
the numeric interface ids / method selectors still await on-car confirmation.

Nothing here contains the key; authentication is delegated to nb1.auth, which
loads the user's own key at runtime.
"""
from __future__ import annotations
from dataclasses import dataclass

from nb1.reflection import RpcMessage  # the recovered catalogue + CMarshalLib codec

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


# NavCore multiplexes services by a u16 *interface id* carried INSIDE each
# reflection message (see nb1.reflection), not by the PRISM channel. One PRISM
# channel carries the reflection stream; these constants are transport-level only.
class Channel:
    CONTROL = 0x01   # the reflection stream — auth + every interface ride here
    BULK = 0x02      # large async payloads (e.g. ImageFlow buffers)


# -------------------------------------------------- reflection RPC (catalogue-aware)
class ReflectionRPC:
    """The property/method layer, driven by the recovered catalogue.

    Calls and dispatch are keyed by (interface, method) names from nb1.reflection;
    each message packs to ``[u16 interface id][u8 selector][params]`` and rides one
    PRISM frame. Build ``params`` with ``reflection.Marshal``; read them back from
    the ``RpcMessage`` dispatch delivers (``msg.reader()``).
    """

    def __init__(self, write_frame):
        self._write = write_frame            # callable(PrismFrame)
        self._seq = 0
        self._handlers = {}                  # (interface, method) -> fn(RpcMessage)

    def _next_seq(self) -> int:
        self._seq = (self._seq + 1) & 0xFFFF
        return self._seq

    def call(self, interface: str, method: str, params: bytes = b"",
             flags: int = 0x01, channel: int = Channel.CONTROL) -> int:
        seq = self._next_seq()
        msg = RpcMessage(interface, method, params).pack()
        self._write(PrismFrame(channel, flags, seq, msg))
        return seq

    def register(self, interface: str, method: str, handler) -> None:
        self._handlers[(interface, method)] = handler

    def dispatch(self, frame: PrismFrame) -> "RpcMessage | None":
        msg = RpcMessage.unpack(frame.payload)
        handler = self._handlers.get((msg.interface, msg.method))
        if handler:
            handler(msg)
        return msg
