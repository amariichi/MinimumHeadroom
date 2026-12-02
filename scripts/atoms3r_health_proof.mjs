import { createHmac, randomBytes, timingSafeEqual } from 'node:crypto';
import { lookup } from 'node:dns/promises';
import { isIPv4 } from 'node:net';

// Shared with Python and firmware. UTF-8, LF separators, including final LF.
// Nonce: 32 random bytes as lowercase hex. Identity: 1–128 printable ASCII.
export function healthProofMessage(nonce, deviceId, ip) {
  if (!/^[0-9a-f]{64}$/.test(nonce) || !validDeviceId(deviceId) || !isIPv4(ip)) {
    throw new Error('Invalid health proof fields');
  }
  return `minimum-headroom-health-proof-v1\n${nonce}\n${deviceId}\n${ip}\n`;
}

function validDeviceId(value) {
  return typeof value === 'string' && /^[\x20-\x7e]{1,128}$/.test(value);
}

export async function pinDeviceUrl(value) {
  const url = new URL(value);
  if (!['http:', 'https:'].includes(url.protocol) || url.username || url.password) {
    throw new Error('Device endpoint must be an HTTP(S) URL without userinfo');
  }
  const ip = isIPv4(url.hostname) ? url.hostname : (await lookup(url.hostname, { family: 4 })).address;
  if (!isIPv4(ip)) throw new Error('Device endpoint requires IPv4');
  url.hostname = ip;
  url.search = '';
  url.hash = '';
  return url;
}

export async function probeDeviceHealth(value, {
  token = '', deviceId, timeoutMs = 3000
} = {}) {
  const url = await pinDeviceUrl(value);
  url.pathname = '/health';
  const nonce = randomBytes(32).toString('hex');
  if (token) {
    if (!validDeviceId(deviceId)) throw new Error('A device ID is required for authenticated device requests');
    url.searchParams.set('proof_version', '1');
    url.searchParams.set('proof_nonce', nonce);
  }
  const response = await fetch(url, { redirect: 'error', signal: AbortSignal.timeout(timeoutMs) });
  if (!response.ok) throw new Error(`Device health status=${response.status}`);
  const reader = response.body.getReader();
  let length = 0;
  const chunks = [];
  try {
    while (true) {
      const { done, value: chunk } = await reader.read();
      if (done) break;
      length += chunk.length;
      if (length > 16384) throw new Error('Device health response is too large');
      chunks.push(chunk);
    }
  } finally {
    await reader.cancel().catch(() => {});
  }
  const health = JSON.parse(Buffer.concat(chunks).toString('utf8'));
  if (health?.ok !== true || health.service !== 'atoms3r-headroom'
    || (deviceId && health.device_id !== deviceId)) throw new Error('Device health identity mismatch');
  if (token) {
    const proof = health.health_proof;
    const fail = () => { throw new Error('Device health proof missing or invalid; update AtomS3R firmware and check device ID/token'); };
    if (!proof || proof.version !== 1 || proof.nonce !== nonce || proof.device_id !== deviceId
      || proof.ip !== url.hostname || typeof proof.hmac_sha256 !== 'string'
      || !/^[0-9a-f]{64}$/.test(proof.hmac_sha256)) fail();
    const expected = createHmac('sha256', token).update(healthProofMessage(nonce, deviceId, url.hostname)).digest();
    if (!timingSafeEqual(expected, Buffer.from(proof.hmac_sha256, 'hex'))) fail();
  }
  url.search = '';
  url.pathname = '/';
  return { health, baseUrl: url.toString() };
}

// The only device-secret-bearing request boundary. Re-prove every request,
// including initial startup, cached addresses and retries, then use the same IP.
export async function authenticatedDeviceFetch(value, options, { token = '', deviceId, timeoutMs } = {}) {
  let url = new URL(value);
  if (token) {
    const { baseUrl } = await probeDeviceHealth(value, { token, deviceId, timeoutMs });
    const pinned = new URL(baseUrl);
    pinned.pathname = url.pathname;
    url = pinned;
  }
  const headers = new Headers(options?.headers);
  if (token) headers.set('x-headroom-auth', token);
  return fetch(url, { ...options, headers, redirect: 'error' });
}
