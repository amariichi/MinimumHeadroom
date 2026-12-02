import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { mkdtemp, rm } from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';

test('setup portal protects its AP, omits stored secrets, and preserves deliberate setting changes', async t => {
  const root = fileURLToPath(new URL('../..', import.meta.url));
  const fixtures = path.join(root, 'test/fixtures/atoms3r-setup-portal');
  const firmware = path.join(root, 'firmware/atoms3r-headroom/src');
  const directory = await mkdtemp(path.join(os.tmpdir(), 'mh-setup-portal-'));
  t.after(() => rm(directory, { recursive: true, force: true }));
  const binary = path.join(directory, 'setup-portal-test');
  const compiled = spawnSync('g++', ['-std=c++17', '-Wall', '-Wextra', '-Werror',
    '-I', fixtures, '-I', firmware, path.join(fixtures, 'harness.cpp'),
    path.join(firmware, 'headroom_setup_portal.cpp'),
    path.join(firmware, 'headroom_settings.cpp'), '-o', binary],
  { encoding: 'utf8', timeout: 30_000 });
  assert.equal(compiled.error, undefined);
  assert.equal(compiled.status, 0, compiled.stderr);
  const result = spawnSync(binary, [], { encoding: 'utf8', timeout: 5000 });
  assert.equal(result.error, undefined);
  assert.equal(result.status, 0, result.stderr);
  assert.match(result.stdout, /setup portal security controls passed/);
});
