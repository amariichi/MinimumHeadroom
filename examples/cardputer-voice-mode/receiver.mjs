// Started by Cardputer over its outbound Tailscale SSH connection.
import { execFileSync } from 'node:child_process';
import { readFileSync, unlinkSync } from 'node:fs';
import { createServer } from 'node:net';
import { createInterface } from 'node:readline';
import { insertDraft, draftController, readDraftTarget, transcribe } from './draft.mjs';

import { hostConfig } from './host-config.mjs';
const peer = hostConfig().peer;
const socketPath = '/run/user/' + process.getuid() + '/mh-cardputer-ptt.sock';
const tmux = (args) => execFileSync('tmux', args, { encoding: 'utf8', timeout: 2000 });
const show = (target, message) => {
  tmux(['display-message', '-c', target.client, '-t', target.pane, '-d', '1400', message]);
};

function attached(pid, pane, epoch) {
  try {
    return locateClient(pid, pane, epoch);
  } catch {
    return null; // tmux or the SSH process may exit between these reads.
  }
}

function locateClient(pid, pane, epoch) {
  const row = tmux([
    'list-clients',
    '-F',
    '#{client_pid} #{client_name} #{@mh_cardputer_epoch} #{session_name} #{@mh_cardputer_pane} #{window_id}',
  ])
    .trim()
    .split('\n')
    .map((line) => line.split(' '))
    .find((fields) => fields[0] === pid);
  if (
    !row ||
    (epoch !== undefined && row[2] !== epoch) ||
    row[4] !== pane ||
    !/^mh-cardputer(?:-claude|-agy)?$/.test(row[3])
  )
    return null;
  if (tmux(['display-message', '-p', '-t', pane, '#{window_id}']).trim() !== row[5]) return null;
  const env = readFileSync('/proc/' + pid + '/environ', 'utf8').split('\0');
  if (!env.some((v) => v.startsWith('SSH_CONNECTION=' + peer + ' '))) return null;
  return { client: row[1], epoch: row[2] };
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

function serve() {
  if (process.env.SSH_CONNECTION?.split(' ')[0] !== peer)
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
  let active = null;
  let deliveries = Promise.resolve();
  async function press(pid, pane, socket) {
    const connection = attached(pid, pane);
    if (!connection) return socket.end('space\n');
    if (active) return socket.end('hold\n'); // Autorepeat during a hold.
    const target = { pid, pane, ...connection, controller: draftController(pane), socket };
    active = target;
    try {
      target.initial = await readDraftTarget(target.controller);
    } catch {
      active = null;
      return socket.end('space\n');
    }
    process.stdout.write('press\n');
  }

  const server = createServer({ allowHalfOpen: true }, (socket) => {
    let line = '';
    socket.setEncoding('utf8');
    socket.on('data', (part) => {
      line += part;
      if (line.length > 64) socket.destroy();
    });
    socket.on('end', () => {
      const match = /^(\d+) (%\d+)$/.exec(line.trim());
      if (!match) return socket.end();
      press(match[1], match[2], socket).catch(() => socket.end('space\n'));
    });
    socket.on('error', () => {});
  });
  server.listen(socketPath);
  const input = createInterface({ input: process.stdin, terminal: false });
  input.on('line', (line) => {
    const t = active;
    if (!t) return;
    try {
      if (line.length > 1280100) throw new Error('録音が長すぎます。');
      const msg = JSON.parse(line);
      if (msg.kind === 'tap') {
        active = null;
        t.socket.end('space\n');
      } else if (msg.kind === 'recording') {
        t.socket.end('hold\n');
        console.error('PTT recording');
        show(t, '● 録音中　Space を離すと入力');
      } else if (msg.kind === 'audio') {
        const bytes = decodeAudio(msg.data, msg.codec);
        show(t, '文字起こし中…');
        deliveries = deliveries
          .then(async () => {
            const text = await transcribe(bytes);
            if (!attached(t.pid, t.pane, t.epoch)) throw new Error('入力先が変わりました。');
            await insertDraft(t.controller, t.initial, text);
            console.error('PTT draft inserted');
          })
          .catch((err) => {
            console.error('PTT draft delivery failed');
            if (attached(t.pid, t.pane, t.epoch)) show(t, err.message);
          });
      } else if (msg.kind === 'up') {
        active = null;
      } else if (msg.kind === 'silent') {
        show(t, '音声を拾えませんでした。');
      } else if (msg.kind === 'error') {
        if (!t.socket.writableEnded) t.socket.end('hold\n');
        show(t, 'マイクを開けませんでした。');
      }
    } catch (err) {
      if (attached(t.pid, t.pane, t.epoch)) show(t, err.message);
    }
  });
  const close = () => {
    server.close();
    process.exit(0);
  };
  input.once('close', close);
  process.once('SIGTERM', close);
  process.once('SIGHUP', close);
}

if (import.meta.main) serve();
