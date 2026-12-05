// Good news feeds for the new tab page. Plain RSS, fetched by Stillwater itself —
// no accounts, no tracking. Every item is still run through your shield before it's shown.

const FEEDS = [
  { source: 'Positive News', url: 'https://www.positive.news/feed/' },
  { source: 'Good News Network', url: 'https://www.goodnewsnetwork.org/feed/' },
  { source: 'Reasons to be Cheerful', url: 'https://reasonstobecheerful.world/feed/' },
  { source: 'The Optimist Daily', url: 'https://www.optimistdaily.com/feed/' },
  { source: 'Colossal', url: 'https://www.thisiscolossal.com/feed/' },
  { source: 'Atlas Obscura', url: 'https://www.atlasobscura.com/feeds/latest' },
  { source: 'NASA Image of the Day', url: 'https://www.nasa.gov/feeds/iotd-feed/' },
  { source: 'ScienceDaily', url: 'https://www.sciencedaily.com/rss/top/science.xml' },
];

const ENTITIES = { amp: '&', lt: '<', gt: '>', quot: '"', apos: "'", nbsp: ' ', hellip: '…', rsquo: '’', lsquo: '‘', rdquo: '”', ldquo: '“', ndash: '–', mdash: '—' };
function decode(s) {
  return String(s || '')
    .replace(/<!\[CDATA\[([\s\S]*?)\]\]>/g, '$1')
    .replace(/&#(\d+);/g, (_, n) => String.fromCodePoint(Number(n)))
    .replace(/&#x([0-9a-f]+);/gi, (_, n) => String.fromCodePoint(parseInt(n, 16)))
    .replace(/&([a-z]+);/gi, (m, n) => ENTITIES[n.toLowerCase()] ?? m);
}
const strip = (html) => decode(html).replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').trim();
const tag = (block, name) => {
  const m = new RegExp(`<${name}(?:\\s[^>]*)?>([\\s\\S]*?)</${name}>`, 'i').exec(block);
  return m ? m[1] : '';
};

function parse(xml, source) {
  const items = [];
  const blocks = xml.match(/<item[\s>][\s\S]*?<\/item>/gi) || xml.match(/<entry[\s>][\s\S]*?<\/entry>/gi) || [];
  for (const b of blocks.slice(0, 15)) {
    const title = strip(tag(b, 'title'));
    let link = decode(tag(b, 'link')).trim();
    if (!link) { const m = /<link[^>]+href="([^"]+)"/i.exec(b); if (m) link = decode(m[1]); }
    if (!title || !/^https?:\/\//.test(link)) continue;
    const content = tag(b, 'content:encoded') || tag(b, 'description') || tag(b, 'summary') || tag(b, 'content');
    let image = '';
    const im = /<media:(?:content|thumbnail)[^>]+url="([^"]+)"/i.exec(b) ||
      /<enclosure[^>]+url="([^"]+)"[^>]*type="image/i.exec(b) ||
      /<enclosure[^>]+type="image[^"]*"[^>]*url="([^"]+)"/i.exec(b) ||
      /<img[^>]+src=["']([^"']+)["']/i.exec(decode(content));
    if (im) image = decode(im[1]);
    if (image && !/^https:\/\//.test(image)) image = '';
    const date = Date.parse(strip(tag(b, 'pubDate') || tag(b, 'updated') || tag(b, 'published'))) || 0;
    items.push({ source, title: title.slice(0, 200), link, image, desc: strip(content).slice(0, 300), date });
  }
  return items;
}

let cache = { at: 0, items: [] };
let inflight = null;

/** Returns cached items (refreshed hourly). `fetchFn(url)` must return the response text. */
async function getGoodNews(fetchFn) {
  if (Date.now() - cache.at < 60 * 60e3 && cache.items.length) return cache.items;
  if (!inflight) {
    inflight = Promise.all(FEEDS.map(async (f) => {
      try { return parse(await fetchFn(f.url), f.source); } catch { return []; }
    })).then((lists) => {
      const items = lists.flat().sort((a, b) => b.date - a.date);
      if (items.length) cache = { at: Date.now(), items };
      inflight = null;
      return cache.items;
    });
  }
  return inflight;
}

module.exports = { FEEDS, parse, getGoodNews };
