// 공유 버튼 — 휴대폰은 공유 창, PC는 링크 복사, 닫기는 복사로 넘기지 않는지
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';

const SRC = readFileSync(new URL('./share-btn.js', import.meta.url), 'utf8');
const URL_ = 'https://doubleshot.space/views/x/';

function setup({ share, coarse = false, writeText = async () => {} } = {}) {
  const out = { copied: [], shared: [], events: [], prompts: 0 };
  const label = { textContent: '공유' };
  let click;
  const btn = { querySelector: () => label, addEventListener: (_, f) => { click = f; } };
  const navigator = { clipboard: { writeText: async t => { await writeText(); out.copied.push(t); } } };
  if (share) navigator.share = async d => { out.shared.push({ ...d }); await share(); };
  const document = {
    title: 't', body: { appendChild() {} },
    querySelector: s => ({ getAttribute: () => (s.includes('canonical') ? URL_ : '제목') }),
    querySelectorAll: () => [btn],
    createElement: () => ({ style: {}, setAttribute() {}, select() {}, remove() {} }),
    execCommand: () => false,
  };
  vm.runInNewContext(SRC, {
    document, navigator, location: { href: URL_ + '?utm=1', pathname: '/views/x/' },
    matchMedia: () => ({ matches: coarse }), setTimeout: () => 0, clearTimeout() {},
    gtag: (...a) => out.events.push(a[2].method), window: { prompt: () => { out.prompts++; } },
  });
  return { out, label, click: () => click() };
}

test('PC는 대표 주소를 복사하고 알려 준다', async () => {
  const s = setup({ share: async () => {} });
  await s.click();
  assert.deepEqual(s.out.copied, [URL_]);
  assert.equal(s.label.textContent, '링크 복사됨');
  assert.deepEqual(s.out.shared, []);
  assert.deepEqual(s.out.events, ['copy']);
});
test('휴대폰은 공유 창을 연다', async () => {
  const s = setup({ share: async () => {}, coarse: true });
  await s.click();
  assert.deepEqual(s.out.shared, [{ title: '제목', url: URL_ }]);
  assert.deepEqual(s.out.copied, []);
});
test('공유 창을 닫으면 아무 일도 하지 않고, 실패하면 복사한다', async () => {
  const err = name => async () => { throw Object.assign(new Error(name), { name }); };
  const a = setup({ share: err('AbortError'), coarse: true }); await a.click();
  assert.deepEqual([a.out.copied, a.out.events], [[], []]);
  const b = setup({ share: err('NotAllowedError'), coarse: true }); await b.click();
  assert.deepEqual(b.out.copied, [URL_]);
});
test('복사가 막히면 주소를 보여 준다', async () => {
  const s = setup({ writeText: async () => { throw new Error('denied'); } });
  await s.click();
  assert.equal(s.out.prompts, 1);
  assert.equal(s.label.textContent, '공유');
});
