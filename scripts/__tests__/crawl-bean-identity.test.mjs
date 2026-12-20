import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import test from 'node:test';
import { applyCrawlBeanWrites, crawlBeanWrites, writeReviewedCatalog } from '../lib/crawl-bean-identity.mjs';

const product = { brand: '보난자', name: '보난자 블렌드 250g', link: 'https://bonanzacoffee.kr/53/?idx=496' };
const legacyId = '0e51455ac1234567';
const digest = (value) => createHash('md5').update(value).digest('hex').slice(0, 16);

test('keeps the Firestore document for a legacy Bonanza listing', () => {
  const previous = { id: legacyId, data: () => ({ ...product, name: 'Old promotional card' }) };
  const [write] = crawlBeanWrites([{ ...product, link: product.link + '&utm_source=test' }], [previous]);
  assert.equal(write.id, legacyId);
  assert.equal(write.existingId, legacyId);
});

test('new Bonanza documents use the same stable hash as the Python event recorder', () => {
  const [write] = crawlBeanWrites([product], []);
  assert.equal(write.id, digest('bonanza:496'));
  const [renamed] = crawlBeanWrites([{ ...product, name: 'Renamed' }], []);
  assert.equal(renamed.id, write.id);
});

test('other brands keep the historical document ID rules', () => {
  const row = { ...product, brand: '다른 브랜드' };
  const [write] = crawlBeanWrites([row], [{ id: legacyId, data: () => product }]);
  assert.equal(write.id, digest(`${row.name}_${row.brand}_${row.link}`));
  assert.equal(write.existingId, undefined);
});

test('only reuses a prior OCR result when the same image is pending', () => {
  const row = { ...product, brand: '304커피로스터스' };
  const image = 'https://www.304coffee.co.kr/example.png';
  const previous = {
    id: digest(`${row.name}_${row.brand}_${row.link}`),
    data: () => ({ ...row, flavor_notes: 'Bergamot, Peach', flavor_notes_image: image }),
  };
  const [same, changed, ordinary] = crawlBeanWrites([
    { ...row, flavor_notes_image_pending: image },
    { ...row, flavor_notes_image_pending: image + '?changed' },
    row,
  ], [previous]);
  assert.equal(same.row.flavor_notes, 'Bergamot, Peach');
  assert.equal(same.row.flavor_notes_image, image);
  assert.equal('flavor_notes_image_pending' in same.row, false);
  assert.equal('flavor_notes' in changed.row, false);
  assert.equal('flavor_notes' in ordinary.row, false);
});

test('catalog apply restores a legacy ID after a product leaves the public list', async () => {
  const companion = { ...product, link: 'https://bonanzacoffee.kr/53/?idx=538', name: '보난자 블렌드 1kg' };
  const companionId = digest('bonanza:538');
  const docs = new Map([
    ['beans/' + legacyId, product],
    ['beans/' + companionId, companion],
  ]);
  const commits = [];
  const db = {
    collection: (path) => ({ where: () => ({ get: async () => ({ docs: [] }) }), doc: (id) => ({ id, key: path + '/' + id }) }),
    getAll: async (...refs) => refs.map(({ id, key }) => ({
      id, exists: docs.has(key), data: () => docs.get(key),
    })),
    batch() {
      const pending = [];
      return {
        set: ({ key }, data) => pending.push([key, data]),
        delete: ({ key }) => pending.push([key]),
        commit: async () => {
          commits.push(pending);
          for (const [key, data] of pending) {
            if (data === undefined) docs.delete(key);
            else docs.set(key, data);
          }
        },
      };
    },
  };
  const publicDocs = () => [...docs.entries()].filter(([key]) => key.startsWith('beans/'))
    .map(([key, data]) => ({ id: key.slice(6), data: () => data }));

  await writeReviewedCatalog(db, [companion], publicDocs());
  assert.deepEqual(commits[0].slice(0, 2), [
    ['bonanza_product_ids/496', { bean_id: legacyId }], ['beans/' + legacyId],
  ]);
  assert.equal(docs.has('beans/' + legacyId), false);

  await writeReviewedCatalog(db, [companion], publicDocs());
  await writeReviewedCatalog(db, [{ ...product, name: 'Restocked' }, companion], publicDocs());
  assert.equal(docs.get('beans/' + legacyId).name, 'Restocked');
  assert.equal(docs.has('beans/' + digest('bonanza:496')), false);
});

import { mergeReviewedRows } from '../lib/verified-ocr.mjs';
import { normalizeBean, catalogHash } from '../lib/catalog-row.mjs';

test('reviewed OCR survives a missing image and wrong OCR without freezing prices or options', () => {
  const item = { brand: '원두집', name: 'fixture', link: 'https://example.org/1' };
  const review = { ...item, process: 'Washed', flavor_notes: '사과, 홍차', flavor_notes_image: 'https://example.org/card.png' };
  for (const incoming of [{ flavor_notes_image_pending: 'other' }, { flavor_notes: 'banner', processing: 'Honey' }]) {
    const raw = normalizeBean({ ...item, ...incoming, price: 12000, weight_options_g: [200, 500] });
    const [result] = mergeReviewedRows([raw], [review]);
    assert.equal(result.flavor_notes, review.flavor_notes);
    assert.equal(result.flavor_notes_image, review.flavor_notes_image);
    assert.equal(result.process, 'Washed');
    assert.equal(result.processing, undefined);
    assert.equal(result.flavor_notes_image_pending, undefined);
    assert.equal(result.price, 12000);
    assert.deepEqual(result.weight_options_g, [200, 500]);
    assert.notEqual(catalogHash(result), catalogHash(raw));
  }
});

