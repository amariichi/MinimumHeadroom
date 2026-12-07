import { spawnSync } from 'node:child_process';
import { accessSync, constants, readFileSync, statSync } from 'node:fs';
import { homedir } from 'node:os';
import { dirname } from 'node:path';
import { CAPTURES } from './photo.mjs';
import { parseEnv } from 'node:util';
import { hostConfig } from './host-config.mjs';

const config = hostConfig();
if (!config.peer || config.peer !== process.env.SSH_CONNECTION?.split(' ')[0]) {
  throw new Error('Run mh doctor from the paired handheld.');
}
function check(name, ok) {
  console.log((ok ? 'OK    ' : 'FAIL  ') + name);
  if (!ok) process.exitCode = 1;
}
for (const [command, args] of [
  ['tmux', ['-V']],
  ['socat', ['-V']],
  ['flock', ['--version']],
  ['ffmpeg', ['-hide_banner', '-encoders']],
]) {
  const result = spawnSync(command, args, { encoding: 'utf8' });
  check(command, result.status === 0 && (command !== 'ffmpeg' || result.stdout.includes('libopus')));
}
// Before the first shot, the receiver creates captures under its installed directory.
try {
  const directory = statSync(CAPTURES, { throwIfNoEntry: false }) ? CAPTURES : dirname(CAPTURES);
  accessSync(directory, constants.W_OK | constants.X_OK);
  check('Writable PC photo directory', statSync(directory).isDirectory());
} catch {
  check('Writable PC photo directory', false);
}
let token = process.env.MH_FACE_AUTH_TOKEN;
if (!token) {
  try {
    token = parseEnv(
      readFileSync(process.env.MH_FACE_ENV_FILE || homedir() + '/.config/minimum-headroom.env', 'utf8'),
    ).MH_FACE_AUTH_TOKEN;
  } catch {
    /* report absent credentials below */
  }
}
check('Face authentication token', Boolean(token));
const panes = spawnSync(
  'tmux',
  ['list-panes', '-a', '-F', '#{session_name}:#{window_name}.#{pane_index}'],
  { encoding: 'utf8' },
);
check('Operator pane ' + config.target, panes.stdout?.split('\n').includes(config.target));
for (const [label, url] of [
  ['Face', new URL('/healthz', config.faceUrl)],
  ['Japanese ASR', new URL('/health', config.asrUrl)],
]) {
  try {
    const response = await fetch(url, { signal: AbortSignal.timeout(4000), redirect: 'error' });
    check(label, response.ok);
  } catch {
    check(label, false);
  }
}
