'use strict';
/**
 * "Blocked today": what Stillwater stopped today, grouped by the blocked address.
 * Starts fresh every day — yesterday's list is deleted the first time anything
 * is logged or viewed after midnight. Incognito tabs are never logged.
 */
const fs = require('fs');

const TRACKER_HINT = /(^|[.-])(analytics|metrics|telemetry|tracking|tracker|track|pixel|stats|stat|beacon|collect|insights|tag|tags|tagmanager|segment|mixpanel|hotjar|clarity|amplitude|heap|fullstory|mouseflow|quantserve|scorecardresearch|chartbeat|newrelic|nr-data|sentry|bugsnag|datadoghq)([.-]|$)/;

class BlockLog {
  constructor(file) {
    this.file = file;
    this.day = '';
    this.items = new Map(); // `${kind}|${host}` -> { kind, host, count, first, last, pages: Map(page -> n) }
    this.timer = null;
    try {
      const j = JSON.parse(fs.readFileSync(file, 'utf8'));
      if (j.day === BlockLog.today()) {
        this.day = j.day;
        for (const it of j.items || []) this.items.set(`${it.kind}|${it.host}`, { ...it, pages: new Map(it.pages || []) });
      }
    } catch { /* first run */ }
    this.roll();
  }

  static today() {
    const d = new Date();
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
  }

  /** New day? Throw yesterday's list away. */
  roll() {
    const t = BlockLog.today();
    if (this.day !== t) {
      this.day = t;
      this.items.clear();
      this.save(true);
    }
  }

  /** kind: 'ad' | 'tracker' | 'news' | 'danger' | 'link' */
  add(kind, host, page, n = 1) {
    if (!host) return;
    this.roll();
    const key = `${kind}|${host}`;
    let it = this.items.get(key);
    const now = Date.now();
    if (!it) {
      if (this.items.size > 4000) return; // plenty for one day
      it = { kind, host, count: 0, first: now, last: now, pages: new Map() };
      this.items.set(key, it);
    }
    it.count += n;
    it.last = now;
    if (page && page !== host) {
      it.pages.set(page, (it.pages.get(page) || 0) + n);
      if (it.pages.size > 12) { // keep the busiest
        const least = [...it.pages.entries()].sort((a, b) => a[1] - b[1])[0];
        it.pages.delete(least[0]);
      }
    }
    this.save();
  }

  save(now = false) {
    clearTimeout(this.timer);
    const write = () => {
      try {
        fs.writeFileSync(this.file, JSON.stringify({
          day: this.day,
          items: [...this.items.values()].map((it) => ({ ...it, pages: [...it.pages.entries()] })),
        }));
      } catch { /* ignore */ }
    };
    if (now) write(); else this.timer = setTimeout(write, 5000);
  }

  clear() { this.items.clear(); this.save(true); }

  /** For the "Blocked today" page. */
  view() {
    this.roll();
    const items = [...this.items.values()]
      .map((it) => ({ kind: it.kind, host: it.host, count: it.count, first: it.first, last: it.last,
        pages: [...it.pages.entries()].sort((a, b) => b[1] - a[1]).map(([p]) => p) }))
      .sort((a, b) => b.count - a.count);
    const totals = {};
    for (const it of items) totals[it.kind] = (totals[it.kind] || 0) + it.count;
    return { day: this.day, items, totals };
  }

  static kindFor(host, trackerSet, inSet) {
    if (trackerSet && inSet(host, trackerSet)) return 'tracker';
    return TRACKER_HINT.test(host) ? 'tracker' : 'ad';
  }
}

module.exports = BlockLog;
