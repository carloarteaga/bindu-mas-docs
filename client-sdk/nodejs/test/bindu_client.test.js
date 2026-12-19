'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const tls = require('node:tls');
const https = require('node:https');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { execFileSync } = require('node:child_process');

const {
  BinduClient,
  BinduProtocolError,
  BinduTimeoutError,
  validateSubscribeTopic,
  topicMatches,
} = require('../index');

const {
  PacketType,
  PacketStreamParser,
  encodeConnect,
  encodePublish,
  encodePuback,
  encodeSubscribe,
  encodePingreq,
} = require('../mqtt_wire');

/**
 * Generates an ephemeral CA + localhost/127.0.0.1 server certificate pair for real TLS tests.
 */
function generateTestCerts(dir) {
  const caKey = path.join(dir, 'ca.key');
  const caCrt = path.join(dir, 'ca.crt');
  const srvKey = path.join(dir, 'srv.key');
  const srvCsr = path.join(dir, 'srv.csr');
  const srvCrt = path.join(dir, 'srv.crt');
  const extCfg = path.join(dir, 'ext.cnf');

  fs.writeFileSync(extCfg, 'subjectAltName=IP:127.0.0.1,DNS:localhost\n');

  execFileSync('openssl', ['genrsa', '-out', caKey, '2048'], { stdio: 'ignore' });
  execFileSync(
    'openssl',
    ['req', '-x509', '-new', '-nodes', '-key', caKey, '-sha256', '-days', '1', '-subj', '/CN=BinduTestCA', '-out', caCrt],
    { stdio: 'ignore' }
  );
  execFileSync('openssl', ['genrsa', '-out', srvKey, '2048'], { stdio: 'ignore' });
  execFileSync('openssl', ['req', '-new', '-key', srvKey, '-subj', '/CN=localhost', '-out', srvCsr], { stdio: 'ignore' });
  execFileSync(
    'openssl',
    ['x509', '-req', '-in', srvCsr, '-CA', caCrt, '-CAkey', caKey, '-CAcreateserial', '-out', srvCrt, '-days', '1', '-sha256', '-extfile', extCfg],
    { stdio: 'ignore' }
  );

  return {
    caCert: fs.readFileSync(caCrt),
    serverKey: fs.readFileSync(srvKey),
    serverCert: fs.readFileSync(srvCrt),
  };
}

/**
 * Minimal in-process TLS MQTT 3.1.1 mock broker for integration testing.
 */
class MockTLSBroker {
  constructor(certs, opts = {}) {
    this.certs = certs;
    this.expectedUser = opts.expectedUser || 'web-trybindu';
    this.expectedPass = opts.expectedPass || 'secret-pass';
    this.rejectSubTopics = opts.rejectSubTopics || new Set();
    this.sockets = new Set();
    this.published = [];
    this.subscriptions = [];
    this.pings = 0;
    this.onPublish = opts.onPublish || null;

    this.server = tls.createServer({ key: certs.serverKey, cert: certs.serverCert }, (sock) => {
      this.sockets.add(sock);
      const parser = new PacketStreamParser();

      sock.on('close', () => this.sockets.delete(sock));
      sock.on('error', () => {});
      sock.on('data', (chunk) => {
        // Parse raw MQTT packets sent by client
        let offset = 0;
        let buf = chunk;
        while (buf.length >= 2) {
          let mult = 1;
          let rem = 0;
          let idx = 1;
          let done = false;
          while (idx < buf.length) {
            const b = buf[idx++];
            rem += (b & 127) * mult;
            if ((b & 128) === 0) {
              done = true;
              break;
            }
            mult *= 128;
          }
          if (!done || buf.length < idx + rem) break;
          const header = buf[0];
          const type = (header >> 4) & 0x0f;
          const flags = header & 0x0f;
          const body = buf.subarray(idx, idx + rem);
          buf = buf.subarray(idx + rem);
          offset += idx + rem;

          this._handleClientPacket(sock, type, flags, body);
        }
        void parser;
        void offset;
      });
    });
  }

