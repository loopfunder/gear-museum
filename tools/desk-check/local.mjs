#!/usr/bin/env node
// Local contributor check for Gear Museum parametric 3-file bundles (parts/kXXX).
import { spawnSync } from 'node:child_process';
import { existsSync, lstatSync, realpathSync } from 'node:fs';
import { basename, join, relative, resolve, sep } from 'node:path';
import { fileURLToPath } from 'node:url';
import { parseArgs } from 'node:util';
import { checkParametricBundle } from './parametric-part.mjs';
import { finish, isProtected, isSafePath, loadProject, matchSlot, safeText } from './lib/common.mjs';

export function readLocalBundle(root, dir, project) {
  const relDir = relative(root, dir).split(sep).join('/');
  const bad = isSafePath(relDir);
  if (bad) throw new Error(`bad path: ${bad}`);
  const probe = `${relDir}/part.gltf`;
  const match = matchSlot(project, probe);
  if (isProtected(project, probe)) throw new Error(`path ${relDir} is protected`);
  if (!match) throw new Error(`not a bundle slot path this project accepts: ${relDir}`);
  const st = lstatSync(dir);
  if (st.isSymbolicLink() || !st.isDirectory()) throw new Error('the slot path must be a regular directory');
  if (realpathSync(dir) !== join(realpathSync(root), relDir)) throw new Error('the directory resolved outside its slot path');
  return { root, dir, relDir, itemId: match.itemId };
}

async function main() {
  try {
    const { positionals, values } = parseArgs({
      allowPositionals: true,
      options: { rebuild: { type: 'boolean' } },
    });
    if (positionals.length !== 1) throw new Error('usage: node tools/desk-check/local.mjs <parts/kXXX> [--rebuild]');
    const root = fileURLToPath(new URL('../../', import.meta.url));
    const project = loadProject(join(root, 'desk/project.json'));
    const bundleDir = resolve(positionals[0]);
    const info = readLocalBundle(root, bundleDir, project);
    console.log(`Slot: ${info.relDir} | Pull request title must be exactly: ${info.itemId}`);

    const verdict = checkParametricBundle(bundleDir, { slot: info.itemId });
    if (verdict.status !== 'ACCEPTED') {
      return finish(null, { accepted: false, reason: verdict.errors[0] || 'Bundle rejected' });
    }

    if (values.rebuild) {
      const cmp = spawnSync('python3', [join(root, 'tools/desk-check/rebuild-compare.py'), bundleDir], {
        encoding: 'utf8',
      });
      if (cmp.status !== 0) {
        return finish(null, { accepted: false, reason: safeText(cmp.stdout || cmp.stderr || 'Rebuild comparison failed') });
      }
      console.log(cmp.stdout.trim());
    }

    const m = verdict.metrics;
    return finish(null, {
      accepted: true,
      item_id: info.itemId,
      summary: `${info.itemId} (${m.triangles} tris, ${m.materials} mats, ${(m.total_bundle_bytes / 1024).toFixed(1)} KiB)`,
    });
  } catch (error) {
    return finish(null, { accepted: false, reason: safeText(error.message) });
  }
}

if (import.meta.main || (process.argv[1] && existsSync(process.argv[1]) && realpathSync(resolve(process.argv[1])) === realpathSync(fileURLToPath(import.meta.url)))) {
  process.exitCode = await main();
}
