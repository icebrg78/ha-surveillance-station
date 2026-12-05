/*
 * ICEPRO-HEALTH: ss-health-card, camera disconnects read from Surveillance
 * Station's log (the surveillance_station/camera_health command, admins only).
 *
 * Per camera: how many times it dropped, the total and the longest downtime,
 * when it last dropped and whether it is down now, with a strip that marks
 * the outages across the chosen window. Tap a camera to list its outages.
 *
 * Loaded by ss-timeline-card.js (same version), so it needs no resource of
 * its own.
 *
 * Card options (all optional):
 *   title:    the heading (default: none)
 *   range:    the window shown first: 3h | 12h | today | 24h | 7d | 30d (default: today)
 *   show_all: list cameras that never dropped too (default: false)
 *   refresh:  seconds between reloads while shown (default: 60, 0 = never)
 */

const HEALTH_TAG = "ss-health-card";
const RANGES = [
  ["3h", "3 h"],
  ["12h", "12 h"],
  ["today", "Today"],
  ["24h", "24 h"],
  ["7d", "7 days"],
  ["30d", "30 days"],
];

const CSS = `
  :host { display: block; }
  ha-card { padding: 12px 0 8px; }
  h2 { margin: 0; padding: 0 16px 8px; font-size: 1.1em; font-weight: 600; }
  .bar { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; padding: 0 16px 10px; }
  .chip { padding: 5px 12px; border-radius: 16px; border: 1px solid var(--divider-color); background: none;
    color: var(--primary-text-color); font: inherit; font-size: 13px; cursor: pointer; }
  .chip.on { background: #d32f2f; border-color: #d32f2f; color: #fff; font-weight: 700; }
  .spacer { flex: 1; }
  .icon-btn { border: 0; background: none; color: var(--secondary-text-color); cursor: pointer; padding: 4px; font: inherit; font-size: 12px;
    display: inline-flex; align-items: center; gap: 4px; }
  .icon-btn ha-icon { --mdc-icon-size: 20px; }
  .busy ha-icon { animation: spin 1s linear infinite; }
  @keyframes spin { to { transform: rotate(360deg); } }
  .stats { display: flex; flex-wrap: wrap; gap: 8px; padding: 0 16px 12px; }
  .stat { flex: 1 1 0; min-width: 70px; background: var(--secondary-background-color); border-radius: 12px; padding: 8px 6px; text-align: center; }
  .stat b { display: block; font-size: 20px; font-weight: 800; line-height: 1.2; }
  .stat span { font-size: 12px; color: var(--secondary-text-color); }
  .stat small { display: block; font-size: 11px; color: var(--secondary-text-color); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .stat.bad b { color: #d32f2f; }
  .stat.ok b { color: #43a047; }
  .cam { border-top: 1px solid var(--divider-color); padding: 8px 16px; cursor: pointer; }
  .cam:hover { background: var(--secondary-background-color); }
  .head { display: flex; align-items: center; gap: 8px; }
  .dot { width: 10px; height: 10px; border-radius: 50%; flex: none; background: #43a047; }
  .dot.warn { background: #f57c00; }
  .dot.down { background: #d32f2f; box-shadow: 0 0 0 3px rgba(211,47,47,.25); }
  .name { flex: 1; min-width: 0; font-weight: 700; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .tag { display: inline-block; padding: 1px 8px; border-radius: 10px; font-size: 12px; font-weight: 700; color: #fff; background: #d32f2f; }
  .count { font-size: 13px; font-weight: 800; min-width: 28px; text-align: end; }
  .nums { display: flex; flex-wrap: wrap; gap: 4px 14px; font-size: 12px; color: var(--secondary-text-color); margin: 3px 0 5px 18px; }
  .nums b { color: var(--primary-text-color); font-weight: 600; }
  .strip { position: relative; height: 8px; margin-left: 18px; border-radius: 4px; background: rgba(67,160,71,.25); overflow: hidden; }
  .strip i { position: absolute; top: 0; bottom: 0; min-width: 2px; background: #d32f2f; }
  .axis { display: flex; justify-content: space-between; font-size: 10px; color: var(--secondary-text-color); margin: 2px 0 0 18px; }
  .list { margin: 6px 0 2px 18px; font-size: 12px; max-height: 220px; overflow-y: auto; }
  .list div { display: flex; justify-content: space-between; gap: 8px; padding: 2px 0; border-bottom: 1px dashed var(--divider-color); }
  .list div:last-child { border-bottom: 0; }
  .msg { padding: 12px 16px; color: var(--secondary-text-color); }
  .msg.err { color: #d32f2f; }
  .foot { padding: 6px 16px 0; font-size: 11px; color: var(--secondary-text-color); }
`;

