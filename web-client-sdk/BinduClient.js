'use strict';

const tls = require('tls');
const http = require('http');
const https = require('https');
const crypto = require('crypto');
const EventEmitter = require('events');

const {
  PacketType,
  PacketStreamParser,
  encodeConnect,
  encodePublish,
  encodePuback,
  encodeSubscribe,
  encodeUnsubscribe,
  encodePingreq,
  encodeDisconnect,
} = require('./mqtt_wire');

class BinduProtocolError extends Error {
  constructor(message, code) {
    super(message);
    this.name = 'BinduProtocolError';
    this.code = code;
  }
}

class BinduTimeoutError extends Error {
  constructor(message) {
    super(message);
    this.name = 'BinduTimeoutError';
    this.code = 'ETIMEDOUT';
  }
}

/**
 * Validates Bindu's 3-level MQTT subscription contract: $type/$group/$producer.
 * Wildcard '#' is forbidden; '+' is permitted at any level.
 */
function validateSubscribeTopic(topic) {
  if (typeof topic !== 'string' || topic.trim() === '') {
    throw new BinduProtocolError('Subscription topic must be a non-empty string', 'WRONG_SUB_TOPIC');
  }
  if (topic.includes('#')) {
    throw new BinduProtocolError("Wildcard '#' is not supported by Bindu. Use '+' per level.", 'WRONG_SUB_TOPIC');
  }
  const parts = topic.split('/');
  if (parts.length !== 3) {
    throw new BinduProtocolError(
      `Topic must have exactly 3 levels ($type/$group/$producer), got ${parts.length}: ${topic}`,
      'WRONG_SUB_TOPIC'
    );
  }
  if (parts.some((p) => p.trim() === '')) {
    throw new BinduProtocolError('Topic levels must not be empty. Use "+" as wildcard.', 'WRONG_SUB_TOPIC');
  }
  return parts;
}

/**
 * Matches a concrete topic against a 3-level Bindu subscription pattern (supporting '+').
 */
function topicMatches(pattern, topic) {
  const pParts = pattern.split('/');
  const tParts = topic.split('/');
  if (pParts.length !== 3 || tParts.length !== 3) return false;
  for (let i = 0; i < 3; i += 1) {
    if (pParts[i] !== '+' && pParts[i] !== tParts[i]) {
      return false;
    }
  }
  return true;
}

/**
 * Sovereign Node.js Backend-for-Frontend Leaf Client for Bindu.
 * Connects over MQTTS (TLS) using a single authenticated application account,
 * publishes SEPN envelopes to 'bindu/in', and isolates replies per request/session.
 */
class BinduClient extends EventEmitter {
  constructor(options = {}) {
    super();
    this.host = options.host || '127.0.0.1';
    this.port = options.port || 8883;
    this.caCert = options.caCert || undefined;
    this.username = options.username || '';
    this.password = options.password || '';
    this.producer = options.producer || options.clientId || `web-bff-${crypto.randomBytes(4).toString('hex')}`;
    this.clientId = options.clientId || this.producer;
    this.defaultGroup = options.group || 'defaultGroup';
    this.keepAliveSec = options.keepAliveSec ?? 30;
    this.connectTimeoutMs = options.connectTimeoutMs ?? 15000;
    this.reconnectMs = options.reconnectMs ?? 2000;
    this.autoReconnect = options.autoReconnect ?? true;
    this.tlsOptions = options.tlsOptions || {};
    this.queryUrl = options.queryUrl || '';

    this._socket = null;
    this._parser = null;
    this._connected = false;
    this._closing = false;
    this._nextPacketId = 1;
    this._pingTimer = null;
    this._reconnectTimer = null;

    this._pendingPubacks = new Map();
    this._pendingSubacks = new Map();
    this._pendingUnsubacks = new Map();
    this._inflightSubscribes = new Map(); // topic -> Promise
    this._subscriptions = new Map(); // topic -> Set<handler>
    this._correlationWaiters = new Map(); // correlationId -> { replyType, match, resolve, reject, timer }
  }

  get isConnected() {
    return this._connected;
  }

  _allocPacketId() {
    const id = this._nextPacketId;
    this._nextPacketId = (this._nextPacketId % 65535) + 1;
    return id;
  }

