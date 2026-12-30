// 요약카드 만들기: 카드 내용(JSON) + 네이버에 저장된 본문 → 검사 → PNG
// 사용: node cards/render.js <카드.json> <본문.txt> <결과 폴더>
// AI를 쓰지 않는다. 무엇을 카드로 만들지는 부르는 쪽(그록봇)이 고르고, 여기서는 검사하고 그리기만 한다.
const fs = require('fs'), path = require('path');
const MAX = 15, SIGN = '@워킹맘 김제리';
const KINDS = {
  cases: { rows: [2, 6], len: { when: 22, then: 20, more: 26 }, need: ['when', 'then'] },
  table: { rows: [2, 9], len: {}, need: ['cells'] },
  steps: { rows: [2, 6], len: { do: 22, more: 30 }, need: ['do'] },
  split: { rows: [2, 12], len: { text: 16 }, need: ['side', 'text'] },
  bars: { rows: [2, 7], len: { name: 18, value: 12 }, need: ['name', 'value'] },
  days: { rows: [1, 1], len: { mark: 8 }, need: ['month', 'days', 'mark'] }
};
const flat = s => String(s == null ? '' : s).normalize('NFC').replace(/[\u200b\u200c\u200d\ufeff\u00a0]/g, ' ').replace(/\s+/g, ' ').trim();
// 날짜는 쓰는 법이 달라도 같게 본다: 2027.01.02 = 1/2 = 1월 2일
const nums = s => (flat(s).match(/\d+(?:[.,:]\d+)*/g) || []).flatMap(n => {
  n = n.replace(/,(?=\d{3}(?!\d))/g, '');
  return /^(\d{4}\.\d{1,2}(\.\d{1,2})?|\d{2}\.\d{2})$/.test(n) ? n.split('.').map(x => String(+x)) : [/^0\d$/.test(n) ? String(+n) : n];
});

// 막대 길이: 숫자가 딱 하나일 때만. '30만 원대 중반'이나 '1억 2천'은 길이를 정할 수 없다
const size = v => { const n = flat(v).match(/\d+(?:,\d{3})*(?:\.\d+)?/g) || []; return n.length === 1 ? Number(n[0].replace(/,/g, '')) : NaN; };
const unit = v => flat(v).replace(/[\d.,\s]/g, '');

/** 틀린 곳을 모두 모아 돌려준다. 비어 있으면 통과. */
function check(cards, body) {
  const bad = [], text = flat(body), lines = String(body).split('\n').map(flat).filter(Boolean);
  if (!Array.isArray(cards)) return ['카드 내용이 목록이 아니에요'];
  if (cards.length > MAX) bad.push('카드가 ' + cards.length + '장이에요. ' + MAX + '장까지만 돼요');
  cards.forEach((c, i) => {
    const at = (i + 1) + '번 카드', k = KINDS[c && c.kind];
    const say = m => bad.push(at + ': ' + m);
    if (!k) return say('kind는 ' + Object.keys(KINDS).join(', ') + ' 중 하나여야 해요');
    if (!flat(c.title)) say('title이 없어요');
    if (flat(c.title).length > 20) say('title이 20자를 넘어요');
    const hit = lines.filter(l => l === flat(c.after)).length;
    if (hit !== 1) say('after "' + flat(c.after) + '" 줄이 본문에 ' + hit + '번 있어요. 본문 한 줄을 그대로 적어야 해요');
    const rows = Array.isArray(c.rows) ? c.rows : [];
    if (rows.length < k.rows[0] || rows.length > k.rows[1]) say('줄이 ' + rows.length + '개예요. ' + k.rows.join('~') + '개여야 해요');
    if (c.kind === 'table') {
      const n = (c.head || []).length;
      if (n < 2 || n > 3) say('head는 2~3칸이어야 해요');
      rows.forEach((r, j) => { if ((r.cells || []).length !== n) say((j + 1) + '번째 줄 칸 수가 head와 달라요'); });
    }
    if (rows.filter(r => r.pick).length > 1) say('강조(pick)는 한 줄만 돼요');
    if (c.kind === 'split' && new Set(rows.map(r => r.side)).size !== 2) say('side는 딱 두 가지여야 해요');
    if (c.kind === 'bars') {
      if (rows.some(r => !(size(r.value) > 0))) say('value는 숫자 하나와 단위만 적어요(예: 31,060원). 안 되면 table로 만드세요');
      else if (new Set(rows.map(r => unit(r.value))).size > 1) say('value의 단위가 서로 달라요. 단위가 같은 것끼리만 막대로 만들어요');
    }
    rows.forEach((r, j) => {
      const who = (j + 1) + '번째 줄', src = flat(r.src);
      k.need.forEach(f => { if (r[f] == null || r[f] === '' ) say(who + '에 ' + f + '이(가) 없어요'); });
      Object.keys(k.len).forEach(f => { if (flat(r[f]).length > k.len[f]) say(who + ' ' + f + '가 ' + k.len[f] + '자를 넘어요: ' + flat(r[f])); });
      if (src.length < 6 || !text.includes(src)) return say(who + '의 src가 본문에 그대로 없어요: ' + (src || '(빈칸)').slice(0, 60));
      const have = nums(src);
      if (c.kind === 'days') {
        const m = /^(\d{4})-(\d{2})$/.exec(r.month || '');
        if (!m) return say('month는 2027-01처럼 적어야 해요');
        const mon = Number(m[2]), last = new Date(Date.UTC(+m[1], mon, 0)).getUTCDate();
        const inSrc = [...src.matchAll(/(\d{1,2})\/(\d{1,2})/g)].filter(x => +x[1] === mon).map(x => +x[2]);
        const want = [].concat(r.days || []);
        want.forEach(d => { if (d < 1 || d > last || !inSrc.includes(d)) say(mon + '/' + d + '이 src에 없어요'); });
        inSrc.forEach(d => { if (!want.includes(d)) say('본문에 있는 ' + mon + '/' + d + '이 days에서 빠졌어요'); });
        return;
      }
      const shown = c.kind === 'table' ? (r.cells || []).join(' ') : [r.when, r.then, r.more, r.do, r.text, r.name, r.value].filter(Boolean).join(' ');
      nums(shown).forEach(n => { if (!have.includes(n)) say(who + '의 숫자 ' + n + '이(가) 그 줄의 src에 없어요'); });
    });
    const all = nums(text);
    if (c.point) {
      const src = flat(c.point.src);
      if (!flat(c.point.mark)) say('point에 mark가 없어요');
      if (flat([c.point.mark, c.point.rest].join(' ')).length > 24) say('point가 24자를 넘어요');
      if (src.length < 6 || !text.includes(src)) say('point의 src가 본문에 그대로 없어요');
      nums([c.point.mark, c.point.rest].join(' ')).forEach(n => { if (!nums(src).includes(n)) say('point의 숫자 ' + n + '이(가) src에 없어요'); });
    }
    if (flat(c.top).length > 20) say('top이 20자를 넘어요');
    nums([c.title, c.top].concat(c.head || []).join(' ')).forEach(n => { if (!all.includes(n)) say('숫자 ' + n + '이(가) 본문에 없어요'); });
  });
  return bad;
}

