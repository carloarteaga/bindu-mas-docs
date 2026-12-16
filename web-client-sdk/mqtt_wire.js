'use strict';

/**
 * Minimal, zero-dependency MQTT 3.1.1 wire codec for Node.js.
 * Supports CONNECT, CONNACK, PUBLISH (QoS 0/1), PUBACK, SUBSCRIBE, SUBACK,
 * UNSUBSCRIBE, UNSUBACK, PINGREQ, PINGRESP, and DISCONNECT.
 */

const PacketType = Object.freeze({
  CONNECT: 1,
  CONNACK: 2,
  PUBLISH: 3,
  PUBACK: 4,
  SUBSCRIBE: 8,
  SUBACK: 9,
  UNSUBSCRIBE: 10,
  UNSUBACK: 11,
  PINGREQ: 12,
  PINGRESP: 13,
  DISCONNECT: 14,
});

function encodeRemainingLength(length) {
  const bytes = [];
  let x = length;
  do {
    let encodedByte = x % 128;
    x = Math.floor(x / 128);
    if (x > 0) {
      encodedByte |= 128;
    }
    bytes.push(encodedByte);
  } while (x > 0);
  return Buffer.from(bytes);
}

function encodeUTF8String(str) {
  const buf = Buffer.from(String(str), 'utf8');
  const len = Buffer.allocUnsafe(2);
  len.writeUInt16BE(buf.length, 0);
  return Buffer.concat([len, buf]);
}

function buildPacket(type, flags, variableHeader, payload = Buffer.alloc(0)) {
  const body = variableHeader ? Buffer.concat([variableHeader, payload]) : payload;
  const headerByte = ((type & 0x0f) << 4) | (flags & 0x0f);
  const remLen = encodeRemainingLength(body.length);
  return Buffer.concat([Buffer.from([headerByte]), remLen, body]);
}

function encodeConnect({ clientId, username, password, keepAlive = 30, cleanSession = true }) {
  let flags = 0;
  if (cleanSession) flags |= 0x02;
  if (username !== undefined && username !== null && username !== '') flags |= 0x80;
  if (password !== undefined && password !== null && password !== '') flags |= 0x40;

  const vh = Buffer.allocUnsafe(10);
  // Protocol Name: "MQTT"
  vh.writeUInt16BE(4, 0);
  vh.write('MQTT', 2, 4, 'ascii');
  vh.writeUInt8(4, 6); // Protocol Level 4 (MQTT 3.1.1)
  vh.writeUInt8(flags, 7);
  vh.writeUInt16BE(keepAlive & 0xffff, 8);

  const payloadParts = [encodeUTF8String(clientId)];
  if (flags & 0x80) payloadParts.push(encodeUTF8String(username));
  if (flags & 0x40) payloadParts.push(encodeUTF8String(password));

  return buildPacket(PacketType.CONNECT, 0, vh, Buffer.concat(payloadParts));
}

function encodePublish({ topic, payload, qos = 1, packetId = 0, dup = false, retain = false }) {
  const flags = ((dup ? 1 : 0) << 3) | ((qos & 0x03) << 1) | (retain ? 1 : 0);
  const topicBuf = encodeUTF8String(topic);
  let vh = topicBuf;
  if (qos > 0) {
    const pid = Buffer.allocUnsafe(2);
    pid.writeUInt16BE(packetId & 0xffff, 0);
    vh = Buffer.concat([topicBuf, pid]);
  }
  const payloadBuf = Buffer.isBuffer(payload) ? payload : Buffer.from(String(payload), 'utf8');
  return buildPacket(PacketType.PUBLISH, flags, vh, payloadBuf);
}

function encodePuback(packetId) {
  const vh = Buffer.allocUnsafe(2);
  vh.writeUInt16BE(packetId & 0xffff, 0);
  return buildPacket(PacketType.PUBACK, 0, vh);
}

