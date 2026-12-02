import assert from 'node:assert/strict';
import { createHash, createHmac } from 'node:crypto';
import { execFileSync, spawn } from 'node:child_process';
import { once } from 'node:events';
import { mkdir, mkdtemp, rm } from 'node:fs/promises';
import http from 'node:http';
import { join } from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';
import { authenticatedDeviceFetch, healthProofMessage, probeDeviceHealth } from '../../scripts/atoms3r_health_proof.mjs';

const token = 'proof-test-key';
const deviceId = 'atom-headroom-m12';
function health(nonce, ip = '127.0.0.1', key = token, id = deviceId) {
  return { ok: true, service: 'atoms3r-headroom', device_id: id,
    health_proof: { version: 1, nonce, device_id: id, ip,
      hmac_sha256: createHmac('sha256', key).update(healthProofMessage(nonce, id, ip)).digest('hex') } };
}
async function serve(t, handler, ip = '127.0.0.1') {
  const server = http.createServer(handler);
  server.listen(0, ip);
  await once(server, 'listening');
  t.after(() => { server.closeAllConnections(); server.close(); });
  return `http://${ip}:${server.address().port}`;
}
async function waitFor(predicate) {
  const until = Date.now() + 5000;
  while (!predicate()) {
    if (Date.now() >= until) throw new Error('Timed out waiting for synthetic bridge');
    await new Promise(resolve => setTimeout(resolve, 10));
  }
}

test('v1 deterministic UTF-8 HMAC vector shared with Python and firmware', () => {
  const message = healthProofMessage('0123456789abcdef'.repeat(4), deviceId, '192.0.2.55');
  assert.equal(createHmac('sha256', token).update(message).digest('hex'),
    'cfbcb408c80e747e8bbb8ee7f38522c079dbbfa8faede87a3a2ab4ddb81be257');
  for (const id of ['', 'line\nbreak', 'x'.repeat(129), '日本語']) {
    assert.throws(() => healthProofMessage('0'.repeat(64), id, '192.0.2.55'));
  }
});

test('firmware helper passes exact vector bytes to bundled HMAC API', async t => {
  const root = fileURLToPath(new URL('../..', import.meta.url));
  const local = join(root, '.agent/local');
  await mkdir(local, { recursive: true });
  const temp = await mkdtemp(join(local, 'health-proof-native-'));
  t.after(() => rm(temp, { recursive: true, force: true }));
  const fixture = join(root, 'test/fixtures/atoms3r-health-proof');
  const binary = join(temp, 'proof');
  execFileSync('c++', ['-std=c++17', '-Wall', '-Wextra', '-Werror', '-I', fixture,
    '-I', join(root, 'firmware/atoms3r-headroom/src'), join(fixture, 'proof.cpp'), '-o', binary]);
  assert.equal(execFileSync(binary, { encoding: 'utf8' }),
    'cfbcb408c80e747e8bbb8ee7f38522c079dbbfa8faede87a3a2ab4ddb81be257');
});

test('unverified candidates, malformed and replayed proofs receive no secret', async t => {
  let mode = '';
  const seen = [];
  const url = await serve(t, (req, res) => {
    seen.push({ url: req.url, headers: req.headers, method: req.method });
    const nonce = new URL(req.url, 'http://localhost').searchParams.get('proof_nonce');
    let body = health(nonce);
    if (mode === 'missing') delete body.health_proof;
    if (mode === 'key') body = health(nonce, '127.0.0.1', 'wrong-key');
    if (mode === 'identity') body = health(nonce, '127.0.0.1', token, 'other-device');
    if (mode === 'address') body = health(nonce, '127.0.0.2');
    if (mode === 'stale') body = health('0'.repeat(64));
    if (mode === 'version') body.health_proof.version = '1';
    if (mode === 'malformed') body.health_proof.hmac_sha256 = 'f'.repeat(65);
    res.setHeader('content-type', 'application/json'); res.end(JSON.stringify(body));
  });
  for (mode of ['missing', 'key', 'identity', 'address', 'stale', 'version', 'malformed']) {
    await assert.rejects(authenticatedDeviceFetch(`${url}/api/headroom/audio`, { method: 'POST', body: 'audio' }, { token, deviceId }));
  }
  assert.equal(seen.length, 7);
  assert.ok(seen.every(req => req.method === 'GET' && !req.headers.authorization && !req.headers['x-headroom-auth'] && !req.url.includes(token)));
  assert.equal(new Set(seen.map(req => new URL(req.url, url).searchParams.get('proof_nonce'))).size, 7);
});

