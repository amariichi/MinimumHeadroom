// Started by Cardputer over its outbound Tailscale SSH connection.
import { execFileSync } from 'node:child_process';
import { unlinkSync } from 'node:fs';
import { createServer } from 'node:net';
import { isCameraCommand, MAX_LINE, savePhoto } from './photo.mjs';
import { insertDraft, draftController, readDraftTarget, transcribe } from './draft.mjs';

import { hostConfig, locateClient } from './host-config.mjs';
const socketPath = '/run/user/' + process.getuid() + '/mh-cardputer-ptt.sock';
const tmux = (args) => execFileSync('tmux', args, { encoding: 'utf8', timeout: 2000 });
const show = (target, message) => {
  tmux(['display-message', '-c', target.client, '-t', target.view, '-d', '1400', message]);
};

function attached(peer, pid, pane, epoch) {
  try {
    return locateClient(peer, pid, pane, epoch);
  } catch {
    return null; // tmux or the SSH process may exit between these reads.
  }
}

export function decodeAudio(data, codec) {
  if (codec !== 'opus' || typeof data !== 'string' || data.length > 144000)
    throw new Error('Invalid Opus recording.');
  const bytes = Buffer.from(data, 'base64');
  const packet = 27 + bytes[26];
  if (
    bytes.toString('ascii', 0, 4) !== 'OggS' ||
    bytes.toString('ascii', packet, packet + 8) !== 'OpusHead'
  ) {
    throw new Error('Invalid Ogg Opus header.');
  }
  return bytes;
}

export function createSession({
  connected,
  controllerFor = draftController,
  snapshot = readDraftTarget,
  recognize = transcribe,
  paste = insertDraft,
  save = savePhoto,
  display = show,
  redraw = (t) => tmux(['refresh-client', '-t', t.client]),
  command = (line) => process.stdout.write(line + '\n'),
} = {}) {
  let active = null;
  let latest = null;
  let camera = null;
  let deliveries = Promise.resolve();
  const stillAttached = (t) => connected(t.pid, t.pane, t.epoch);

  function notify(t, message) {
    if (!stillAttached(t)) return;
    try {
      display(t, message);
    } catch (error) {
      console.error('Cardputer status unavailable:', error.message);
    }
  }

  function deliver(t, job) {
    deliveries = deliveries.then(job).catch((error) => {
      console.error('Cardputer delivery failed:', error.message);
      notify(t, error.message);
    });
    return deliveries;
  }

  function startCamera(t) {
    if (active || camera || latest !== t || !stillAttached(t))
      throw new Error('入力先が変わったか、次の入力が始まりました。');
    camera = t;
    command('camera');
    notify(t, '📷 カメラ起動中…');
  }

  async function press(pid, pane, socket, manualCamera = false) {
    const connection = connected(pid, pane);
    if (!connection) return socket.end(manualCamera ? 'hold\n' : 'space\n');
    if (active || camera) return socket.end('hold\n');
    const t = { pid, pane, ...connection, controller: controllerFor(pane), socket };
    latest = t;
    active = t;
    try {
      t.initial = await snapshot(t.controller);
      if (!stillAttached(t)) throw new Error('入力先が変わりました。');
      if (manualCamera) {
        active = null;
        startCamera(t);
        socket.end('hold\n');
      } else {
        t.release = Promise.withResolvers();
        command('press');
      }
    } catch (error) {
      active = null;
      if (manualCamera) notify(t, error.message);
      socket.end(manualCamera ? 'hold\n' : 'space\n');
    }
  }

  function closeCamera(t) {
    camera = null;
    // The LCD overlay restores its saved pixels. Repaint output that changed underneath.
    try {
      redraw(t);
    } catch {
      // The handheld tmux client may already have detached.
    }
  }

  function cameraMessage(t, msg) {
    if (msg.kind === 'camera_ready') return notify(t, '📷 Space で撮影 / Esc で中止');
    if (!['photo', 'camera_cancel', 'camera_error'].includes(msg.kind)) return;
    closeCamera(t);
    if (msg.kind === 'camera_cancel') return notify(t, '撮影を中止しました。');
    if (msg.kind === 'camera_error') return notify(t, 'カメラで撮影できませんでした。mh doctor で確認してください。');
    return deliver(t, async () => {
      const path = await save(msg);
      if (!stillAttached(t)) return;
      try {
        await paste(t.controller, t.initial, 'この画像を見てください: ' + path + ' ');
      } catch (error) {
        notify(t, '画像を保存しました。' + error.message + ' ' + path);
        return;
      }
      notify(t, '画像を保存しました。質問を追加して Enter で送信');
    });
  }

  function receive(line) {
    const t = camera || active;
    if (!t) return;
    try {
      if (line === null) throw new Error('受信データが大きすぎます。');
      const msg = JSON.parse(line);
      if (camera) return cameraMessage(t, msg);
      if (!t.release) return;
      if (msg.kind === 'tap') {
        active = null;
        t.release.resolve();
        t.socket.end('space\n');
      } else if (msg.kind === 'recording') {
        t.socket.end('hold\n');
        console.error('PTT recording');
        notify(t, '● 録音中　Space を離すと入力');
      } else if (msg.kind === 'audio') {
        const bytes = decodeAudio(msg.data, msg.codec);
        notify(t, '文字起こし中…');
        return deliver(t, async () => {
          const text = await recognize(bytes);
          if (!stillAttached(t)) throw new Error('入力先が変わりました。');
          if (isCameraCommand(text)) {
            // A 30-second recording can finish while Space is still held.
            await t.release.promise;
            startCamera(t);
          } else {
            await paste(t.controller, t.initial, text);
            console.error('PTT draft inserted');
          }
        });
      } else if (msg.kind === 'up') {
        active = null;
        t.release.resolve();
      } else if (msg.kind === 'silent') {
        notify(t, '音声を拾えませんでした。');
      } else if (msg.kind === 'error') {
        if (!t.socket.writableEnded) t.socket.end('hold\n');
        notify(t, 'マイクを開けませんでした。');
      }
    } catch (error) {
      if (camera === t) closeCamera(t);
      notify(t, error.message);
    }
  }
  return { press, receive };
}