  /**
   * Connects to the Bindu MQTTS broker and resolves once CONNACK is accepted.
   */
  connect() {
    if (this._connected) {
      return Promise.resolve();
    }
    this._closing = false;
    if (this._reconnectTimer) {
      clearTimeout(this._reconnectTimer);
      this._reconnectTimer = null;
    }

    return new Promise((resolve, reject) => {
      let settled = false;
      const parser = new PacketStreamParser();
      this._parser = parser;

      const tlsOpts = {
        host: this.host,
        port: this.port,
        ca: this.caCert,
        rejectUnauthorized: this.tlsOptions.rejectUnauthorized ?? true,
        ...this.tlsOptions,
      };

      const socket = tls.connect(tlsOpts);
      this._socket = socket;

      const connTimer = setTimeout(() => {
        if (!settled) {
          settled = true;
          socket.destroy();
          reject(new BinduTimeoutError(`Timed out connecting to ${this.host}:${this.port}`));
        }
      }, this.connectTimeoutMs);

      socket.on('secureConnect', () => {
        const pkt = encodeConnect({
          clientId: this.clientId,
          username: this.username,
          password: this.password,
          keepAlive: this.keepAliveSec,
          cleanSession: true,
        });
        socket.write(pkt);
      });

      socket.on('data', (chunk) => {
        let packets;
        try {
          packets = parser.push(chunk);
        } catch (err) {
          this.emit('error', err);
          socket.destroy();
          return;
        }

        for (const pkt of packets) {
          if (pkt.type === PacketType.CONNACK) {
            clearTimeout(connTimer);
            if (pkt.returnCode !== 0) {
              const err = new BinduProtocolError(
                `MQTT CONNACK rejected with code ${pkt.returnCode}`,
                `CONNACK_${pkt.returnCode}`
              );
              if (!settled) {
                settled = true;
                reject(err);
              }
              socket.destroy();
              return;
            }
            this._connected = true;
            this._startKeepAlive();
            this._resubscribeAll().catch((err) => this.emit('error', err));
            this.emit('connected');
            if (!settled) {
              settled = true;
              resolve();
            }
          } else {
            this._handlePacket(pkt);
          }
        }
      });

      socket.on('error', (err) => {
        clearTimeout(connTimer);
        if (!settled) {
          settled = true;
          reject(err);
        } else {
          this.emit('error', err);
        }
      });

      socket.on('close', () => {
        clearTimeout(connTimer);
        this._stopKeepAlive();
        const wasConnected = this._connected;
        this._connected = false;
        this._socket = null;
        this._rejectInFlightAcks(new BinduProtocolError('MQTT connection closed', 'CONNECTION_CLOSED'));

        if (!settled) {
          settled = true;
          reject(new BinduProtocolError('Connection closed before CONNACK', 'CONNECTION_CLOSED'));
        }
        if (wasConnected) {
          this.emit('disconnected');
        }
        if (!this._closing && this.autoReconnect) {
          this._scheduleReconnect();
        }
      });
    });
  }

  async _resubscribeAll() {
    for (const topic of this._subscriptions.keys()) {
      await this._sendSubscribe(topic, 1);
    }
  }

  _startKeepAlive() {
    this._stopKeepAlive();
    if (this.keepAliveSec <= 0) return;
    const intervalMs = Math.max(1000, Math.floor((this.keepAliveSec * 1000) / 2));
    this._pingTimer = setInterval(() => {
      if (this._connected && this._socket) {
        this._socket.write(encodePingreq());
      }
    }, intervalMs);
    if (this._pingTimer.unref) this._pingTimer.unref();
  }

  _stopKeepAlive() {
    if (this._pingTimer) {
      clearInterval(this._pingTimer);
      this._pingTimer = null;
    }
  }

  _scheduleReconnect() {
    if (this._reconnectTimer || this._closing) return;
    this.emit('reconnecting');
    this._reconnectTimer = setTimeout(() => {
      this._reconnectTimer = null;
      if (this._closing) return;
      this.connect().catch((err) => {
        this.emit('error', err);
        if (!this._closing && this.autoReconnect) {
          this._scheduleReconnect();
        }
      });
    }, this.reconnectMs);
    if (this._reconnectTimer.unref) this._reconnectTimer.unref();
  }

  _rejectInFlightAcks(err) {
    for (const [, p] of this._pendingPubacks) {
      clearTimeout(p.timer);
      p.reject(err);
    }
    this._pendingPubacks.clear();

    for (const [, s] of this._pendingSubacks) {
      clearTimeout(s.timer);
      s.reject(err);
    }
    this._pendingSubacks.clear();

    for (const [, u] of this._pendingUnsubacks) {
      clearTimeout(u.timer);
      u.reject(err);
    }
    this._pendingUnsubacks.clear();
  }

