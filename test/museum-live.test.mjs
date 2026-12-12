import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

test('each open plinth offers its own reservation destination', async () => {
  const { claimUrl } = await import('../src/viewer.js');
  for (const id of ['k015', 'k022', 'k030']) {
    assert.equal(typeof claimUrl, 'function', 'viewer must link to a specific plinth');
    assert.equal(claimUrl(id), 'https://loopfunder.com/help-build/gear-museum?claim=' + id);
  }
});

import { Museum, countLine, isFounding, markerLabel, readBoard, watchMuseum } from '../src/museum-live.js';
import { presence } from '../src/museum-presence.js';

const read = path => JSON.parse(readFileSync(new URL(path, import.meta.url)));
const fixture = read('./fixtures/museum-feed.json');
const index = items => ({ items: items.map(p => ({ built: true, ...p })), open_slots: [] });
const part = { id: 'k016', title: 'Timing Pulley GT2 30T Flanged', builder: '~ada' };

test('the desk marks a plinth while its published part supplies the geometry', () => {
  const m = new Museum();
  m.publish(index([]));
  const [claimed, submitted, accepted, removed, claimAgain, release] = fixture.transitions;
  m.activity(claimed);
  assert.equal(markerLabel(m.marker('k016')), 'Claimed by ~ada');
  m.activity(submitted);
  assert.equal(markerLabel(m.marker('k016')), 'Being checked · ~ada');
  for (const state of ['checked', 'agreeing']) {
    m.activity({ ...submitted, live: [{ ...submitted.live[0], state }] });
    assert.equal(markerLabel(m.marker('k016')), 'Being checked · ~ada');
  }
  m.activity(accepted);
  assert.equal(m.marker('k016').state, 'pending');
  assert.deepEqual(m.parts(), []);
  m.publish(index([part]), Date.parse(accepted.events[0].at));
  assert.equal(m.parts().length, 1);
  assert.equal(m.parts()[0].id, 'k016');
  m.activity(removed);
  m.publish(index([part]));
  assert.deepEqual(m.parts(), []);
  assert.equal(m.marker('k016'), null);
  m.activity(accepted); // Duplicate earlier page cannot resurrect a removal.
  assert.deepEqual(m.parts(), []);
  m.activity(claimAgain);
  m.activity(release);
  assert.equal(m.marker('k017'), null);
  m.activity({ ...release, events: [{ ...release.events[0], seq: 146, kind: 'rejected' }] });
  assert.equal(m.marker('k017'), null);
});

test('a later acceptance waits for the previously withdrawn record to change', () => {
  const m = new Museum();
  m.publish(index([part]));
  m.activity(fixture.transitions[3]);
  m.activity({ ...fixture.transitions[2], events: [{ ...fixture.transitions[2].events[0], seq: 150 }] });
  m.publish(index([part]));
  assert.deepEqual(m.parts(), []);
  m.publish(index([{ ...part, title: 'Replacement' }]));
  assert.equal(m.parts()[0].title, 'Replacement');
});

test('an offline desk clears claims, backs off and keeps polling the published index', async () => {
  const m = new Museum(), requests = [], timers = [];
  let published = [], time = 100000, offline = false;
  const now = Date.now;
  Date.now = () => time;
  const clock = { setTimeout(fn, delay) { timers.push({ fn, delay }); return fn; }, clearTimeout() { timers.length = 0; } };
  const running = watchMuseum(m, () => {}, async url => {
    requests.push(url);
    if (!url.startsWith('.')) {
      if (offline) throw Error('Offline');
      return Response.json(fixture.transitions[0]);
    }
    return Response.json(index(published));
  }, clock);
  try {
    running(true);
    await new Promise(resolve => setImmediate(resolve));
    assert.equal(timers[0].delay, 15000);
    offline = true; time += 15000;
    await timers.shift().fn();
    assert.ok(requests.at(-1).endsWith('&since=140'));
    assert.equal(m.live.size, 0);
    time += 15000; published = [part]; requests.length = 0;
    await timers.shift().fn();
    assert.deepEqual(requests, ['./parts/index.json']);
    assert.equal(m.parts()[0].id, 'k016');
    running(false);
    assert.equal(timers.length, 0);
  } finally { Date.now = now; running(false); }
});

