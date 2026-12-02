import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

test('each open plinth offers its own reservation destination', async () => {
  const { claimUrl } = await import('../src/viewer.js');
  for (const id of ['a005', 'a017', 'a033']) {
    assert.equal(typeof claimUrl, 'function', 'viewer must link to a specific plinth');
    assert.equal(claimUrl(id), 'https://loopfunder.com/help-build/gear-museum?claim=' + id);
  }
});

import { Museum, countLine, installations, isFounding, markerLabel, readBoard, replaySteps, watchMuseum } from '../src/museum-live.js';
import { presence } from '../src/museum-presence.js';

const read = path => JSON.parse(readFileSync(new URL(path, import.meta.url)));
const fixture = read('./fixtures/museum-feed.json');
const index = machines => ({ machines, open_slots: [] });
const machine = { id:'a005', title:'Mounted machine', author:'~ada' };
test('the desk marks a plinth while its published machine supplies the artwork', () => {
  const m = new Museum();
  m.publish(index([]));
  const [claimed, submitted, accepted, removed, claimAgain, release] = fixture.transitions;
  m.activity(claimed);
  assert.equal(markerLabel(m.marker('a005')), 'Claimed by ~ada');
  m.activity(submitted);
  assert.equal(markerLabel(m.marker('a005')), 'Being checked · ~ada');
  for (const state of ['checked','agreeing']) {
    m.activity({...submitted,live:[{...submitted.live[0],state}]});
    assert.equal(markerLabel(m.marker('a005')), 'Being checked · ~ada');
  }
  m.activity(accepted);
  assert.equal(m.marker('a005').state, 'pending');
  assert.deepEqual(m.machines(), []);
  m.publish(index([machine]), Date.parse(accepted.events[0].at));
  assert.deepEqual(m.machines(), [machine]);
  m.activity(removed);
  m.publish(index([machine]));
  assert.deepEqual(m.machines(), []);
  assert.equal(m.marker('a005'), null);
  m.activity(accepted); // Duplicate earlier page cannot resurrect a removal.
  assert.deepEqual(m.machines(), []);
  m.activity(claimAgain);
  m.activity(release);
  assert.equal(m.marker('a006'), null);
  m.activity({...release,events:[{...release.events[0],seq:146,kind:'rejected'}]});
  assert.equal(m.marker('a006'), null);
});

test('a later acceptance waits for the previously withdrawn record to change', () => {
  const m = new Museum();
  m.publish(index([machine]));
  m.activity(fixture.transitions[3]);
  m.activity({...fixture.transitions[2],events:[{...fixture.transitions[2].events[0],seq:150}]});
  m.publish(index([machine]));
  assert.deepEqual(m.machines(), []);
  m.publish(index([{...machine,title:'Replacement'}]));
  assert.equal(m.machines()[0].title,'Replacement');
});

test('the replay leaves removed installations out and shows the refill as a normal arrival', () => {
  const machines = ['a001','a004','a009','a024'].map(id=>({ id, author:'a builder' }));
  const steps = replaySteps(machines,{items:[...fixture.timeline.items].reverse()});
  assert.deepEqual(steps.map(s => [s.row.item_id,!!s.remove]),
    [['a001',false],['a004',false],['a024',false],['a009',false]]);
  assert.ok(steps.every(s => !s.row.removed_at));
  assert.equal(installations(steps,0).size,0);
  assert.equal(installations(steps,2).get('a004').handle,'~sol-seed-c');
  assert.deepEqual([...installations(steps,4).keys()].sort(), machines.map(m=>m.id));
  assert.deepEqual(replaySteps(machines,null).map(s=>s.row.item_id),machines.map(m=>m.id));
});

test('an offline desk clears claims, backs off and keeps polling the published index', async () => {
  const m = new Museum(), requests = [], timers = [];
  let published = [], time = 100000, offline = false;
  const now = Date.now;
  Date.now = () => time;
  const clock = {setTimeout(fn,delay) { timers.push({fn,delay}); return fn; },clearTimeout() {timers.length=0;}};
  const running = watchMuseum(m,()=>{},async url => {
    requests.push(url);
    if (!url.startsWith('.')) {
      if (offline) throw Error('Offline');
      return Response.json(fixture.transitions[0]);
    }
    return Response.json(index(published));
  },clock);
  try {
    running(true);
    await new Promise(resolve=>setImmediate(resolve));
    assert.equal(timers[0].delay,15000);
    offline = true; time += 15000;
    await timers.shift().fn();
    assert.ok(requests.at(-1).endsWith('&since=140'));
    assert.equal(m.live.size,0);
    time += 15000; published = [machine]; requests.length = 0;
    await timers.shift().fn();
    assert.deepEqual(requests,['./machines/index.json']);
    assert.equal(m.machines()[0].id,'a005');
    running(false);
    assert.equal(timers.length,0);
  } finally { Date.now = now; running(false); }
});

