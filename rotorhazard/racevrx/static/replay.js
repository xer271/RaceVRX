// The Replay page: RotorHazard's saved races with every pilot's recording from RaceVRX, all at the same moment of the
// race. A recording's file starts at start_ms (epoch), so race time t is at start_ms(race) + t in it.
const $ = (s, el = document) => el.querySelector(s), $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
function toast(text) {
  $('.rp-toast')?.remove();
  const el = document.createElement('div');
  el.className = 'rp-toast';
  el.textContent = text;
  (document.fullscreenElement || document.body).append(el);
  setTimeout(() => el.remove(), 4000);
}

const COLORS = ['#a970ff', '#4ade80', '#fb923c', '#38bdf8', '#f87171', '#facc15', '#f472b6', '#a3e635'];
const LEAD = 5, TAIL = 3;       // seconds shown before the start and after the last crossing
const FAR = 0.25, NEAR = 0.03;  // seconds a video may be off: more is a jump, in between it runs a little faster or slower

// 72860 (ms) -> "1:12.860"
export function lapTime(ms) {
  const s = Math.round(ms) / 1000, m = Math.floor(s / 60);
  return m ? `${m}:${(s - m * 60).toFixed(3).padStart(6, '0')}` : s.toFixed(3);
}
const raceTime = t => `${t < 0 ? '−' : ''}${Math.floor(Math.abs(t) / 60)}:${(Math.floor(Math.abs(t) * 10) % 600 / 10).toFixed(1).padStart(4, '0')}`;

// Pure: a pilot's crossings (ms since the start) -> laps [{n, from, to, ms}]. n 0: the run from the start to the gate,
// unless the format counts it as lap 1 (firstLap)
export function lapsOf(crossings, firstLap) {
  return crossings.map((to, i) => ({n: i + (firstLap ? 1 : 0), from: i ? crossings[i - 1] : 0, to, ms: to - (i ? crossings[i - 1] : 0)}));
}

// Pure: where this browser finds RaceVRX. The plugin's address is as RotorHazard's computer sees it: 127.0.0.1 there is
// RotorHazard's computer, by the name this page was opened with
export function videoBase(address, pageHost) {
  const u = new URL(address), here = h => /^(localhost|127\.\d+\.\d+\.\d+)$/.test(h);
  if (here(u.hostname)) u.hostname = here(pageHost) ? '127.0.0.1' : pageHost;
  return u.origin;
}