test('a review hold suppresses disputed fields only on the same product', () => {
  const item = { brand: '제주커피로스테리아', name: 'fixture', link: 'https://example.org/2' };
  const input = { ...item, flavor_notes: 'wrong', process: 'wrong', price: 15000 };
  const others = [{ ...input, name: 'different' }, { ...input, link: 'https://example.org/3' }];
  const [held, ...untouched] = mergeReviewedRows([input, ...others], [{ ...item, hold: true }]);
  assert.deepEqual(held, { ...item, price: 15000 });
  assert.deepEqual(untouched, others);
});

test('missing or corrupt reviews stop writes before a batch can delete products', async () => {
  for (const data of [undefined, { payload: '[]' }]) {
    const db = { doc: () => ({ get: async () => ({ data: () => data }) }) };
    await assert.rejects(applyCrawlBeanWrites(db, [{ brand: '원두집' }], []), /verified coffee/);
  }
});

test('reviewed variety replaces region guesses and old holds leave variety alone', () => {
  const item = { ...product, variety: '시다모' };
  assert.equal(mergeReviewedRows([item], [{ ...product, variety: '74110' }])[0].variety, '74110');
  assert.equal(mergeReviewedRows([item], [{ ...product, hold: true }])[0].variety, item.variety);
});

test('catalog gaps count new blanks separately from lost fields on unchanged products', async () => {
  const { catalogGaps } = await import('../lib/crawl-bean-identity.mjs');
  const current = { ...product, weight_options_g: [100, 200], processing: 'Washed' };
  const before = { ...product, weight_g: 100, process: 'Washed', variety: 'Bourbon' };
  assert.deepEqual(catalogGaps([current, { ...product, name: 'new' }], [before]),
    { weight: 1, variety: 2, process: 1, notes: 2, lost: 1 });
  const review = { ...product, weight_g: 300 };
  const [withOptions, empty] = mergeReviewedRows([current, product], [review]);
  assert.equal(withOptions.weight_g, undefined);
  assert.equal(empty.weight_g, 300);
});

test('review queue prioritizes losses, ignores complete rows and isolates renamed products', async () => {
  const { reviewQueue } = await import('../lib/crawl-bean-identity.mjs');
  const old = { ...product, weight_g: 200, variety: 'SL28', process: 'Washed', flavor_notes: 'Apple' };
  const queue = reviewQueue([{ ...product, name: 'new' }, old, { ...old, process: null }], [old]);
  assert.equal(queue.length, 2);
  assert.deepEqual(queue[0].lost, ['process']);
  assert.equal(queue[1].isNew, true);
  assert.deepEqual(queue[1].lost, []);
});

import { assessBean, planQuality } from '../lib/new-bean-quality.mjs';

test('quality separates invalid values from gaps and allows optional blend fields', () => {
  const good = { ...product, price: 15000, weight_options_g: [200, 500], flavor_notes: '사과' };
  assert.equal(assessBean(good).status, '통과');
  assert.equal(assessBean({ ...good, name: 'Single Origin' }).status, '정보 부족');
  assert.deepEqual(assessBean({ ...good, flavor_notes: '미상' }).reasons, ['향미 누락']);
  for (const patch of [{ price: 0 }, { link: 'bad' }, { weight_options_g: [-1] },
    { process: '2026-01-01' }, { variety: '구지' }]) {
    assert.equal(assessBean({ ...good, ...patch }).status, '오류 의심');
  }
});

test('only new problems enter review and open items expire on correction or removal', () => {
  const row = { ...product, price: 15000, weight_g: 250 };
  const write = { id: 'a', row };
  const old = { id: 'a', data: () => row };
  const first = planQuality([write], [], [], new Map(), 'first');
  assert.equal(first.flagged, 1);
  const pending = [{ id: 'a', data: () => first.queue.get('a') }];
  assert.equal(planQuality([write], [old], []).assessed, 0);
  assert.equal(planQuality([write], [], [], new Map([['496', 'a']])).assessed, 0);
  const renamed = { id: 'b', row: { ...row, name: row.name.replace('블렌드', '블랜드') } };
  assert.equal(planQuality([renamed], [old], []).assessed, 0);
  assert.equal(planQuality([renamed], [old], pending).queue.get('b').detectedAt, 'first');
  const same = planQuality([write], [old], pending);
  assert.equal(same.assessed, 0);
  assert.deepEqual(same.queue, first.queue);
  assert.equal(planQuality([], [old], pending).queue.size, 0);
  const fixed = { ...write, row: { ...row, flavor_notes: '체리' } };
  assert.equal(planQuality([fixed], [old], pending).queue.size, 0);
  assert.equal(planQuality([fixed], [], []).flagged, 0);
});
