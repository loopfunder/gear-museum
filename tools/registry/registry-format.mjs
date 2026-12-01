#!/usr/bin/env node
import { credit, addedCredit } from './history.mjs';
import { loadProject } from '../desk-check/lib/common.mjs';
// Builds machines/index.json from the machine files and the git history. The file
// is never committed: .github/workflows/main.yml builds it when the site is
// deployed, and you build it locally to preview.
//   node tools/registry/build-machines-index.mjs           write machines/index.json
//   node tools/registry/build-machines-index.mjs --check   exit 1 if it would change
//
// Author: the GitHub handle of whoever added the file, taken from the commit
// that added it (git log --diff-filter=A). A machine can be removed by the desk
// and added again later, so the credit comes from the most recent addition:
// the file as it exists now. With squash merges made through the GitHub API
// that commit's author is the pull request author; the handle is read from the
// noreply e-mail when present, otherwise the author name is used if it looks
// like a handle.
//
// A builder without a GitHub account: the desk's GitHub App opens the pull
// request and squash-merges it with the message "Builder: ~name". Only when
// the adding commit was authored by that App (its noreply e-mail) and its
// message has that exact line is the author "~name". The same line in anyone
// else's commit is ignored.
import { readdirSync, readFileSync, writeFileSync } from 'node:fs';
import { join, dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { makeThumbs } from '../make-thumbs.mjs';
import { inspectMachine, readMachineText } from '../desk-check/gear.mjs';

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..', '..');
export { handleFrom, parseLog } from './history.mjs';
export function authorFrom(record) {
  return credit(record, loadProject(join(ROOT, 'desk/project.json')).desk_bot_id);
}

// entries: [{ file: 'a001.json', text, email, name, message }] -> { index, skipped }
export function buildMachinesIndex(entries, items = [], reserved = []) {
  const byId = new Map(items.map(item => [item.item_id, item]));
  const machines = [];
  const skipped = [];
  for (const entry of [...entries].sort((a, b) => a.file.localeCompare(b.file))) {
    const id = entry.file.replace(/\.json$/, '');
    const result = inspectMachine(entry.text, { expectedId: id });
    if (!result.ok) {
      skipped.push({ file: entry.file, reason: result.errors[0] });
      continue;
    }
    const seed = reserved.includes(id) || /^a00[123]$/.test(id);
    const item = byId.get(id);
    machines.push({
      ...result.machine,
      author: authorFrom(entry) ?? (seed ? 'Loopfunder' : 'unknown'),
      ...result.stats,
      preview: `thumbs/${id}.svg`,
      tier: item?.detail.tier,
      rates: result.rates,
      phase_quarters: result.phase_quarters,
    });
  }
  const filled = new Set(machines.map(m => m.id));
  const open_slots = items.filter(item => !filled.has(item.item_id) && !reserved.includes(item.item_id))
    .map(({item_id, title, detail}) => ({id: item_id, title, ...detail}));
  return { index: { version: 1, generated_by: 'tools/registry/build-machines-index.mjs', machines, open_slots }, skipped };
}

export function serialize(index) {
  return `${JSON.stringify(index, null, 2)}\n`;
}

export function addedBy(file, cwd = ROOT) {
  return addedCredit("machines/" + file, cwd);
}

export function main() {
  const dir = join(ROOT, 'machines');
  const files = readdirSync(dir).filter((f) => /^a(?:00[1-9]|0[1-9][0-9]|1[01][0-9]|120)\.json$/.test(f));
  const includeHistory = !process.argv.includes('--without-history');
  const entries = files.map((file) => ({ file, text: readMachineText(join(dir, file)), ...(includeHistory ? addedBy(file) : {}) }));
  const itemsDir = join(ROOT, 'desk/items');
  const items = readdirSync(itemsDir).filter(name => /^a\d{3}\.json$/.test(name)).sort()
    .map(name => JSON.parse(readFileSync(join(itemsDir, name), 'utf8')));
  const reserved = JSON.parse(readFileSync(join(ROOT, 'desk/kit.json'), 'utf8')).seedIds;
  const { index, skipped } = buildMachinesIndex(entries, items, reserved);
  makeThumbs(ROOT, process.argv.includes('--check'));
  for (const s of skipped) console.log(`skipped ${s.file}: ${s.reason}`);
  const next = serialize(index);
  const target = join(dir, 'index.json');
  let prev = '';
  try {
    prev = readFileSync(target, 'utf8');
  } catch {}
  if (process.argv.includes('--check')) {
    if (prev !== next) {
      console.log('machines/index.json is out of date');
      process.exit(1);
    }
    return;
  }
  if (prev !== next) writeFileSync(target, next);
  console.log(`machines/index.json: ${index.machines.length} machines${prev === next ? ' (unchanged)' : ''}`);
}