  _handlePacket(pkt) {
    switch (pkt.type) {
      case PacketType.PUBACK: {
        const waiter = this._pendingPubacks.get(pkt.packetId);
        if (waiter) {
          clearTimeout(waiter.timer);
          this._pendingPubacks.delete(pkt.packetId);
          waiter.resolve();
        }
        break;
      }
      case PacketType.SUBACK: {
        const waiter = this._pendingSubacks.get(pkt.packetId);
        if (waiter) {
          clearTimeout(waiter.timer);
          this._pendingSubacks.delete(pkt.packetId);
          if (pkt.granted.some((g) => g === 0x80)) {
            waiter.reject(new BinduProtocolError('Subscription rejected by broker ACL (0x80)', 'ACL_DENIED'));
          } else {
            waiter.resolve(pkt.granted);
          }
        }
        break;
      }
      case PacketType.UNSUBACK: {
        const waiter = this._pendingUnsubacks.get(pkt.packetId);
        if (waiter) {
          clearTimeout(waiter.timer);
          this._pendingUnsubacks.delete(pkt.packetId);
          waiter.resolve();
        }
        break;
      }
      case PacketType.PUBLISH: {
        if (pkt.qos === 1 && this._socket && this._connected) {
          this._socket.write(encodePuback(pkt.packetId));
        }
        this._dispatchPublish(pkt.topic, pkt.payload);
        break;
      }
      case PacketType.PINGRESP:
        break;
      default:
        break;
    }
  }

  _dispatchPublish(topic, payloadBuf) {
    const raw = payloadBuf.toString('utf8');
    let envelope;
    try {
      envelope = JSON.parse(raw);
    } catch (err) {
      this.emit('error', new BinduProtocolError(`Invalid JSON payload on topic ${topic}: ${err.message}`, 'INVALID_JSON'));
      return;
    }

    this.emit('message', topic, envelope);

    // 1. Resolve correlation waiters (per-case isolation in Backend-for-Frontend)
    const msgType = envelope.$type || topic.split('/')[0];
    const corrId = envelope.$correlation_id;
    for (const [key, waiter] of this._correlationWaiters.entries()) {
      if (waiter.replyType && waiter.replyType !== msgType) continue;
      const matched = waiter.match ? waiter.match(envelope, topic) : (corrId && corrId === key);
      if (matched) {
        clearTimeout(waiter.timer);
        this._correlationWaiters.delete(key);
        waiter.resolve(envelope);
      }
    }

    // 2. Dispatch to topic subscribers
    for (const [pattern, handlers] of this._subscriptions.entries()) {
      if (topicMatches(pattern, topic)) {
        for (const handler of handlers) {
          try {
            handler(envelope, topic);
          } catch (err) {
            this.emit('error', err);
          }
        }
      }
    }
  }

  /**
   * Builds a canonical Bindu SEPN envelope.
   */
  buildEnvelope(messageType, fields = {}, opts = {}) {
    if (!messageType || typeof messageType !== 'string') {
      throw new BinduProtocolError('messageType is required', 'INVALID_ENVELOPE');
    }
    const id = opts.id || crypto.randomUUID();
    const envelope = {
      $id: id,
      $type: messageType,
      $producer: opts.producer || this.producer,
      $when: opts.when || new Date().toISOString(),
      $group: opts.group || this.defaultGroup,
      fields: fields || {},
    };
    if (opts.correlationId) envelope.$correlation_id = opts.correlationId;
    if (opts.causationId) envelope.$causation_id = opts.causationId;
    if (opts.where) {
      envelope.$where = opts.where;
    } else if (opts.location && typeof opts.location.lat === 'number' && typeof opts.location.lon === 'number') {
      envelope.$where = {
        lat: opts.location.lat,
        lon: opts.location.lon,
        alt: opts.location.alt ?? 0,
      };
    }
    return envelope;
  }

