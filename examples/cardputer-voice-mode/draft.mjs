import { realpathSync } from 'node:fs';
import { homedir } from 'node:os';
import { delimiter, join } from 'node:path';
import { stripVTControlCharacters } from 'node:util';
import { createTmuxController } from './tmux-draft.mjs';
import { hostConfig } from './host-config.mjs';

export async function transcribe(bytes) {
  const response = await fetch(hostConfig().asrUrl, {
    method: 'POST',
    redirect: 'error',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ mimeType: 'audio/ogg', audioBase64: bytes.toString('base64') }),
    signal: AbortSignal.timeout(90000),
  });
  if (!response.ok) throw new Error('文字起こしに失敗しました (HTTP ' + response.status + ')。');
  const result = await response.json();
  const text = result.text?.replace(/[\p{Cc}\s]+/gu, ' ').trim();
  if (!text || result.clipped || result.complete === false)
    throw new Error('発話を最後まで認識できませんでした。');
  return text;
}

// Resolve the PC's installed binaries once per SSH worker, including the
// native Claude symlink to a release named after its version.
const installedAgents = new Map();
for (const agent of ['claude', 'agy']) {
  for (const dir of [...(process.env.PATH || '').split(delimiter), join(homedir(), '.local/bin')]) {
    if (!dir.startsWith('/')) continue;
    try {
      installedAgents.set(realpathSync(join(dir, agent)), agent);
      break;
    } catch {
      /* This PATH entry has no such CLI. */
    }
  }
}

export async function readDraftTarget(controller) {
  const state = await controller.readVoiceInputState(installedAgents);
  if (!state.voiceProcess || state.dead || state.inMode || state.paneId !== controller.pane) {
    throw new Error('エージェントの入力欄に戻ってください。');
  }
  const lines = state.lines.map(stripVTControlCharacters);
  if (
    !Number.isInteger(state.cursorY) ||
    state.cursorY < 0 ||
    state.cursorY >= lines.length ||
    /Do you want to proceed\?|Do you trust|Would you like to run|Press enter to confirm|Allow the .+ MCP server to run tool|Select Model|Switch to gpt-|\b(?:allow once|approval required)\b/i.test(
      lines.join('\n'),
    )
  ) {
    throw new Error('エージェントの入力欄に戻ってください。');
  }
  const agent = state.voiceProcess.agent;
  const marker = { codex: '›', claude: '❯', agy: '>' }[agent];
  const rule = /^\s*─{8,}\s*$/u;
  const prompt = lines.findLastIndex(
    (line, index) =>
      index <= state.cursorY &&
      line.trimStart().startsWith(marker) &&
      /^(?:\s|$)/u.test(line.trimStart().slice(1)) &&
      (agent === 'codex' || (index > 0 && rule.test(lines[index - 1]))),
  );
  const bottom = lines.findIndex((line, index) => index > prompt && rule.test(line));
  if (prompt < 0 || (agent !== 'codex' && (bottom < 0 || bottom <= state.cursorY))) {
    throw new Error('エージェントの入力欄に戻ってください。');
  }
  return state;
}

export async function insertDraft(controller, initial, text) {
  const current = await readDraftTarget(controller);
  if (
    initial.paneId !== current.paneId ||
    initial.voiceProcess.pid !== current.voiceProcess.pid ||
    initial.voiceProcess.startTicks !== current.voiceProcess.startTicks
  )
    throw new Error('入力先が変わりました。');
  const buffer = await controller.prepareVoiceText(text, current);
  try {
    await buffer.paste();
  } finally {
    await buffer.dispose().catch(() => {}); // A successful paste consumes its private buffer.
  }
}

export function draftController(pane) {
  if (!/^%\d+$/.test(pane)) throw new Error('入力ペインが見つかりません。');
  return createTmuxController({ pane });
}
