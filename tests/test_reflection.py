"""Tests for the catalogue-accurate reflection layer — no key, no hardware.

Run:  python -m pytest -q    (from the repo root)
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from nb1 import reflection as rfl  # noqa: E402
from nb1.prism import PrismFrame, ReflectionRPC, Channel  # noqa: E402


def test_catalogue_shape():
    # 19 interfaces recovered from ttn 10.814; every CarPlay-critical one present.
    assert len(rfl.CATALOGUE) == 19
    for name in rfl.CARPLAY_INTERFACES:
        assert name in rfl.CATALOGUE
    # no duplicate method within an interface, and every method has a selector.
    for iface, methods in rfl.CATALOGUE.items():
        assert len(methods) == len(set(methods)), iface
        for m in methods:
            assert rfl.method_name(iface, rfl.selector(iface, m)) == m


def test_interface_ids_unique_and_reversible():
    ids = list(rfl.INTERFACE_ID.values())
    assert len(ids) == len(set(ids))
    for name, iid in rfl.INTERFACE_ID.items():
        assert rfl.interface_name(iid) == name


def test_marshal_roundtrips_every_scalar_type():
    m = rfl.Marshal()
    (m.add_bool(True).add_i8(-5).add_u8(200).add_i16(-3000).add_u16(60000)
      .add_i32(-70000).add_u32(4000000000).add_i64(-5).add_u64(2**63).add_bytes(b"\xde\xad"))
    u = rfl.Unmarshal(m.bytes())
    assert u.get_bool() is True
    assert u.get_i8() == -5
    assert u.get_u8() == 200
    assert u.get_i16() == -3000
    assert u.get_u16() == 60000
    assert u.get_i32() == -70000
    assert u.get_u32() == 4000000000
    assert u.get_i64() == -5
    assert u.get_u64() == 2**63
    assert u.get_bytes() == b"\xde\xad"
    assert u.remaining() == 0


def test_byte_order_is_honoured():
    assert rfl.Marshal(big_endian=True).add_u16(0x0102).bytes() == b"\x01\x02"
    assert rfl.Marshal(big_endian=False).add_u16(0x0102).bytes() == b"\x02\x01"


def test_rpc_message_roundtrip_and_wire_shape():
    params = rfl.Marshal().add_u16(7500).add_u16(5519).bytes()
    raw = rfl.RpcMessage("HidReport", "Report", params).pack()
    # [u16 interface id][u8 selector][params...]
    sel = rfl.selector("HidReport", "Report")
    assert raw[:2] == rfl.INTERFACE_ID["HidReport"].to_bytes(2, "big")
    assert raw[2] == sel
    back = rfl.RpcMessage.unpack(raw)
    assert (back.interface, back.method) == ("HidReport", "Report")
    r = back.reader()
    assert (r.get_u16(), r.get_u16()) == (7500, 5519)


def test_reflectionrpc_dispatch_by_name():
    sent = []
    rpc = ReflectionRPC(lambda frame: sent.append(frame))
    rpc.call("Focus", "AssignFullMode", rfl.Marshal().add_u8(0).bytes())
    assert len(sent) == 1 and isinstance(sent[0], PrismFrame)
    assert sent[0].channel == Channel.CONTROL

    got = {}
    rx = ReflectionRPC(lambda f: None)
    rx.register("Focus", "AssignFullMode", lambda msg: got.update(prio=msg.reader().get_u8()))
    msg = rx.dispatch(sent[0])
    assert (msg.interface, msg.method) == ("Focus", "AssignFullMode")
    assert got["prio"] == 0


def test_no_key_or_tomtom_material_shipped():
    src = open(rfl.__file__, "r", encoding="utf-8").read()
    assert "PSK" not in src
    # the module is catalogue + codec only; it must not embed a key constant.
    assert "KEY =" not in src and "KEY=" not in src