// 색 조합: 바탕, 표 머리, 선, 강조 글자, 글자, 옅은 글자, 형광
const COLORS = [
  { name: '하늘', bg: '#dcebfb', head: '#cbe0f9', line: '#afcbee', key: '#1d5bb8', ink: '#14233b', sub: '#465b78', hl: '#b4d3fa' },
  { name: '민트', bg: '#d6f0e1', head: '#c3e7d2', line: '#a0d0b5', key: '#1a7142', ink: '#14301f', sub: '#42604f', hl: '#a6e0bd' },
  { name: '레몬', bg: '#ffeebd', head: '#ffe293', line: '#e9c973', key: '#875900', ink: '#33270a', sub: '#66562b', hl: '#ffd658' },
  { name: '분홍', bg: '#fbdde4', head: '#f8ccd6', line: '#ecaebc', key: '#a62450', ink: '#3a1721', sub: '#754653', hl: '#f9b0c2' },
  { name: '보라', bg: '#e5defa', head: '#d6ccf6', line: '#beb0ea', key: '#5b3fb0', ink: '#241b41', sub: '#574c7a', hl: '#c8b9f6' },
  { name: '살구', bg: '#ffe0cd', head: '#ffceb1', line: '#eeb191', key: '#9a3d0a', ink: '#3a2012', sub: '#734e3b', hl: '#ffb98f' }
];
/** 글마다 순서를 섞어 앞에서부터 쓴다. 한 글 안에서는 색이 겹치지 않고, 같은 key면 늘 같은 색이다. */
function colors(key) {
  const rnd = i => require('crypto').createHash('md5').update(key + '/' + i).digest('hex');
  return COLORS.map((c, i) => [rnd(i), c]).sort((a, b) => a[0] < b[0] ? -1 : 1).map(x => x[1]);
}

