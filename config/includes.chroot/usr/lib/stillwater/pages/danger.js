(() => {
  const q = new URLSearchParams(location.search);
  const url = q.get('u') || '';
  const kind = q.get('k') || 'phishing';
  const brand = q.get('b') || '';
  const real = q.get('r') || '';
  let host = url;
  try { host = new URL(url).hostname; } catch { /* ignore */ }
  const $ = (s) => document.getElementById(s);
  $('site').textContent = host;

  const NAMES = { britishgas: 'British Gas', fasthosts: 'Fasthosts', octopusenergy: 'Octopus Energy', edf: 'EDF', edfenergy: 'EDF', eon: 'E.ON', eonnext: 'E.ON Next', ovo: 'OVO', ovoenergy: 'OVO', scottishpower: 'ScottishPower', thameswater: 'Thames Water', unitedutilities: 'United Utilities', severntrent: 'Severn Trent', yorkshirewater: 'Yorkshire Water', tvlicensing: 'TV Licensing', ionos: 'IONOS', '123reg': '123 Reg', godaddy: 'GoDaddy', tsb: 'TSB', virginmoney: 'Virgin Money', firstdirect: 'first direct', metrobank: 'Metro Bank', bankofscotland: 'Bank of Scotland', rbs: 'RBS', talktalk: 'TalkTalk', o2: 'O2', johnlewis: 'John Lewis', nhs: 'NHS', dvsa: 'DVSA',
    paypal: 'PayPal', ebay: 'eBay', hsbc: 'HSBC', hmrc: 'HMRC', dvla: 'DVLA', icloud: 'iCloud', linkedin: 'LinkedIn',
    whatsapp: 'WhatsApp', royalmail: 'Royal Mail', govuk: 'GOV.UK', virginmedia: 'Virgin Media', lloydsbank: 'Lloyds Bank', lloyds: 'Lloyds Bank',
    steamcommunity: 'Steam', bt: 'BT', ee: 'EE', dpd: 'DPD', dhl: 'DHL', ups: 'UPS', github: 'GitHub', docusign: 'DocuSign', natwest: 'NatWest',
    fedex: 'FedEx', coinbase: 'Coinbase', sainsburys: "Sainsbury's" };
  const nice = NAMES[brand] || (brand ? brand.charAt(0).toUpperCase() + brand.slice(1) : '');
  if (kind === 'lookalike') {
    $('title').textContent = 'This is not the real ' + nice;
    $('lead').textContent = 'The address is made to look like ' + real + ', but it belongs to someone else.';
    $('why').innerHTML = '<b>Why this matters:</b> fake sites copy the look of a real one so you\'ll type your password or card details. ' +
      'Look closely at the address — swapped letters (1 for l, 0 for o), extra words like “secure” or “login”, or letters from other alphabets are common tricks.';
    const a = $('real');
    a.hidden = false;
    a.href = 'https://www.' + real.replace(/^www\./, '') + '/';
    a.textContent = 'Go to the real ' + real;
  } else if (kind === 'malware') {
    $('title').textContent = 'This site spreads harmful software';
    $('why').innerHTML = '<b>Why it was blocked:</b> this address is on a public list of sites caught handing out viruses, ransomware or other harmful downloads (URLhaus). ' +
      'Even visiting can start an unwanted download.';
  } else {
    $('title').textContent = 'This is a known scam site';
    $('why').innerHTML = '<b>Why it was blocked:</b> this address is on a public list of phishing sites — pages that pretend to be banks, delivery firms or shops to steal passwords and card details.';
  }

  $('back').addEventListener('click', () => {
    if (history.length > 1) history.go(-1);
    else location.href = location.href.replace(/danger\.html.*$/, 'newtab.html');
  });

  // Visiting anyway needs a deliberate 4-second hold (Calm Lock style)
  const hold = $('hold');
  let t = null;
  const start = (e) => {
    if (e.button !== undefined && e.button !== 0) return;
    hold.classList.add('on');
    hold.querySelector('span').textContent = 'Keep holding…';
    t = setTimeout(async () => {
      try { await window.sw.allowOnce(url); } catch { /* ignore */ }
      location.replace(url);
    }, 4000);
  };
  const stop = () => {
    clearTimeout(t);
    hold.classList.remove('on');
    hold.querySelector('span').textContent = 'Hold for 4 seconds to visit anyway (not recommended)';
  };
  hold.addEventListener('pointerdown', start);
  ['pointerup', 'pointerleave', 'pointercancel'].forEach((ev) => hold.addEventListener(ev, stop));
})();
