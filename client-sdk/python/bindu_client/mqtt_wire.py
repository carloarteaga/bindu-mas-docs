"""Minimal, zero-dependency MQTT 3.1.1 wire codec for Python.

Supports CONNECT, CONNACK, PUBLISH (QoS 0/1), PUBACK, SUBSCRIBE, SUBACK,
UNSUBSCRIBE, UNSUBACK, PINGREQ, PINGRESP, and DISCONNECT.
"""

from __future__ import annotations

import struct
from enum import IntEnum
from typing import Any, Sequence


class PacketType(IntEnum):
    CONNECT = 1
    CONNACK = 2
    PUBLISH = 3
    PUBACK = 4
    SUBSCRIBE = 8
    SUBACK = 9
    UNSUBSCRIBE = 10
    UNSUBACK = 11
    PINGREQ = 12
    PINGRESP = 13
    DISCONNECT = 14


def encode_remaining_length(length: int) -> bytes:
    """Encodes an MQTT variable-length integer (up to 268,435,455)."""
    if length < 0 or length > 268_435_455:
        raise ValueError(f"MQTT remaining length out of range: {length}")
    out = bytearray()
    x = length
    while True:
        encoded_byte = x % 128
        x //= 128
        if x > 0:
            encoded_byte |= 128
        out.append(encoded_byte)
        if x == 0:
            break
    return bytes(out)


def encode_utf8_string(value: str) -> bytes:
    """Encodes a length-prefixed UTF-8 MQTT string."""
    raw = str(value).encode("utf-8")
    if len(raw) > 65535:
        raise ValueError(f"MQTT UTF-8 string exceeds 65535 bytes: {len(raw)}")
    return struct.pack("!H", len(raw)) + raw


def build_packet(
    packet_type: int,
    flags: int,
    variable_header: bytes = b"",
    payload: bytes = b"",
) -> bytes:
    """Assembles a complete MQTT 3.1.1 control packet."""
    body = variable_header + payload
    header_byte = ((packet_type & 0x0F) << 4) | (flags & 0x0F)
    return bytes([header_byte]) + encode_remaining_length(len(body)) + body


def encode_connect(
    client_id: str,
    username: str | None = None,
    password: str | None = None,
    keep_alive: int = 30,
    clean_session: bool = True,
) -> bytes:
    """Encodes an MQTT 3.1.1 CONNECT packet."""
    flags = 0
    if clean_session:
        flags |= 0x02
    if username:
        flags |= 0x80
    if password:
        flags |= 0x40

    vh = struct.pack("!H4sBBH", 4, b"MQTT", 4, flags, keep_alive & 0xFFFF)
    parts = [encode_utf8_string(client_id)]
    if flags & 0x80:
        parts.append(encode_utf8_string(username or ""))
    if flags & 0x40:
        parts.append(encode_utf8_string(password or ""))
    return build_packet(PacketType.CONNECT, 0, vh, b"".join(parts))


def encode_publish(
    topic: str,
    payload: bytes | str,
    qos: int = 1,
    packet_id: int = 0,
    dup: bool = False,
    retain: bool = False,
) -> bytes:
    """Encodes an MQTT 3.1.1 PUBLISH packet (QoS 0 or 1)."""
    if qos not in (0, 1):
        raise ValueError(f"Unsupported QoS level: {qos}")
    flags = ((1 if dup else 0) << 3) | ((qos & 0x03) << 1) | (1 if retain else 0)
    vh = encode_utf8_string(topic)
    if qos > 0:
        vh += struct.pack("!H", packet_id & 0xFFFF)
    payload_bytes = payload if isinstance(payload, (bytes, bytearray)) else str(payload).encode("utf-8")
    return build_packet(PacketType.PUBLISH, flags, vh, bytes(payload_bytes))


def encode_puback(packet_id: int) -> bytes:
    """Encodes an MQTT 3.1.1 PUBACK packet."""
    return build_packet(PacketType.PUBACK, 0, struct.pack("!H", packet_id & 0xFFFF))


def encode_subscribe(
    packet_id: int,
    topics: Sequence[str | tuple[str, int] | dict[str, Any]],
) -> bytes:
    """Encodes an MQTT 3.1.1 SUBSCRIBE packet."""
    vh = struct.pack("!H", packet_id & 0xFFFF)
    parts: list[bytes] = []
    for item in topics:
        if isinstance(item, str):
            topic, qos = item, 1
        elif isinstance(item, tuple):
            topic, qos = item[0], int(item[1])
        else:
            topic = item["topic"]
            qos = int(item.get("qos", 1))
        parts.append(encode_utf8_string(topic))
        parts.append(bytes([qos & 0x03]))
    return build_packet(PacketType.SUBSCRIBE, 0x02, vh, b"".join(parts))