test('visitors omit self, reject invalid points, bound markers and ignore callbacks after leaving', async () => {
  let state, callback, sent, left = 0;
  const service = presence((peers, count) => { state = { peers, count }; }, async () => ({
    async join(project, { onChange }) { assert.equal(project, 'gear-museum'); callback = onChange; return { active: true, move(p) { sent = p; }, leave() { left++; } }; }
  }));
  await service.enable(true);
  service.move({ x: 2, y: -5, slot: 'k015' });
  await new Promise(resolve => setTimeout(resolve, 5));
  assert.deepEqual(sent, { x: 0.999, y: 0, slot: 'k015' });
  const raw = { key: 'other', slot: 'k016', handle: '<img>', x: 10, y: -1 };
  const update = { enabled: true, count: 58, selfKey: 'self', visitors: [{ ...raw, key: 'self' }, { ...raw, x: NaN }, ...Array(55).fill(raw)] };
  callback(update);
  assert.equal(state.peers.length, 50);
  assert.deepEqual(state.peers[0], { slot: 'k016', label: 'a visitor', x: 0.999, y: 0 });
  await service.enable(false);
  callback(update);
  assert.deepEqual(state, { peers: [], count: null });
  assert.equal(left, 1);
});

test('withdrawn plinth cards use the commissioning tier and effort shipped in the Pages tree', () => {
  const fallback = read('../src/plinths.json');
  const seeds = new Set(read('../desk/kit.json').seedIds);
  for (const row of fallback) {
    const item = read('../desk/items/' + row.id + '.json');
    assert.deepEqual(row, { id: item.item_id, title: item.title, tier: item.detail.tier, minutes: item.detail.effort.minutes });
    assert.ok(!seeds.has(row.id));
  }
  assert.equal(fallback.length, 30 - seeds.size);
});

test('the initial history can arrive before or after an index containing the former installation', () => {
  for (const deskFirst of [false, true]) {
    const m = new Museum();
    const former = { id: 'k015', builder: '~pilot-builder', title: 'First installation' };
    const oldIndex = index([former]);
    if (!deskFirst) m.publish(oldIndex);
    m.activity(fixture.activity);
    m.publish(oldIndex);
    assert.deepEqual(m.parts(), []);
    const replacement = { ...former, builder: '~sol-seed-c', title: 'New installation' };
    m.publish(index([replacement]));
    assert.equal(m.parts()[0].title, 'New installation');
  }
});

test('the count line splits founding and contributors parts and takes open and slot numbers from the desk', () => {
  const seedIds = Array.from({ length: 14 }, (_, i) => 'k' + String(i + 1).padStart(3, '0'));
  const parts = [...seedIds, 'k015', 'k016'].map(id => ({ id, built: true }));
  const items = Array.from({ length: 30 }, (_, i) => 'k' + String(i + 1).padStart(3, '0'))
    .map(item_id => ({ item_id, state: (seedIds.includes(item_id) || ['k015', 'k016'].includes(item_id)) ? 'merged' : 'open' }));
  const board = readBoard({ project: { slug: 'gear-museum' }, items });
  assert.equal(countLine(parts, board), '16 parts built · 14 open of 30 slots');
  assert.equal(isFounding('k001', board), false);
  assert.equal(countLine(parts, null), '16 parts built');
  assert.equal(isFounding('k001', null), false);
  assert.equal(readBoard({ project: { slug: 'other' }, items }), null);
  assert.equal(readBoard({ error: 'rate limited' }), null);
});

test('an old desk snapshot cannot demote published parts or reopen a full collection', () => {
  const m = new Museum();
  const part = { id: 'k030', title: 'Reduction', built: true };
  const fallback = [part, { id: 'k016', title: 'Pulley' }];
  m.publish({ items: [part] });
  m.board = readBoard({ project: { slug: 'gear-museum' }, items: [
    { item_id: 'k030', state: 'open' },
    { item_id: 'k016', state: 'open' },
  ] });
  assert.deepEqual(m.openSlots(fallback).map(s => s.id), ['k016']);
  assert.equal(countLine(m.parts(), m.board), '1 part built · 1 open of 2 slots');
  m.publish({ items: [part], open_slots: [] });
  assert.deepEqual(m.openSlots(fallback), []);
});
