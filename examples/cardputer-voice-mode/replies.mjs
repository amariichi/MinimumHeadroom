// Runs on the PC and streams one Ogg Opus logical stream per spoken reply.
import { spawn } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { homedir } from 'node:os';
import { hostConfig } from './host-config.mjs';
import { parseEnv } from 'node:util';

if (process.stdout.isTTY) throw new Error('Audio output requires a pipe.');
const token =
  process.env.MH_FACE_AUTH_TOKEN ||
  parseEnv(
    readFileSync(process.env.MH_FACE_ENV_FILE || homedir() + '/.config/minimum-headroom.env', 'utf8'),
  ).MH_FACE_AUTH_TOKEN;
if (!token) throw new Error('Minimum Headroom の認証設定が見つかりません。');

const origin = hostConfig().faceUrl;
const agent = '__operator__';
const mode = process.argv[2] || 'operator';
if (!['operator', 'claude', 'agy'].includes(mode)) throw new Error('Unknown Cardputer agent');
if (process.env.SSH_CONNECTION?.split(' ')[0] !== hostConfig().peer)
  throw new Error('Paired handheld SSH login required.');
const privateSessions = new Set(['cardputer-claude', 'cardputer-agy']);
let socket;
const output = process.stdout;
let current;
const pending = [];
const seen = new Set();

function stop(code, message) {
  if (message) console.error(message);
  current?.abort();
  process.exit(code);
}

async function play(message, signal) {
  let bytes;
  if (message.type === 'tts_audio') {
    bytes = Buffer.from(message.audio_base64, 'base64');
  } else {
    if (!/^\/api\/tts\/audio\/[a-f0-9-]+\.(mp3|wav)$/i.test(message.url)) {
      throw new Error('音声ファイルの場所を確認できません。');
    }
    const response = await fetch(origin + message.url, {
      headers: { Authorization: 'Bearer ' + token },
      redirect: 'error',
      signal: AbortSignal.any([signal, AbortSignal.timeout(5000)]),
    });
    if (!response.ok) throw new Error('音声の取得に失敗しました (HTTP ' + response.status + ')。');
    bytes = Buffer.from(await response.arrayBuffer());
  }
  signal.throwIfAborted();
  const format = message.mime_type === 'audio/mpeg' ? 'mp3' : 'wav';
  await new Promise((resolve, reject) => {
    const encoding = [
      '-c:a',
      'libopus',
      '-application',
      'voip',
      '-b:a',
      '24k',
      '-vbr',
      'off',
      '-page_duration',
      '60000',
      '-flush_packets',
      '1',
      '-f',
      'opus',
    ];
    const decoder = spawn(
      'ffmpeg',
      [
        '-nostdin',
        '-hide_banner',
        '-loglevel',
        'error',
        '-re',
        '-protocol_whitelist',
        'pipe',
        '-f',
        format,
        '-i',
        'pipe:0',
        '-ar',
        '24000',
        '-ac',
        '1',
        ...encoding,
        'pipe:1',
      ],
      {
        signal,
        stdio: ['pipe', 'pipe', 'inherit'],
      },
    );
    // Aborting ffmpeg sends SIGTERM. Wait for close so its last Ogg page
    // cannot be interleaved with the beginning of the next reply.
    decoder.on('error', (error) => {
      if (error.name !== 'AbortError') reject(error);
    });
    decoder.on('close', (code) =>
      code === 0 ? resolve() : reject(new Error('音声の変換が終了しました (' + code + ')。')),
    );
    decoder.stdin.on('error', () => {}); // An interrupted decoder closes its input.
    decoder.stdout.pipe(output, { end: false });
    decoder.stdin.end(bytes);
  });
}

async function drain() {
  if (current) return;
  while (pending.length) {
    const item = pending.shift();
    const controller = new AbortController();
    current = controller;
    controller.key = item.key;
    try {
      await play(item.message, controller.signal);
    } catch (error) {
      if (!controller.signal.aborted) console.error(error.message);
    } finally {
      current = undefined;
    }
  }
}

function connect() {
  const url = new URL('/ws', origin);
  url.protocol = url.protocol === 'https:' ? 'wss:' : 'ws:';
  url.searchParams.set('auth_token', token);
  socket = new WebSocket(url);
  socket.onopen = () => {
    console.error('読み上げを受信中です。終了は Ctrl+C。');
  };
  socket.onmessage = ({ data }) => {
    if (typeof data !== 'string') return;
    const m = JSON.parse(data);
    if (m.agent_id !== agent || (m.audio_endpoint && m.audio_endpoint !== 'browser')) return;
    if (mode === 'operator' ? privateSessions.has(m.session_id) : m.session_id !== 'cardputer-' + mode)
      return;
    const key = JSON.stringify([m.session_id, m.generation, m.utterance_id]);
    if (
      m.type === 'tts_state' &&
      (m.phase === 'interrupt_requested' || (m.phase === 'play_stop' && m.reason === 'interrupted'))
    ) {
      if (current?.key === key) current.abort();
      const index = pending.findIndex((item) => item.key === key);
      if (index !== -1) pending.splice(index, 1);
      seen.add(key);
    } else if ((m.type === 'tts_audio_ref' || m.type === 'tts_audio') && !seen.has(key)) {
      seen.add(key);
      if (pending.length >= 12) pending.shift();
      pending.push({ key, message: m });
      void drain();
    }
    if (seen.size > 128) seen.delete(seen.values().next().value);
  };
  socket.onerror = () => stop(1, 'Minimum Headroom に接続できません。');
  socket.onclose = () => stop(1, 'Minimum Headroom との接続が終了しました。');
}

process.on('SIGINT', () => stop(0));
process.on('SIGTERM', () => stop(0));
output.on('error', () => stop(1));
connect();
