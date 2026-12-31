#!/usr/bin/env python3
"""
nb1.reflection — the NavCore reflection-RPC layer, catalogue-accurate.

Recovered statically from the stripped `ttn` binary (see emulation/FINDINGS.md):
every generated proxy keeps an ``OnUnmarshall<Method>`` handler, so the full
interface + method catalogue and the ``CMarshalLib`` parameter encoding are known
without a car.

What is RECOVERED and modelled faithfully here
    * the 19 interfaces and their method names (CATALOGUE below);
    * the message shape — a u16 interface id, then a method selector, then the
      marshalled params (``CMarshalLib::GetInterfaceId(u8*, u32, u16&)``);
    * CMarshalLib parameter encoding — ordered, typed scalars, byte-order aware
      (the ``AddParam``/``GetParam`` overloads: i8 u8 i16 u16 i32 u32 i64 u64 bool).

What is NOT yet confirmed (needs a real head unit or a live trace) and is
therefore assigned DETERMINISTICALLY here and clearly flagged
    * the numeric u16 interface ids   — assigned in catalogue order;
    * the per-method numeric selector  — assigned = the method's index.
Both are stable and self-consistent, so two copies of this module interoperate
perfectly; they are NOT claimed to match a real head unit until validated on
hardware. Everything else (names, types, ordering, framing) is the real thing.

No key or TomTom material lives here; see docs/LEGAL.md.
"""
from __future__ import annotations

import struct
from dataclasses import dataclass

# CMarshalLib negotiates byte order (IsBigEndian/iEndianBig); the PRISM header is
# big-endian, so we default to that. Flip per-connection if a trace shows little.
BIG_ENDIAN = True

# --------------------------------------------------------------- the catalogue
# interface name -> ordered method names, exactly as recovered from ttn 10.814
# (emulation/dump_catalogue.sh reproduces this list from the binary).
CATALOGUE: dict[str, list[str]] = {
    "Authentication": ["Request", "Challenge", "Proof", "Result", "Abort"],
    "Focus": [
        "Init", "SetTemplate", "SetHostTemplate", "SetProperty", "SetIndexedProperty",
        "ResetProperties", "ResetIndexedProperties", "SetClientPriority", "AssignFullMode",
        "LostFullMode", "RaiseEvent", "RaiseIndexedEvent", "Reply", "UpdateScreen",
    ],
    "ImageFlow": ["RequestBuffers", "CurrentBuffer", "Dirty", "SafeArea"],
    "ImageFlow2": ["RequestBuffers", "CurrentBuffer", "Dirty", "SafeArea"],
    "HidReport": ["DeviceAvailable", "DeviceUnavailable", "Report"],
    "Feature": ["RequestState", "CurrentState"],
    "Setting": ["Get", "Set", "Report", "ReportResetToFactoryDefault"],
    "ResourceStatus": ["Configuration", "Status"],
    "NavTerminate": ["Terminate", "Terminated", "ThermalResume"],
    "PositioningSensor": ["Subscribe", "Configuration", "SensorData"],
    "Route": [
        "RequestActiveRoute", "ActiveRoute", "GetRouteList", "RouteList", "GetRouteSummary",
        "RouteSummary", "GetLocationHandle", "LocationHandle", "GetLocationDistance",
        "LocationDistance", "ProgressOnRoute", "Release",
    ],
    "RouteConstructor": [
        "ConstructRoute", "DestructRoute", "RouteConstruction", "Route",
        "PlanningProgress", "Invalidate",
    ],
    "RouteInstruction": ["GetInstructions", "Instructions"],
    "Location": [
        "GetCurrentLocation", "GetLocationsByAddress", "GetLocationsByCoordinate",
        "GetAddress", "Address", "GetWGS84Coordinate", "WGS84Coordinate", "GetClone",
        "Clone", "Locations", "Release",
    ],
    "LocationStorage": [
        "AddLocation", "RemoveLocations", "GetLocations", "Locations", "GetAttributes",
        "Attributes", "GetRichText", "RichText", "Release",
    ],
    "LocationCategory": [
        "GetCategoryKeys", "CategoryKeys", "GetCategoryName", "CategoryName",
        "AddUserCategoryKey", "RemoveUserCategoryKey", "AddedCategories", "RemovedCategories",
    ],
    "ChargeStation": [
        "requestSearch", "searchResult", "requestBook", "bookResult", "requestUnBook",
        "unbookResult", "chargeStationInfo", "statusInfo",
    ],
    "SpeechDialog": ["Start", "Cancel", "State", "GrantMicrophone", "GrantSpeaker"],
    "CallControl3": [
        "CreateCall", "Accept", "Hold", "Delete", "SendSignal", "Signal", "State",
        "CallInstance",
    ],
}

# The CarPlay retrofit only needs this slice; the rest are nav-app functions that
# matter for the emulation oracle / completeness.
CARPLAY_INTERFACES = (
    "Authentication", "Focus", "ImageFlow", "ImageFlow2", "HidReport",
    "Feature", "Setting", "ResourceStatus", "NavTerminate",
)

