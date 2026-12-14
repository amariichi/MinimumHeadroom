import assert from 'node:assert/strict';
import test from 'node:test';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const checkout = fileURLToPath(new URL('../../', import.meta.url));
for (const [fixture, commands] of [
  ['install', ['python3']],
  ['tmux', ['python3', 'tmux', 'cc']],
]) {
  const available =
    process.platform === 'linux' && commands.every((c) => spawnSync('which', [c]).status === 0);
  test('Cardputer ' + fixture + ' integration', { skip: !available }, () => {
    const result = spawnSync('python3', ['-B', 'test/scripts/cardputer_' + fixture + '.py'], {
      cwd: checkout,
      encoding: 'utf8',
      timeout: 30000,
    });
    assert.equal(result.status, 0, result.stderr + result.stdout);
  });
}
import { readForegroundVoiceAgent } from '../../examples/cardputer-voice-mode/tmux-draft.mjs';
import { insertDraft, readDraftTarget } from '../../examples/cardputer-voice-mode/draft.mjs';

import { routesCardputerReply } from '../../examples/cardputer-voice-mode/host-config.mjs';

test('Cardputer spoken replies stay in the selected session', () => {
  const modes = ['operator', 'codex', 'claude', 'agy'];
  for (const target of modes) {
    const speech = {
      agent_id: '__operator__',
      audio_endpoint: 'browser',
      session_id: target === 'operator' ? 'normal-operator-session' : 'cardputer-' + target,
    };
    for (const mode of modes) assert.equal(routesCardputerReply(mode, speech), target === mode);
    assert.equal(routesCardputerReply(target, { ...speech, audio_endpoint: 'atom' }), false);
    assert.equal(routesCardputerReply(target, { ...speech, agent_id: 'other-agent' }), false);
  }
});

for (const [agent, exe, marker] of [
  ['claude', '/installed/claude/versions/2.1.332', '❯'],
  ['agy', '/installed/agy', '>'],
]) {
  test(`Cardputer positively identifies ${agent}; automatic Codex voice stays scoped`, async () => {
    const pane = { panePid: '100', tty: '/dev/pts/4' };
    const rows = async () => ({ stdout: `100 1 100 101 bash\n101 100 101 101 ${agent}\n` });
    const proc = {
      readFile: async () =>
        '101 (agent) ' + ['S', '100', '101', '100', '4', '101', ...Array(13).fill('0'), '1234'].join(' '),
      readlink: async (name) => (name.endsWith('/exe') ? exe : pane.tty),
    };
    const proof = await readForegroundVoiceAgent(pane, rows, new Map([[exe, agent]]), proc);
    assert.equal(proof.agent, agent);
    assert.equal(await readForegroundVoiceAgent(pane, rows, new Map(), proc), null);
    assert.equal(
      await readForegroundVoiceAgent(pane, rows, new Map([['/another/path', agent]]), proc),
      null,
    );
  });

  test(`${agent} draft accepts Japanese in the composer and refuses a modal or changed process`, async () => {
    const rule = '─'.repeat(45);
    const state = {
      paneId: '%4',
      cursorX: 8,
      cursorY: 1,
      currentCommand: agent,
      lines: [rule, marker + ' 編集中', rule],
      voiceProcess: { agent, pid: '100', startTicks: '55' },
    };
    const calls = [];
    const controller = {
      pane: '%4',
      readVoiceInputState: async () => state,
      prepareVoiceText: async (text) => ({
        paste: async () => calls.push(text),
        dispose: async () => {},
        submit: () => assert.fail('unexpected Enter'),
      }),
    };
    const initial = structuredClone(await readDraftTarget(controller));
    await insertDraft(controller, initial, 'こんにちは');
    state.lines.unshift('Do you trust the contents of this project?');
    await assert.rejects(insertDraft(controller, initial, '別の入力'));
    state.lines.shift();
    state.voiceProcess.startTicks = '56';
    await assert.rejects(insertDraft(controller, initial, '別の入力'));
    assert.deepEqual(calls, ['こんにちは']);
  });
}
