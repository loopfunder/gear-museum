import { project } from './museum-live.js';

export function presence(draw, load = () => import('https://loopfunder.com/js/world-presence.js')) {
  let generation = 0, wanted = false, channel, joining, last = -Infinity, timer, point;
  let queue = Promise.resolve();
  const clamp = value => Math.max(0, Math.min(0.999, value));
  function send() {
    timer = undefined;
    if (!channel || !point) return;
    last = performance.now();
    try { channel.move(point); } catch { /* Optional service. */ }
  }
  return {
    enable(on) {
      if (wanted === on) return queue;
      wanted = on;
      const turn = ++generation;
      clearTimeout(timer);
      timer = point = undefined;
      try { (channel ?? joining)?.leave(); } catch { /* Already disconnected. */ }
      channel = joining = null;
      draw([], null);
      queue = queue.then(async () => {
        if (!on || turn !== generation) return;
        try {
          const api = await load();
          if (turn !== generation) return;
          joining = api.createPresence?.() ?? api;
          const instance = joining;
          const session = await instance.join(project, { onChange(state) {
            if (turn !== generation) return;
            if (!state?.enabled || !Array.isArray(state.visitors)) { draw([], null); return; }
            const peers = [];
            for (const v of state.visitors.slice(0, 100)) {
              if (!v || v.key === state.selfKey || !Number.isFinite(v.x) || !Number.isFinite(v.y)) continue;
              peers.push({ x: clamp(v.x), y: clamp(v.y), slot: /^k\d{3}$/.test(v.slot) ? v.slot : null,
                label: typeof v.handle === 'string' && /^[a-z0-9][a-z0-9-]{0,38}$/i.test(v.handle) ? v.handle : 'a visitor' });
              if (peers.length === 50) break;
            }
            draw(peers, Number.isSafeInteger(state.count) && state.count >= 0 ? state.count : peers.length + 1);
          } });
          if (joining === instance) joining = null;
          if (session?.active === false || session === false) return;
          const joined = session?.move ? session : instance;
          if (turn !== generation) joined.leave();
          else { channel = joined; send(); }
        } catch { /* The floor is usable without presence. */ }
      });
      return queue;
    },
    move(next) {
      if (!wanted || !Number.isFinite(next.x) || !Number.isFinite(next.y) || !/^k\d{3}$/.test(next.slot)) return;
      point = { x: clamp(next.x), y: clamp(next.y), slot: next.slot };
      if (timer === undefined && channel) timer = setTimeout(send, Math.max(0, 200 - (performance.now() - last)));
    },
  };
}