function encodeSubscribe(packetId, topics) {
  const vh = Buffer.allocUnsafe(2);
  vh.writeUInt16BE(packetId & 0xffff, 0);
  const parts = [];
  for (const item of topics) {
    const topic = typeof item === 'string' ? item : item.topic;
    const qos = typeof item === 'string' ? 1 : (item.qos ?? 1);
    parts.push(encodeUTF8String(topic), Buffer.from([qos & 0x03]));
  }
  return buildPacket(PacketType.SUBSCRIBE, 0x02, vh, Buffer.concat(parts));
}

function encodeUnsubscribe(packetId, topics) {
  const vh = Buffer.allocUnsafe(2);
  vh.writeUInt16BE(packetId & 0xffff, 0);
  const parts = topics.map((t) => encodeUTF8String(t));
  return buildPacket(PacketType.UNSUBSCRIBE, 0x02, vh, Buffer.concat(parts));
}

function encodePingreq() {
  return Buffer.from([PacketType.PINGREQ << 4, 0x00]);
}

function encodeDisconnect() {
  return Buffer.from([PacketType.DISCONNECT << 4, 0x00]);
}

/**
 * Incremental frame parser handling arbitrary TCP chunk boundaries.
 */
class PacketStreamParser {
  constructor() {
    this.buffer = Buffer.alloc(0);
  }

  push(chunk) {
    this.buffer = this.buffer.length === 0 ? chunk : Buffer.concat([this.buffer, chunk]);
    const packets = [];

    while (this.buffer.length >= 2) {
      let multiplier = 1;
      let remainingLength = 0;
      let idx = 1;
      let encodedByte = 0;
      let completeHeader = false;

      while (idx < this.buffer.length) {
        encodedByte = this.buffer[idx];
        remainingLength += (encodedByte & 127) * multiplier;
        idx += 1;
        if ((encodedByte & 128) === 0) {
          completeHeader = true;
          break;
        }
        multiplier *= 128;
        if (multiplier > 128 * 128 * 128) {
          throw new Error('Malformed MQTT remaining length');
        }
      }

      if (!completeHeader) break;
      const totalLength = idx + remainingLength;
      if (this.buffer.length < totalLength) break;

      const headerByte = this.buffer[0];
      const type = (headerByte >> 4) & 0x0f;
      const flags = headerByte & 0x0f;
      const body = this.buffer.subarray(idx, totalLength);
      this.buffer = this.buffer.subarray(totalLength);

      packets.push(decodePacketBody(type, flags, body));
    }

    return packets;
  }
}

function decodePacketBody(type, flags, body) {
  switch (type) {
    case PacketType.CONNACK: {
      if (body.length < 2) throw new Error('Malformed CONNACK');
      return {
        type,
        sessionPresent: (body[0] & 0x01) === 1,
        returnCode: body[1],
      };
    }
    case PacketType.PUBLISH: {
      if (body.length < 2) throw new Error('Malformed PUBLISH');
      const qos = (flags >> 1) & 0x03;
      const topicLen = body.readUInt16BE(0);
      let offset = 2 + topicLen;
      if (offset > body.length) throw new Error('Malformed PUBLISH topic');
      const topic = body.toString('utf8', 2, offset);
      let packetId = 0;
      if (qos > 0) {
        if (offset + 2 > body.length) throw new Error('Malformed PUBLISH packetId');
        packetId = body.readUInt16BE(offset);
        offset += 2;
      }
      const payload = body.subarray(offset);
      return { type, qos, topic, packetId, payload };
    }
    case PacketType.PUBACK:
    case PacketType.UNSUBACK: {
      if (body.length < 2) throw new Error('Malformed ACK packet');
      return { type, packetId: body.readUInt16BE(0) };
    }
    case PacketType.SUBACK: {
      if (body.length < 3) throw new Error('Malformed SUBACK');
      const packetId = body.readUInt16BE(0);
      const granted = Array.from(body.subarray(2));
      return { type, packetId, granted };
    }
    case PacketType.PINGRESP:
    case PacketType.PINGREQ:
    case PacketType.DISCONNECT:
      return { type };
    default:
      return { type, flags, body };
  }
}

module.exports = {
  PacketType,
  PacketStreamParser,
  encodeConnect,
  encodePublish,
  encodePuback,
  encodeSubscribe,
  encodeUnsubscribe,
  encodePingreq,
  encodeDisconnect,
};
