/* Avant Protocol: Backing, Yield and Risk. No framework; uPlot for charts. Chart definitions live in charts.js. All dates are UTC days. */
(function () {
  'use strict';
  const D = {}, CHARTS = window.CHARTS, charts = new Map(), S = { range: 0, fam: 'avUSD' };
  const FAMS = ['avUSD', 'avBTC', 'avETH', 'avkBTC'];
  const Q = new URLSearchParams(location.search), EAGER = Q.get('render') === 'all';
  const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const DAY = 86400;
  const SCAN = { Avalanche: 'https://snowtrace.io/', Ethereum: 'https://etherscan.io/', Ink: 'https://explorer.inkonchain.com/', Base: 'https://basescan.org/', Plasma: 'https://plasmascan.to/', Monad: 'https://monadscan.com/' };

  // ------------------------------------------------------------------ formatting
  const cmp = new Intl.NumberFormat('en', { notation: 'compact', maximumFractionDigits: 2 });
  const int = new Intl.NumberFormat('en', { maximumFractionDigits: 0 });
  const num = v => {
    const a = Math.abs(v);
    return a === 0 ? '0' : a < 1 ? String(+v.toPrecision(2)) : a < 1000 ? String(Math.round(v * 100) / 100) : cmp.format(v);
  };
  const N = () => D.overview.families[S.fam].names;
  const names = s => s.replace(/\{b\}/g, () => N()[0]).replace(/\{s\}/g, () => N()[1]).replace(/\{j\}/g, () => N()[2]);
  function fmt(v, unit) {
    if (v == null || !isFinite(v)) return 'n/a';
    switch (unit) {
      case 'usd': return (v < 0 ? '-$' : '$') + num(Math.abs(v));
      case 'pct': return v.toFixed(2) + '%';
      case 'pp': return v.toFixed(2) + ' pts';
      case 'x': return v.toFixed(2) + 'x';
      case 'price': return v.toFixed(4) + ' ' + N()[0];
      case 'frx': return v.toFixed(4) + ' frxUSD';
      case 'base': return num(v) + ' ' + N()[0];
      case 'sav': return num(v) + ' savUSD';
      case 'count': return Math.abs(v) < 10000 ? int.format(v) : cmp.format(v);
      default: return num(v);
    }
  }
  function axisFmt(v, unit, step) {
    if (unit === 'usd') return fmt(v, 'usd');
    if (unit === 'pct') return +v.toFixed(2) + '%';
    if (unit === 'price' || unit === 'frx') return v.toFixed(step < 0.01 ? 3 : 2);
    return num(v);
  }
  const signed = (v, f) => (v > 0 ? '+' : v < 0 ? '-' : '') + f(Math.abs(v));
  const esc = s => String(s == null ? '' : s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const short = a => a.slice(0, 6) + '...' + a.slice(-4);
  const link = (a, chain, kind = 'address') => SCAN[chain] ? `<a class="mono" href="${SCAN[chain]}${kind}/${esc(a)}" target="_blank" rel="noopener" title="${esc(a)}">${esc(short(a))}</a>` : `<span class="mono" title="${esc(a)}">${esc(short(a))}</span>`;
  const tsOf = d => Date.UTC(+d.slice(0, 4), +d.slice(5, 7) - 1, +d.slice(8, 10)) / 1000;
  const css = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
  const MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  const nice = d => `${MON[+d.slice(5, 7) - 1]} ${+d.slice(8, 10)}, ${d.slice(0, 4)}`;
  const FROM = { onchain: ['Onchain', 'Read from public contracts'], reported: ['Reported by Avant', 'Published by the Avant team, not verified by the chain'], llama: ['DefiLlama', 'Third-party figure'], mixed: ['Reported and onchain', 'Compares a team figure with contract data'] };
  const badge = (k, single) => `<span class="src src-${k}" title="${FROM[k][1]}${single ? '. No independent second source' : ''}">${FROM[k][0]}${single ? ', single source' : ''}</span>`;

  // ------------------------------------------------------------------ data
  const cache = {};
  function load(name) {
    if (!cache[name]) cache[name] = fetch('data/' + name + '.json', { cache: 'no-cache' }).then(r => {
      if (!r.ok) throw new Error(name + ': HTTP ' + r.status);
      return r.json();
    }).then(j => (D[name] = j));
    return cache[name];
  }
  const fileOf = f => f === '@' ? S.fam : f;
  const unitOf = id => CHARTS[id].views[charts.get(id).view].unit || CHARTS[id].unit;
  function frame(id) {
    const c = CHARTS[id], r = charts.get(id), name = fileOf(c.file), f = D[name], block = c.path ? f[c.path] : f;
    if (!block || !block.dates) throw new Error(`${name}.json has no data block for ${id}`);
    const view = c.views[r.view], col = k => { if (!(k in block)) throw new Error(`column '${k}' missing in ${name}.json`); return block[k]; };
    const last = block.dates.length - 1, from = S.range && last >= 0 ? tsOf(D.meta.last_complete_day) - (S.range - 1) * DAY : 0;
    let i0 = 0;
    while (i0 <= last && tsOf(block.dates[i0]) < from) i0++;
    let ser = view.series.map(([k, label, color, kind]) => ({ label: names(label), color, kind, y: col(k).slice(i0) }));
    const x = block.dates.slice(i0), total = view.total ? { label: 'Total', y: col(view.total).slice(i0) } : null;
    if (ser.length > 1) { const live = ser.filter(s => s.y.some(v => v)); if (live.length) ser = live; }
    let a = 0, z = x.length;
    while (a < z && ser.every(s => !s.y[a])) a++;
    while (z > a && ser.every(s => s.y[z - 1] == null)) z--;
    if (a === z) return { x: [], ser, total, view };
    ser.forEach(s => { s.y = s.y.slice(a, z); });
    if (total) total.y = total.y.slice(a, z);
    return { x: x.slice(a, z), ser, total, view };
  }

  // ------------------------------------------------------------------ charts
  function xVal(u, splits, ai, space, incr) {
    return splits.map(ts => { const d = new Date(ts * 1000), m = d.getUTCMonth(); return incr < 28 * DAY ? `${MON[m]} ${d.getUTCDate()}` : m === 0 ? String(d.getUTCFullYear()) : MON[m]; });
  }
  function overlay(c) {
    return { hooks: { draw: u => {
      const ctx = u.ctx, { left, width } = u.bbox, p = devicePixelRatio || 1, line = (v, label, dash) => {
        const y = u.valToPos(v, 'y', true); ctx.setLineDash(dash); ctx.beginPath(); ctx.moveTo(left, y); ctx.lineTo(left + width, y); ctx.stroke(); if (label) ctx.fillText(label, left + width - 4 * p, y - 6 * p);
      };
      ctx.save(); ctx.strokeStyle = ctx.fillStyle = css('--muted'); ctx.lineWidth = p; ctx.font = `${11 * p}px system-ui,sans-serif`; ctx.textAlign = 'right'; ctx.textBaseline = 'alphabetic';
      if (c.ref) line(c.ref[0], c.ref[1], [6 * p, 4 * p]); else if (u.scales.y.min < 0) line(0, '', []);
      ctx.restore();
    } } };
  }
  function tooltip(f, unit) {
    let el;
    return { hooks: {
      init: u => { el = document.createElement('div'); el.className = 'tip'; el.hidden = true; u.over.appendChild(el); u.over.addEventListener('mouseleave', () => { el.hidden = true; }); },
      setCursor: u => {
        const i = u.cursor.idx; if (i == null || u.cursor.left < 0) { el.hidden = true; return; }
        el.textContent = '';
        const add = (label, v, color) => {
          const row = document.createElement('div'), k = document.createElement('i'), b = document.createElement('b'), t = document.createElement('span');
          if (color) k.style.background = color; b.textContent = fmt(v, unit); t.textContent = label; row.append(k, b, t); el.append(row);
        };
        const h = document.createElement('div'); h.className = 'tip-d'; h.textContent = nice(f.x[i]) + ' UTC'; el.append(h);
        (f.view.type === 'stack' ? [...f.ser].reverse() : f.ser).forEach(s => add(s.label, s.y[i], css('--s' + s.color)));
        if (f.total) add(f.total.label, f.total.y[i]);
        el.hidden = false;
        const w = el.offsetWidth, W = u.over.clientWidth, x = u.cursor.left;
        el.style.left = Math.max(0, x + 14 + w > W ? x - w - 14 : x + 14) + 'px'; el.style.top = '4px';
      },
    } };
  }
  const height = c => (c.tall ? 60 : 0) + (window.innerWidth < 560 ? 210 : 240);
  function yRange(c) {
    return (u, mn, mx) => {
      if (mn == null) return [0, 1];
      if (c.ref) { const lo = Math.min(c.ref[0], mn), hi = Math.max(c.ref[0], mx), pad = (hi - lo || 0.01) * 0.12; return [lo - pad, hi + pad]; }
      const top = Math.max(0, mx) * 1.06, low = Math.min(0, mn) * 1.06;
      return [low, c.max ? Math.min(c.max, top || 1) : top || (low ? 0 : 1)];
    };
  }
  function render(id) {
    const r = charts.get(id), c = CHARTS[id]; if (!r) return;
    if (r.u) { r.u.destroy(); r.u = null; }
    r.title.textContent = names(c.title); $$('[data-m]', r.card).forEach((x, i) => { x.textContent = names(c.views[i].id); }); r.method.innerHTML = method(c);
    const f = frame(id), box = r.plot, unit = unitOf(id); box.textContent = '';
    r.unit.textContent = `${UNIT[unit] ? names(UNIT[unit]) : ''}, ${c.grain || 'daily'}`;
    if (!f.x.length) { box.innerHTML = '<p class="note nodata">No data in this range.</p>'; r.legend.textContent = r.latest.textContent = ''; return; }
    const xs = f.x.map(tsOf), n = xs.length, stacked = f.view.type === 'stack', bar = f.view.type === 'bar', step = uPlot.paths.stepped({ align: 1 });
    const muted = css('--muted'), grid = css('--grid');
    const series = [{}], data = [xs], bands = [];
    if (stacked) {
      const acc = new Array(n).fill(0), cum = f.ser.map(s => s.y.map((v, i) => (acc[i] += v || 0)));
      for (let i = f.ser.length - 1; i >= 0; i--) {              // top layer first; each fill stops at the layer below it
        const col = css('--s' + f.ser[i].color);
        series.push({ stroke: col, width: 1, fill: col + 'b3', points: { show: false } }); data.push(cum[i]);
        if (i > 0) bands.push({ series: [series.length - 1, series.length] });
      }
    } else f.ser.forEach(s => {
      const col = css('--s' + s.color);
      series.push(bar ? { stroke: col, fill: col, width: 0, paths: uPlot.paths.bars({ size: [0.7, 24], radius: 0.2 }), points: { show: false } }
        : { stroke: col, width: 2, dash: s.kind === 'dash' ? [6, 4] : undefined, paths: s.kind === 'step' ? step : undefined, fill: f.ser.length === 1 && !c.ref ? col + '1f' : undefined, points: { show: n < 3 }, spanGaps: s.kind === 'step' });
      data.push(s.y);
    });
    r.u = new uPlot({
      width: box.clientWidth || 600, height: height(c), tzDate: ts => uPlot.tzDate(new Date(ts * 1000), 'Etc/UTC'), series, bands, legend: { show: false },
      cursor: { drag: { x: false, y: false }, points: { size: 8, show: stacked ? false : undefined }, y: false },
      scales: { x: { time: true }, y: { range: yRange(c) } },
      axes: [{ stroke: muted, grid: { show: false }, ticks: { stroke: grid }, size: 32, values: xVal },
        { stroke: muted, grid: { stroke: grid, width: 1 }, ticks: { show: false }, size: 58, values: (u, v, ai, sp, incr) => v.map(y => y == null ? '' : axisFmt(y, unit, incr)) }],
      plugins: [overlay(c), tooltip(f, unit)],
    }, data, box);
    const head = f.total || f.ser[f.ser.length > 1 && f.ser[0].color === 9 ? 1 : 0];
    let last = n - 1; while (last > 0 && head.y[last] == null) last--;
    r.latest.innerHTML = `<b>${esc(fmt(head.y[last], unit))}</b><span>${esc(head.label)}, ${nice(f.x[last])}</span>`;
    r.legend.textContent = '';
    if (f.ser.length > 1) (stacked ? [...f.ser].reverse() : f.ser).forEach(s => {
      const li = document.createElement('li'), k = document.createElement('i'); k.style.background = css('--s' + s.color); if (!stacked) k.className = 'ln';
      const v = document.createElement('b'); v.textContent = s.y[last] == null ? (c.grain === 'weekly' ? 'week not finished' : 'no value') : fmt(s.y[last], unit); li.append(k, s.label + ' ', v); r.legend.append(li);
    });
    box.setAttribute('aria-label', `${names(c.title)}. ${f.x[0]} to ${f.x[last]}. Latest: ` + [...f.ser, ...(f.total ? [f.total] : [])].map(s => `${s.label} ${fmt(s.y[last], unit)}`).join(', '));
    if (r.table.open) dataTable(id);
  }
  function rowsOf(f) { return { head: ['Date (UTC)', ...f.ser.map(s => s.label), ...(f.total ? ['Total'] : [])], rows: f.x.map((d, i) => [d, ...f.ser.map(s => s.y[i]), ...(f.total ? [f.total.y[i]] : [])]) }; }
  function dataTable(id) {
    const r = charts.get(id), t = rowsOf(frame(id)), u = unitOf(id);
    r.table.querySelector('div').innerHTML = table('', t.head, t.rows.reverse().slice(0, 31).map(x => x.map((v, i) => i ? esc(fmt(v, u)) : v))) + (t.rows.length > 31 ? '<p class="note">Latest 31 rows. The CSV has every row in the selected range.</p>' : '');
  }
  function csv(id) {
    const t = rowsOf(frame(id)), a = document.createElement('a'), c = CHARTS[id];
    a.href = URL.createObjectURL(new Blob([[t.head.map(h => h.replace(/,/g, '')), ...t.rows].map(r => r.map(v => v == null ? '' : v).join(',')).join('\n')], { type: 'text/csv' }));
    a.download = `avant-${id}${c.file === '@' ? '-' + S.fam : ''}.csv`; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  }
  const UNIT = { usd: 'USD', pct: 'Percent', pp: 'Percentage points', x: 'Times', price: '{b} per token', frx: 'frxUSD', base: '{b}', sav: 'savUSD', count: 'Addresses', tok: 'Tokens' };
  const method = c => `<p><b>Definition.</b> ${esc(names(c.def))}</p><p><b>Source.</b> ${esc(names(c.src))}</p>${c.note ? `<p><b>Notes.</b> ${esc(names(c.note))}</p>` : ''}`;
  function card(id) {
    const c = CHARTS[id], el = document.createElement('article');
    el.className = 'card from-' + c.from + (c.wide ? ' wide' : ''); el.id = 'c-' + id;
    const seg = c.views.length > 1 ? `<div class="seg seg-sm" role="radiogroup" aria-label="View">${c.views.map((v, i) => `<button type="button" role="radio" data-m="${i}" aria-checked="${!i}">${esc(v.id.includes('{') ? '' : v.id)}</button>`).join('')}</div>` : '';
    el.innerHTML = `<div class="card-head"><div><h3>&nbsp;</h3><div class="unit"><span class="u"></span> ${badge(c.from, c.single)}</div></div>${seg}</div><div class="latest"></div>
      <div class="plot" role="img" aria-label="Chart" style="min-height:${height(c)}px"><div class="skel"></div></div><ul class="legend"></ul>
      <div class="tools"><details class="m"><summary>Method</summary><div></div></details>
      <details class="t"><summary>Table</summary><div class="scroll"></div></details><button class="csv" type="button">CSV</button></div>`;
    const r = { card: el, title: $('h3', el), unit: $('.u', el), method: $('.m div', el), plot: $('.plot', el), latest: $('.latest', el), legend: $('.legend', el), table: $('.t', el), view: 0 };
    $('.csv', el).addEventListener('click', () => csv(id));
    r.table.addEventListener('toggle', () => { if (r.table.open && D[fileOf(c.file)]) dataTable(id); });
    $$('[data-m]', el).forEach(b => b.addEventListener('click', () => { r.view = +b.dataset.m; $$('[data-m]', el).forEach(x => x.setAttribute('aria-checked', String(x === b))); draw(id); }));
    charts.set(id, r);
    return el;
  }
  function fail(id, e) {
    console.error('chart ' + id + ':', e);
    const r = charts.get(id); if (r.u) { try { r.u.destroy(); } catch (_) { /* ignore */ } r.u = null; }
    r.plot.innerHTML = '<p class="err chart-error">This chart could not be drawn. The other charts are not affected.</p>';
  }
  function draw(id) { try { render(id); } catch (e) { fail(id, e); } }
  const queue = []; let pumping = false;
  function pump() { if (!queue.length) { pumping = false; return; } pumping = true; draw(queue.shift()); if (window.requestIdleCallback) requestIdleCallback(pump, { timeout: 120 }); else setTimeout(pump, 16); }
  function enqueue(id) { if (!queue.includes(id)) queue.push(id); if (!pumping) pump(); }
  const seen = id => { charts.get(id).seen = true; enqueue(id); };
  const io = 'IntersectionObserver' in window ? new IntersectionObserver(es => es.forEach(e => { if (e.isIntersecting) { io.unobserve(e.target); seen(e.target.id.slice(2)); } }), { rootMargin: '250px 0px' }) : null;
  const renderAll = () => { for (const [id, r] of charts) if (r.seen) enqueue(id); };

  // ------------------------------------------------------------------ tables and blocks
  function table(caption, head, rows, note, src) {
    return `<table>${caption ? `<caption>${caption}${src ? ' ' + src : ''}</caption>` : ''}<thead><tr>${head.map(h => `<th scope="col">${h}</th>`).join('')}</tr></thead><tbody>${rows.map(r => `<tr>${r.map(c => `<td>${c}</td>`).join('')}</tr>`).join('')}</tbody></table>${note ? `<p class="note">${note}</p>` : ''}`;
  }
  const box = (id, html, from = 'onchain') => { $('#' + id).innerHTML = `<div class="card from-${from}"><div class="scroll">${html}</div></div>`; };
  const meter = (p, cls = '') => `<span class="meter ${cls}" aria-hidden="true"><i style="width:${Math.max(0, Math.min(100, p))}%"></i></span>`;
  const usd = v => fmt(v, 'usd'), p1 = v => v == null ? 'n/a' : v.toFixed(1) + '%', p2 = v => v == null ? 'n/a' : v.toFixed(2) + '%';
  // amounts of the selected product: dollars for avUSD, tokens for the others
  const amt = v => S.fam === 'avUSD' ? usd(v) : fmt(v, 'base');
  const LAYERS = [['reserve', 'Reserve fund', '--s5'], ['junior', 'Junior', '--s3'], ['ahead', 'Senior and base', '--s2'], ['debt', 'Borrowed from lenders', '--s9']];

  function segbar(label, total, parts) {
    const sum = parts.reduce((a, x) => a + x[1], 0), show = parts.filter(x => x[1] > 0);
    return `<div class="whole"><div class="whole-h"><span>${label}</span><b>${total}</b></div><div class="segbar" role="img" aria-label="${esc(label)}: ${show.map(([k, v]) => `${LAYERS.find(l => l[0] === k)[1]} ${(v / sum * 100).toFixed(1)}%`).join(', ')}">` +
      show.map(([k, v]) => { const L = LAYERS.find(l => l[0] === k), p = v / sum * 100; return `<span style="flex:${p} 1 0;background:var(${L[2]})" title="${L[1]}: ${p.toFixed(1)}%">${p >= 9 ? p.toFixed(0) + '%' : ''}</span>`; }).join('') + '</div></div>';
  }
  function overview() {
    const o = D.overview, m = D.meta, f = o.families[S.fam], L = f.layers, b = f.backing, k = f.kpis, P = o.protocol, [base, senior, junior] = f.names;
    $('#through').textContent = m.last_complete_day; $('#through').dateTime = m.last_complete_day;
    $('#updated').textContent = m.generated_at.slice(0, 16).replace('T', ' ');
    $('#snapdate').textContent = b.as_of;
    $('#verdict').textContent = f.verdict; $('#sentence').textContent = f.sentence;
    const res = L.reserve_shared ? 0 : L.reserve, net = [['reserve', res], ['junior', L.junior], ['ahead', L.supply - res - L.junior]];
    const on = L.on_snapshot, claims = on.supply * L.snapshot_price, scale = L.snapshot_price;
    $('#ladder').innerHTML = segbar(`Who takes losses first, all ${base}`, amt(L.supply), net) +
      segbar('The same layers against everything the strategies hold', usd(b.assets), [['reserve', on.reserve * scale], ['junior', on.junior * scale], ['ahead', claims - (on.reserve + on.junior) * scale], ['debt', b.debt]]) +
      `<ul class="legend">${LAYERS.filter(l => l[0] !== 'reserve' || !L.reserve_shared).map(([x, n, c]) => `<li><i style="background:var(${c})"></i>${n}</li>`).join('')}</ul>
      <p class="note">Losses run from left to right. First bar: ${badge('onchain')} Second bar: ${badge('mixed')} on ${nice(b.as_of)}.</p>
      <dl class="three"><div><dt>What backs it</dt><dd>Leveraged DeFi positions. The largest asset is ${esc(f.top_asset.name)}, ${f.top_asset.pct.toFixed(0)}% of the total ${badge('reported')}</dd></div>
      <div><dt>Where yield comes from</dt><dd>Return on those assets minus the cost of borrowing. ${esc(senior)} earned ${p2(f.yield30)} a year over 30 days ${badge('onchain')}</dd></div>
      <div><dt>What can be confirmed</dt><dd>${p1(f.verified_pct)} of the net value was found in Avant's published wallets ${badge('mixed')}</dd></div></dl>`;
    const ch = (v, pts, n) => v == null ? `<span>${n}D n/a</span>` : `<span>${n}D <b>${signed(v, x => x.toFixed(1) + (pts ? ' pts' : '%'))}</b></span>`;
    const tile = (t, v, x, src, single) => `<div class="kpi"><h2>${t}</h2><div class="v">${v}</div><div class="sub">${ch(x.d7, x.points, 7)}${ch(x.d30, x.points, 30)}</div>${badge(src, single)}</div>`;
    $('#kpis').innerHTML = tile('TVL, all products', usd(P.tvl.value), P.tvl, 'onchain') + tile(`${base} supply`, num(k.supply.value), k.supply, 'onchain') + tile(`Share of ${base} staked`, p1(k.staked.value), k.staked, 'onchain') +
      tile(`${senior} yield, last 7 days`, p2(k.yield7.value), k.yield7, 'onchain') + tile(`Junior buffer, share of ${senior}`, p1(k.buffer_senior.value), k.buffer_senior, 'onchain') + tile(`${junior} value`, amt(k.junior.value), k.junior, 'onchain') +
      tile('Fees, last 30 days, all products', usd(P.fees30.value), P.fees30, 'llama') + tile(`${senior} holders`, int.format(k.holders_senior.value), k.holders_senior, 'onchain');
    $('#findings').innerHTML = o.findings.map(x => `<li><b>${esc(x.title)}</b> ${badge(x.source)}<p>${esc(x.text)}</p></li>`).join('');
    $('#products').innerHTML = '<div class="scroll">' + table('All products side by side', ['', ...FAMS.map(esc)], [
      ['Supply', ...FAMS.map(x => num(o.families[x].kpis.supply.value))],
      ['Staked', ...FAMS.map(x => p1(o.families[x].kpis.staked.value))],
      ['Senior yield, 7 days', ...FAMS.map(x => p2(o.families[x].kpis.yield7.value))],
      ['Junior buffer, share of senior', ...FAMS.map(x => p1(o.families[x].kpis.buffer_senior.value))],
      ['First-loss cushion, share of supply', ...FAMS.map(x => p1(o.families[x].layers.first_loss_pct))],
      ['Reported leverage', ...FAMS.map(x => o.families[x].backing.leverage.toFixed(1) + 'x')],
      ['Reported net NAV / token claims', ...FAMS.map(x => p1(o.families[x].backing.nav_cover_pct))],
      ['Net NAV confirmed onchain', ...FAMS.map(x => p1(o.families[x].verified_pct))],
      ['Snapshot date', ...FAMS.map(x => o.families[x].backing.as_of)],
    ], 'Leverage and NAV are reported by Avant on the snapshot date. The rest is read from contracts. For BTC and ETH products, a NAV ratio slightly off 100% can come from the price Avant used.') + '</div>';
  }
  const expo = (id, title, rows, note) => {
    const max = Math.max(...rows.map(r => Math.abs(r.pct)), 1);
    box(id, table(title, ['', 'Value', 'Share', ''], rows.map((r, i) => [i || r.name === 'Other' ? esc(r.name) : `<b>${esc(r.name)}</b> <span class="tag">largest</span>`, usd(r.value), p1(r.pct), meter(Math.abs(r.pct) / max * 100, i ? '' : 'top')]), note, badge('reported')), 'reported');
  };
  const BLOCKS = {
    tranches() {
      const h = D[S.fam].junior_place, [b, , j] = N(), t = h.found + h.pool;
      box('t-junior', table(`Where the junior ${esc(b)} sits`, ['Place', esc(b)], [['Wallets Avant lists as junior', num(h.found)], ...(h.pool ? [['A listed junior wallet\'s position in the Pharaoh savUSD/avUSD pool', num(h.pool)]] : []), ['<b>Found together</b>', `<b>${num(t)}</b>`], [`Value of all ${esc(j)}`, num(h.claim)], ['Found / value', p1(t / h.claim * 100)]],
        `Compares what ${esc(j)} is worth with ${esc(b)} that can be pointed at onchain. The rest may sit in wallets that are not on the list.`, badge('onchain')));
    },
    tvl() {
      const p = D.protocol, n = p.dates.length - 1, sum = (k, d) => p[k].slice(n - d + 1).reduce((a, b) => a + b, 0), cell = v => `<span class="${v > 0 ? 'up' : v < 0 ? 'down' : ''}">${signed(v, usd)}</span>`;
      const rows = [7, 30, 90, 365].filter(d => d <= n).map(d => [`${d} days`, cell(p.tvl[n] - p.tvl[n - d]), cell(sum('flow', d)), cell(sum('price', d))]);
      box('t-change', table('What changed TVL', ['', 'Change', 'Token flow', 'Price effect'], rows, 'Token flow is mints minus redemptions, valued on the day. The two parts add up to the change.', badge('onchain')));
    },
    backing() {
      const f = D[S.fam], b = f.backing, [base] = f.names;
      box('t-backing', table(`Reported backing on ${nice(b.as_of)}`, ['', 'Value', 'What it is'], [
        ['Gross assets', usd(b.assets), 'Everything the strategies hold, bought partly with borrowed money'],
        ['Debt', usd(b.debt), 'Owed to lending markets. Paid back before any token holder'],
        ['<b>Net NAV</b>', `<b>${usd(b.nav)}</b>`, 'Gross assets minus debt. This is what backs the tokens'],
        [`${esc(base)} claims`, usd(b.supply_usd), `${esc(base)} supply that day at ${f.unit === 'USD' ? '$1' : 'the ' + f.unit + ' price'}. Read onchain`],
        ['Net NAV / claims', p1(b.nav_cover_pct), 'Net NAV / (supply x price)'],
        ['Leverage', b.leverage.toFixed(2) + 'x', 'Gross assets / net NAV'],
      ], `Avant's site also shows a "coverage" of ${p1(b.ratio_reported)}. That figure is gross assets / debt, not the backing of ${esc(base)}.`, badge('reported')), 'reported');
      box('t-archive', table('Snapshot archive', ['Date', 'Gross assets', 'Debt', 'Net NAV', 'Leverage'], [...b.archive].reverse().slice(0, 30).map(x => [x.as_of, usd(x.assets), usd(x.debt), usd(x.nav), x.leverage.toFixed(2) + 'x']),
        `Avant publishes only the latest snapshot. Each new one is saved here with its own date, starting ${nice(b.archive[0].as_of)}. No earlier history is filled in.`, badge('reported')), 'reported');
    },
    check() {
      const v = D[S.fam].verification;
      if (!v) { box('t-verify', '<p class="note">The snapshot date is older than the first daily wallet reading.</p>', 'mixed'); $('#verified').innerHTML = ''; return; }
      const nav = D[S.fam].backing.nav, un = nav - v.verified;
      $('#verified').innerHTML = `<div class="card from-mixed"><h3>${p1(v.verified_pct)} of reported net NAV found onchain ${badge('mixed')}</h3><div class="segbar big"><span style="flex:${v.verified} 1 0;background:var(--s5)">${usd(v.verified)} found</span><span class="hatch" style="flex:${Math.max(un, 0)} 1 0">${usd(un)} not confirmed</span></div>
        <p class="note">Both sides are taken at the end of ${nice(v.as_of)}. Each position counts only up to the reported amount. "Not confirmed" is not proof of a shortfall.</p></div>`;
      const row = r => [esc(r.protocol), esc(r.chain), r.reported == null ? 'not listed' : usd(r.reported), r.found == null ? `<span class="tag">${r.read ? 'not found' : 'not read'}</span>` : usd(r.found), r.found == null || !r.reported ? '' : p1(r.found / r.reported * 100)];
      box('t-verify', table('Reported and found, by protocol and chain', ['Protocol', 'Chain', 'Reported net', 'Found onchain', 'Found / reported'], [...v.rows, ...v.extra].map(row), 'Net of debt. Lines under $10K are left out. "Not read" means this page does not cover that place. "Not found" means it does, but saw nothing, for example a deposit on Aave that is not switched on as collateral. "Not listed" is a balance the snapshot files elsewhere.', badge('mixed')), 'mixed');
      box('t-positions', `<details><summary>Every position found (${v.positions.length})</summary>` + table('', ['Protocol', 'Chain', 'Wallet', 'Position', 'Assets', 'Debt'], v.positions.map(r => [esc(r.protocol), esc(r.chain), link(r.wallet, r.chain), esc(r.what), usd(r.assets), usd(r.debt)])) + '</details>');
    },
    deployment() {
      const e = D[S.fam].exposure, d = nice(D[S.fam].backing.as_of);
      expo('t-assets', 'Assets held, gross', e.assets, `Share of gross assets on ${d}.`); expo('t-debts', 'Assets borrowed', e.debts, `Share of debt on ${d}.`);
      expo('t-protocols', 'By protocol, net', e.protocols, `Share of net NAV on ${d}. Net of debt in the same protocol.`); expo('t-chains', 'By chain, net', e.chains, `Share of net NAV on ${d}.`);
    },
    flows() {
      const f = D[S.fam];
      box('t-events', table('Largest single flows, last 90 days', ['Date (UTC)', 'Type', esc(f.names[0]), 'Transaction'], f.events.map(r => [r[0], r[1], num(r[2]), link(r[3], f.chain, 'tx')]), 'Single events above $100K, 50 ETH or 1 BTC. Mints and stakes by Avant itself are included. Who is behind an address is not known.', badge('onchain')));
    },
    exit() {
      const f = D[S.fam], [b, s, j] = f.names, o = D.overview.pool;
      box('t-exit', table('Ways out', ['Path', 'Waiting time', 'Now in the queue'], [
        [`${esc(s)} to ${esc(b)}`, `${f.exit.cooldown_hours} hours (set in the contract)`, fmt(f.exit.silo, 'base')],
        [`${esc(j)} to ${esc(b)}`, '7 days (Avant docs)', fmt(f.exit.junior_queue, 'base')],
        [`${esc(b)} to the reserve asset, through Avant`, 'Up to 7 days (Avant docs)', 'Not visible onchain'],
        ...(S.fam === 'avUSD' ? [['avUSD on Curve', 'Immediate', `${num(o.frxusd_in_pool)} frxUSD in the pool. Selling 50K avUSD costs ${p2(o.impact50)}`]] : []),
      ], 'Avant\'s docs say a junior request is paid at the lower of the price on the request day and the price on the processing day.', badge('onchain')));
    },
    use() {
      const c = D.overview.cross;
      box('t-cross', table("savUSD held by Avant's other products", ['Product', 'Snapshot', 'Reported savUSD', 'Found onchain'], [...c.rows.map(r => [esc(r.family), r.as_of, usd(r.reported), usd(r.seen)]), ['<b>Total</b>', '', `<b>${usd(c.reported)}</b>`, usd(c.seen)]],
        `The reported total equals ${p1(c.pct)} of savUSD assets. These strategies often borrow against savUSD, so a loss in avUSD would reach the ETH and BTC products too.`, badge('mixed')), 'mixed');
    },
    fees() {
      const m = [...D.fees.monthly].reverse();
      box('t-months', table('Fees by month', ['Month', 'avUSD', 'avETH', 'avBTC', 'Total'], m.map(r => [r.month + (r.partial ? ' <span class="tag">so far</span>' : ''), usd(r.avUSD), usd(r.avETH), usd(r.avBTC), `<b>${usd(r.total)}</b>`]), 'USD. Whole UTC months except the current one.', badge('llama')), 'llama');
    },
    stress() {
      const f = D[S.fam], s = f.stress, L = f.layers, [b, se, j] = f.names;
      const bar = r => `<span class="ab" aria-hidden="true">${[['reserve', '--s5'], ['junior', '--s3'], ['senior', '--s2'], ['beyond', '--s9']].map(([k, c]) => r[k] > 0 ? `<i style="flex:${r[k] / r.loss} 1 0;background:var(${c})"></i>` : '').join('')}</span>`;
      const rows = x => x.map(r => [`-${r.shock}%`, amt(r.loss), bar(r), amt(r.reserve), `${amt(r.junior)}<br><span class="note">${r.junior_pct == null ? '' : p1(r.junior_pct) + ' of junior'}</span>`, r.senior > 0 ? `<b class="down">${amt(r.senior)}</b><br><span class="note">${p1(r.senior_pct)} of senior and base</span>${r.beyond > 0 ? `<br><span class="note">+ ${amt(r.beyond)} for lenders</span>` : ''}` : '0']);
      const head = ['Loss', 'Amount', 'Who absorbs it', 'Reserve', 'Junior', 'Senior and base'];
      box('t-stress-net', table('If net backing falls', head, rows(s.net), `Loss as a share of ${esc(b)} supply on ${nice(f.last)}. Senior holders are untouched up to a fall of <b>${p1(L.first_loss_pct)}</b>.`, badge('onchain')));
      box('t-stress-gross', table('If the assets the strategies hold fall', head, rows(s.gross), `Loss as a share of reported gross assets on ${nice(f.backing.as_of)}, with debt unchanged. Senior holders are untouched up to a fall of <b>${p1(L.first_loss_gross_pct)}</b>.`, badge('mixed')), 'mixed');
    },
    control() {
      const c = D.control, f = D[S.fam], rows = c.contracts.filter(x => x.family === S.fam), P = c.params[S.fam], own = c.owners.find(x => x.chain === (rows[0] || {}).chain) || {};
      box('t-control', table(`Contracts of ${esc(S.fam)}`, ['Contract', 'Address', 'Owner', 'Delay on owner change'], rows.map(r => [esc(r.name), link(r.address, f.chain), r.owner ? link(r.owner, f.chain) : 'none', r.transfer_delay_hours ? r.transfer_delay_hours + ' hours' : 'none found']),
        `Read live on ${c.checked_at.slice(0, 10)}.`, badge('onchain')));
      const one = new Set(c.contracts.map(x => x.owner)).size === 1;
      $('#control-facts').innerHTML = `<li>${one ? `One address, ${link(own.address, f.chain)}, owns every contract listed here, on all three native chains.` : 'The listed contracts have more than one owner.'}</li>
        <li>${own.code_bytes === 0 ? 'That address has no contract code. The chain therefore shows no onchain multisig and no timelock in front of the owner. Avant\'s docs say its wallets use MPC, a way to split one key between several parties. That cannot be confirmed onchain.' : `The owner is a contract (${own.code_bytes} bytes of code).`}</li>
        <li>The owner can appoint minters. Current limits per block: ${num(P.max_mint_per_block)} ${esc(f.names[0])} minted, ${num(P.max_redeem_per_block)} redeemed.</li>
        <li>One update of the ${esc(f.names[2])} price can move it by at most +${P.junior_up_pct}% or -${P.junior_down_pct}%.</li>`;
    },
  };

  // ------------------------------------------------------------------ health and checks
  function health(h) {
    const el = $('#health'), st = $('#stale');
    if (!h) { el.textContent = 'Status unknown'; return; }
    const age = (Date.now() / 1000 - tsOf(D.meta ? D.meta.last_complete_day : h.last_good_day || '1970-01-01')) / DAY;      // finished yesterday: between 1 and 2 days
    if (h.status !== 'ok') { el.className = 'pill bad'; el.textContent = 'Stale: last refresh failed'; }
    else if (age > 3) { el.className = 'pill bad'; el.textContent = 'Stale data'; }
    else { el.className = 'pill ok'; el.innerHTML = `${+h.passed} checks passed` + (h.warnings ? `<span class="more">, ${+h.warnings} note${h.warnings > 1 ? 's' : ''}</span>` : ''); }
    if (el.classList.contains('bad')) { st.hidden = false; st.textContent = `The latest refresh did not publish new data. This page shows the last data that passed every check${D.meta ? ', through ' + nice(D.meta.last_complete_day) : ''}.`; }
    el.title = `Checked ${h.checked_at}`;
  }
  function checks(v) {
    const d = c => c.max_diff_pct != null ? c.max_diff_pct.toFixed(3) + '%' : c.diff_pct != null ? c.diff_pct.toFixed(3) + '%' : '';
    box('checks', table(`Validation for ${v.last_complete_day}: ${v.summary.pass} passed, ${v.summary.warn} notes, ${v.summary.fail} failed`, ['Result', 'Check', 'Largest difference', 'Tolerance', 'Detail'],
      [...v.checks].sort((a, b) => (a.status === 'pass') - (b.status === 'pass')).map(c => [`<span class="st ${c.status}">${{ pass: 'Pass', warn: 'Note', fail: 'Fail' }[c.status]}</span>`, esc(c.name), d(c), c.tolerance_pct != null ? c.tolerance_pct + '%' : '', esc((c.detail || '').slice(0, 160))]),
      'A failed check blocks publishing. Notes are comparisons that are logged only. Full report: <a href="data/validation.json">data/validation.json</a>.'), 'none');
  }

  // ------------------------------------------------------------------ start
  const started = new Set();
  const files = sec => [...sec.dataset.files.split(',').map(fileOf), 'overview', 'meta'];
  const failed = (sec, e) => { console.error(e); sec.insertAdjacentHTML('beforeend', `<p class="err">Could not load data: ${esc(e.message)}</p>`); };
  const blocks = sec => { sec.classList.toggle('other', S.fam !== 'avUSD'); if (BLOCKS[sec.id]) BLOCKS[sec.id](); };
  function section(sec) {
    const ids = $$('[data-chart]', sec).map(h => h.dataset.chart);
    $$('[data-chart]', sec).forEach(h => h.replaceWith(card(h.dataset.chart)));
    const go = () => {
      if (started.has(sec)) return; started.add(sec);
      Promise.all(files(sec).map(load)).then(() => {
        ids.forEach(id => { if (io && !EAGER) io.observe(charts.get(id).card); else seen(id); });
        blocks(sec);
      }).catch(e => failed(sec, e));
    };
    if ('IntersectionObserver' in window && !EAGER) { const o = new IntersectionObserver(es => { if (es.some(e => e.isIntersecting)) { go(); o.disconnect(); } }, { rootMargin: '500px 0px' }); o.observe(sec); } else go();
  }
  function radio(g, get, set) {
    const sync = () => $$('button', g).forEach(b => { const on = b.dataset.v === String(get()); b.setAttribute('aria-checked', String(on)); b.tabIndex = on ? 0 : -1; });
    g.addEventListener('click', e => { const b = e.target.closest('button'); if (b) set(b.dataset.v); });
    g.addEventListener('keydown', e => { if (!/^Arrow(Left|Right)$/.test(e.key)) return; const b = $$('button', g), i = b.indexOf(document.activeElement), n = b[(i + (e.key === 'ArrowRight' ? 1 : b.length - 1)) % b.length]; n.focus(); n.click(); });
    sync();
    return sync;
  }
  function init() {
    if (Q.has('range')) S.range = Number(Q.get('range')) || 0;
    if (FAMS.includes(Q.get('p'))) S.fam = Q.get('p');
    const syncR = radio($('#range'), () => S.range, v => { S.range = +v; syncR(); renderAll(); });
    const pick = v => load(v).then(() => { S.fam = v; syncs.forEach(f => f()); overview(); renderAll(); started.forEach(blocks); if (window.history.replaceState && !EAGER) { const u = new URL(location); if (v === 'avUSD') u.searchParams.delete('p'); else u.searchParams.set('p', v); history.replaceState(null, '', u); } }).catch(e => console.error(e));
    const syncs = $$('.fams').map(g => { g.innerHTML = FAMS.map(f => `<button type="button" role="radio" data-v="${f}">${f}</button>`).join(''); return radio(g, () => S.fam, pick); });
    const t = $('#theme'), cur = () => document.documentElement.dataset.theme || (matchMedia('(prefers-color-scheme: light)').matches ? 'light' : 'dark');
    const label = () => t.setAttribute('aria-label', `Switch to ${cur() === 'dark' ? 'light' : 'dark'} theme`);
    t.addEventListener('click', () => { const v = cur() === 'dark' ? 'light' : 'dark'; document.documentElement.dataset.theme = v; try { localStorage.setItem('theme', v); } catch (e) { /* private mode */ } label(); renderAll(); });
    label();
    Promise.all([load('overview'), load('meta')]).then(overview).catch(e => { console.error(e); $('#sentence').textContent = 'Could not load data: ' + e.message; })
      .then(() => fetch('data/health.json', { cache: 'no-cache' })).then(r => r.ok ? r.json() : null).then(health).catch(() => health(null));
    $$('section.sec[data-files]').forEach(section);
    load('validation').then(checks).catch(e => { $('#checks').textContent = 'Could not load the validation report: ' + e.message; });
    // A link such as #stress: sections above it grow while they load, so hold the target in place until the reader moves.
    const goal = location.hash.length > 1 && document.getElementById(location.hash.slice(1));
    if (goal && 'ResizeObserver' in window) {
      const ro = new ResizeObserver(() => goal.scrollIntoView()), stop = () => ro.disconnect();
      ro.observe($('main')); ['wheel', 'touchstart', 'keydown', 'pointerdown'].forEach(e => window.addEventListener(e, stop, { once: true, passive: true })); setTimeout(stop, 8000);
    }
    let rt; window.addEventListener('resize', () => { clearTimeout(rt); rt = setTimeout(() => { for (const [id, r] of charts) if (r.u) r.u.setSize({ width: r.plot.clientWidth, height: height(CHARTS[id]) }); }, 150); });
    if ('IntersectionObserver' in window) {
      const nav = $$('.nav a'), so = new IntersectionObserver(es => es.forEach(e => { if (e.isIntersecting) nav.forEach(a => { if (a.getAttribute('href') === '#' + e.target.id) a.setAttribute('aria-current', 'true'); else a.removeAttribute('aria-current'); }); }), { rootMargin: '-40% 0px -55% 0px' });
      $$('main section[id]').forEach(s => so.observe(s));
    }
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init); else init();
})();
