import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import test from 'node:test';
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { pcm16ToWavBuffer } from '../../face-app/dist/atom_audio_vad_bridge.js';

const relay = fileURLToPath(new URL('../../examples/cardputer-voice-mode/replies.mjs', import.meta.url));
const available = spawnSync('ffmpeg', ['-hide_banner', '-encoders'], { encoding: 'utf8' }).stdout?.includes(
  'libopus',
);
const rate = 24000;

function tone(id, frequency, seconds) {
  const pcm = Buffer.alloc(Math.round(rate * seconds) * 2);
  for (let i = 0; i < pcm.length / 2; i++) {
    pcm.writeInt16LE(Math.round(9000 * Math.sin((2 * Math.PI * frequency * i) / rate)), 2 * i);
  }
  return {
    type: 'tts_audio',
    session_id: 'operator',
    agent_id: '__operator__',
    audio_endpoint: 'browser',
    utterance_id: id,
    generation: 1,
    mime_type: 'audio/wav',
    audio_base64: pcm16ToWavBuffer(pcm, rate).toString('base64'),
  };
}

function frequency(pcm, start, count) {
  let crosses = 0;
  for (let i = start + 1; i < start + count; i++) {
    if (pcm.readInt16LE(2 * (i - 1)) <= 0 && pcm.readInt16LE(2 * i) > 0) crosses++;
  }
  return (crosses * rate) / count;
}

for (const interrupt of [false, true]) {
  test(
    'Opus relay decodes the next reply on the same pipe after ' +
      (interrupt ? 'interruption' : 'completion'),
    { skip: !available },
    (t) => {
      const configDir = mkdtempSync(join(tmpdir(), 'mh-relay-'));
      t.after(() => rmSync(configDir, { recursive: true, force: true }));
      mkdirSync(join(configDir, 'minimum-headroom'));
      writeFileSync(
        join(configDir, 'minimum-headroom/cardputer.json'),
        JSON.stringify({ peer: '100.64.1.2', faceUrl: 'http://localhost' }),
      );
      const first = tone('one', 400, interrupt ? 1.2 : 0.3);
      const second = tone('two', 1000, 0.3);
      const messages = [first, second];
      if (interrupt)
        messages.push({
          ...first,
          type: 'tts_state',
          phase: 'interrupt_requested',
          audio_base64: undefined,
        });
      const stub = `globalThis.WebSocket=class { constructor() { setImmediate(()=>{
        this.onopen();
        const messages=JSON.parse(process.env.MH_TEST_MESSAGES);
        const send=m=>this.onmessage({data:JSON.stringify(m)});
        send(messages[0]); send(messages[1]);
        if(messages[2]) setTimeout(()=>send(messages[2]), 180);
      }); } };`;
      const result = spawnSync(
        process.execPath,
        ['--import', 'data:text/javascript,' + encodeURIComponent(stub), relay, 'operator'],
        {
          env: {
            ...process.env,
            XDG_CONFIG_HOME: configDir,
            SSH_CONNECTION: '100.64.1.2 1024 100.64.1.1 22',
            MH_FACE_AUTH_TOKEN: 'fixture',
            MH_TEST_MESSAGES: JSON.stringify(messages),
          },
          timeout: 6000,
        },
      );
      assert.equal(result.status, 0, String(result.stderr || result.error));
      assert.equal(result.stdout.subarray(0, 4).toString(), 'OggS');
      const decoded = spawnSync(
        'ffmpeg',
        [
          '-nostdin',
          '-loglevel',
          'error',
          '-probesize',
          '32',
          '-analyzeduration',
          '1',
          '-f',
          'ogg',
          '-i',
          'pipe:0',
          '-af',
          'asetpts=N/SR/TB',
          '-ar',
          '24000',
          '-ac',
          '1',
          '-f',
          's16le',
          'pipe:1',
        ],
        { input: result.stdout },
      );
      assert.equal(decoded.status, 0, String(decoded.stderr));
      const samples = decoded.stdout.length / 2;
      if (interrupt) assert.ok(samples >= rate * 0.3 && samples < rate, 'cancelled reply kept playing');
      else {
        assert.equal(samples, rate * 0.6);
        assert.ok(Math.abs(frequency(decoded.stdout, 500, 2400) - 400) < 15);
      }
      assert.ok(Math.abs(frequency(decoded.stdout, samples - 3000, 2400) - 1000) < 15);
    },
  );
}