test('a challenge relayed to a genuine device at another IP cannot authenticate the relay', async t => {
  const genuine = await serve(t, (req, res) => {
    assert.equal(req.headers['x-headroom-auth'], undefined);
    res.end(JSON.stringify(health(new URL(req.url, 'http://localhost').searchParams.get('proof_nonce'), '127.0.0.2')));
  }, '127.0.0.2');
  let secretRequests = 0;
  const relay = await serve(t, async (req, res) => {
    if (req.headers['x-headroom-auth']) secretRequests++;
    res.end(await (await fetch(genuine + req.url)).text());
  });
  await assert.rejects(authenticatedDeviceFetch(`${relay}/api/headroom/payload`, { method: 'POST' }, { token, deviceId }), /proof/);
  assert.equal(secretRequests, 0);
});

test('health redirects and authenticated redirects are never followed; legitimate proof pins DNS', async t => {
  let targetRequests = 0;
  const target = await serve(t, (req, res) => { targetRequests++; res.end('bad'); });
  let mode = 'health-redirect';
  const requests = [];
  const base = await serve(t, (req, res) => {
    requests.push(req);
    if (mode === 'health-redirect' || req.method === 'POST') {
      res.writeHead(307, { location: target }); res.end(); return;
    }
    res.end(JSON.stringify(health(new URL(req.url, base).searchParams.get('proof_nonce'))));
  });
  const named = base.replace('127.0.0.1', 'localhost');
  await assert.rejects(probeDeviceHealth(named, { token, deviceId }));
  mode = 'post-redirect';
  assert.equal((await probeDeviceHealth(named, { token, deviceId })).baseUrl, `${base}/`);
  await assert.rejects(authenticatedDeviceFetch(`${named}/api/headroom/volume`, { method: 'POST' }, { token, deviceId }));
  assert.equal(targetRequests, 0);
  assert.equal(requests.at(-1).headers['x-headroom-auth'], token);
  assert.match(requests.at(-1).headers.host, /^127\.0\.0\.1:/);
});

test('tokenless legacy health remains usable and keyed unsafe authorities are rejected', async t => {
  let calls = 0;
  const base = await serve(t, (req, res) => {
    calls++;
    assert.equal(req.headers['x-headroom-auth'], undefined);
    assert.equal(new URL(req.url, base).search, '');
    res.end(JSON.stringify({ ok: true, service: 'atoms3r-headroom', device_id: deviceId }));
  });
  assert.equal((await probeDeviceHealth(base, { deviceId })).baseUrl, base + '/');
  for (const url of [base.replace('http://', 'http://user:password@'), base.replace('http:', 'ftp:')]) {
    await assert.rejects(authenticatedDeviceFetch(url, { method: 'POST' }, { token, deviceId }));
  }
  assert.equal(calls, 1);
});