// Drop an oversized record through its newline, without buffering its tail.
export async function readMessages(stream, receive) {
  const line = Buffer.allocUnsafe(MAX_LINE);
  let size = 0;
  for await (const chunk of stream) {
    for (let offset = 0; offset < chunk.length;) {
      const nl = chunk.indexOf(10, offset);
      const part = chunk.subarray(offset, nl < 0 ? chunk.length : nl);
      if (size + part.length <= MAX_LINE) part.copy(line, size);
      size += part.length;
      if (nl < 0) break;
      receive(size > MAX_LINE ? null : line.toString('utf8', 0, size));
      size = 0;
      offset = nl + 1;
    }
  }
}

function serve() {
  const peer = hostConfig().peer;
  if (!peer || process.env.SSH_CONNECTION?.split(' ')[0] !== peer)
    throw new Error('Cardputer SSH connection required');
  // Noninteractive SSH has no locale. tmux otherwise rewrites metadata tabs to underscores.
  process.env.LC_ALL = 'C.UTF-8';
  process.umask(0o077);
  // The launching flock excludes other receivers before removing a stale socket.
  try {
    unlinkSync(socketPath);
  } catch (err) {
    if (err.code !== 'ENOENT') throw err;
  }
  const session = createSession({ connected: (pid, pane, epoch) => attached(peer, pid, pane, epoch) });
  const server = createServer({ allowHalfOpen: true }, (socket) => {
    let line = '';
    socket.setEncoding('utf8');
    socket.on('data', (part) => {
      line += part;
      if (line.length > 64) socket.destroy();
    });
    socket.on('end', () => {
      const match = /^(camera )?(\d+) (%\d+)$/.exec(line.trim());
      if (!match) return socket.end();
      session.press(match[2], match[3], socket, Boolean(match[1])).catch(() => socket.end());
    });
    socket.on('error', () => {});
  });
  server.listen(socketPath);
  const close = () => {
    server.close();
    process.exit(0);
  };
  readMessages(process.stdin, session.receive).then(close).catch((error) => {
    console.error(error.message);
    close();
  });
  process.once('SIGTERM', close);
  process.once('SIGHUP', close);
}

if (import.meta.main) serve();
