import { execFileSync } from 'node:child_process';
import { readFile, readlink } from 'node:fs/promises';
import { randomUUID } from 'node:crypto';
import path from 'node:path';

const run = (command, args, input) =>
  execFileSync(command, args, { encoding: 'utf8', input, timeout: 2500 });
const tmux = (args, input) => run('tmux', args, input);

export async function readForegroundVoiceAgent(pane, runCommand, installed, proc = { readFile, readlink }) {
  if (!/^\d+$/.test(String(pane.panePid)) || !/^\/dev\/pts\/\d+$/.test(pane.tty ?? '')) return null;
  const result = await runCommand('ps', ['-o', 'pid=,ppid=,pgid=,tpgid=,comm=', '-t', pane.tty.slice(5)]);
  const rows = result.stdout
    .trim()
    .split('\n')
    .map((line) => {
      const [pid, ppid, pgid, tpgid, comm] = line.trim().split(/\s+/);
      return { pid, ppid, pgid, tpgid, comm };
    });
  const byPid = new Map(rows.map((row) => [row.pid, row]));
  for (const row of rows) {
    const codex = /^codex(?:\.exe)?$/.test(row.comm ?? '');
    if ((!codex && !installed?.size) || row.pgid !== row.tpgid || row.tpgid === '-1') continue;
    let ancestor = row,
      depth = 0;
    while (ancestor && ancestor.pid !== String(pane.panePid) && depth++ < 16)
      ancestor = byPid.get(ancestor.ppid);
    if (ancestor?.pid !== String(pane.panePid)) continue;
    try {
      const [stat, exe, stdin] = await Promise.all([
        proc.readFile(`/proc/${row.pid}/stat`, 'utf8'),
        proc.readlink(`/proc/${row.pid}/exe`),
        proc.readlink(`/proc/${row.pid}/fd/0`),
      ]);
      const values = stat
        .slice(stat.lastIndexOf(')') + 2)
        .trim()
        .split(/\s+/);
      const agent = codex && /^codex(?:\.exe)?$/.test(path.basename(exe)) ? 'codex' : installed?.get(exe);
      if (
        !agent ||
        stdin !== pane.tty ||
        values[2] !== row.pgid ||
        values[5] !== row.tpgid ||
        !/^\d+$/.test(values[19])
      )
        continue;
      return { agent, pid: row.pid, startTicks: values[19], pgid: row.pgid, exe, tty: stdin };
    } catch {
      /* A process that exited or changed during the read is unknown. */
    }
  }
  return null;
}

const quote = (value) => "'" + String(value).replace(/'/g, "'\\''") + "'";
export function voiceProcessShellGuard(state) {
  const p = state.voiceProcess;
  if (!p || !/^\d+$/.test(p.pid) || !/^\d+$/.test(p.startTicks) || !/^\d+$/.test(p.pgid))
    throw new Error('Voice conversation not connected');
  return `test -r /proc/${p.pid}/stat && test "$(awk '{print $22}' /proc/${p.pid}/stat)" = ${quote(p.startTicks)} && test "$(readlink /proc/${p.pid}/exe)" = ${quote(p.exe)} && test "$(readlink /proc/${p.pid}/fd/0)" = ${quote(p.tty)} && test "$(ps -o tpgid= -p ${p.pid} | tr -d '[:space:]')" = ${quote(p.pgid)}`;
}

export function createTmuxController({ pane }) {
  if (!/^%\d+$/.test(pane)) throw new Error('Invalid pane ID');
  return {
    pane,
    async readVoiceInputState(installedAgents) {
      const format =
        '#{pane_id}\t#{pane_pid}\t#{pane_tty}\t#{cursor_x}\t#{cursor_y}\t#{pane_in_mode}\t#{pane_dead}';
      const [paneId, panePid, tty, x, y, mode, dead] = tmux(['display-message', '-p', '-t', pane, format])
        .trim()
        .split('\t');
      const state = {
        paneId,
        panePid,
        tty,
        cursorX: Number(x),
        cursorY: Number(y),
        inMode: mode !== '0',
        dead: dead !== '0',
        lines: tmux(['capture-pane', '-ep', '-t', pane]).split('\n'),
      };
      state.voiceProcess = await readForegroundVoiceAgent(
        state,
        (cmd, args) => ({ stdout: run(cmd, args) }),
        installedAgents,
      );
      return state;
    },
    async prepareVoiceText(text, state) {
      const name = 'mh-cardputer-' + randomUUID();
      const guard = voiceProcessShellGuard(state);
      tmux(['load-buffer', '-b', name, '-'], text);
      return {
        async paste() {
          const marker = 'pasted-' + name;
          const reply = tmux([
            'if-shell',
            '-t',
            pane,
            guard,
            'paste-buffer -p -d -b ' +
              quote(name) +
              ' -t ' +
              quote(pane) +
              '; display-message -p ' +
              quote(marker),
            '',
          ]);
          if (!reply.includes(marker)) throw new Error('Input target changed.');
        },
        async dispose() {
          if (tmux(['list-buffers', '-F', '#{buffer_name}']).split('\n').includes(name))
            tmux(['delete-buffer', '-b', name]);
        },
      };
    },
  };
}