test('actual bridge gates initial and subsequent payload/audio/volume sends', async t => {
  for (const proofMode of ['missing', 'valid', 'removed-after-startup']) {
    let current = proofMode === 'missing' ? 'missing' : 'valid';
    const posts = [];
    let probes = 0;
    const base = await serve(t, (req, res) => {
      if (req.method === 'GET') {
        probes++;
        assert.equal(req.headers['x-headroom-auth'], undefined);
        const body = health(new URL(req.url, base).searchParams.get('proof_nonce'));
        if (current === 'missing') delete body.health_proof;
        res.end(JSON.stringify(body)); return;
      }
      posts.push({ path: req.url, token: req.headers['x-headroom-auth'] });
      req.resume();
      res.end(JSON.stringify({ ok: true, speaker_volume: 100 }));
    });
    const face = http.createServer();
    let peer;
    face.on('upgrade', (req, socket) => {
      peer = socket;
      const accept = createHash('sha1').update(req.headers['sec-websocket-key'] + '258EAFA5-E914-47DA-95CA-C5AB0DC85B11').digest('base64');
      socket.write(`HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: ${accept}\r\nSec-WebSocket-Protocol: mh-atom-http-bridge-v1\r\n\r\n`);
    });
    face.listen(0, '127.0.0.1'); await once(face, 'listening');
    const child = spawn(process.execPath, ['scripts/atoms3r-http-bridge.mjs'], {
      cwd: new URL('../..', import.meta.url),
      env: { PATH: process.env.PATH, ATOM_HEADROOM_URL: base, ATOM_HEADROOM_DEVICE_ID: deviceId,
        ATOM_HEADROOM_AUTH_TOKEN: token, MH_FACE_AUTH_TOKEN: 'synthetic-face-token',
        FACE_WS_URL: `ws://127.0.0.1:${face.address().port}/ws`, ATOM_HEADROOM_DISCOVERY: '0',
        ATOM_HEADROOM_HEALTH_HEARTBEAT_MS: '60000' }, stdio: ['ignore', 'pipe', 'pipe']
    });
    let output = '';
    child.stdout.on('data', chunk => { output += chunk; }); child.stderr.on('data', chunk => { output += chunk; });
    try {
      await waitFor(() => output.includes('connected to face-app websocket'));
      // Heartbeat on websocket-open must finish before removing the proof.
      if (proofMode !== 'missing') await waitFor(() => probes >= 2);
      if (proofMode === 'removed-after-startup') current = 'missing';
      const messages = [ { type: 'event', name: 'test' },
        { type: 'tts_audio', audio_base64: 'YWJj', audio_endpoint: 'atom' },
        { type: 'atom_volume_set', request_id: 'vol', device_id: deviceId, volume: 100 } ];
      for (const message of messages) {
        const data = Buffer.from(JSON.stringify(message));
        const prefix = data.length < 126 ? Buffer.from([0x81, data.length]) : Buffer.from([0x81, 126, data.length >> 8, data.length & 255]);
        peer.write(Buffer.concat([prefix, data]));
      }
      if (proofMode === 'valid') {
        await waitFor(() => posts.length === 3);
        assert.deepEqual(posts.map(post => post.path).sort(), ['/api/headroom/audio', '/api/headroom/payload', '/api/headroom/volume']);
        assert.ok(posts.every(post => post.token === token));
      } else {
        await waitFor(() => (output.match(/Device health proof missing or invalid/g) ?? []).length >= (proofMode === 'missing' ? 4 : 3));
        assert.equal(posts.length, 0);
      }
    } finally {
      child.kill('SIGTERM'); await once(child, 'exit'); peer?.destroy();
      await new Promise(resolve => face.close(resolve));
    }
  }
});

