import { credit, deskUrl, installations, project, readJSON, replaySteps } from './museum-live.js';

export function mountPlayer({ getMachines, render, mode, reduced }) {
  const el = id => document.getElementById(id);
  const slider = el('scrub'), play = el('replay-play');
  let active = false, steps, snapshot, historyRequest, position = 0, timer, generation = 0, truncated = false;

  function pause() {
    clearTimeout(timer);
    timer = undefined;
    play.textContent = position && position === steps?.length ? 'Play again' : 'Play';
  }
  function seek(value, highlight = false) {
    position = value;
    slider.value = value;
    const event = steps[value - 1], visible = installations(steps, value);
    const end = value === steps.length;
    const count = end ? getMachines().length : visible.size;
    const date = event?.at ? new Date(event.at).toLocaleString('en-GB', { timeZone: 'UTC' }) + ' UTC' : '';
    const caption = event ? event.row.item_id.toUpperCase() +
      (event.remove ? ' removed' : ' placed by ' + credit(event.row.handle)) : 'Before the first placement';
    const text = [caption, date || (event ? 'Date unrecorded' : ''), count + (count === 1 ? ' machine' : ' machines'),
      end ? 'Present gallery' : '', truncated ? 'Partial history' : ''].filter(Boolean).join(' · ');
    if (el('replay-caption').textContent !== text) el('replay-caption').textContent = text;
    slider.setAttribute('aria-valuetext', text);
    render({ visible, end, snapshot, inspection: event?.remove ? null : event?.row.item_id, arrival: highlight && !event?.remove ? event?.row.item_id : null });
  }
  function start() {
    if (!steps?.length) return;
    if (position === steps.length) seek(0);
    play.textContent = 'Pause';
    const interval = Math.min(250, 40000 / steps.length) / Number(el('replay-speed').value);
    const origin = performance.now();
    const initial = position;
    function advance() {
      const elapsed = performance.now() - origin;
      const next = Math.min(steps.length, initial + Math.floor(elapsed / interval));
      if (next > position) seek(next, true);
      if (position === steps.length) { pause(); return; }
      const due = origin + (position + 1 - initial) * interval;
      timer = setTimeout(advance, Math.max(8, due - performance.now()));
    }
    timer = setTimeout(advance, Math.max(8, interval));
  }
  async function sync() {
    const next = new URLSearchParams(location.search).get('replay') === '1';
    if (next === active) return;
    active = next;
    const turn = ++generation;
    pause();
    steps = null;
    el('replay-panel').hidden = !next;
    el('happening').hidden = el('replay-link').hidden = next;
    mode(next);
    if (!next) { render(null); return; }
    render({ visible: new Map(), end: false });
    slider.disabled = play.disabled = true;
    el('replay-caption').textContent = 'Opening history…';
    historyRequest ??= readJSON(deskUrl('timeline'), AbortSignal.timeout(6000))
      .then(data => data.project === project && Array.isArray(data.items) ? data : null).catch(() => null);
    const history = await historyRequest;
    if (turn !== generation) return;
    truncated = Boolean(history?.truncated);
    snapshot = getMachines();
    steps = replaySteps(snapshot, history);
    slider.max = steps.length;
    slider.disabled = play.disabled = !steps.length;
    seek(0);
    if (!reduced.matches && !document.hidden) start();
  }
  function navigate(on) {
    const url = new URL(location.href);
    if (on) url.searchParams.set('replay', '1');
    else url.searchParams.delete('replay');
    history.pushState(null, '', url);
    void sync();
    el(on ? 'back-live' : 'replay-link').focus();
  }
  el('replay-link').onclick = e => {
    if (e.ctrlKey || e.shiftKey || e.altKey || e.metaKey) return;
    e.preventDefault();
    navigate(true);
  };
  el('back-live').onclick = () => navigate(false);
  slider.oninput = () => { seek(slider.valueAsNumber); pause(); };
  play.onclick = () => timer === undefined ? start() : pause();
  el('replay-speed').onchange = () => { if (timer !== undefined) { pause(); start(); } };
  document.addEventListener('visibilitychange', () => { if (document.hidden) pause(); });
  reduced.addEventListener('change', () => { if (reduced.matches) pause(); });
  window.addEventListener('popstate', sync);
  return { sync, refresh() { if (active && steps && position === steps.length) seek(position); }, get active() { return active; } };
}
