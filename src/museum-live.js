export const project = 'gear-museum';
export const activityInterval = 15000;
const states = new Set(['claimed', 'submitted', 'checked', 'agreeing']);
const kinds = new Set(['accepted', 'removed', 'released', 'rejected']);
const validId = id => typeof id === 'string' && /^k\d{3}$/.test(id);
export const credit = name => typeof name === 'string' && /^[~@]?[a-z0-9][a-z0-9-]{0,38}$/i.test(name) ? name : 'a contributor';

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
  board = null;

  publish(index, now = Date.now()) {
    const rawItems = Array.isArray(index?.items) ? index.items : null;
    if (!rawItems || (index.open_slots !== undefined && !Array.isArray(index.open_slots))) {
      throw Error('Invalid catalogue');
    }
    const builtItems = rawItems.filter(p => p.built === true);
    const previous = new Map((this.index?.items ?? []).filter(p => p.built === true).map(p => [p.id, p]));
    const next = new Map(builtItems.map(p => [p.id, p]));
    const at = new Date(now).toISOString();
    if (this.index) {
      for (const [id, part] of next) {
        if (!previous.has(id) && !this.withdrawn.has(id)) {
          this.observed.set(id, { item_id: id, at, kind: 'accepted', handle: part.builder });
        }
      }
      for (const [id, part] of previous) {
        if (!next.has(id)) {
          this.observed.set(id, { item_id: id, at, kind: 'removed', handle: part.builder });
        }
      }
    }
    for (const [id, removal] of this.withdrawn) {
      const published = next.get(id);
      const accepted = this.recent.get(id);
      if (!published) { this.withdrawn.delete(id); continue; }
      if (removal.record === undefined) removal.record = JSON.stringify(published);
      if (accepted?.kind !== 'accepted') continue;
      const knownReplacement = accepted.handle && (removal.bootstrap || accepted.handle !== removal.handle) && accepted.handle === published.builder;
      if (knownReplacement || JSON.stringify(published) !== removal.record) this.withdrawn.delete(id);
    }
    this.index = index;
  }

  activity(page) {
    if (typeof page?.cursor !== 'string' || !Array.isArray(page.live) || !Array.isArray(page.events)) {
      throw Error('Invalid activity');
    }
    this.live = new Map(page.live.filter(r => validId(r?.item_id) && states.has(r.state)).map(r => [r.item_id, r]));
    for (const e of page.events) {
      if (!validId(e?.item_id) || !Number.isSafeInteger(e.seq) || !kinds.has(e.kind)) continue;
      if ((this.recent.get(e.item_id)?.seq ?? -1) >= e.seq) continue;
      this.recent.set(e.item_id, e);
      this.observed.delete(e.item_id);
      if (e.kind === 'removed') {
        const p = (this.index?.items ?? []).find(x => x.id === e.item_id);
        this.withdrawn.set(e.item_id, { record: JSON.stringify(p), handle: e.handle, bootstrap: !this.cursor });
      } else if (e.kind === 'accepted' && this.withdrawn.has(e.item_id)) {
        const published = (this.index?.items ?? []).find(x => x.id === e.item_id);
        const old = this.withdrawn.get(e.item_id);
        old.bootstrap = !this.cursor;
        if (published && (!this.cursor || e.handle !== old.handle) && e.handle === published.builder) {
          this.withdrawn.delete(e.item_id);
        }
      }
    }
    this.cursor = page.cursor;
  }

  parts() {
    return (this.index?.items ?? []).filter(p => p.built === true && !this.withdrawn.has(p.id));
  }

  openSlots(fallback = []) {
    // A published empty list means the collection is complete. Only use the
    // commissioning list when the registry omitted the open_slots field.
    const built = new Set(this.parts().map(p => p.id));
    return (this.index?.open_slots ?? [...fallback])
      .filter(row => !built.has(row.id) && !this.board?.merged.has(row.id));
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

export function watchMuseum(museum, changed, get = fetch, clock = globalThis) {
  let controller, timer, failures = 0, retryAt = 0;
  async function poll(signal) {
    const timeout = AbortSignal.any([signal, AbortSignal.timeout(8000)]);
    const published = readJSON('./parts/index.json', timeout, get).then(index => {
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

export function readBoard(page) {
  if (page?.project?.slug !== project || !Array.isArray(page.items)) return null;
  const items = page.items.filter(r => validId(r?.item_id));
  if (!items.length) return null;
  return {
    tickets: new Set(items.map(r => r.item_id)),
    open: items.filter(r => r.state === 'open').length,
    openIds: new Set(items.filter(r => r.state === 'open').map(r => r.item_id)),
    merged: new Set(items.filter(r => r.state === 'merged').map(r => r.item_id)),
  };
}

export function isFounding(id, board) {
  return Boolean(board) && !board.tickets.has(id);
}

export function countLine(parts, board) {
  const word = n => n === 1 ? 'part' : 'parts';
  if (!board) return `${parts.length} ${word(parts.length)} built`;
  // Published exhibits stay visible while the desk board catches up.
  const ids = new Set([...board.tickets, ...parts.map(p => p.id)]);
  const awaitingBoard = parts.filter(p => board.openIds?.has(p.id)).length;
  const open = Math.max(0, board.open - awaitingBoard);
  return `${parts.length} ${word(parts.length)} built · ${open} open of ${ids.size} slots`;
}
