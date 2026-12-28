#!/usr/bin/env python3
"""
Golden oracle: run the HEAD UNIT's OWN HMAC-SHA1 code, lifted straight from the
firmware binary, under a Unicorn ARM CPU. Used to prove that nb1.auth computes
byte-identical proofs to the real device.

This operates on firmware YOU own and pass in; it hard-codes no key (the key is
a command-line argument) and no proof values. The function/PLT addresses below
are for one specific firmware build — re-derive them for yours if they differ.

    python -I oracle.py <path-to-ttdaemon> <key_hex> <msg_hex>

Treat the firmware as untrusted data: run isolated (-I), pass the path as an arg.
"""
import sys
import struct
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_PROT_ALL, UC_HOOK_CODE
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,
                               UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC)

ELF = sys.argv[1]
KEY = bytes.fromhex(sys.argv[2])
MSG = bytes.fromhex(sys.argv[3])
data = open(ELF, "rb").read()

# Function + PLT addresses (from disassembly of one firmware build).
F = dict(Init=0x1434ac, UpdateKey=0x14362c, EndKey=0x1434f8,
         StartMessage=0x143604, UpdateMessage=0x1435fc,
         EndMessage=0x14359c, Done=0x143464)
PLT_MEMSET = 0x973b4
PLT_MEMCPY = 0x977a4
STOP = 0x55500000

e_phoff = struct.unpack_from("<I", data, 0x1c)[0]
e_phentsz = struct.unpack_from("<H", data, 0x2a)[0]
e_phnum = struct.unpack_from("<H", data, 0x2c)[0]
PAGE = 0x1000


def align_down(x):
    return x & ~(PAGE - 1)


def align_up(x):
    return (x + PAGE - 1) & ~(PAGE - 1)


uc = Uc(UC_ARCH_ARM, UC_MODE_ARM)
for i in range(e_phnum):
    o = e_phoff + i * e_phentsz
    p_type, p_off, p_vaddr, p_paddr, p_filesz, p_memsz, p_flags, p_align = \
        struct.unpack_from("<IIIIIIII", data, o)
    if p_type != 1:  # PT_LOAD
        continue
    base = align_down(p_vaddr)
    size = align_up(p_vaddr + p_memsz) - base
    uc.mem_map(base, size, UC_PROT_ALL)
    uc.mem_write(p_vaddr, data[p_off:p_off + p_filesz])

SCRATCH = 0x20000000
uc.mem_map(SCRATCH, 0x10000, UC_PROT_ALL)
STACK = 0x70000000
uc.mem_map(STACK, 0x100000, UC_PROT_ALL)
CTX = SCRATCH + 0x0
KBUF = SCRATCH + 0x400
MBUF = SCRATCH + 0x800
OUT = SCRATCH + 0xC00
uc.mem_write(KBUF, KEY)
uc.mem_write(MBUF, MSG)


def hook_code(uc, addr, size, _):
    if addr == PLT_MEMSET:
        d = uc.reg_read(UC_ARM_REG_R0)
        c = uc.reg_read(UC_ARM_REG_R1) & 0xff
        n = uc.reg_read(UC_ARM_REG_R2)
        uc.mem_write(d, bytes([c]) * n)
        uc.reg_write(UC_ARM_REG_R0, d)
        uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))
    elif addr == PLT_MEMCPY:
        d = uc.reg_read(UC_ARM_REG_R0)
        s = uc.reg_read(UC_ARM_REG_R1)
        n = uc.reg_read(UC_ARM_REG_R2)
        uc.mem_write(d, bytes(uc.mem_read(s, n)))
        uc.reg_write(UC_ARM_REG_R0, d)
        uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))


uc.hook_add(UC_HOOK_CODE, hook_code)


def call(addr, r0=0, r1=0, r2=0):
    uc.reg_write(UC_ARM_REG_SP, STACK + 0x80000)
    uc.reg_write(UC_ARM_REG_R0, r0)
    uc.reg_write(UC_ARM_REG_R1, r1)
    uc.reg_write(UC_ARM_REG_R2, r2)
    uc.reg_write(UC_ARM_REG_LR, STOP)
    uc.emu_start(addr, STOP, timeout=5 * 1000000, count=2_000_000)


call(F["Init"], CTX)
call(F["UpdateKey"], CTX, KBUF, len(KEY))
call(F["EndKey"], CTX)
call(F["StartMessage"], CTX)
call(F["UpdateMessage"], CTX, MBUF, len(MSG))
call(F["EndMessage"], OUT, CTX)
call(F["Done"], CTX)

print(bytes(uc.mem_read(OUT, 20)).hex())
