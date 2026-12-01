import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import test from 'node:test';
import { crawlBeanWrites } from '../lib/crawl-bean-identity.mjs';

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