  _handleClientPacket(sock, type, flags, body) {
    if (type === PacketType.CONNECT) {
      // Parse protocol + flags + keepAlive + clientId + user + pass
      const protoLen = body.readUInt16BE(0);
      let off = 2 + protoLen + 1; // level
      const connFlags = body[off++];
      off += 2; // keepAlive
      const cidLen = body.readUInt16BE(off);
      off += 2 + cidLen;
      let user = '';
      let pass = '';
      if (connFlags & 0x80) {
        const uLen = body.readUInt16BE(off);
        off += 2;
        user = body.toString('utf8', off, off + uLen);
        off += uLen;
      }
      if (connFlags & 0x40) {
        const pLen = body.readUInt16BE(off);
        off += 2;
        pass = body.toString('utf8', off, off + pLen);
      }
      const rc = user === this.expectedUser && pass === this.expectedPass ? 0 : 4;
      sock.write(Buffer.from([PacketType.CONNACK << 4, 2, 0, rc]));
      return;
    }

    if (type === PacketType.PUBLISH) {
      const qos = (flags >> 1) & 0x03;
      const tLen = body.readUInt16BE(0);
      let off = 2;
      const topic = body.toString('utf8', off, off + tLen);
      off += tLen;
      let pid = 0;
      if (qos > 0) {
        pid = body.readUInt16BE(off);
        off += 2;
      }
      const payloadStr = body.subarray(off).toString('utf8');
      if (qos === 1) {
        sock.write(encodePuback(pid));
      }
      const env = JSON.parse(payloadStr);
      this.published.push({ topic, envelope: env });
      if (this.onPublish) {
        this.onPublish(topic, env, sock);
      }
      return;
    }

    if (type === PacketType.SUBSCRIBE) {
      const pid = body.readUInt16BE(0);
      let off = 2;
      const granted = [];
      while (off < body.length) {
        const tLen = body.readUInt16BE(off);
        off += 2;
        const topic = body.toString('utf8', off, off + tLen);
        off += tLen;
        const reqQos = body[off++];
        this.subscriptions.push(topic);
        granted.push(this.rejectSubTopics.has(topic) ? 0x80 : reqQos);
      }
      sock.write(Buffer.from([PacketType.SUBACK << 4, 2 + granted.length, (pid >> 8) & 0xff, pid & 0xff, ...granted]));
      return;
    }

    if (type === PacketType.UNSUBSCRIBE) {
      const pid = body.readUInt16BE(0);
      sock.write(Buffer.from([PacketType.UNSUBACK << 4, 2, (pid >> 8) & 0xff, pid & 0xff]));
      return;
    }

    if (type === PacketType.PINGREQ) {
      this.pings += 1;
      sock.write(Buffer.from([PacketType.PINGRESP << 4, 0]));
    }
  }

  sendToClients(topic, envelope, qos = 1) {
    const pkt = encodePublish({
      topic,
      payload: JSON.stringify(envelope),
      qos,
      packetId: 42,
    });
    for (const sock of this.sockets) {
      if (!sock.destroyed) sock.write(pkt);
    }
  }

  dropAllClients() {
    for (const sock of this.sockets) {
      sock.destroy();
    }
  }

  async start() {
    await new Promise((resolve) => this.server.listen(0, '127.0.0.1', resolve));
    return this.server.address().port;
  }

  async stop() {
    this.dropAllClients();
    await new Promise((resolve) => this.server.close(resolve));
  }
}

test('MQTT wire codec handles multi-byte remaining length and fragmented TCP chunks', () => {
  const bigPayload = 'x'.repeat(500);
  const pkt1 = encodePublish({ topic: 'bindu/in', payload: bigPayload, qos: 1, packetId: 7 });
  const pkt2 = encodePingreq();
  const combined = Buffer.concat([pkt1, pkt2]);

  const parser = new PacketStreamParser();
  const decoded = [];
  // Feed 3 bytes at a time to simulate arbitrary TCP fragmentation
  for (let i = 0; i < combined.length; i += 3) {
    decoded.push(...parser.push(combined.subarray(i, i + 3)));
  }

  assert.equal(decoded.length, 2);
  assert.equal(decoded[0].type, PacketType.PUBLISH);
  assert.equal(decoded[0].topic, 'bindu/in');
  assert.equal(decoded[0].packetId, 7);
  assert.equal(decoded[0].payload.toString('utf8'), bigPayload);
  assert.equal(decoded[1].type, PacketType.PINGREQ);
});

test('validateSubscribeTopic and topicMatches enforce Bindu 3-level contract', () => {
  assert.deepEqual(validateSubscribeTopic('WebCaseReply/+/+'), ['WebCaseReply', '+', '+']);
  assert.deepEqual(validateSubscribeTopic('WebCaseReply/defaultGroup/web-encaje-ia'), ['WebCaseReply', 'defaultGroup', 'web-encaje-ia']);

  assert.throws(() => validateSubscribeTopic('WebCaseReply/#'), BinduProtocolError);
  assert.throws(() => validateSubscribeTopic('WebCaseReply/defaultGroup'), BinduProtocolError);
  assert.throws(() => validateSubscribeTopic('WebCaseReply/a/b/c'), BinduProtocolError);
  assert.throws(() => validateSubscribeTopic('/defaultGroup/prod'), BinduProtocolError);
  assert.throws(() => validateSubscribeTopic(''), BinduProtocolError);

  assert.equal(topicMatches('WebCaseReply/+/+', 'WebCaseReply/defaultGroup/web-encaje-ia'), true);
  assert.equal(topicMatches('WebCaseReply/defaultGroup/+', 'WebCaseReply/other/web-encaje-ia'), false);
});

