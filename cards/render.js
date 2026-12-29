// 요약카드 만들기: 카드 내용(JSON) + 네이버에 저장된 본문 → 검사 → PNG
// 사용: node cards/render.js <카드.json> <본문.txt> <결과 폴더>
// AI를 쓰지 않는다. 무엇을 카드로 만들지는 부르는 쪽(그록봇)이 고르고, 여기서는 검사하고 그리기만 한다.
const fs = require('fs'), path = require('path');
const MAX = 4;
const KINDS = {
  cases: { rows: [3, 5], len: { when: 22, then: 20, more: 26 }, need: ['when', 'then'] },
  table: { rows: [3, 7], len: {}, need: ['cells'] },
  steps: { rows: [3, 5], len: { do: 22, more: 30 }, need: ['do'] },
  split: { rows: [4, 12], len: { text: 16 }, need: ['side', 'text'] },
  days: { rows: [1, 1], len: { mark: 8 }, need: ['month', 'days', 'mark'] }
};
const flat = s => String(s == null ? '' : s).normalize('NFC').replace(/[\u200b\u200c\u200d\ufeff\u00a0]/g, ' ').replace(/\s+/g, ' ').trim();
// 날짜는 쓰는 법이 달라도 같게 본다: 2027.01.02 = 1/2 = 1월 2일
const nums = s => (flat(s).match(/\d+(?:[.,:]\d+)*/g) || []).flatMap(n => {
  n = n.replace(/,(?=\d{3}(?!\d))/g, '');
  return /^(\d{4}\.\d{1,2}(\.\d{1,2})?|\d{2}\.\d{2})$/.test(n) ? n.split('.').map(x => String(+x)) : [/^0\d$/.test(n) ? String(+n) : n];
});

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
    if (flat(c.title).length > 24) say('title이 24자를 넘어요');
    const hit = lines.filter(l => l === flat(c.after)).length;
    if (hit !== 1) say('after "' + flat(c.after) + '" 줄이 본문에 ' + hit + '번 있어요. 소제목 한 줄을 그대로 적어야 해요');
    const rows = Array.isArray(c.rows) ? c.rows : [];
    if (rows.length < k.rows[0] || rows.length > k.rows[1]) say('줄이 ' + rows.length + '개예요. ' + k.rows.join('~') + '개여야 해요');
    if (c.kind === 'table') {
      const n = (c.head || []).length;
      if (n < 2 || n > 3) say('head는 2~3칸이어야 해요');
      rows.forEach((r, j) => { if ((r.cells || []).length !== n) say((j + 1) + '번째 줄 칸 수가 head와 달라요'); });
    }
    if (rows.filter(r => r.pick).length > 1) say('강조(pick)는 한 줄만 돼요');
    if (c.kind === 'split' && new Set(rows.map(r => r.side)).size !== 2) say('side는 딱 두 가지여야 해요');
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
      const shown = c.kind === 'table' ? (r.cells || []).join(' ') : [r.when, r.then, r.more, r.do, r.text].filter(Boolean).join(' ');
      nums(shown).forEach(n => { if (!have.includes(n)) say(who + '의 숫자 ' + n + '이(가) 그 줄의 src에 없어요'); });
    });
    const all = nums(text);
    nums([c.title, c.note].concat(c.head || []).join(' ')).forEach(n => { if (!all.includes(n)) say('숫자 ' + n + '이(가) 본문에 없어요'); });
    if (flat(c.note).length > 60) say('note가 60자를 넘어요');
  });
  return bad;
}

// 색 조합: 바탕, 글자, 옅은 글자, 선. 강조는 어느 색에서나 흰색
const COLORS = [
  { name: '하늘', bg: '#c5dff6', ink: '#11304c', sub: '#3a5872', line: '#9dc1e0' },
  { name: '민트', bg: '#bfe8d8', ink: '#0f3a2c', sub: '#34604f', line: '#93cbb5' },
  { name: '살구', bg: '#ffd3b8', ink: '#4a2310', sub: '#784a33', line: '#eeb08d' },
  { name: '보라', bg: '#d9d1f5', ink: '#2b2150', sub: '#544a7e', line: '#b8abe3' },
  { name: '레몬', bg: '#ffe684', ink: '#3b2f04', sub: '#665513', line: '#e3c351' },
  { name: '분홍', bg: '#fbc9d5', ink: '#4c1527', sub: '#7a3d4f', line: '#eaa0b2' }
];
/** 글마다 순서를 섞어 앞에서부터 쓴다. 한 글 안에서는 색이 겹치지 않고, 같은 key면 늘 같은 색이다. */
function colors(key) {
  const rnd = i => require('crypto').createHash('md5').update(key + '/' + i).digest('hex');
  return COLORS.map((c, i) => [rnd(i), c]).sort((a, b) => a[0] < b[0] ? -1 : 1).map(x => x[1]);
}

