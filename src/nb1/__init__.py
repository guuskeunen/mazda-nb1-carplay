"""
nb1 — open-source emulation of the Mazda NB1 (TomTom 'Fuji') navigation box,
so a Raspberry Pi can stand in for it and put Apple CarPlay on the factory
480x272 screen of a 2012–2016 Mazda (CX-5, 3, 6, CX-9, 2) that shipped with
TomTom navigation.

Modules:
    auth    - mutual HMAC-SHA1 challenge/response (key loaded at runtime, never shipped)
    keytool - extract the PSK from firmware/config you own
    prism   - CDC-ACM / SLIP / PRISM control channel + reflection-RPC scaffold
    video   - CarPlay-frame -> 480x272 pipeline and touch coordinate mapping
"""
__version__ = "0.1.0"
