// node cards/check.test.js — 틀린 카드가 걸러지는지 본다
const { check } = require('./render.js'), assert = require('assert');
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
bad(T({ note: '세일은 9월까지' }), /숫자 9/);
bad(D([1, 2]), /1\/8이 days에서 빠졌어요/); bad(D([1, 2, 8, 9]), /1\/9이 src에 없어요/);
bad(one('cases', { when: '용량', then: '2.1GB', src: '용량은 1.2GB' }), /2\.1/);
bad([T(), T(), T(), T(), T()], /4장까지만/); bad(one('cases', { when: '용량', then: '1.2GB', pick: true, src: '용량은 1.2GB' }), /한 줄만/); bad({ kind: 'photo' }, /kind는/); bad(T({ title: '가'.repeat(25) }), /24자/);
assert.deepEqual(check([T()], body.replace(/ /g, '\u00a0\u200b')), []); // 네이버에서 읽은 글의 특수 공백
console.log('모두 통과');
