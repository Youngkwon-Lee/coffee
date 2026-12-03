import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import test from 'node:test';
import { applyCrawlBeanWrites, crawlBeanWrites } from '../lib/crawl-bean-identity.mjs';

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
    collection: (path) => ({ doc: (id) => ({ id, key: path + '/' + id }) }),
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

  await applyCrawlBeanWrites(db, [companion], publicDocs());
  assert.deepEqual(commits[0].slice(0, 2), [
    ['bonanza_product_ids/496', { bean_id: legacyId }], ['beans/' + legacyId],
  ]);
  assert.equal(docs.has('beans/' + legacyId), false);

  await applyCrawlBeanWrites(db, [companion], publicDocs());
  await applyCrawlBeanWrites(db, [{ ...product, name: 'Restocked' }, companion], publicDocs());
  assert.equal(docs.get('beans/' + legacyId).name, 'Restocked');
  assert.equal(docs.has('beans/' + digest('bonanza:496')), false);
});
