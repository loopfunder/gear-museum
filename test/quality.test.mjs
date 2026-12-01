import assert from 'node:assert/strict';
import test from 'node:test';
import { cpSync, existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { checkGear, checkSlot, driveDistance, driveProfile, fingerprint, loadSpec } from '../tools/desk-check/gear.mjs';
import { makeThumbs } from '../tools/make-thumbs.mjs';
import { makeItems } from '../tools/desk-check/make-items.mjs';

const root = new URL('../', import.meta.url);
const read = path => readFileSync(new URL(path,root),'utf8');
const starter = makeItems().find(item => item.item_id === 'a004');

function directory(t) {
  const dir = mkdtempSync(join(tmpdir(),'museum-quality-'));
  t.after(() => rmSync(dir,{recursive:true,force:true}));
  for (const name of ['desk/items','machines','tools']) mkdirSync(join(dir,name),{recursive:true});
  return dir;
}

test('slightly resizing an idler still fails after a mirror, translation, layer swap and reordered gears', () => {
  const original = JSON.parse(read('test/fixtures/a004.json'));
  const copy = structuredClone(original);
  copy.gears[1].teeth += 2;
  for (const gear of copy.gears.slice(1)) gear.x++;
  for (const gear of copy.gears.slice(2)) gear.y++;
  copy.gears = copy.gears.toReversed().map(g => ({ ...g, layer:1, x:40-g.x, y:g.y+1 }));
  copy.meshes = copy.meshes.map(pair=>pair.map(i=>3-i));
  copy.input=3;
  copy.output=0;
  const profile = driveProfile(original);
  const changed = driveProfile(copy);
  const score = driveDistance(profile,changed);
  assert.ok(score > 0 && score <= 2);
  assert.equal(score, driveDistance(changed,profile));
  assert.notEqual(fingerprint(copy),fingerprint(original));
  const peer = {name:'a099.json',key:fingerprint(original),profile};
  assert.match(checkGear(JSON.stringify(copy),{ spec:starter.spec,existing:[peer] }).errors[0],/distance to a099.json.*need at least 6/);
  const scaled = { ...original, gears:original.gears.map(g => ({ ...g, x:2*g.x, y:2*g.y, teeth:2*g.teeth })) };
  assert.ok(driveDistance(profile,driveProfile(scaled)) <= 2);
});

test('each independent quality minimum returns the achieved and required counts', () => {
  const raw = read('test/fixtures/a014.json');
  const {spec} = makeItems().find(item=>item.item_id==='a014');
  for (const [name,value,reason] of [
    ['min_engaged',7,/6 meshing wheels.*7 \(add 1\)/],
    ['min_sizes',7,/6 engaged tooth sizes.*7 \(add 1\)/],
    ['min_corners',4,/3 pegs turning a corner.*4 \(add 1\)/],
    ['min_shared',2,/1 shared working axles.*2 \(add 1\)/],
  ]) {
    assert.match(checkGear(raw,{spec:{...spec,quality:{...spec.quality,[name]:value}}}).errors[0],reason);
  }
});

test('only a base catalogue readback can use historical admission and the trusted limits are mandatory', t => {
  const dir=directory(t), specsDir=join(dir,'desk/items'), existingDir=join(dir,'machines');
  const itemPath=join(specsDir,'a004.json');
  writeFileSync(itemPath,JSON.stringify(starter));
  const text=read('test/fixtures/a004-lazy.json');
  writeFileSync(join(existingDir,'a004.json'),text);
  writeFileSync(join(dir,'desk/legacy.json'),'["a004"]');
  const args={specsDir,existingDir,itemId:'a004',text};
  assert.equal(checkSlot({...args,skipName:'a004.json'}).accepted,true);
  // A fresh addition to the now-empty directory has the same historical ID.
  rmSync(join(existingDir,'a004.json'));
  assert.match(checkSlot(args).reason,/2 meshing wheels.*4/);
  writeFileSync(join(dir,'desk/legacy.json'),'{"ids":[]}');
  assert.match(checkSlot(args).reason,/legacy/);
  const { quality, ...mechanics }=starter.spec;
  writeFileSync(itemPath,JSON.stringify({...starter,spec:mechanics}));
  assert.throws(()=>loadSpec(specsDir,'a004'),/needs quality limits/);
});

test('filling and reopening a plinth regenerate its actual and commissioned previews', t => {
  const dir=directory(t);
  for (const path of ['desk/items/a004.json','desk/kit.json','tools/plinth-studies.json']) cpSync(new URL(path,root),join(dir,path));
  const actual = join(dir,'thumbs/a004.svg'), preview=join(dir,starter.detail.preview);
  makeThumbs(dir);
  const ghost=readFileSync(preview,'utf8');
  assert.match(ghost,/starter plinth study/);
  const file=join(dir,starter.slot_path);
  writeFileSync(file,read('test/fixtures/a004.json'));
  makeThumbs(dir);
  const filled=readFileSync(actual,'utf8');
  assert.ok(Buffer.byteLength(filled)<20000);
  assert.notEqual(ghost,filled);
  assert.equal(readFileSync(preview,'utf8'),filled);
  assert.equal((filled.match(/pathLength="/g)??[]).length,4);
  makeThumbs(dir,true);
  rmSync(file);
  makeThumbs(dir);
  assert.equal(existsSync(actual),false);
  assert.equal(readFileSync(preview,'utf8'),ghost);
});

test('the published index moves a filled commission from the workshop to the collection', async () => {
  const { buildMachinesIndex } = await import('../tools/registry/registry-format.mjs');
  const reserved = ['a001'];
  const items = makeItems().filter(item => ['a001','a004','a014'].includes(item.item_id));
  const entry = { file:'a004.json', text:read('test/fixtures/a004.json'), name:'mechanic' };
  const { index } = buildMachinesIndex([entry],items,reserved);
  assert.deepEqual(index.machines.map(m => [m.id,m.tier,m.preview,m.author]),[
    ['a004','starter','thumbs/a004.svg','mechanic'],
  ]);
  assert.deepEqual(index.open_slots.map(s => s.id),['a014']);
  assert.deepEqual(index.open_slots[0].effort,items[2].detail.effort);
  const reopened = buildMachinesIndex([],items,reserved).index;
  assert.deepEqual(reopened.open_slots.map(s => s.id),['a004','a014']);
});