const esc = s => String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
function inner(c) {
  const R = c.rows, more = r => r.more ? `<div class="more">${esc(r.more)}</div>` : '';
  if (c.kind === 'cases') return '<div class="cases">' + R.map(r => `<div class="case"><div class="when">${esc(r.when)}</div><div class="then">${r.pick ? `<b>${esc(r.then)}</b>` : esc(r.then)}</div>${more(r)}</div>`).join('') + '</div>';
  if (c.kind === 'steps') return '<div class="steps">' + R.map((r, i) => `<div class="step"><div class="no">${i + 1}</div><div><div class="do">${esc(r.do)}</div>${more(r)}</div></div>`).join('') + '</div>';
  if (c.kind === 'split') {
    const sides = [...new Set(R.map(r => r.side))];
    return '<div class="split">' + sides.map((s, i) => `<div class="side s${i}"><div class="sh"><b>${esc(s)}</b></div>${R.filter(r => r.side === s).map(r => `<div class="it">${esc(r.text)}</div>`).join('')}</div>`).join('') + '</div>';
  }
  if (c.kind === 'table') return `<table class="n${c.head.length}"><tr>${c.head.map(h => `<th>${esc(h)}</th>`).join('')}</tr>${R.map(r => `<tr${r.pick ? ' class="pick"' : ''}>${r.cells.map(x => `<td><span>${esc(x)}</span></td>`).join('')}</tr>`).join('')}</table>`;
  const r = R[0], [y, m] = r.month.split('-').map(Number), first = new Date(Date.UTC(y, m - 1, 1)).getUTCDay(), last = new Date(Date.UTC(y, m, 0)).getUTCDate();
  let cells = '';
  for (let i = 0; i < first; i++) cells += '<i></i>';
  for (let d = 1; d <= last; d++) cells += `<i class="${r.days.includes(d) ? 'on' : ''}">${d}</i>`;
  return `<div class="cal"><div class="wk">${[...'일월화수목금토'].map(d => `<i>${d}</i>`).join('')}</div><div class="ds">${cells}</div></div><div class="key"><i></i>${esc(r.mark)}</div>`;
}
function page(c, k) {
  const font = fs.readFileSync(path.join(__dirname, 'font/PretendardVariable.woff2')).toString('base64');
  return `<!doctype html><meta charset="utf-8"><style>@font-face{font-family:P;src:url(data:font/woff2;base64,${font}) format("woff2");font-weight:45 920}${fs.readFileSync(path.join(__dirname, 'card.css'), 'utf8')}</style><div class="card" style="--bg:${k.bg};--ink:${k.ink};--sub:${k.sub};--line:${k.line}"><h1>${esc(c.title)}</h1>${inner(c)}${c.note ? `<div class="note">${esc(c.note)}</div>` : ''}</div>`;
}

async function draw(cards, dir) {
  const { chromium } = require(process.env.PW || 'playwright-core');
  const b = await chromium.launch(process.env.CHROME ? { executablePath: process.env.CHROME } : process.env.PW ? {} : { channel: 'chrome' });
  const bad = [], pal = colors(path.basename(dir));
  try {
    const p = await b.newPage({ viewport: { width: 1080, height: 600 } });
    for (let i = 0; i < cards.length; i++) {
      await p.setContent(page(cards[i], pal[i % pal.length])); await p.evaluate(() => document.fonts.ready);
      const wide = await p.evaluate(() => [...document.querySelectorAll('.card *')].filter(e => e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).display !== 'inline' || e.getBoundingClientRect().right > 1080).map(e => e.textContent.slice(0, 30)));
      if (wide.length) bad.push((i + 1) + '번 카드: 글자가 칸을 넘쳐요: ' + wide[0]);
      await p.screenshot({ path: path.join(dir, (i + 1) + '.png'), fullPage: true });
    }
  } finally { await b.close(); }
  return bad;
}

async function main(a) {
  let cards, bad; fs.mkdirSync(a[2], { recursive: true });
  try { cards = JSON.parse(fs.readFileSync(a[0], 'utf8')); bad = check(cards, fs.readFileSync(a[1], 'utf8')); } catch (e) { bad = ['카드 내용을 읽지 못했어요: ' + e.message]; }
  if (!bad.length && cards.length) bad = await draw(cards, a[2]);
  if (bad.length) fs.readdirSync(a[2]).filter(f => /^\d+\.png$/.test(f)).forEach(f => fs.unlinkSync(path.join(a[2], f)));
  const out = { ok: !bad.length, errors: bad, cards: bad.length ? [] : cards.map((c, i) => ({ file: (i + 1) + '.png', after: flat(c.after) })) };
  fs.writeFileSync(path.join(a[2], 'result.json'), JSON.stringify(out, null, 1) + '\n');
  console.log(out.ok ? '만든 카드 ' + out.cards.length + '장' : bad.join('\n'));
}
module.exports = { check, colors, COLORS };
if (require.main === module) main(process.argv.slice(2)).catch(e => { console.error(e); process.exit(1); });
