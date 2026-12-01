#!/usr/bin/env node
import { mkdirSync, readdirSync, readFileSync, unlinkSync, writeFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { inspectMachine, readMachineText } from './desk-check/gear.mjs';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const read = path => JSON.parse(readFileSync(path, 'utf8'));
const fmt = value => Number(value.toFixed(3));
const escape = text => String(text).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;');

function plate(title, label, legend, drawing) {
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 188 116" role="img">
<title>${escape(title)}</title>
<defs><pattern id="pegs" width="9" height="9" patternUnits="userSpaceOnUse"><circle cx="4" cy="4" r=".6" fill="#547161"/></pattern></defs>
<rect width="188" height="116" fill="#21392f"/><rect width="188" height="96" fill="url(#pegs)"/>
${drawing}
<path d="M8 96H180" stroke="#74907c"/><g fill="#f5e9c9" font-family="monospace" font-size="10"><text x="8" y="110">${escape(label)}</text><text x="180" y="110" text-anchor="end">${escape(legend)}</text></g>
</svg>\n`;
}

// Each stage is a sketch of its turns and endpoints, in thumbnail pixels.
// Rims and pegs are rounded, and straight-through idlers are omitted.
export function renderStudy(item, stages) {
  const parts = [];
  for (const [i,wheels] of stages.entries()) {
    const color = i % 2 ? '#f4b188' : '#e3c490';
    const line = wheels.map(([x,y]) => x + ',' + y).join(' ');
    parts.push(`<polyline points="${line}" fill="none" stroke="${color}" stroke-width="1.2"/>`);
    for (const [x,y,r] of wheels) {
      parts.push(`<g transform="translate(${x} ${y})"><circle r="${r}" fill="#21392f" fill-opacity=".76" stroke="${color}" stroke-width="1.4" stroke-dasharray="3 2"/><circle r="2" fill="${color}"/></g>`);
    }
  }
  const ratio = item.spec.target_num + '/' + item.spec.target_den;
  return plate(item.title + ' · ' + item.detail.tier + ' plinth study · ' + ratio,
    item.detail.tier.toUpperCase(), item.item_id.toUpperCase() + ' · ' + ratio, parts.join(''));
}

export function renderThumb(machine, phases, item) {
  const { gears, id, title } = machine;
  const ratio = item.spec.target_num + '/' + item.spec.target_den;
  const left = Math.min(...gears.map(g => g.x - g.teeth / 2));
  const right = Math.max(...gears.map(g => g.x + g.teeth / 2));
  const top = Math.min(...gears.map(g => g.y - g.teeth / 2));
  const bottom = Math.max(...gears.map(g => g.y + g.teeth / 2));
  const scale = Math.min(164 / (right-left), 86 / (bottom-top));
  const tx = fmt(94 - scale * (right + left) / 2);
  const ty = fmt(48 - scale * (bottom + top) / 2);
  const parts = [];
  for (const level of [0,1]) for (const [i,g] of gears.entries()) {
    if (g.layer !== level) continue;
    const r = g.teeth / 2;
    const color = i === machine.output ? '#a3d9bb' : i === machine.input ? '#ffda85' : level ? '#e6a77f' : '#d7b783';
    const phase = fmt(360 * phases[i] / (4 * g.teeth));
    const circle = (radius, attrs) => `<circle r="${fmt(radius)}" ${attrs}/>`;
    parts.push(`<g transform="translate(${g.x} ${g.y}) rotate(${phase})">`);
    parts.push(circle(r * .85, `fill="${color}"`));
    // One raised block per tooth, centered at the checker's mounted phase.
    parts.push(circle(r * .916, `fill="none" stroke="${color}" stroke-width="${fmt(r*.168)}" pathLength="${g.teeth}" stroke-dasharray=".52 .48" stroke-dashoffset=".26"`));
    parts.push(circle(r*.67,'fill="#273c33"'));
    for (const angle of [0,60,120]) parts.push(`<path d="M-${fmt(r*.72)} 0H${fmt(r*.72)}" transform="rotate(${angle})" stroke="${color}" stroke-width="${fmt(r*.13)}"/>`);
    parts.push(circle(r*.21,`fill="${color}"`), circle(r*.09,'fill="#1a312b"'), '</g>');
  }
  return plate(title + ' · machine · ' + ratio, id.toUpperCase(), ratio,
    `<g transform="translate(${tx} ${ty}) scale(${fmt(scale)})">${parts.join('')}</g>`);
}

export function makeThumbs(projectRoot = root, check = false) {
  const destination = join(projectRoot,'thumbs');
  const studies = read(join(projectRoot,'tools/plinth-studies.json'));
  const reserved = new Set(read(join(projectRoot,'desk/kit.json')).seedIds);
  const files = new Set(readdirSync(join(projectRoot,'machines')));
  const wanted = new Map();
  const items = readdirSync(join(projectRoot,'desk/items')).filter(f => /^a\d{3}\.json$/.test(f)).sort()
    .map(file => read(join(projectRoot,'desk/items', file)));
  for (const item of items) {
    const id = item.item_id;
    const filled = files.has(id+'.json');
    if (!filled && reserved.has(id)) continue;
    if (!filled && !studies[id]) throw new Error('missing plinth study for '+id);
    const name = (filled ? '' : 'slot-') + id + '.svg';
    let svg;
    if (filled) {
      const raw = readMachineText(join(projectRoot, 'machines', id+'.json'));
      const result = inspectMachine(raw, { expectedId:id, spec:item.spec });
      if (!result.ok) throw new Error(id + ' preview: ' + result.errors[0]);
      svg = renderThumb(result.machine, result.phase_quarters, item);
    } else {
      svg = renderStudy(item, studies[id]);
    }
    if (Buffer.byteLength(svg) >= 20000) throw new Error(name+' exceeds its preview budget');
    wanted.set(name, svg);
    // Keep the commissioning record's published preview URL valid after a fill.
    if (filled && !reserved.has(id)) wanted.set('slot-' + id + '.svg', svg);
  }
  if (!check) mkdirSync(destination, { recursive:true });
  const previous = new Set(readdirSync(destination));
  for (const [name, svg] of wanted) {
    const path = join(destination, name);
    if (!previous.has(name) || readFileSync(path,'utf8') !== svg) {
      if (check) throw new Error('outdated thumbnail '+name);
      writeFileSync(path, svg);
    }
  }
  for (const name of previous) if (/^(slot-)?a\d{3}\.svg$/.test(name) && !wanted.has(name)) {
    if (check) throw new Error('obsolete thumbnail '+name);
    unlinkSync(join(destination, name));
  }
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) makeThumbs(root, process.argv.includes('--check'));
