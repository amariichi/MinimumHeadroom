import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { mkdir, mkdtemp, readFile, readdir, rm, stat, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { Readable } from 'node:stream';
import test from 'node:test';
import { isCameraCommand, MAX_LINE, savePhoto } from '../../examples/cardputer-voice-mode/photo.mjs';
import { createSession, readMessages } from '../../examples/cardputer-voice-mode/receiver.mjs';

const data = Buffer.from([0xff, 0xd8, 0xff, 0xe0, 0, 2, 0xff, 0xd9]).toString('base64');
const photo = { kind: 'photo', mime: 'image/jpeg', data };

test('camera commands match a whole short Japanese utterance', () => {
  for (const text of ['カメラ起動', ' カメラを起動してください。 ', 'カメラオンにして！', '写真撮って', '写真を撮りたい', 'カメラをつけてください'])
    assert.ok(isCameraCommand(text), text);
  for (const text of ['カメラの設定ファイル直して', '写真を撮って送って', 'カメラを起動しないで', '「カメラ起動」って言った', 'カメラ', '写真', 'カメラオンにしていい？'])
    assert.ok(!isCameraCommand(text), text);
});

test('savePhoto validates before creating files, limits size, and rotates only its own photos', async (t) => {
  const dir = await mkdtemp(join(tmpdir(), 'cardputer-photo-'));
  t.after(() => rm(dir, { recursive: true, force: true }));
  const dest = join(dir, 'captures');
  const invalid = [
    { ...photo, mime: 'image/png' }, { ...photo, data: null },
    { ...photo, data: Buffer.from('not jpeg').toString('base64') },
    { ...photo, data: data + '!' }, { ...photo, data: data.slice(0, -4) },
    { ...photo, data: 'A'.repeat(1_280_004) },
  ];
  for (const msg of invalid) await assert.rejects(savePhoto(msg, dest), /JPEG/);
  assert.deepEqual(await readdir(dir), []);
  const full = Buffer.alloc(960_000);
  full.set([0xff, 0xd8, 0xff]);
  full.set([0xff, 0xd9], full.length - 2);
  const path = await savePhoto({ ...photo, data: full.toString('base64') }, dest);
  assert.equal((await stat(path)).mode & 0o777, 0o600);
  assert.equal((await stat(dest)).mode & 0o777, 0o700);
  assert.deepEqual(await readFile(path), full);
  const oldest = '2000-01-01T00-00-00.000Z_00000000-0000-0000-0000-000000000001.jpg';
  await writeFile(join(dest, oldest), 'old');
  await writeFile(join(dest, 'manual.jpg'), 'keep');
  await mkdir(join(dest, 'notes'));
  for (let i = 0; i < 19; i++) await savePhoto(photo, dest);
  const files = await readdir(dest);
  assert.equal(files.length, 22);
  assert.ok(!files.includes(oldest) && files.includes('manual.jpg') && files.includes('notes'));
});

test('SSH record reader drops an oversized fragmented line and resumes after its newline', async () => {
  const lines = [];
  await readMessages(Readable.from([
    Buffer.alloc(MAX_LINE, 65), Buffer.from('B\nnext'), Buffer.from('\nlast\nunfinished'),
  ]), (line) => lines.push(line));
  assert.deepEqual(lines, [null, 'next', 'last']);
});

function harness(overrides = {}) {
  const commands = [], pastes = [], notices = [];
  const target = { paneId: '%2', voiceProcess: { pid: '42', startTicks: '5' } };
  const initial = structuredClone(target);
  const { press, receive } = createSession({
    command: (line) => commands.push(line),
    redraw: () => {},
    controllerFor: (pane) => ({ pane }),
    connected: () => ({ client: 'terminal', epoch: '1' }),
    snapshot: async () => initial,
    paste: async (controller, state, text) => {
      assert.equal(controller.pane, '%2');
      assert.equal(state, initial);
      pastes.push(text);
    },
    recognize: async () => 'カメラオンにして',
    save: async (msg) => { assert.deepEqual(msg, photo); return '/pc/private/capture.jpg'; },
    display: (_, text) => notices.push(text),
    ...overrides,
  });
  return {
    commands, pastes, notices,
    start: (manual = false) => press('4', '%2', { end() {} }, manual),
    event: (kind, fields = {}) => receive(JSON.stringify({ kind, ...fields })),
    receive,
  };
}

const audio = Buffer.alloc(36);
audio.write('OggS');
audio.write('OpusHead', 27);
const recording = { codec: 'opus', data: audio.toString('base64') };

test('a spoken camera command waits for release, inserts one photo draft, then accepts a PTT question', async () => {
  const speech = ['カメラを起動して', 'これは何ですか'];
  const h = harness({ recognize: async () => speech.shift() });
  await h.start();
  const recognized = h.event('audio', recording);
  await new Promise((resolve) => setImmediate(resolve));
  assert.deepEqual(h.commands, ['press']);
  h.event('up');
  await recognized;
  assert.deepEqual(h.commands, ['press', 'camera']);
  assert.deepEqual(h.pastes, []);
  await h.start(); // autorepeat while the grab is starting
  assert.deepEqual(h.commands, ['press', 'camera']);
  h.event('camera_ready');
  await h.event('photo', photo);
  await h.event('photo', photo);
  await h.start();
  const question = h.event('audio', recording);
  h.event('up');
  await question;
  assert.deepEqual(h.pastes, ['この画像を見てください: /pc/private/capture.jpg ', 'これは何ですか']);
});

test('a later press supersedes a late camera transcript without interrupting the next gesture', async () => {
  const asr = Promise.withResolvers();
  const h = harness({ recognize: () => asr.promise });
  await h.start();
  const done = h.event('audio', recording);
  h.event('up');
  await h.start();
  asr.resolve('カメラ起動');
  await done;
  assert.deepEqual(h.commands, ['press', 'press']);
  assert.deepEqual(h.pastes, []);
  h.event('tap');
  await h.start(true);
  assert.equal(h.commands.at(-1), 'camera');
});

test('cancellation, bad input, camera failure and a detached target do not deliver a photo', async () => {
  let attached = true;
  const h = harness({ connected: () => attached && { client: 'terminal', epoch: '1' } });
  for (const terminal of ['camera_cancel', 'camera_error', 'oversize']) {
    await h.start(true);
    if (terminal === 'oversize') h.receive(null);
    else h.event(terminal);
    await h.event('photo', photo);
  }
  await h.start(true);
  attached = false;
  await h.event('photo', photo);
  assert.deepEqual(h.commands, Array(4).fill('camera'));
  assert.deepEqual(h.pastes, []);
});

test('handheld camera cleanup and shutter tests', { skip: process.platform !== 'linux' }, () => {
  const r = spawnSync('python3', ['-B', 'test/scripts/cardputer_camera.py'], { encoding: 'utf8', timeout: 15000 });
  assert.equal(r.status, 0, r.stderr + r.stdout);
});