test('visitors omit self, reject invalid points, bound markers and ignore callbacks after leaving', async () => {
  let state, callback, sent, left = 0;
  const service = presence((peers,count)=>{state={peers,count};},async()=>({
    async join(project,{onChange}) { assert.equal(project,'gear-museum'); callback=onChange; return {active:true,move(p){sent=p;},leave(){left++;}}; }
  }));
  await service.enable(true);
  service.move({x:2,y:-5,slot:'a005'});
  await new Promise(resolve => setTimeout(resolve,5));
  assert.deepEqual(sent,{x:.999,y:0,slot:'a005'});
  const raw = {key:'other',slot:'a006',handle:'<img>',x:10,y:-1};
  const update = {enabled:true,count:58,selfKey:'self',visitors:[{...raw,key:'self'}, {...raw,x:NaN},...Array(55).fill(raw)]};
  callback(update);
  assert.equal(state.peers.length,50);
  assert.deepEqual(state.peers[0],{slot:'a006',label:'a visitor',x:.999,y:0});
  await service.enable(false);
  callback(update);
  assert.deepEqual(state,{peers:[],count:null});
  assert.equal(left,1);
});

test('withdrawn plinth cards use the commissioning tier and effort shipped in the Pages tree', () => {
  const fallback = read('../src/plinths.json');
  const seeds = new Set(read('../desk/kit.json').seedIds);
  for (const row of fallback) {
    const item = read('../desk/items/'+row.id+'.json');
    assert.deepEqual(row,{id:item.item_id,title:item.title,tier:item.detail.tier,minutes:item.detail.effort.minutes});
    assert.ok(!seeds.has(row.id));
  }
  assert.equal(fallback.length,36-seeds.size);
});

test('the initial history can arrive before or after an index containing the former installation', () => {
  for (const deskFirst of [false,true]) {
    const m = new Museum();
    const former = { id:'a004',author:'~pilot-builder',title:'First installation' };
    const oldIndex = index([former]);
    if (!deskFirst) m.publish(oldIndex);
    m.activity(fixture.activity);
    m.publish(oldIndex);
    assert.deepEqual(m.machines(),[]);
    const replacement = { ...former,author:'~sol-seed-c',title:'New installation' };
    m.publish(index([replacement]));
    assert.deepEqual(m.machines(),[replacement]);
  }
});

test('replay retains acceptance order within one millisecond', () => {
  const items = [
    { item_id: 'a005', accepted_at: '2026-12-01T19:00:00.200920Z' },
    { item_id: 'a024', accepted_at: '2026-12-01T19:00:00.200319Z' },
  ];
  assert.deepEqual(replaySteps([], {items}).map(step => step.row.item_id), ['a024','a005']);
});

test('the count line splits founding and contributors\' machines and takes open and ticket numbers from the desk', () => {
  const ids = ['a001','a002','a003','a004','a009','a016','a019','a024','a027','a034','a035','a036'];
  const machines = ids.map(id => ({ id }));
  const items = Array.from({ length: 30 }, (_, i) => 'a' + String(i + 4).padStart(3, '0'))
    .map(item_id => ({ item_id, state: ['a004','a009','a016','a019','a024','a027'].includes(item_id) ? 'merged' : 'open' }));
  const board = readBoard({ project: { slug: 'gear-museum' }, items });
  assert.equal(countLine(machines, board), '12 machines built: 6 founding, 6 by contributors · 24 open of 30 tickets');
  assert.equal(isFounding('a034', board), true);
  assert.equal(isFounding('a024', board), false);
  // A merged ticket the catalogue has not published yet still counts; the open number is the desk's.
  const later = readBoard({ project: { slug: 'gear-museum' }, items: items.map(r => r.item_id === 'a005' ? { ...r, state: 'merged' } : r) });
  assert.equal(countLine(machines, later), '13 machines built: 6 founding, 7 by contributors · 23 open of 30 tickets');
  // Without a board read there are no open or ticket numbers and nothing is called founding.
  assert.equal(countLine(machines, null), '12 machines built');
  assert.equal(isFounding('a001', null), false);
  assert.equal(readBoard({ project: { slug: 'other' }, items }), null);
  assert.equal(readBoard({ error: 'rate limited' }), null);
});
