export const project = 'gear-museum';
export const activityInterval = 15000;
const states = new Set(['claimed', 'submitted', 'checked', 'agreeing']);
const kinds = new Set(['accepted', 'removed', 'released', 'rejected']);
const validId = id => typeof id === 'string' && /^a\d{3}$/.test(id);
export const credit = name => typeof name === 'string' && /^[~@]?[a-z0-9][a-z0-9-]{0,38}$/i.test(name) ? name : 'a builder';

export function deskUrl(action, cursor) {
  const query = new URLSearchParams({ action, project });
  if (cursor) query.set('since', cursor);
  return 'https://loopfunder.com/api/desk?' + query;
}

export async function readJSON(url, signal, get = fetch) {
  const response = await get(url, { cache: 'no-cache', credentials: 'omit', signal });
  if (!response.ok) throw Error('Unavailable');
  return response.json();
}

export class Museum {
  index = null;
  cursor = '';
  live = new Map();
  recent = new Map();
  withdrawn = new Map();
  observed = new Map();

  publish(index, now = Date.now()) {
    if (!Array.isArray(index?.machines) || (index.open_slots !== undefined && !Array.isArray(index.open_slots))) throw Error('Invalid catalogue');
    const previous = new Map(this.index?.machines.map(m => [m.id, m]));
    const next = new Map(index.machines.map(m => [m.id, m]));
    const at = new Date(now).toISOString();
    if (this.index) {
      for (const [id, machine] of next) {
        if (!previous.has(id) && !this.withdrawn.has(id)) this.observed.set(id, { item_id: id, at, kind: 'accepted', handle: machine.author });
      }
      for (const [id, machine] of previous) {
        if (!next.has(id)) this.observed.set(id, { item_id: id, at, kind: 'removed', handle: machine.author });
      }
    }
    for (const [id, removal] of this.withdrawn) {
      const published = next.get(id);
      const accepted = this.recent.get(id);
      if (!published) { this.withdrawn.delete(id); continue; }
      if (removal.record === undefined) removal.record = JSON.stringify(published);
      if (accepted?.kind !== 'accepted') continue;
      const knownReplacement = accepted.handle && (removal.bootstrap || accepted.handle !== removal.handle) && accepted.handle === published.author;
      if (knownReplacement || JSON.stringify(published) !== removal.record) this.withdrawn.delete(id);
    }
    this.index = index;
  }

  activity(page) {
    if (typeof page?.cursor !== 'string' || !Array.isArray(page.live) || !Array.isArray(page.events))
      throw Error('Invalid activity');
    this.live = new Map(page.live.filter(r => validId(r?.item_id) && states.has(r.state)).map(r => [r.item_id, r]));
    for (const e of page.events) {
      if (!validId(e?.item_id) || !Number.isSafeInteger(e.seq) || !kinds.has(e.kind)) continue;
      if ((this.recent.get(e.item_id)?.seq ?? -1) >= e.seq) continue;
      this.recent.set(e.item_id, e);
      this.observed.delete(e.item_id);
      if (e.kind === 'removed') {
        const m = this.index?.machines.find(m => m.id === e.item_id);
        this.withdrawn.set(e.item_id, { record: JSON.stringify(m), handle: e.handle, bootstrap: !this.cursor });
      } else if (e.kind === 'accepted' && this.withdrawn.has(e.item_id)) {
        const published = this.index?.machines.find(m => m.id === e.item_id);
        const old = this.withdrawn.get(e.item_id);
        // The initial history may describe an older installation on this plinth.
        old.bootstrap = !this.cursor;
        if (published && (!this.cursor || e.handle !== old.handle) && e.handle === published.author) this.withdrawn.delete(e.item_id);
      }
    }
    this.cursor = page.cursor;
  }

  machines() {
    return (this.index?.machines ?? []).filter(m => !this.withdrawn.has(m.id));
  }

  event(id) {
    const seen = this.observed.get(id), desk = this.recent.get(id);
    if (seen && desk && seen.kind !== desk.kind && Date.parse(seen.at) > Date.parse(desk.at)) return seen;
    return desk ?? seen;
  }

  marker(id) {
    const row = this.live.get(id);
    if (row) return row;
    if (this.event(id)?.kind === 'accepted') return { state: 'pending', handle: this.event(id).handle };
    return null;
  }
}

export function markerLabel(row) {
  if (!row) return 'Open';
  if (row.state === 'pending') return 'Awaiting publication';
  return (row.state === 'claimed' ? 'Claimed by ' : 'Being checked · ') + credit(row.handle);
}