// Pure: the answer of /replay/data -> races, newest first. Times in seconds of the race.
export function readRaces(j, base) {
  const races = [];
  for (const r of j.races) {
    r.id = String(r.start).replace(/\D/g, '');
    let last = 0;
    r.pilots = r.pilots.map((p, i) => {
      const laps = lapsOf(p.laps, r.first_lap), full = laps.filter(l => l.n > 0);
      last = Math.max(last, (p.laps.at(-1) || 0) / 1000);
      return {...p, laps, best: full.length ? Math.min(...full.map(l => l.ms)) : 0,
        color: /^#[0-9a-f]{6}$/i.test(p.color) ? p.color : COLORS[(p.seat - 1) % COLORS.length]};
    });
    r.to = Math.max(last, r.length_s || 0) + TAIL;
    r.from = -LEAD;
    for (const p of r.pilots)
      p.clips = j.videos.filter(v => v.slot === p.seat)
        .map(v => ({url: base + v.url, from: (v.start_ms - r.start_ms) / 1000, to: ((v.end_ms || j.now_ms) - r.start_ms) / 1000}))
        .filter(c => c.to > 0 && c.from < Math.max(last, r.length_s || 0));
    r.video = r.pilots.some(p => p.clips.length);
    if (r.video) {  // no empty ends: the race may have been stopped early
      const clips = r.pilots.flatMap(p => p.clips);
      r.to = Math.max(last + 0.5, Math.min(r.to, Math.max(...clips.map(c => c.to))));
      r.from = Math.min(0, Math.max(r.from, Math.min(...clips.map(c => c.from))));
    }
    races.push(r);
  }
  return races.sort((a, b) => b.start_ms - a.start_ms);
}

function view(el) {
  let races = [], race = null, player = null, filter = '', again = 0;
  el.innerHTML = `
    <p class="rp-note" id="rp-note"></p>
    <div class="rp-layout">
      <div class="rp-card rp-list"><div class="rp-find"><input type="text" id="rp-find" placeholder="Find a pilot, heat or class" aria-label="Find a pilot, heat or class"></div><div id="rp-races"></div></div>
      <div id="rp-main"></div>
    </div>`;
  const list = $('#rp-races', el), main = $('#rp-main', el);

  function drawList() {
    const words = filter.toLowerCase().split(/\s+/).filter(Boolean);
    const shown = races.filter(r => {
      const text = [r.heat, r.class, `round ${r.round}`, ...r.pilots.map(p => p.name)].join(' ').toLowerCase();
      return words.every(w => text.includes(w));
    });
    let day = '';
    list.innerHTML = shown.map(r => {
      const d = new Date(r.start_ms), dd = d.toLocaleDateString(undefined, {weekday: 'short', day: 'numeric', month: 'short', year: 'numeric'});
      const head = dd === day ? '' : `<div class="rp-day">${esc(day = dd)}</div>`;
      return `${head}<button class="rp-race ${r.id === race?.id ? 'on' : ''}" data-id="${esc(r.id)}">
        <span class="rp-l1"><b>${esc(r.heat)}</b><span class="rp-faint">Round ${esc(r.round)}</span><span class="rp-faint rp-has ${r.video ? 'yes' : ''}">${r.video ? 'Video' : 'No video'}</span></span>
        <span class="rp-l2">${d.toLocaleTimeString(undefined, {hour: '2-digit', minute: '2-digit'})} · ${esc(r.pilots.map(p => p.name).join(', ') || 'no pilots')}</span></button>`;
    }).join('') || (races.length ? '<div class="rp-empty">Nothing found</div>' : '');
  }

  function open(r) {
    race = r;
    player?.close();
    player = r ? play(main, r) : null;
    if (!r) {
      main.innerHTML = `<div class="rp-card"><div class="rp-empty"><b>No races yet</b>
        Races appear here when they are saved. RaceVRX records them by itself while Record races is on (Settings, RaceVRX Sync).</div></div>`;
    }
    drawList();
  }

  async function load() {
    let j;
    clearTimeout(again);
    try {
      const res = await fetch('/replay/data', {cache: 'no-store'});
      if (!res.ok) throw 0;
      j = await res.json();
    } catch { again = setTimeout(load, 5000); return; }
    const base = videoBase(j.racevrx, location.hostname);
    if (!j.problem) await fetch(base + '/api/replay/clock', {signal: AbortSignal.timeout(3000)}).catch(() => { j.problem = 'network'; });
    if (j.problem) j.videos = [];
    $('#rp-note', el).textContent = {
      '': '',
      old: 'There are no videos: this version of RaceVRX cannot show them here. Update it to 0.3.1 or newer.',
      away: `There are no videos: RaceVRX does not answer at ${j.racevrx}. Start it, or correct its address under Settings, RaceVRX Sync.`,
      network: `There are no videos: this device cannot reach RaceVRX at ${base}. Turn on "Allow other devices on the network" in RaceVRX's settings and restart it.`,
    }[j.problem];
    races = readRaces(j, base);
    // RaceVRX was closed, or a recording was still being finished: look again
    const open_end = v => !v.end_ms && races[0] && v.start_ms < races[0].start_ms + races[0].to * 1000;
    if (j.problem || j.videos.some(open_end)) again = setTimeout(load, 10000);
    const want = race?.id || location.hash.slice(1);
    const r = races.find(x => x.id === want) || races[0] || null;
    // the race on screen only starts over when it has changed: someone may be watching it
    const key = x => x && JSON.stringify([x.rev, x.pilots.map(p => p.clips.map(c => [c.url, Math.round(Math.min(c.to, x.to))]))]);
    if (!r || !race || key(r) !== key(race)) open(r);
    else drawList();
  }

  list.onclick = e => {
    const b = e.target.closest('[data-id]');
    if (!b) return;
    history.replaceState(null, '', '#' + b.dataset.id);
    open(races.find(r => r.id === b.dataset.id));
  };
  $('#rp-find', el).oninput = e => { filter = e.target.value; drawList(); };
  // RotorHazard's own connection, made by its page script once the page is ready
  jQuery(() => socket.on('racevrx_replay', load));
  load();
}

// One race: the videos, the controls, the timeline and the laps
function play(main, race) {
  const span = race.to - race.from, pct = t => `${Math.max(0, Math.min(100, (t - race.from) / span * 100))}%`;
  const order = [...race.pilots].sort((a, b) => (a.pos || 99) - (b.pos || 99) || a.seat - b.seat);
  let layout = 'big';
  try { layout = localStorage.getItem('rp-layout') || 'big'; } catch { /* no storage */ }
  let big = (order.find(p => p.clips.length) || order[0])?.seat;
  const most = Math.max(0, ...race.pilots.map(p => p.laps.length));
  const lapHead = Array.from({length: most}, (_, i) => `<th>${race.first_lap ? i + 1 : i || 'Start'}</th>`).join('');
  main.innerHTML = `
    <div class="rp-card rp-player" tabindex="-1">
      <div class="rp-title"><b>${esc(race.heat)}</b><span class="rp-faint">Round ${esc(race.round)}${race.class ? ' · ' + esc(race.class) : ''}</span><div class="rp-spacer"></div>
        <div class="rp-seg" id="rp-lay"><button data-l="big">One big</button><button data-l="grid">All the same</button></div></div>
      ${race.video ? `<div class="rp-stage">${race.pilots.map(p => `
        <div class="rp-vid" data-seat="${p.seat}" style="--c:${p.color}"><video muted playsinline preload="auto"></video><span class="rp-none">No video</span>
          <span class="rp-cap"><b>${esc(p.name)}</b><i></i></span></div>`).join('')}</div>` : `
        <div class="rp-empty"><b>No video of this race</b>The lap times are below.</div>`}
      <div class="rp-ctl">
        <button id="rp-play" title="Play or pause (space)"></button>
        <span class="rp-time" id="rp-time"></span>
        <button data-go="-5" title="Left arrow">−5 s</button><button data-go="5" title="Right arrow">+5 s</button>
        <button data-step="-1" title="One picture back (,)">◂ Frame</button><button data-step="1" title="One picture on (.)">Frame ▸</button>
        <div class="rp-seg" id="rp-speed">${[0.25, 0.5, 1, 2].map(s => `<button data-s="${s}">${s}×</button>`).join('')}</div>
        <div class="rp-spacer"></div><button id="rp-full">Full screen</button>
      </div>
      <div class="rp-line" id="rp-line">
        ${race.pilots.map(p => `<div class="rp-lane" style="--c:${p.color}"><span class="rp-who">${esc(p.name)}</span><div class="rp-track">
          ${p.clips.map(c => `<i class="rp-clip" style="left:${pct(c.from)};right:calc(100% - ${pct(c.to)})"></i>`).join('')}
          ${p.laps.map(l => `<i class="rp-gate" style="left:${pct(l.to / 1000)}" title="${esc(p.name)}: ${l.n ? 'lap ' + l.n : 'first time through the gate'}, ${lapTime(l.ms)}"></i>`).join('')}</div></div>`).join('')}
        <div class="rp-over"><i class="rp-zero" style="left:${pct(0)}"></i><i class="rp-head"></i></div>
      </div>
      <div class="rp-tablebox"><table class="rp-laps"><thead><tr><th></th><th>Pilot</th><th>Laps</th><th>Best</th>${lapHead}</tr></thead><tbody>
        ${order.map(p => `<tr style="--c:${p.color}"><td>${p.pos || ''}</td><td><b class="rp-name">${esc(p.name)}</b></td><td>${p.laps.filter(l => l.n > 0).length}</td>
          <td>${p.best ? lapTime(p.best) : '–'}</td>${Array.from({length: most}, (_, i) => {
            const l = p.laps[i];
            return `<td>${l ? `<button class="rp-lap ${l.n && l.ms === p.best ? 'best' : ''}" data-seat="${p.seat}" data-lap="${i}" title="Watch it">${lapTime(l.ms)}</button>` : ''}</td>`;
          }).join('')}</tr>`).join('')}</tbody></table></div>
    </div>`;
  const box = $('.rp-player', main), stage = $('.rp-stage', main);
  const tiles = race.pilots.map(p => {
    const tile = $(`.rp-vid[data-seat="${p.seat}"]`, main);
    return {p, tile, v: tile && $('video', tile), note: tile && $('.rp-cap i', tile), clip: null};
  });
  const cells = $$('.rp-lap', main).map(b => ({b, seat: Number(b.dataset.seat), l: race.pilots.find(p => p.seat === Number(b.dataset.seat)).laps[b.dataset.lap]}));

  // ---- the race's clock: the big video's own while it plays, so that it never skips, and the others follow. Without one
  // (no clip here, or nothing from it for 3 s) the time that passes
  let t = 0, at = performance.now(), playing = false, speed = 1, raf = 0, waiting = 0, closed = false;
  function tick() {
    if (closed) return;
    const now = performance.now(), dt = (now - at) / 1000;
    at = now;
    if (playing) {
      const m = tiles.find(x => x.p.seat === big), has = m?.v && m.clip && !m.v.error && !m.v.ended;
      const its = has && !m.v.seeking && !m.v.paused && m.v.readyState > 1 ? m.clip.from + m.v.currentTime : t;
      waiting = has && Math.abs(its - t) < .001 ? waiting + dt : 0;
      if (!has || waiting > 3 || Math.abs(its - t) > 1) t += dt * speed;
      else t = its;
      if (t >= race.to) t = race.to, setPlaying(false);
    }
    sync();
    draw();
    raf = playing ? requestAnimationFrame(tick) : 0;
  }
  function sync() {
    for (const x of tiles) {
      if (!x.v) continue;
      const clip = x.p.clips.find(c => t >= c.from && t < c.to) || null;
      if (clip !== x.clip) {
        x.clip = clip;
        x.tile.classList.toggle('none', !clip);
        if (clip) x.v.src = clip.url;
        else x.v.pause();
      }
      if (!clip) continue;
      const want = t - clip.from, off = want - x.v.currentTime;
      if (!playing) {
        if (!x.v.paused) x.v.pause();
        if (Math.abs(off) > 0.002 && !x.v.seeking) x.v.currentTime = want;
        continue;
      }
      if (x.v.seeking) continue;
      if (Math.abs(off) > FAR) x.v.currentTime = want;
      const rate = speed * (Math.abs(off) > NEAR ? 1 + Math.max(-.15, Math.min(.15, off)) : 1);
      if (Math.abs(x.v.playbackRate - rate) > .005) x.v.playbackRate = rate;
      if (x.v.paused) x.v.play().catch(() => {});
    }
  }
  function draw() {
    $('#rp-time', main).textContent = raceTime(t);
    $('.rp-head', main).style.left = pct(t);
    for (const {b, l} of cells) b.classList.toggle('now', t * 1000 >= l.from && t * 1000 < l.to);
    for (const x of tiles) {
      if (!x.note) continue;
      const l = x.p.laps.find(l => t * 1000 >= l.from && t * 1000 < l.to), done = x.p.laps.findLast(l => l.n && l.to <= t * 1000);
      const text = [l && t >= 0 ? (l.n ? `Lap ${l.n}` : 'Start') : '', done ? lapTime(done.ms) : ''].filter(Boolean).join(' · ');
      if (x.note.textContent !== text) x.note.textContent = text;
    }
  }
  function setPlaying(on) {
    if (on && t >= race.to - .05) t = race.from;
    playing = on && !!race.video;
    at = performance.now(), waiting = 0;
    $('#rp-play', main).innerHTML = playing ? '<svg viewBox="0 0 24 24" fill="currentColor"><path d="M6 5h4v14H6zM14 5h4v14h-4z"/></svg>' : '<svg viewBox="0 0 24 24" fill="currentColor"><path d="M7 4l13 8-13 8z"/></svg>';
    if (!raf) raf = requestAnimationFrame(tick);
  }
  function seek(to) {
    t = Math.max(race.from, Math.min(race.to, to));
    at = performance.now(), waiting = 0;
    if (!raf) raf = requestAnimationFrame(tick);
  }
  // a paused picture that was still being fetched when the clock moved on: go to the right one when it is there
  for (const x of tiles) if (x.v) for (const e of ['seeked', 'loadedmetadata']) x.v.addEventListener(e, () => { if (!playing && !closed) sync(); });
  for (const x of tiles) x.v?.addEventListener('error', () => { if (!closed && x.clip) { x.tile.classList.add('none'); toast(`Could not play ${x.p.name}'s video`); } });

  function setBig(seat) {
    big = seat;
    for (const x of tiles) x.tile?.classList.toggle('big', x.p.seat === seat);
  }
  function setLayout(l) {
    layout = l;
    try { localStorage.setItem('rp-layout', l); } catch { /* no storage */ }
    $$('#rp-lay button', main).forEach(b => b.classList.toggle('on', b.dataset.l === l));
    if (!stage) return;
    stage.classList.toggle('grid', l === 'grid');
    stage.classList.toggle('solo', tiles.length === 1);
    const beside = Math.max(1, tiles.length - 1), across = beside > 4 ? 2 : 1;
    stage.style.setProperty('--across', across);
    stage.style.setProperty('--n', Math.ceil(beside / across));
    stage.style.setProperty('--cols', Math.ceil(Math.sqrt(tiles.length)));
    stage.style.setProperty('--rows', Math.ceil(tiles.length / Math.ceil(Math.sqrt(tiles.length))));
  }
  function setSpeed(s) {
    speed = s;
    $$('#rp-speed button', main).forEach(b => b.classList.toggle('on', Number(b.dataset.s) === s));
  }
  const step = d => { setPlaying(false); seek(t + d / 60); };

  box.onclick = e => {
    const b = e.target.closest('button'), tile = e.target.closest('.rp-vid');
    if (tile) { if (layout === 'grid' || Number(tile.dataset.seat) === big) setPlaying(!playing); else setBig(Number(tile.dataset.seat)); return; }
    if (!b) return;
    if (b.id === 'rp-play') setPlaying(!playing);
    else if (b.dataset.go) seek(t + Number(b.dataset.go));
    else if (b.dataset.step) step(Number(b.dataset.step));
    else if (b.dataset.s) setSpeed(Number(b.dataset.s));
    else if (b.dataset.l) setLayout(b.dataset.l);
    else if (b.id === 'rp-full') document.fullscreenElement ? document.exitFullscreen() : box.requestFullscreen?.().catch(() => toast('Full screen is not available here'));
    else if (b.dataset.lap) {  // from just before the lap begins
      setBig(Number(b.dataset.seat));
      seek(cells.find(c => c.b === b).l.from / 1000 - 1);
      stage?.scrollIntoView({block: 'nearest'});
      if (race.video) setPlaying(true);
    }
  };
  const line = $('#rp-line', main), over = $('.rp-over', main);
  const seekTo = e => { const r = over.getBoundingClientRect(); seek(race.from + (e.clientX - r.left) / r.width * span); };
  line.onpointerdown = e => { line.setPointerCapture(e.pointerId); seekTo(e); };
  line.onpointermove = e => { if (line.hasPointerCapture(e.pointerId)) seekTo(e); };
  const key = e => {
    if (e.target.closest?.('input, select, textarea') || e.ctrlKey || e.altKey || e.metaKey) return;
    const go = {' ': () => setPlaying(!playing), ArrowLeft: () => seek(t - 5), ArrowRight: () => seek(t + 5), ',': () => step(-1), '.': () => step(1)}[e.key];
    if (go) e.preventDefault(), go();
  };
  addEventListener('keydown', key);
  setBig(big);
  setLayout(layout);
  setSpeed(1);
  for (const x of tiles) x.tile?.classList.add('none');
  setPlaying(false);
  return {close() {
    closed = true;
    cancelAnimationFrame(raf);
    removeEventListener('keydown', key);
    for (const x of tiles) if (x.v) x.v.pause(), x.v.removeAttribute('src'), x.v.load();  // let go of the file
  }};
}

const root = document.getElementById('replay');
if (root) view(root);