def encode_unsubscribe(packet_id: int, topics: Sequence[str]) -> bytes:
    """Encodes an MQTT 3.1.1 UNSUBSCRIBE packet."""
    vh = struct.pack("!H", packet_id & 0xFFFF)
    parts = [encode_utf8_string(t) for t in topics]
    return build_packet(PacketType.UNSUBSCRIBE, 0x02, vh, b"".join(parts))


def encode_pingreq() -> bytes:
    """Encodes an MQTT 3.1.1 PINGREQ packet."""
    return bytes([PacketType.PINGREQ << 4, 0x00])


def encode_disconnect() -> bytes:
    """Encodes an MQTT 3.1.1 DISCONNECT packet."""
    return bytes([PacketType.DISCONNECT << 4, 0x00])


def decode_packet_body(packet_type: int, flags: int, body: bytes) -> dict[str, Any]:
    """Decodes the variable header + payload of an MQTT 3.1.1 packet."""
    if packet_type == PacketType.CONNACK:
        if len(body) < 2:
            raise ValueError("Malformed CONNACK")
        return {
            "type": PacketType.CONNACK,
            "session_present": (body[0] & 0x01) == 1,
            "return_code": body[1],
        }

    if packet_type == PacketType.PUBLISH:
        if len(body) < 2:
            raise ValueError("Malformed PUBLISH")
        qos = (flags >> 1) & 0x03
        topic_len = struct.unpack("!H", body[:2])[0]
        offset = 2 + topic_len
        if offset > len(body):
            raise ValueError("Malformed PUBLISH topic")
        topic = body[2:offset].decode("utf-8")
        packet_id = 0
        if qos > 0:
            if offset + 2 > len(body):
                raise ValueError("Malformed PUBLISH packet_id")
            packet_id = struct.unpack("!H", body[offset : offset + 2])[0]
            offset += 2
        payload = bytes(body[offset:])
        return {
            "type": PacketType.PUBLISH,
            "qos": qos,
            "dup": bool((flags >> 3) & 0x01),
            "retain": bool(flags & 0x01),
            "topic": topic,
            "packet_id": packet_id,
            "payload": payload,
        }

    if packet_type in (PacketType.PUBACK, PacketType.UNSUBACK):
        if len(body) < 2:
            raise ValueError("Malformed ACK packet")
        return {
            "type": PacketType(packet_type),
            "packet_id": struct.unpack("!H", body[:2])[0],
        }

    if packet_type == PacketType.SUBACK:
        if len(body) < 3:
            raise ValueError("Malformed SUBACK")
        packet_id = struct.unpack("!H", body[:2])[0]
        granted = list(body[2:])
        return {
            "type": PacketType.SUBACK,
            "packet_id": packet_id,
            "granted": granted,
        }

    if packet_type in (PacketType.PINGRESP, PacketType.PINGREQ, PacketType.DISCONNECT):
        return {"type": PacketType(packet_type)}

    return {"type": packet_type, "flags": flags, "body": bytes(body)}


class PacketStreamParser:
    """Incremental MQTT 3.1.1 frame parser handling arbitrary TCP chunk boundaries."""

    def __init__(self) -> None:
        self._buffer = bytearray()

    def push(self, chunk: bytes) -> list[dict[str, Any]]:
        """Feeds raw bytes into the parser and returns any complete decoded packets."""
        if chunk:
            self._buffer.extend(chunk)
        packets: list[dict[str, Any]] = []

        while len(self._buffer) >= 2:
            multiplier = 1
            remaining_length = 0
            idx = 1
            complete_header = False

            while idx < len(self._buffer):
                encoded_byte = self._buffer[idx]
                remaining_length += (encoded_byte & 127) * multiplier
                idx += 1
                if (encoded_byte & 128) == 0:
                    complete_header = True
                    break
                multiplier *= 128
                if multiplier > 128 * 128 * 128:
                    raise ValueError("Malformed MQTT remaining length")

            if not complete_header:
                break

            total_length = idx + remaining_length
            if len(self._buffer) < total_length:
                break

            header_byte = self._buffer[0]
            packet_type = (header_byte >> 4) & 0x0F
            flags = header_byte & 0x0F
            body = bytes(self._buffer[idx:total_length])
            del self._buffer[:total_length]

            packets.append(decode_packet_body(packet_type, flags, body))

        return packets