test('BinduClient TLS verification rejects untrusted CA and connects with trusted CA', async (t) => {
  const dir1 = fs.mkdtempSync(path.join(os.tmpdir(), 'bindu-tls-1-'));
  const dir2 = fs.mkdtempSync(path.join(os.tmpdir(), 'bindu-tls-2-'));
  t.after(() => {
    fs.rmSync(dir1, { recursive: true, force: true });
    fs.rmSync(dir2, { recursive: true, force: true });
  });

  const certs = generateTestCerts(dir1);
  const wrongCerts = generateTestCerts(dir2);
  const broker = new MockTLSBroker(certs);
  const port = await broker.start();
  t.after(() => broker.stop());

  // Untrusted CA must fail TLS handshake
  const badClient = new BinduClient({
    host: '127.0.0.1',
    port,
    caCert: wrongCerts.caCert,
    username: 'web-trybindu',
    password: 'secret-pass',
    autoReconnect: false,
  });
  await assert.rejects(() => badClient.connect());

  // Wrong password must fail CONNACK
  const badAuthClient = new BinduClient({
    host: '127.0.0.1',
    port,
    caCert: certs.caCert,
    username: 'web-trybindu',
    password: 'wrong-password',
    autoReconnect: false,
  });
  await assert.rejects(() => badAuthClient.connect(), /CONNACK rejected with code 4/);

  // Valid CA + credentials succeeds
  const client = new BinduClient({
    host: '127.0.0.1',
    port,
    caCert: certs.caCert,
    username: 'web-trybindu',
    password: 'secret-pass',
    autoReconnect: false,
  });
  await client.connect();
  assert.equal(client.isConnected, true);
  await client.disconnect();
  assert.equal(client.isConnected, false);
});

test('BinduClient publishEvent sends canonical SEPN envelope with $where and $correlation_id', async (t) => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'bindu-pub-'));
  t.after(() => fs.rmSync(dir, { recursive: true, force: true }));

  const certs = generateTestCerts(dir);
  const broker = new MockTLSBroker(certs);
  const port = await broker.start();
  t.after(() => broker.stop());

  const client = new BinduClient({
    host: '127.0.0.1',
    port,
    caCert: certs.caCert,
    username: 'web-trybindu',
    password: 'secret-pass',
    producer: 'web-bff-01',
    group: 'web',
    autoReconnect: false,
  });
  await client.connect();
  t.after(() => client.disconnect());

  const res = await client.publishEvent(
    'WebCase',
    { text: 'Cold room alert' },
    {
      correlationId: 'case-99',
      location: { lat: 40.4168, lon: -3.7038, alt: 650 },
    }
  );

  assert.equal(broker.published.length, 1);
  assert.equal(broker.published[0].topic, 'bindu/in');
  const env = broker.published[0].envelope;
  assert.equal(env.$id, res.id);
  assert.equal(env.$type, 'WebCase');
  assert.equal(env.$producer, 'web-bff-01');
  assert.equal(env.$group, 'web');
  assert.equal(env.$correlation_id, 'case-99');
  assert.deepEqual(env.$where, { lat: 40.4168, lon: -3.7038, alt: 650 });
  assert.deepEqual(env.fields, { text: 'Cold room alert' });
});

