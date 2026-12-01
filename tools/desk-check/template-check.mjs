// The local wrapper and the Actions check use the same verifier and base data.
import { join, basename } from 'node:path';
import { checkSlot } from './gear.mjs';

export function runTemplateCheck({ text, itemId, path, root }) {
  return checkSlot({
    text, itemId,
    specsDir: join(root, 'desk', 'items'),
    existingDir: join(root, 'machines'),
    skipName: basename(path),
  });
}
