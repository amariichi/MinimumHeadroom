import { readFileSync } from 'node:fs';
import { homedir } from 'node:os';
import { join } from 'node:path';
import { execFileSync } from 'node:child_process';

export const cardputerAgents = Object.freeze(['codex', 'claude', 'agy']);

export function routesCardputerReply(mode, message) {
  if (
    message.agent_id !== '__operator__' ||
    (message.audio_endpoint && message.audio_endpoint !== 'browser')
  ) return false;
  if (mode === 'operator')
    return !cardputerAgents.some((agent) => message.session_id === 'cardputer-' + agent);
  return cardputerAgents.includes(mode) && message.session_id === 'cardputer-' + mode;
}

export function hostConfig() {
  const file = join(
    process.env.XDG_CONFIG_HOME || join(homedir(), '.config'),
    'minimum-headroom',
    'cardputer.json',
  );
  return JSON.parse(readFileSync(file, 'utf8'));
}

export function locateClient(peer, pid, pane, epoch) {
  const row = execFileSync('tmux', [
    'list-clients',
    '-F',
    '#{client_pid} #{client_name} #{@mh_cardputer_epoch} #{session_name} #{@mh_cardputer_pane} #{pane_id} #{@mh_cardputer_view} #{pane_in_mode}',
  ], { encoding: 'utf8', timeout: 2000 })
    .trim()
    .split('\n')
    .map((line) => line.split(' '))
    .find((fields) => fields[0] === pid);
  if (!row) return null;
  const [, client, clientEpoch, session, source, focus, view, inMode] = row;
  if (
    (epoch !== undefined && clientEpoch !== epoch) ||
    source !== pane || focus !== view || inMode !== '0' ||
    !/^mh-cardputer-(?:view|codex|claude|agy)$/.test(session)
  ) return null;
  const env = readFileSync('/proc/' + pid + '/environ', 'utf8').split('\0');
  if (!env.some((v) => v.startsWith('SSH_CONNECTION=' + peer + ' '))) return null;
  return { client, epoch: clientEpoch, view };
}

if (import.meta.main) {
  const config = hostConfig();
  if (process.env.SSH_CONNECTION?.split(' ')[0] !== config.peer) {
    throw new Error('Connect from the paired Cardputer over Tailscale.');
  }
  if (process.argv[2] === 'operator') {
    const format = '#{session_name}:#{window_name}.#{pane_index}\t#{pane_id}';
    const rows = execFileSync('tmux', ['list-panes', '-a', '-F', format], { encoding: 'utf8' })
      .trimEnd()
      .split('\n');
    const match = rows.map((row) => row.split('\t')).find(([name]) => name === config.target);
    if (!match) throw new Error('Operator pane unavailable: ' + config.target);
    console.log(match[1]);
  }
}