  /**
   * Publishes a canonical SEPN event to 'bindu/in' (QoS 1 by default).
   */
  async publishEvent(messageType, fields = {}, opts = {}) {
    if (!this._connected || !this._socket) {
      throw new BinduProtocolError('Not connected to Bindu MQTT broker', 'NOT_CONNECTED');
    }
    const envelope = this.buildEnvelope(messageType, fields, opts);
    const qos = opts.qos ?? 1;
    const topic = opts.topic || 'bindu/in';
    const payload = JSON.stringify(envelope);

    if (qos === 0) {
      this._socket.write(encodePublish({ topic, payload, qos: 0 }));
      return { id: envelope.$id, correlationId: envelope.$correlation_id, envelope };
    }

    const packetId = this._allocPacketId();
    const ackTimeoutMs = opts.ackTimeoutMs ?? 10000;

    await new Promise((resolve, reject) => {
      const timer = setTimeout(() => {
        this._pendingPubacks.delete(packetId);
        reject(new BinduTimeoutError(`PUBACK timeout for ${messageType} (${envelope.$id})`));
      }, ackTimeoutMs);
      this._pendingPubacks.set(packetId, { resolve, reject, timer });
      this._socket.write(encodePublish({ topic, payload, qos: 1, packetId }));
    });

    return { id: envelope.$id, correlationId: envelope.$correlation_id, envelope };
  }