// Poll the two sources independently so an unavailable desk cannot delay the floor.
export function watchMuseum(museum, changed, get = fetch, clock = globalThis) {
  let controller, timer, failures = 0, retryAt = 0;
  async function poll(signal) {
    const timeout = AbortSignal.any([signal, AbortSignal.timeout(8000)]);
    const published = readJSON('./machines/index.json', timeout, get).then(index => {
      if (!signal.aborted) { museum.publish(index); changed(); }
    }).catch(() => { if (!signal.aborted) changed('index-error'); });
    const desk = Date.now() >= retryAt && readJSON(deskUrl('activity', museum.cursor), timeout, get).then(page => {
      if (signal.aborted) return;
      museum.activity(page);
      failures = retryAt = 0;
      changed();
    }).catch(() => {
      if (signal.aborted) return;
      retryAt = Date.now() + activityInterval * 2 ** Math.min(++failures, 4);
      museum.live.clear();
      changed();
    });
    await Promise.all([published, desk]);
  }
  return function visible(on) {
    if (on === Boolean(controller)) return;
    if (!on) {
      controller.abort();
      controller = null;
      clock.clearTimeout(timer);
      return;
    }
    controller = new AbortController();
    const { signal } = controller;
    async function cycle() {
      const start = Date.now();
      await poll(signal);
      if (!signal.aborted) timer = clock.setTimeout(cycle, Math.max(0, activityInterval - (Date.now() - start)));
    }
    void cycle();
  };
}

export function relative(at) {
  const minutes = Math.max(0, Math.floor((Date.now() - Date.parse(at)) / 60000));
  if (!Number.isFinite(minutes)) return 'Published collection';
  if (!minutes) return 'Just now';
  if (minutes < 60) return minutes + ' min ago';
  if (minutes < 1440) return Math.floor(minutes / 60) + ' h ago';
  return Math.floor(minutes / 1440) + ' d ago';
}

// The public replay leaves removed pieces out entirely; a refill arrives like any other placement.
export function replaySteps(machines, timeline) {
  const all = (timeline?.items ?? []).filter(r => validId(r?.item_id) && Number.isFinite(Date.parse(r.accepted_at)));
  const rows = all.filter(r => !r.removed_at);
  const covered = new Set(rows.map(r => r.item_id));
  const former = new Set(all.filter(r => r.removed_at).map(r => r.item_id));
  const steps = [];
  for (const r of rows) steps.push({ row: r, at: r.accepted_at, time: Date.parse(r.accepted_at) });
  for (const m of machines) if (!covered.has(m.id)) {
    steps.push({ row: { item_id: m.id, title: m.title, handle: m.author }, time: former.has(m.id) ? Infinity : -Infinity });
  }
  // Preserve the desk's fractional-second precision when events share a millisecond.
  const fraction = at => (at?.match(/\.(\d+)/)?.[1] ?? '').padEnd(9, '0').slice(3, 9);
  return steps.sort((a, b) => a.time - b.time || fraction(a.at).localeCompare(fraction(b.at)) ||
    a.row.item_id.localeCompare(b.row.item_id));
}

export function installations(steps, position) {
  const visible = new Map();
  for (const { row, remove } of steps.slice(0, position)) {
    if (!remove) visible.set(row.item_id, row);
    else if (visible.get(row.item_id) === row) visible.delete(row.item_id);
  }
  return visible;
}

// The desk's public board read: tickets, open and merged counts. Anything malformed counts as unavailable.
export function readBoard(page) {
  if (page?.project?.slug !== project || !Array.isArray(page.items)) return null;
  const items = page.items.filter(r => validId(r?.item_id));
  if (!items.length) return null;
  return {
    tickets: new Set(items.map(r => r.item_id)),
    open: items.filter(r => r.state === 'open').length,
    merged: new Set(items.filter(r => r.state === 'merged').map(r => r.item_id)),
  };
}

// A founding machine is in the museum without being a desk ticket.
export function isFounding(id, board) {
  return Boolean(board) && !board.tickets.has(id);
}

// One honest line: built machines split into founding and contributors' pieces, with the desk's open and
// ticket numbers. Without a board read it states the built number only.
export function countLine(machines, board) {
  const word = n => n === 1 ? 'machine' : 'machines';
  if (!board) return `${machines.length} ${word(machines.length)} built`;
  const founding = machines.filter(m => isFounding(m.id, board)).length;
  const contributors = board.merged.size;
  const built = founding + contributors;
  return `${built} ${word(built)} built: ${founding} founding, ${contributors} by contributors · ` +
    `${board.open} open of ${board.tickets.size} tickets`;
}
