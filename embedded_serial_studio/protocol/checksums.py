"""Small checksum algorithms used by custom binary frames."""

from __future__ import annotations


def crc16_modbus(data: bytes) -> int:
    crc = 0xFFFF
    for value in data:
        crc ^= value
        for _ in range(8): crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
    return crc & 0xFFFF


def crc16_ccitt(data: bytes) -> int:
    crc = 0xFFFF
    for value in data:
        crc ^= value << 8
        for _ in range(8): crc = ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    return crc


def calculate(name: str, data: bytes) -> int:
    if name == "Sum8": return sum(data) & 0xFF
    if name == "XOR8":
        value = 0
        for byte in data: value ^= byte
        return value
    if name == "CRC16-MODBUS": return crc16_modbus(data)
    if name == "CRC16-CCITT": return crc16_ccitt(data)
    if name == "None": return 0
    raise ValueError(f"Unsupported checksum: {name}")

