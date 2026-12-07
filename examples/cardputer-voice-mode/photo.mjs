// Four base64 characters per three bytes leave room for the JSON envelope.
import { randomUUID } from 'node:crypto';
import { mkdir, open, readdir, unlink } from 'node:fs/promises';
import { homedir } from 'node:os';
import { join } from 'node:path';

export const MAX_LINE = 1_280_100;
const MAX_JPEG = 960_000;
export const CAPTURES = join(homedir(), '.local/share/minimum-headroom/cardputer/captures');
const captureName = /^\d{4}-\d\d-\d\dT\d\d-\d\d-\d\d\.\d{3}Z_[\da-f-]{36}\.jpg$/;
const command = /^(?:カメラ(?:を)?(?:起動(?:して)?|オン(?:にして|に)?|つけて|付けて)|写真(?:を)?撮(?:って|りたい))(?:ください)?[。！!]?$/u;

export function isCameraCommand(text) {
  const phrase = text.trim();
  return phrase.length < 15 && command.test(phrase);
}

export async function savePhoto({ mime, data }, directory = CAPTURES) {
  if (mime !== 'image/jpeg' || typeof data !== 'string' || data.length > MAX_JPEG / 3 * 4)
    throw new Error('JPEG の形式またはサイズが正しくありません。');
  const bytes = Buffer.from(data, 'base64');
  if (
    bytes.length < 5 || bytes.length > MAX_JPEG || bytes.toString('base64') !== data ||
    !bytes.subarray(0, 3).equals(Buffer.from([0xff, 0xd8, 0xff])) ||
    bytes.readUInt16BE(bytes.length - 2) !== 0xffd9
  ) throw new Error('JPEG データが正しくありません。');

  await mkdir(directory, { recursive: true, mode: 0o700 });
  const timestamp = new Date().toISOString().replaceAll(':', '-');
  const name = timestamp + '_' + randomUUID() + '.jpg';
  const path = join(directory, name);
  const file = await open(path, 'wx', 0o600);
  try {
    await file.writeFile(bytes);
  } catch (error) {
    await unlink(path);
    throw error;
  } finally {
    await file.close();
  }
  // The paired receiver runs under flock. Only rotate completed files we named.
  const previous = (await readdir(directory, { withFileTypes: true }))
    .filter((f) => f.isFile() && captureName.test(f.name) && f.name !== name)
    .map((f) => f.name).sort().reverse();
  for (const old of previous.slice(19)) await unlink(join(directory, old));
  return path;
}
