'use strict';

/**
 * Example Zero-Dependency Node.js Backend-for-Frontend (BFF) for Public Web Apps.
 *
 * - Keeps ONE authenticated MQTTS connection to Bindu Root using an 'application' user.
 * - Never exposes Bindu MQTT credentials, ports, or ca.crt to browser visitors.
 * - Isolates each visitor's WebCaseReply strictly by case_id / $correlation_id.
 */

const fs = require('fs');
const http = require('http');
const { BinduClient, BinduTimeoutError } = require('../index');

const BINDU_HOST = process.env.BINDU_HOST || '127.0.0.1';
const BINDU_MQTTS_PORT = Number(process.env.BINDU_MQTTS_PORT || 8883);
const BINDU_CA_PATH = process.env.BINDU_CA_PATH || './ca.crt';
const BINDU_USER = process.env.BINDU_USER || 'web-trybindu';
const BINDU_PASS = process.env.BINDU_PASS || '';
const HTTP_PORT = Number(process.env.PORT || 3000);

async function main() {
  const bindu = new BinduClient({
    host: BINDU_HOST,
    port: BINDU_MQTTS_PORT,
    caCert: fs.readFileSync(BINDU_CA_PATH),
    username: BINDU_USER,
    password: BINDU_PASS,
    producer: BINDU_USER,
    group: 'defaultGroup',
  });

  bindu.on('error', (err) => {
    console.error('[bindu] error:', err.message);
  });

  await bindu.connect();
  console.log(`[bindu] connected over MQTTS to ${BINDU_HOST}:${BINDU_MQTTS_PORT}`);

  const server = http.createServer(async (req, res) => {
    if (req.method === 'POST' && req.url === '/api/case') {
      const chunks = [];
      for await (const chunk of req) chunks.push(chunk);
      let body;
      try {
        body = JSON.parse(Buffer.concat(chunks).toString('utf8'));
      } catch {
        res.writeHead(400, { 'Content-Type': 'application/json' });
        res.end(JSON.stringify({ error: 'Invalid JSON body' }));
        return;
      }

      try {
        // Each HTTP request gets an isolated correlationId/case_id.
        // Only the reply matching this request's case_id is returned to this visitor.
        const reply = await bindu.requestReply(
          'WebCase',
          { text: String(body.text || ''), source: 'public-web' },
          'WebCaseReply',
          {
            correlationField: 'case_id',
            timeoutMs: 45000,
          }
        );

        res.writeHead(200, { 'Content-Type': 'application/json' });
        res.end(JSON.stringify({
          case_id: reply.$correlation_id || reply.fields?.case_id,
          reply: reply.fields,
        }));
      } catch (err) {
        const status = err instanceof BinduTimeoutError ? 504 : 502;
        res.writeHead(status, { 'Content-Type': 'application/json' });
        res.end(JSON.stringify({ error: err.message }));
      }
      return;
    }

    res.writeHead(404, { 'Content-Type': 'application/json' });
    res.end(JSON.stringify({ error: 'Not found' }));
  });

  server.listen(HTTP_PORT, () => {
    console.log(`[bff] listening on http://127.0.0.1:${HTTP_PORT}`);
  });

  const shutdown = async () => {
    server.close();
    await bindu.disconnect();
    process.exit(0);
  };
  process.on('SIGINT', shutdown);
  process.on('SIGTERM', shutdown);
}

if (require.main === module) {
  main().catch((err) => {
    console.error(err);
    process.exit(1);
  });
}