const esc = s => String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
function inner(c) {
  const R = c.rows, on = r => r.pick ? ' pick' : '', more = r => r.more ? `<div class="more">${esc(r.more)}</div>` : '';
  if (c.kind === 'cases') return R.map(r => `<div class="box case${on(r)}"><div class="chip">${esc(r.when)}</div><div class="then">${esc(r.then)}</div>${more(r)}</div>`).join('');
  if (c.kind === 'steps') return '<div class="box steps">' + R.map((r, i) => `<div class="step"><div class="no">${i + 1}</div><div><div class="do">${esc(r.do)}</div>${more(r)}</div></div>`).join('') + '</div>';
  if (c.kind === 'split') {
    const sides = [...new Set(R.map(r => r.side))];
    return '<div class="halves">' + sides.map((s, i) => `<div class="box half h${i}"><div class="sh">${esc(s)}</div>${R.filter(r => r.side === s).map(r => `<div class="it">${esc(r.text)}</div>`).join('')}</div>`).join('') + '</div>';
  }
  if (c.kind === 'bars') {
    const top = Math.max(...R.map(r => size(r.value))), some = R.some(r => r.pick);
    return '<div class="box bars">' + R.map(r => `<div class="bar${some && !r.pick ? ' dim' : ''}"><div class="nm">${esc(r.name)}</div><div class="ln"><i style="width:${(size(r.value) / top * 100).toFixed(1)}%"></i><b>${esc(r.value)}</b></div></div>`).join('') + '</div>';
  }
  if (c.kind === 'table') return `<div class="box"><table class="n${c.head.length}"><tr>${c.head.map(h => `<th>${esc(h)}</th>`).join('')}</tr>${R.map(r => `<tr class="${on(r)}">${r.cells.map(x => `<td>${esc(x)}</td>`).join('')}</tr>`).join('')}</table></div>`;
  const r = R[0], [y, m] = r.month.split('-').map(Number), first = new Date(Date.UTC(y, m - 1, 1)).getUTCDay(), last = new Date(Date.UTC(y, m, 0)).getUTCDate();
  let cells = '';
  for (let i = 0; i < first; i++) cells += '<i></i>';
  for (let d = 1; d <= last; d++) cells += `<i${r.days.includes(d) ? ' class="on"' : ''}>${d}</i>`;
  return `<div class="box cal"><div class="wk">${[...'일월화수목금토'].map(d => `<i>${d}</i>`).join('')}</div><div class="ds">${cells}</div><div class="key"><i></i>${esc(r.mark)}</div></div>`;
}
function page(c, k) {
  const font = fs.readFileSync(path.join(__dirname, 'font/PretendardVariable.woff2')).toString('base64');
  return `<!doctype html><meta charset="utf-8"><style>@font-face{font-family:P;src:url(data:font/woff2;base64,${font}) format("woff2");font-weight:45 920}${fs.readFileSync(path.join(__dirname, 'card.css'), 'utf8')}</style><div class="card" style="${['bg', 'head', 'line', 'key', 'ink', 'sub', 'hl'].map(x => '--' + x + ':' + k[x]).join(';')}">${c.top ? `<div class="top">${esc(c.top)}</div>` : ''}<h1>${esc(c.title)}</h1>${inner(c)}${c.point ? `<div class="point"><span><b>${esc(c.point.mark)}</b>${c.point.rest ? ' ' + esc(c.point.rest) : ''}</span></div>` : ''}<div class="foot">${SIGN}</div></div>`;
}

/** good: 그릴 카드 번호들. 넘치는 카드는 지우고 이유를 돌려준다 */
async function draw(cards, dir, good) {
  const { chromium } = require(process.env.PW || 'playwright-core');
  const b = await chromium.launch(process.env.CHROME ? { executablePath: process.env.CHROME } : process.env.PW ? {} : { channel: 'chrome' });
  const bad = [], pal = colors(path.basename(dir));
  try {
    const p = await b.newPage({ viewport: { width: 1080, height: 600 } });
    for (const i of good) {
      await p.setContent(page(cards[i], pal[i % pal.length])); await p.evaluate(() => document.fonts.ready);
      // 형광 한 줄은 한 줄에 들어가는 가장 큰 크기로 (78~62px)
      await p.evaluate(() => { const e = document.querySelector('.point'); if (!e) return; const s = e.firstElementChild; for (let z = 78; z >= 62; z -= 2) { e.style.fontSize = z + 'px'; if (s.offsetWidth <= e.clientWidth) return; } e.classList.add('wrap'); });
      const wide = await p.evaluate(() => [...document.querySelectorAll('.card *')].filter(e => e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).display !== 'inline' || e.getBoundingClientRect().right > 1080).map(e => e.textContent.slice(0, 30)));
      if (wide.length) { bad.push((i + 1) + '번 카드: 글자가 칸을 넘쳐요: ' + wide[0]); continue; }
      await p.screenshot({ path: path.join(dir, (i + 1) + '.png'), fullPage: true });
    }
  } finally { await b.close(); }
  return bad;
}

async function main(a) {
  let cards = [], bad, good = []; fs.mkdirSync(a[2], { recursive: true });
  try { cards = JSON.parse(fs.readFileSync(a[0], 'utf8')); bad = check(cards, fs.readFileSync(a[1], 'utf8')); } catch (e) { bad = ['카드 내용을 읽지 못했어요: ' + e.message]; }
  // 틀린 카드가 있어도 나머지는 그린다
  const of = m => { const x = /^(\d+)번 카드/.exec(m); return x ? x[1] - 1 : -1; };
  const ok = i => !bad.some(m => of(m) === i);
  if (!bad.some(m => of(m) < 0)) good = cards.map((c, i) => i).filter(ok);
  if (good.length) { bad = bad.concat(await draw(cards, a[2], good)); good = good.filter(ok); }
  const out = { ok: !bad.length, errors: bad, cards: good.map(i => ({ file: (i + 1) + '.png', title: flat(cards[i].title), after: flat(cards[i].after) })) };
  fs.writeFileSync(path.join(a[2], 'result.json'), JSON.stringify(out, null, 1) + '\n');
  console.log(['만든 카드 ' + good.length + '장'].concat(bad).join('\n'));
}
module.exports = { check, colors, COLORS };
if (require.main === module) main(process.argv.slice(2)).catch(e => { console.error(e); process.exit(1); });