test('BinduClient requestReply isolates 10 concurrent visitors with out-of-order replies', async (t) => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'bindu-corr-'));
  t.after(() => fs.rmSync(dir, { recursive: true, force: true }));

  const certs = generateTestCerts(dir);
  const pendingRequests = [];
  const broker = new MockTLSBroker(certs, {
    onPublish: (_topic, env) => {
      pendingRequests.push(env);
      // Once all 10 requests arrive, deliver replies in reverse (out-of-order)
      if (pendingRequests.length === 10) {
        for (let i = pendingRequests.length - 1; i >= 0; i -= 1) {
          const reqEnv = pendingRequests[i];
          broker.sendToClients('WebCaseReply/defaultGroup/web-encaje-ia', {
            $id: `reply-${i}`,
            $type: 'WebCaseReply',
            $producer: 'web-encaje-ia',
            $group: 'defaultGroup',
            $when: new Date().toISOString(),
            $correlation_id: reqEnv.$correlation_id,
            fields: {
              case_id: reqEnv.fields.case_id,
              answer_for: reqEnv.fields.visitor,
            },
          });
        }
      }
    },
  });
  const port = await broker.start();
  t.after(() => broker.stop());

  const client = new BinduClient({
    host: '127.0.0.1',
    port,
    caCert: certs.caCert,
    username: 'web-trybindu',
    password: 'secret-pass',
    autoReconnect: false,
  });
  await client.connect();
  t.after(() => client.disconnect());

  const promises = [];
  for (let i = 0; i < 10; i += 1) {
    promises.push(
      client.requestReply(
        'WebCase',
        { visitor: `visitor-${i}` },
        'WebCaseReply',
        { correlationField: 'case_id', timeoutMs: 5000 }
      ).then((reply) => ({ visitor: `visitor-${i}`, reply }))
    );
  }

  const results = await Promise.all(promises);
  for (const r of results) {
    assert.equal(r.reply.fields.answer_for, r.visitor);
  }
  assert.equal(client._correlationWaiters.size, 0);
  await client.disconnect();
});

test('BinduClient requestReply cleans up waiter on timeout and rejects ACL-denied subscriptions', async (t) => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'bindu-acl-'));
  t.after(() => fs.rmSync(dir, { recursive: true, force: true }));

  const certs = generateTestCerts(dir);
  const broker = new MockTLSBroker(certs, {
    rejectSubTopics: new Set(['ForbiddenType/+/+']),
  });
  const port = await broker.start();
  t.after(() => broker.stop());

  const client = new BinduClient({
    host: '127.0.0.1',
    port,
    caCert: certs.caCert,
    username: 'web-trybindu',
    password: 'secret-pass',
    autoReconnect: false,
  });
  await client.connect();
  t.after(() => client.disconnect());

  await assert.rejects(
    () => client.subscribe('ForbiddenType/+/+', () => {}),
    (err) => err instanceof BinduProtocolError && err.code === 'ACL_DENIED'
  );

  await assert.rejects(
    () => client.requestReply('WebCase', { text: 'no reply' }, 'WebCaseReply', { timeoutMs: 80 }),
    BinduTimeoutError
  );
  assert.equal(client._correlationWaiters.size, 0);
});

test('BinduClient automatically reconnects and re-subscribes after broker drops connection', async (t) => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'bindu-reconn-'));
  t.after(() => fs.rmSync(dir, { recursive: true, force: true }));

  const certs = generateTestCerts(dir);
  const broker = new MockTLSBroker(certs);
  const port = await broker.start();
  t.after(() => broker.stop());

  const client = new BinduClient({
    host: '127.0.0.1',
    port,
    caCert: certs.caCert,
    username: 'web-trybindu',
    password: 'secret-pass',
    autoReconnect: true,
    reconnectMs: 50,
  });
  client.on('error', () => {});

  await client.connect();
  t.after(() => client.disconnect());

  const received = [];
  await client.subscribe('WebCaseReply/+/+', (env) => {
    received.push(env);
  });

  const reconnected = new Promise((resolve) => {
    let seenDisconnect = false;
    client.on('disconnected', () => { seenDisconnect = true; });
    client.on('connected', () => {
      if (seenDisconnect) resolve();
    });
  });

  broker.dropAllClients();
  await reconnected;
  // Give _resubscribeAll a tick to complete
  await new Promise((r) => setTimeout(r, 30));

  broker.sendToClients('WebCaseReply/defaultGroup/web-encaje-ia', {
    $id: 'after-reconn',
    $type: 'WebCaseReply',
    fields: { summary: 'recovered' },
  });

  await new Promise((r) => setTimeout(r, 50));
  assert.equal(received.length, 1);
  assert.equal(received[0].fields.summary, 'recovered');
});