# Deterministic, self-consistent numeric assignment — NOT confirmed on hardware.
# (The real ids come from CReflectionCommunicator::RegisterInterface at runtime;
# recover them from a live trace or each interface's OnUnmarshall(u8*,u32) switch.)
INTERFACE_ID: dict[str, int] = {name: 0x0100 + i for i, name in enumerate(CATALOGUE)}
_ID_TO_NAME: dict[int, str] = {v: k for k, v in INTERFACE_ID.items()}


def selector(interface: str, method: str) -> int:
    """Numeric method selector = the method's index within its interface."""
    return CATALOGUE[interface].index(method)


def method_name(interface: str, sel: int) -> str:
    return CATALOGUE[interface][sel]


def interface_name(iface_id: int) -> str:
    return _ID_TO_NAME[iface_id]


# ------------------------------------------------------- CMarshalLib codec
# AddParam/GetParam typed overloads -> struct code. The mangled suffix in ttn is
# the type tag: a=i8 h=u8 s=i16 t=u16 i=i32 j=u32 x=i64 y=u64 (bool rides a u8).
_CODES = {
    "i8": "b", "u8": "B", "i16": "h", "u16": "H",
    "i32": "i", "u32": "I", "i64": "q", "u64": "Q",
}


class Marshal:
    """CMarshalLib writer: ordered, typed scalars, byte-order aware."""

    def __init__(self, big_endian: bool = BIG_ENDIAN):
        self._e = ">" if big_endian else "<"
        self._buf = bytearray()

    def _add(self, code: str, value: int) -> "Marshal":
        self._buf += struct.pack(self._e + code, value)
        return self

    def add_bool(self, v: bool) -> "Marshal": return self._add("B", 1 if v else 0)
    def add_i8(self, v: int) -> "Marshal": return self._add("b", v)
    def add_u8(self, v: int) -> "Marshal": return self._add("B", v)
    def add_i16(self, v: int) -> "Marshal": return self._add("h", v)
    def add_u16(self, v: int) -> "Marshal": return self._add("H", v)
    def add_i32(self, v: int) -> "Marshal": return self._add("i", v)
    def add_u32(self, v: int) -> "Marshal": return self._add("I", v)
    def add_i64(self, v: int) -> "Marshal": return self._add("q", v)
    def add_u64(self, v: int) -> "Marshal": return self._add("Q", v)

    def add_bytes(self, b: bytes) -> "Marshal":
        """A length-prefixed (u32) opaque blob — for nonces, proofs, frame data.

        NOTE: the real framework's buffer/array param overload is not yet pinned
        (the bare ``AddParam`` overload in ttn); this u32-prefixed form is our
        convention so blobs round-trip, and is flagged like the ids/selectors.
        """
        self._add("I", len(b))
        self._buf += b
        return self

    def bytes(self) -> bytes:
        return bytes(self._buf)


class Unmarshal:
    """CMarshalLib reader: pull typed scalars back in the order they were added."""

    def __init__(self, data: bytes, big_endian: bool = BIG_ENDIAN):
        self._e = ">" if big_endian else "<"
        self._d = bytes(data)
        self._o = 0

    def _get(self, code: str) -> int:
        size = struct.calcsize(code)
        (v,) = struct.unpack_from(self._e + code, self._d, self._o)
        self._o += size
        return v

    def get_bool(self) -> bool: return bool(self._get("B"))
    def get_i8(self) -> int: return self._get("b")
    def get_u8(self) -> int: return self._get("B")
    def get_i16(self) -> int: return self._get("h")
    def get_u16(self) -> int: return self._get("H")
    def get_i32(self) -> int: return self._get("i")
    def get_u32(self) -> int: return self._get("I")
    def get_i64(self) -> int: return self._get("q")
    def get_u64(self) -> int: return self._get("Q")

    def get_bytes(self) -> bytes:
        n = self._get("I")
        b = self._d[self._o:self._o + n]
        self._o += n
        return b

    def remaining(self) -> int:
        return len(self._d) - self._o


# ------------------------------------------------------- the RPC message
@dataclass
class RpcMessage:
    """One reflection call: [u16 interface id][u8 method selector][params...].

    ``params`` is already-marshalled bytes (build it with Marshal). This packed
    message is the payload of one PRISM frame (see nb1.prism).
    """
    interface: str
    method: str
    params: bytes = b""

    def pack(self, big_endian: bool = BIG_ENDIAN) -> bytes:
        e = ">" if big_endian else "<"
        head = struct.pack(e + "HB", INTERFACE_ID[self.interface],
                           selector(self.interface, self.method))
        return head + self.params

    @classmethod
    def unpack(cls, data: bytes, big_endian: bool = BIG_ENDIAN) -> "RpcMessage":
        if len(data) < 3:
            raise ValueError("short reflection message")
        e = ">" if big_endian else "<"
        iface_id, sel = struct.unpack_from(e + "HB", data, 0)
        iface = interface_name(iface_id)
        return cls(iface, method_name(iface, sel), bytes(data[3:]))

    def reader(self, big_endian: bool = BIG_ENDIAN) -> Unmarshal:
        return Unmarshal(self.params, big_endian)