test('actual bridge follows configured hostname changes with subnet discovery disabled', async t => {
  const requests = [];
  function device(ip) {
    return http.createServer((req, res) => {
      requests.push({ ip, method: req.method, path: req.url, headers: req.headers });
      req.resume();
      if (req.method === 'GET') {
        assert.equal(req.headers['x-headroom-auth'], undefined);
        assert.equal(req.headers.authorization, undefined);
        assert.equal(req.url.includes(token), false);
        const nonce = new URL(req.url, 'http://localhost').searchParams.get('proof_nonce');
        res.end(JSON.stringify(health(nonce, ip)));
      } else {
        assert.equal(req.headers['x-headroom-auth'], token);
        assert.equal(req.headers.host, `${ip}:${first.address().port}`);
        res.end(JSON.stringify({ ok: true, speaker_volume: 100 }));
      }
    });
  }
  const first = device('127.0.0.1');
  first.listen(0, '127.0.0.1'); await once(first, 'listening');
  t.after(() => { first.closeAllConnections(); first.close(); });
  // A DNS change preserves the configured port while changing its IPv4 target.
  const second = device('127.0.0.2');
  second.listen(first.address().port, '127.0.0.2'); await once(second, 'listening');
  t.after(() => { second.closeAllConnections(); second.close(); });

  const face = http.createServer();
  let peer;
  face.on('upgrade', (req, socket) => {
    peer = socket;
    const accept = createHash('sha1').update(req.headers['sec-websocket-key'] + '258EAFA5-E914-47DA-95CA-C5AB0DC85B11').digest('base64');
    socket.write(`HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: ${accept}\r\nSec-WebSocket-Protocol: mh-atom-http-bridge-v1\r\n\r\n`);
  });
  face.listen(0, '127.0.0.1'); await once(face, 'listening');
  t.after(() => { peer?.destroy(); face.close(); });

  // Isolate the fake DNS mapping to this child; no hosts file or DNS service is
  // changed. Every real HTTP connection still reaches a numeric loopback IP.
  const preload = `
    import dns from 'node:dns/promises';
    import { syncBuiltinESMExports } from 'node:module';
    let address = '127.0.0.1';
    dns.lookup = async (hostname) => {
      if (hostname !== 'roaming-atom.test') throw new Error('Unexpected synthetic DNS lookup');
      return { address, family: 4 };
    };
    syncBuiltinESMExports();
    process.on('message', (message) => {
      if (message?.testDeviceIp !== '127.0.0.2') return;
      address = message.testDeviceIp;
      process.send({ testDeviceIp: address });
    });
  `;
  const child = spawn(process.execPath, ['--import', `data:text/javascript,${encodeURIComponent(preload)}`, 'scripts/atoms3r-http-bridge.mjs'], {
    cwd: new URL('../..', import.meta.url),
    env: { PATH: process.env.PATH,
      ATOM_HEADROOM_URL: `http://roaming-atom.test:${first.address().port}`,
      ATOM_HEADROOM_DEVICE_ID: deviceId, ATOM_HEADROOM_AUTH_TOKEN: token,
      MH_FACE_AUTH_TOKEN: 'synthetic-face-token', FACE_WS_URL: `ws://127.0.0.1:${face.address().port}/ws`,
      ATOM_HEADROOM_DISCOVERY: '0', ATOM_HEADROOM_HEALTH_HEARTBEAT_MS: '60000' },
    stdio: ['ignore', 'pipe', 'pipe', 'ipc']
  });
  let output = '';
  child.stdout.on('data', chunk => { output += chunk; });
  child.stderr.on('data', chunk => { output += chunk; });
  const send = message => {
    const data = Buffer.from(JSON.stringify(message));
    const prefix = data.length < 126 ? Buffer.from([0x81, data.length]) : Buffer.from([0x81, 126, data.length >> 8, data.length & 255]);
    peer.write(Buffer.concat([prefix, data]));
  };
  try {
    await waitFor(() => output.includes('connected to face-app websocket'));
    await waitFor(() => requests.filter(req => req.method === 'GET').length >= 2);
    send({ type: 'event', name: 'before_dns_change' });
    await waitFor(() => requests.some(req => req.method === 'POST'));
    assert.equal(requests.find(req => req.method === 'POST').ip, '127.0.0.1');

    const moved = once(child, 'message');
    child.send({ testDeviceIp: '127.0.0.2' });
    assert.deepEqual((await moved)[0], { testDeviceIp: '127.0.0.2' });
    send({ type: 'event', name: 'after_dns_change' });
    send({ type: 'tts_audio', audio_base64: 'YWJj', audio_endpoint: 'atom' });
    send({ type: 'atom_volume_set', request_id: 'roaming-volume', device_id: deviceId, volume: 100 });
    await waitFor(() => requests.filter(req => req.method === 'POST').length === 4);
    const laterPosts = requests.filter(req => req.method === 'POST').slice(1);
    assert.deepEqual(laterPosts.map(req => req.path).sort(), ['/api/headroom/audio', '/api/headroom/payload', '/api/headroom/volume']);
    assert.ok(laterPosts.every(req => req.ip === '127.0.0.2'));
    const secondProofs = requests.filter(req => req.ip === '127.0.0.2' && req.method === 'GET');
    assert.ok(secondProofs.length >= 3);
    assert.equal(new Set(secondProofs.map(req => new URL(req.path, 'http://localhost').searchParams.get('proof_nonce'))).size, secondProofs.length);
    assert.equal(output.includes('discovering Atom'), false);
  } finally {
    child.kill('SIGTERM'); await once(child, 'exit');
  }
});