test('BinduClient querySQL queries HTTPS REST endpoint with Basic Auth and CA trust', async (t) => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'bindu-sql-'));
  t.after(() => fs.rmSync(dir, { recursive: true, force: true }));

  const certs = generateTestCerts(dir);
  let gotAuth = '';
  let gotBody = null;

  const httpsSrv = https.createServer({ key: certs.serverKey, cert: certs.serverCert }, (req, res) => {
    gotAuth = req.headers.authorization || '';
    const chunks = [];
    req.on('data', (c) => chunks.push(c));
    req.on('end', () => {
      gotBody = JSON.parse(Buffer.concat(chunks).toString('utf8'));
      res.writeHead(200, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify({ success: true, details: { rows: [{ cnt: 3 }] } }));
    });
  });

  await new Promise((resolve) => httpsSrv.listen(0, '127.0.0.1', resolve));
  t.after(() => new Promise((resolve) => httpsSrv.close(resolve)));
  const sqlPort = httpsSrv.address().port;

  const client = new BinduClient({
    caCert: certs.caCert,
    username: 'web-trybindu',
    password: 'secret-pass',
    queryUrl: `https://127.0.0.1:${sqlPort}/api/v1/messages/sql`,
  });

  const resp = await client.querySQL('SELECT count(*) AS cnt FROM v_messages WHERE "$type"=?', ['WebCase']);
  assert.equal(resp.success, true);
  assert.equal(resp.details.rows[0].cnt, 3);
  assert.equal(gotAuth, `Basic ${Buffer.from('web-trybindu:secret-pass').toString('base64')}`);
  assert.deepEqual(gotBody, { sql: 'SELECT count(*) AS cnt FROM v_messages WHERE "$type"=?', args: ['WebCase'] });
});

test('BinduClient supports unsubscribe, QoS 0 publish, AbortSignal, and keepalive PINGREQ', async (t) => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'bindu-extra-'));
  t.after(() => fs.rmSync(dir, { recursive: true, force: true }));

  const certs = generateTestCerts(dir);
  const broker = new MockTLSBroker(certs);
  const port = await broker.start();
  t.after(() => broker.stop());

  const client = new BinduClient({
    host: '127.0.0.1',
    port,
    caCert: certs.caCert,
    username: 'web-trybindu',
    password: 'secret-pass',
    keepAliveSec: 1,
    autoReconnect: false,
  });
  await client.connect();
  t.after(() => client.disconnect());

  // QoS 0 publish
  const q0 = await client.publishEvent('WebCase', { text: 'qos0' }, { qos: 0 });
  assert.ok(q0.id);

  // Subscribe & unsubscribe removes handler and sends UNSUBSCRIBE when last handler removed
  const received = [];
  const unsub1 = await client.subscribe('Notify/+/+', (env) => received.push(env));
  await client.subscribe('Notify/+/+', (env) => received.push(env));
  broker.sendToClients('Notify/defaultGroup/sys', { $id: 'n1', $type: 'Notify', fields: {} });
  await new Promise((r) => setTimeout(r, 40));
  assert.equal(received.length, 2);

  await unsub1();
  assert.equal(client._subscriptions.has('Notify/+/+'), true);
  await client.unsubscribe('Notify/+/+');
  assert.equal(client._subscriptions.has('Notify/+/+'), false);

  // AbortSignal cancels requestReply and cleans up waiter
  const ac = new AbortController();
  setTimeout(() => ac.abort(), 30);
  await assert.rejects(
    () => client.requestReply('WebCase', { text: 'abort me' }, 'WebCaseReply', { signal: ac.signal, timeoutMs: 5000 }),
    (err) => err instanceof BinduProtocolError && err.code === 'ABORTED'
  );
  assert.equal(client._correlationWaiters.size, 0);

  // Keepalive PINGREQ fires
  await new Promise((r) => setTimeout(r, 1200));
  assert.ok(broker.pings >= 1);
});

test('BinduClient querySQL rejects missing queryUrl and HTTP error statuses', async (t) => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'bindu-sql-err-'));
  t.after(() => fs.rmSync(dir, { recursive: true, force: true }));

  const certs = generateTestCerts(dir);
  const httpsSrv = https.createServer({ key: certs.serverKey, cert: certs.serverCert }, (_req, res) => {
    res.writeHead(400, { 'Content-Type': 'application/json' });
    res.end(JSON.stringify({ error: 'read-only violation' }));
  });
  await new Promise((resolve) => httpsSrv.listen(0, '127.0.0.1', resolve));
  t.after(() => new Promise((resolve) => httpsSrv.close(resolve)));

  const noUrlClient = new BinduClient({ caCert: certs.caCert });
  await assert.rejects(
    () => noUrlClient.querySQL('SELECT 1'),
    (err) => err instanceof BinduProtocolError && err.code === 'NO_QUERY_URL'
  );

  const client = new BinduClient({
    caCert: certs.caCert,
    queryUrl: `https://127.0.0.1:${httpsSrv.address().port}/api/v1/messages/sql`,
  });
  await assert.rejects(
    () => client.querySQL('DELETE FROM v_messages'),
    (err) => err instanceof BinduProtocolError && err.code === 'SQL_HTTP_ERROR'
  );
});
