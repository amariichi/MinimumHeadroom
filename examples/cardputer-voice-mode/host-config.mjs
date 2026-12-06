import { readFileSync } from 'node:fs';
import { homedir } from 'node:os';
import { join } from 'node:path';
import { execFileSync } from 'node:child_process';

export function hostConfig() {
  const file = join(
    process.env.XDG_CONFIG_HOME || join(homedir(), '.config'),
    'minimum-headroom',
    'cardputer.json',
  );
  return JSON.parse(readFileSync(file, 'utf8'));
}

if (import.meta.main) {
  const config = hostConfig();
  if (process.env.SSH_CONNECTION?.split(' ')[0] !== config.peer) {
    throw new Error('Connect from the paired Cardputer over Tailscale.');
  }
  if (process.argv[2] === 'operator') {
    const format =
      '#{session_name}:#{window_name}.#{pane_index}\t#{session_name}\t#{window_index}\t#{pane_id}\t#{pane_index}';
    const rows = execFileSync('tmux', ['list-panes', '-a', '-F', format], { encoding: 'utf8' })
      .trimEnd()
      .split('\n');
    const match = rows.map((row) => row.split('\t')).find(([name]) => name === config.target);
    if (!match) throw new Error('Operator pane unavailable: ' + config.target);
    console.log(match.slice(1).join('\n'));
  }
}