  _sendSubscribe(topic, qos = 1) {
    if (!this._connected || !this._socket) {
      return Promise.reject(new BinduProtocolError('Not connected to Bindu MQTT broker', 'NOT_CONNECTED'));
    }
    const packetId = this._allocPacketId();
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => {
        this._pendingSubacks.delete(packetId);
        reject(new BinduTimeoutError(`SUBACK timeout for ${topic}`));
      }, 10000);
      this._pendingSubacks.set(packetId, { resolve, reject, timer });
      this._socket.write(encodeSubscribe(packetId, [{ topic, qos }]));
    });
  }

  /**
   * Subscribes to a 3-level Bindu topic ($type/$group/$producer).
   */
  async subscribe(topic, handler, opts = {}) {
    validateSubscribeTopic(topic);
    if (typeof handler !== 'function') {
      throw new BinduProtocolError('Subscription handler must be a function', 'INVALID_HANDLER');
    }
    let set = this._subscriptions.get(topic);
    const needsBrokerSub = !set;
    if (!set) {
      set = new Set();
      this._subscriptions.set(topic, set);
    }
    set.add(handler);
    if (needsBrokerSub && this._connected) {
      await this._sendSubscribe(topic, opts.qos ?? 1);
    }
    return () => this.unsubscribe(topic, handler);
  }

  async unsubscribe(topic, handler) {
    const set = this._subscriptions.get(topic);
    if (!set) return;
    if (handler) {
      set.delete(handler);
    } else {
      set.clear();
    }
    if (set.size === 0) {
      this._subscriptions.delete(topic);
      if (this._connected && this._socket) {
        const packetId = this._allocPacketId();
        await new Promise((resolve, reject) => {
          const timer = setTimeout(() => {
            this._pendingUnsubacks.delete(packetId);
            reject(new BinduTimeoutError(`UNSUBACK timeout for ${topic}`));
          }, 10000);
          this._pendingUnsubacks.set(packetId, { resolve, reject, timer });
          this._socket.write(encodeUnsubscribe(packetId, [topic]));
        });
      }
    }
  }

  /**
   * Backend-for-Frontend request/reply pattern:
   * 1. Ensures subscription to `${replyType}/+/+` (or opts.replyTopic).
   * 2. Publishes the request event with a unique correlationId (and optional fields[correlationField]).
   * 3. Resolves ONLY with the reply matching that correlationId (or custom opts.match predicate),
   *    isolating concurrent web visitors without requiring per-user MQTT broker ACLs.
   */
  async requestReply(messageType, fields = {}, replyType, opts = {}) {
    if (!replyType) {
      throw new BinduProtocolError('replyType is required for requestReply', 'INVALID_ARGUMENT');
    }
    const replyTopic = opts.replyTopic || `${replyType}/+/+`;
    validateSubscribeTopic(replyTopic);

    const correlationId = opts.correlationId || crypto.randomUUID();
    const timeoutMs = opts.timeoutMs ?? 45000;
    const outFields = { ...(fields || {}) };
    if (opts.correlationField && outFields[opts.correlationField] === undefined) {
      outFields[opts.correlationField] = correlationId;
    }

    if (!this._subscriptions.has(replyTopic)) {
      // Register empty handler set so broker subscription is tracked and restored on reconnect
      this._subscriptions.set(replyTopic, new Set());
    }
    if (this._connected) {
      let subPromise = this._inflightSubscribes.get(replyTopic);
      if (!subPromise) {
        subPromise = this._sendSubscribe(replyTopic, 1).finally(() => {
          this._inflightSubscribes.delete(replyTopic);
        });
        this._inflightSubscribes.set(replyTopic, subPromise);
      }
      await subPromise;
    }

    const replyPromise = new Promise((resolve, reject) => {
      const timer = setTimeout(() => {
        this._correlationWaiters.delete(correlationId);
        reject(new BinduTimeoutError(`Timed out waiting for ${replyType} (correlationId=${correlationId})`));
      }, timeoutMs);

      if (opts.signal) {
        const onAbort = () => {
          clearTimeout(timer);
          this._correlationWaiters.delete(correlationId);
          reject(new BinduProtocolError('requestReply aborted by caller', 'ABORTED'));
        };
        if (opts.signal.aborted) {
          onAbort();
          return;
        }
        opts.signal.addEventListener('abort', onAbort, { once: true });
      }

      const defaultMatch = (env) => {
        if (env.$correlation_id && env.$correlation_id === correlationId) return true;
        if (opts.correlationField && env.fields && env.fields[opts.correlationField] === correlationId) return true;
        return false;
      };

      this._correlationWaiters.set(correlationId, {
        replyType,
        match: opts.match || defaultMatch,
        resolve,
        reject,
        timer,
      });
    });

    try {
      await this.publishEvent(messageType, outFields, { ...opts, correlationId });
    } catch (err) {
      const w = this._correlationWaiters.get(correlationId);
      if (w) {
        clearTimeout(w.timer);
        this._correlationWaiters.delete(correlationId);
      }
      throw err;
    }

    return replyPromise;
  }

  /**
   * Executes a read-only SQL query against Bindu's REST Query API (/api/v1/messages/sql).
   */
  async querySQL(sql, args = []) {
    if (!this.queryUrl) {
      throw new BinduProtocolError('queryUrl is not configured', 'NO_QUERY_URL');
    }
    const target = new URL(this.queryUrl);
    const isHttps = target.protocol === 'https:';
    const transport = isHttps ? https : http;
    const body = JSON.stringify({ sql, args });
    const headers = {
      'Content-Type': 'application/json',
      'Content-Length': Buffer.byteLength(body),
    };
    if (this.username) {
      headers.Authorization = `Basic ${Buffer.from(`${this.username}:${this.password}`).toString('base64')}`;
    }

    return new Promise((resolve, reject) => {
      const req = transport.request(
        target,
        {
          method: 'POST',
          headers,
          ca: isHttps ? this.caCert : undefined,
          rejectUnauthorized: isHttps ? (this.tlsOptions.rejectUnauthorized ?? true) : undefined,
        },
        (res) => {
          const chunks = [];
          res.on('data', (c) => chunks.push(c));
          res.on('end', () => {
            const raw = Buffer.concat(chunks).toString('utf8');
            if (res.statusCode >= 400) {
              reject(new BinduProtocolError(`SQL query failed HTTP ${res.statusCode}: ${raw}`, 'SQL_HTTP_ERROR'));
              return;
            }
            try {
              resolve(JSON.parse(raw));
            } catch (err) {
              reject(new BinduProtocolError(`Invalid JSON from SQL query API: ${err.message}`, 'INVALID_JSON'));
            }
          });
        }
      );
      req.on('error', reject);
      req.write(body);
      req.end();
    });
  }

  /**
   * Cleanly disconnects from the MQTT broker and cancels reconnect/waiters.
   */
  async disconnect() {
    this._closing = true;
    this._stopKeepAlive();
    if (this._reconnectTimer) {
      clearTimeout(this._reconnectTimer);
      this._reconnectTimer = null;
    }
    for (const [, w] of this._correlationWaiters) {
      clearTimeout(w.timer);
      w.reject(new BinduProtocolError('Client disconnected', 'DISCONNECTED'));
    }
    this._correlationWaiters.clear();

    const sock = this._socket;
    if (!sock) return;
    await new Promise((resolve) => {
      sock.once('close', resolve);
      if (this._connected) {
        try {
          sock.write(encodeDisconnect());
        } catch (_) {
          // ignore write error on closing socket
        }
      }
      sock.end();
      setTimeout(() => {
        if (!sock.destroyed) sock.destroy();
        resolve();
      }, 500).unref();
    });
  }
}

module.exports = {
  BinduClient,
  BinduProtocolError,
  BinduTimeoutError,
  validateSubscribeTopic,
  topicMatches,
};
