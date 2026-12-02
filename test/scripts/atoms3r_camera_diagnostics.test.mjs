import assert from 'node:assert/strict';
import { createHmac } from 'node:crypto';
import { spawnSync } from 'node:child_process';
import { once } from 'node:events';
import { mkdtemp, rm } from 'node:fs/promises';
import http from 'node:http';
import os from 'node:os';
import path from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';
import { authenticatedDeviceFetch, healthProofMessage } from '../../scripts/atoms3r_health_proof.mjs';

test('M12 diagnostic routes authenticate before hardware access and bound test tones', async t => {
  const root = fileURLToPath(new URL('../..', import.meta.url));
  const fixtures = path.join(root, 'test/fixtures/atoms3r-camera');
  const firmware = path.join(root, 'firmware/atoms3r-headroom/src');
  const directory = await mkdtemp(path.join(os.tmpdir(), 'mh-camera-test-'));
  t.after(() => rm(directory, { recursive: true, force: true }));
  const binary = path.join(directory, 'camera-test');
  const compiled = spawnSync('g++', ['-std=c++17', '-Wall', '-Wextra', '-Werror',
    '-DHEADROOM_M12', '-I', fixtures, '-I', firmware, path.join(fixtures, 'harness.cpp'),
    path.join(firmware, 'headroom_camera.cpp'), '-o', binary],
  { encoding: 'utf8', timeout: 30_000 });
  assert.equal(compiled.error, undefined);
  assert.equal(compiled.status, 0, compiled.stderr);
  const result = spawnSync(binary, [], { encoding: 'utf8', timeout: 5000 });
  assert.equal(result.error, undefined);
  assert.equal(result.status, 0, result.stderr);
  assert.match(result.stdout, /camera diagnostic security controls passed/);
});

test('PC diagnostic POST proves the recipient and sends form fields with the configured key', async t => {
  const token = 'diagnostic-pc-test-key';
  const deviceId = 'atom-headroom-m12';
  let proofs = 0;
  let changes = 0;
  const server = http.createServer(async (request, response) => {
    const url = new URL(request.url, 'http://127.0.0.1');
    if (url.pathname === '/health') {
      assert.equal(request.headers['x-headroom-auth'], undefined);
      const nonce = url.searchParams.get('proof_nonce');
      assert.match(nonce, /^[0-9a-f]{64}$/);
      ++proofs;
      response.end(JSON.stringify({ ok: true, service: 'atoms3r-headroom', device_id: deviceId,
        health_proof: { version: 1, nonce, device_id: deviceId, ip: '127.0.0.1',
          hmac_sha256: createHmac('sha256', token)
            .update(healthProofMessage(nonce, deviceId, '127.0.0.1')).digest('hex') } }));
      return;
    }
    assert.equal(request.method, 'POST');
    assert.equal(request.headers['x-headroom-auth'], token);
    assert.equal(url.search, '');
    assert.match(request.headers['content-type'], /^application\/x-www-form-urlencoded/);
    const chunks = [];
    for await (const chunk of request) chunks.push(chunk);
    const args = new URLSearchParams(Buffer.concat(chunks).toString());
    if (url.pathname === '/camera/tune') assert.equal(args.get('hmirror'), '1');
    else {
      assert.equal(url.pathname, '/audiotest');
      assert.deepEqual(Object.fromEntries(args), { vol: '80', freq: '880', ms: '200' });
    }
    ++changes;
    response.end('{"ok":true}');
  });
  server.listen(0, '127.0.0.1');
  await once(server, 'listening');
  t.after(() => { server.closeAllConnections(); server.close(); });
  const endpoint = `http://127.0.0.1:${server.address().port}/snapshot`;
  for (const [route, fields] of [['/camera/tune', { hmirror: '1' }],
    ['/audiotest', { vol: '80', freq: '880', ms: '200' }]]) {
    const result = await authenticatedDeviceFetch(new URL(route, endpoint), {
      method: 'POST', body: new URLSearchParams(fields), signal: AbortSignal.timeout(3000),
    }, { token, deviceId });
    assert.equal(result.status, 200);
  }
  assert.equal(proofs, 2);
  assert.equal(changes, 2);
});
