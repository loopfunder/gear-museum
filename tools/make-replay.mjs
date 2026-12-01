// Optional developer capture. The viewer and its tests do not import this file.
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const capture = fileURLToPath(new URL('./museum_browser.py', import.meta.url));
const run = spawnSync(process.argv[2] || 'python', ['-B', capture, '--capture'], { stdio: 'inherit' });
if (run.error) console.error(run.error.message);
process.exitCode = run.status ?? 1;
