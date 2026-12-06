#!/usr/bin/env node
// Sandbox container entrypoint matching desk/project.json sandbox.command.
import { checkParametricBundle } from './parametric-part.mjs';

const target = process.argv[2] || process.env.DESK_SUBMISSION_DIR;
if (!target) {
  console.error('Missing target submission directory');
  process.exit(2);
}

const verdict = checkParametricBundle(target);
console.log(JSON.stringify(verdict, null, 2));
process.exit(verdict.status === 'ACCEPTED' ? 0 : 1);