function esc(s) {
  return String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
}

/** "55 s", "4 m 10 s", "2 h 05 m", "1 d 3 h". */
export function duration(sec) {
  sec = Math.max(0, Math.round(sec));
  if (sec < 60) return `${sec} s`;
  const m = Math.floor(sec / 60), s = sec % 60;
  if (m < 60) return s ? `${m} m ${s} s` : `${m} m`;
  const h = Math.floor(m / 60), mm = m % 60;
  if (h < 24) return `${h} h ${String(mm).padStart(2, "0")} m`;
  return `${Math.floor(h / 24)} d ${h % 24} h`;
}

/** The window [start, end] in epoch seconds for a range key, at `now` (ms). */
export function windowFor(key, now = Date.now()) {
  const end = Math.floor(now / 1000);
  const hours = { "3h": 3, "12h": 12, "24h": 24, "7d": 168, "30d": 720 }[key];
  if (hours) return [end - hours * 3600, end];
  const midnight = new Date(now);
  midnight.setHours(0, 0, 0, 0);
  return [Math.floor(midnight.getTime() / 1000), end];
}

function when(sec, withDay) {
  const d = new Date(sec * 1000);
  const t = d.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit", second: "2-digit" });
  return withDay ? `${d.toLocaleDateString("en-GB", { day: "2-digit", month: "2-digit" })} ${t}` : t;
}

class SSHealthCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._open = new Set();
    this._data = null;
    this._error = null;
    this._loading = false;
    this._seq = 0;
  }

  static getStubConfig() {
    return { range: "today" };
  }

  setConfig(config) {
    const range = config.range ?? "today";
    if (!RANGES.some(([k]) => k === range)) throw new Error(`range must be one of ${RANGES.map(([k]) => k).join(", ")}`);
    this._config = { show_all: false, refresh: 60, ...config, range };
    this._range = range;
    this._showAll = !!this._config.show_all;
    this._render();
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    if (first && this.isConnected) this._load();
  }

  getCardSize() {
    return 3 + (this._data ? this._data.cameras.length : 2);
  }

  getGridOptions() {
    return { columns: "full", rows: "auto" };
  }

  connectedCallback() {
    if (this._hass) this._load();
    const every = Number(this._config?.refresh ?? 60);
    if (every > 0 && !this._timer) this._timer = setInterval(() => !document.hidden && this._load(), every * 1000);
  }

  disconnectedCallback() {
    clearInterval(this._timer);
    this._timer = null;
  }

  async _load() {
    if (!this._hass) return;
    const seq = ++this._seq;
    const [start, end] = windowFor(this._range);
    this._loading = true;
    this._render();
    try {
      const data = await this._hass.callWS({ type: "surveillance_station/camera_health", start, end });
      if (seq !== this._seq) return;
      this._data = data;
      this._error = null;
    } catch (err) {
      if (seq !== this._seq) return;
      this._error = err && err.code === "unauthorized" ? "Only administrators can see the camera log." : (err && err.message) || String(err);
    }
    this._loading = false;
    this._render();
  }

  _pick(range) {
    if (range === this._range) return;
    this._range = range;
    this._data = null;
    this._load();
  }

  _render() {
    if (!this._config) return;
    const root = this.shadowRoot;
    const c = this._config;
    const d = this._data;
    const chips = RANGES.map(
      ([k, label]) => `<button class="chip${k === this._range ? " on" : ""}" data-range="${k}">${label}</button>`
    ).join("");
    let body = "";
    if (this._error) body = `<div class="msg err">${esc(this._error)}</div>`;
    else if (!d) body = `<div class="msg">Reading the Surveillance Station log…</div>`;
    else body = this._body(d);
    root.innerHTML = `<style>${CSS}</style><ha-card>
      ${c.title ? `<h2>${esc(c.title)}</h2>` : ""}
      <div class="bar">${chips}<span class="spacer"></span>
        <button class="icon-btn" data-act="all" title="Show cameras with no drops">
          <ha-icon icon="${this._showAll ? "mdi:eye" : "mdi:eye-off"}"></ha-icon>${this._showAll ? "All" : "Dropped"}</button>
        <button class="icon-btn${this._loading ? " busy" : ""}" data-act="reload" title="Reload"><ha-icon icon="mdi:refresh"></ha-icon></button>
      </div>${body}</ha-card>`;
    root.querySelectorAll("[data-range]").forEach((b) => b.addEventListener("click", () => this._pick(b.dataset.range)));
    root.querySelector('[data-act="reload"]').addEventListener("click", () => this._load());
    root.querySelector('[data-act="all"]').addEventListener("click", () => {
      this._showAll = !this._showAll;
      this._render();
    });
    root.querySelectorAll(".cam").forEach((el) =>
      el.addEventListener("click", () => {
        const id = Number(el.dataset.id);
        this._open.has(id) ? this._open.delete(id) : this._open.add(id);
        this._render();
      })
    );
  }

  _body(d) {
    const cams = d.cameras;
    const hit = cams.filter((x) => x.count > 0);
    const down = cams.filter((x) => x.down);
    const drops = hit.reduce((a, x) => a + x.count, 0);
    const total = hit.reduce((a, x) => a + x.total, 0);
    const worst = hit.reduce((a, x) => (!a || x.longest > a.longest ? x : a), null);
    const span = d.end - d.start;
    const multiDay = span > 86400 || new Date(d.start * 1000).toDateString() !== new Date(d.end * 1000).toDateString();
    const stat = (v, label, cls, sub) =>
      `<div class="stat ${cls}"><b>${v}</b><span>${label}</span>${sub ? `<small>${esc(sub)}</small>` : ""}</div>`;
    const stats = `<div class="stats">
      ${stat(down.length, "Down now", down.length ? "bad" : "ok", down.map((x) => x.name).join(", "))}
      ${stat(`${hit.length}<small style="display:inline">/${cams.length}</small>`, "Cameras dropped", hit.length ? "" : "ok")}
      ${stat(drops, "Disconnects", drops ? "bad" : "ok")}
      ${stat(total ? duration(total) : "0", "Total down", "")}
      ${stat(worst ? duration(worst.longest) : "–", "Longest", "", worst ? worst.name : "")}
    </div>`;
    const shown = this._showAll ? cams : cams.filter((x) => x.count > 0 || x.down);
    const rows = shown.map((x) => this._row(x, d, span, multiDay)).join("");
    const empty = shown.length ? "" : `<div class="msg">No camera disconnected in this window.</div>`;
    const note = d.log_start
      ? ` · the log only goes back to ${when(d.log_start, true)}`
      : d.complete ? "" : " (log too long: the oldest part was not read)";
    const foot = `<div class="foot">Window ${when(d.start, true)} – ${when(d.end, true)} · from the Surveillance Station log${note}</div>`;
    return stats + rows + empty + foot;
  }

  _row(x, d, span, multiDay) {
    const dot = x.down ? "down" : x.count ? "warn" : "";
    const marks = x.outages
      .map((o) => {
        const s = Math.max(o.start, d.start), e = Math.min(o.end, d.end);
        return `<i style="left:${(((s - d.start) / span) * 100).toFixed(3)}%;width:${(((e - s) / span) * 100).toFixed(3)}%"></i>`;
      })
      .join("");
    const open = this._open.has(x.id);
    const list = open && x.outages.length
      ? `<div class="list">${x.outages
          .slice()
          .reverse()
          .map((o) => `<div><span>${when(o.start, multiDay)} → ${o.ongoing ? "now" : when(o.end, multiDay)}</span><b>${duration(o.seconds)}</b></div>`)
          .join("")}</div>`
      : "";
    const nums = x.count
      ? `<div class="nums"><span>Total <b>${duration(x.total)}</b></span><span>Longest <b>${duration(x.longest)}</b></span><span>Last <b>${when(x.last, multiDay)}</b></span></div>`
      : `<div class="nums"><span>No drops</span></div>`;
    return `<div class="cam" data-id="${x.id}">
      <div class="head"><span class="dot ${dot}"></span><span class="name">${esc(x.name)}</span>
        ${x.down ? `<span class="tag">DOWN</span>` : ""}<span class="count">${x.count}×</span></div>
      ${nums}<div class="strip">${marks}</div>${list}</div>`;
  }
}

if (!customElements.get(HEALTH_TAG)) {
  customElements.define(HEALTH_TAG, SSHealthCard);
  window.customCards = window.customCards || [];
  window.customCards.push({
    type: HEALTH_TAG,
    name: "Surveillance Station camera health",
    description: "Camera disconnects from the Surveillance Station log: count, total and longest downtime.",
  });
}
