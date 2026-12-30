// node cards/check.test.js — 틀린 카드가 걸러지는지 본다
const { check, colors, COLORS } = require('./render.js'), assert = require('assert');
const body = '첫 문단\n💰 가격\n기본판: 41,420원 → 31,060원\n디럭스: 55,230원 → 41,420원\n🎆 불꽃쇼\n공연일: 1/1(금), 1/2(토), 1/8(금)\n운휴: 2027.01.02(토) ~ 02.19(금)\n용량은 1.2GB\n';
const T = o => Object.assign({ kind: 'table', title: '가격 비교', after: '💰 가격', head: ['판', '정가', '세일가'], rows: [
  { cells: ['기본판', '41,420원', '31,060원'], src: '기본판: 41,420원 → 31,060원' }, { cells: ['디럭스', '55,230원', '41,420원'], src: '디럭스: 55,230원 → 41,420원' }, { cells: ['용량', '1.2GB', ''], src: '용량은 1.2GB' }] }, o);
const D = d => ({ kind: 'days', title: '1월 불꽃쇼', after: '🎆 불꽃쇼', rows: [{ month: '2027-01', days: d, mark: '있음', src: '공연일: 1/1(금), 1/2(토), 1/8(금)' }] });
const one = (kind, row) => ({ kind, title: '제목', after: '💰 가격', rows: [row, row, row] });
const bad = (c, re) => assert.match(check([].concat(c), body).join('\n'), re);
assert.deepEqual(check([T(), D([1, 2, 8])], body), []);
assert.deepEqual(check([], body), []);
assert.deepEqual(check([one('cases', { when: '쉬어요', then: '1/2 ~ 2/19', src: '운휴: 2027.01.02(토) ~ 02.19(금)' })], body), []);
bad(T({ rows: [{ cells: ['기본판', '41,420원', '41,420원'], src: '기본판: 41,420원 → 31,060원' }, { cells: ['디럭스', '55,230원', '31,060원'], src: '디럭스: 55,230원 → 41,420원' }] }), /31060/); // 줄이 바뀐 가격
bad(T({ rows: [{ cells: ['기본판', '1원', '2원'], src: '본문에 없는 문장입니다' }, { cells: ['a', 'b', 'c'], src: '' }] }), /그대로 없어요/);
bad(T({ after: '가격' }), /0번/);
bad(T({ top: '세일은 9월까지' }), /숫자 9/);
bad(D([1, 2]), /1\/8이 days에서 빠졌어요/); bad(D([1, 2, 8, 9]), /1\/9이 src에 없어요/);
bad(one('cases', { when: '용량', then: '2.1GB', src: '용량은 1.2GB' }), /2\.1/);
bad(Array(16).fill(T()), /15장까지만/); assert.deepEqual(check([T(), T()], body), []); bad(one('cases', { when: '용량', then: '1.2GB', pick: true, src: '용량은 1.2GB' }), /한 줄만/); bad({ kind: 'photo' }, /kind는/); bad(T({ title: '가'.repeat(25) }), /20자/);
assert.deepEqual(check([T()], body.replace(/ /g, '\u00a0\u200b')), []); // 네이버에서 읽은 글의 특수 공백
// 색: 한 글 안에서 안 겹치고, 같은 key는 같은 색, 글씨는 바탕과 충분히 차이 난다
const N = k => colors(k).map(c => c.name).join();
assert.equal(new Set(colors('081-12291530').map(c => c.name)).size, COLORS.length); assert.equal(N('081-12291530'), N('081-12291530'));
const first = {}; for (let i = 0; i < 600; i++) { const n = colors(String(i).padStart(3, '0') + '-12291530')[0].name; first[n] = (first[n] || 0) + 1; }
assert.ok(Object.keys(first).length === 6 && Math.min(...Object.values(first)) > 60, JSON.stringify(first));
const lum = h => [1, 3, 5].map(i => parseInt(h.substr(i, 2), 16) / 255).map(v => v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4).reduce((a, v, i) => a + v * [.2126, .7152, .0722][i], 0);
const q = (a, b) => { const [x, y] = [lum(a), lum(b)].sort((m, n) => n - m); return (x + .05) / (y + .05); };
COLORS.forEach(c => { const v = { 바탕위글자: q(c.ink, c.bg), 바탕위옅은글자: q(c.sub, c.bg), 머리옅은글자: q(c.sub, c.head), 강조: q(c.key, '#ffffff'), 머리강조: q(c.key, c.head), 형광위글자: q(c.ink, c.hl) }; Object.keys(v).forEach(k => assert.ok(v[k] >= 4.5, c.name + ' ' + k + ' ' + v[k].toFixed(2))); });
bad(T({ point: { mark: '기본판 41,420원', src: '디럭스: 55,230원' } }), /point의 숫자 41420/); bad(T({ point: { mark: '지금 사세요', src: '없는 문장이에요' } }), /point의 src/);
assert.deepEqual(check([T({ top: '한국 e숍', point: { mark: '기본판 31,060원', src: '기본판: 41,420원 → 31,060원' } })], body), []); bad(T({ top: '2026.12.29 기준' }), /숫자 2026/);
// 막대: 숫자 하나, 같은 단위만
const V = (a, b) => ({ kind: 'bars', title: '세일가', after: '💰 가격', rows: [{ name: '기본판', value: a, src: '기본판: 41,420원 → 31,060원' }, { name: '디럭스', value: b, src: '디럭스: 55,230원 → 41,420원' }] });
assert.deepEqual(check([V('31,060원', '41,420원')], body), []); bad(V('31,060원', '41,420'), /단위가/); bad(V('41,420~31,060원', '41,420원'), /숫자 하나/); bad(V('비싸요', '41,420원'), /숫자 하나/); bad(V('41,420원', '31,060원'), /2번째 줄의 숫자 31060/);
console.log('모두 통과', JSON.stringify(first));
