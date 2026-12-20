import { planQuality } from './new-bean-quality.mjs';
import { isDeepStrictEqual } from 'node:util';
import { appendFileSync, mkdirSync, writeFileSync } from 'node:fs';
import { catalogHash } from './catalog-row.mjs';
import { protectReviewedRows } from './verified-ocr.mjs';
import { createHash } from 'node:crypto';

const RETIRED_PRODUCT_IDS = 'bonanza_product_ids';

function bonanzaNumber(bean) {
  if (bean.brand !== '보난자') return null;
  try {
    const url = new URL(bean.url || bean.link || '');
    if (!['bonanzacoffee.kr', 'www.bonanzacoffee.kr'].includes(url.hostname)) return null;
    const numbers = url.searchParams.getAll('idx');
    return numbers.length === 1 && /^[0-9]+$/.test(numbers[0]) ? numbers[0] : null;
  } catch {
    return null;
  }
}

function existingBonanzaIds(existingDocs) {
  const ids = new Map();
  for (const doc of existingDocs) {
    const number = bonanzaNumber(doc.data());
    if (number !== null) ids.set(number, doc.id);
  }
  return ids;
}

export function crawlBeanWrites(rows, existingDocs, retiredIds = new Map()) {
  const bonanzaIds = existingBonanzaIds(existingDocs);
  const existingById = new Map(existingDocs.map((doc) => [doc.id, doc]));
  return rows.map((row) => {
    const number = bonanzaNumber(row);
    const key = number === null
      ? `${row.name || ''}_${row.brand || ''}_${row.url || row.link || ''}`
      : `bonanza:${number}`;
    const existingId = bonanzaIds.get(number);
    const id = existingId || retiredIds.get(number) || createHash('md5').update(key).digest('hex').slice(0, 16);
    if (!row.flavor_notes_image_pending) return { id, row, existingId };
    const { flavor_notes_image_pending: pendingImage, ...product } = row;
    const previous = existingById.get(id)?.data();
    if (!product.flavor_notes && previous?.flavor_notes_image === pendingImage && previous.flavor_notes) {
      product.flavor_notes = previous.flavor_notes;
      product.flavor_notes_image = pendingImage;
    }
    return { id, row: product, existingId };
  });
}

async function loadRetiredIds(db, rows, existingIds) {
  const numbers = [...new Set(rows.map(bonanzaNumber))]
    .filter((number) => number !== null && !existingIds.has(number));
  if (!numbers.length) return new Map();

  const collection = db.collection(RETIRED_PRODUCT_IDS);
  const docs = await db.getAll(...numbers.map((number) => collection.doc(number)));
  return new Map(docs.filter((doc) => doc.exists).map((doc) => {
    const id = doc.data().bean_id;
    if (typeof id !== 'string' || !/^[0-9a-f]{16}$/.test(id)) {
      throw new Error(`Invalid Bonanza document ID for product ${doc.id}`);
    }
    return [doc.id, id];
  }));
}

const completeness = {
  weight: row => row.weight_g > 0 || row.weight_options_g?.length > 0,
  variety: row => row.variety,
  process: row => row.process || row.processing,
  notes: row => row.flavor_notes,
};

export function reviewQueue(rows, previous) {
  const key = row => JSON.stringify([row.brand, row.name, row.link || row.url]);
  const prior = new Map(previous.map(row => [key(row), row]));
  const queue = [];
  for (const row of rows) {
    const old = prior.get(key(row));
    const missing = Object.keys(completeness).filter(field => !completeness[field](row));
    if (!missing.length) continue;
    const lost = old ? missing.filter(field => completeness[field](old)) : [];
    queue.push({ brand: row.brand, name: row.name, link: row.link || row.url, missing, lost, isNew: !old });
  }
  return queue.sort((a, b) => b.lost.length - a.lost.length || b.missing.length - a.missing.length);
}

export function catalogGaps(rows, previous) {
  const result = { weight: 0, variety: 0, process: 0, notes: 0, lost: 0 };
  for (const item of reviewQueue(rows, previous)) {
    for (const field of item.missing) result[field]++;
    result.lost += item.lost.length;
  }
  return result;
}

export async function applyCrawlBeanWrites(db, rows, existingDocs) {
  // Read and validate the review snapshot before scheduling any deletes.
  const reviewed = await protectReviewedRows(db, rows);
  return writeReviewedCatalog(db, reviewed, existingDocs);
}

export async function writeReviewedCatalog(db, rows, existingDocs) {
  const existingIds = existingBonanzaIds(existingDocs);
  const incomingNumbers = new Set(rows.map(bonanzaNumber));
  const retiredIds = await loadRetiredIds(db, rows, existingIds);
  const candidates = crawlBeanWrites(rows, existingDocs, retiredIds);
  const writes = [...new Map(candidates.map(write => [write.id, write])).values()];
  const retainedIds = new Set(writes.map(({ id }) => id));
  const reviews = db.collection('crawler_quality_queue');
  const brand = rows[0]?.brand || existingDocs[0]?.data().brand;
  const snapshot = brand ? await reviews.where('brand', '==', brand).get() : { docs: [] };
  const { assessed, flagged, queue, pending } = planQuality(writes, existingDocs, snapshot.docs, retiredIds);
  const beans = db.collection('beans');
  let batch = db.batch();
  let ops = 0;
  let batches = 0;
  let deleted = 0;

  async function commit() {
    await batch.commit();
    batch = db.batch();
    ops = 0;
    batches++;
  }

  for (const doc of existingDocs) {
    if (retainedIds.has(doc.id)) continue;
    const number = bonanzaNumber(doc.data());
    if (number !== null && !incomingNumbers.has(number) && existingIds.get(number) === doc.id) {
      // The lookup must survive the same commit that removes the public product.
      batch.set(db.collection(RETIRED_PRODUCT_IDS).doc(number), { bean_id: doc.id });
      ops++;
    }
    if (pending.has(doc.id)) {
      batch.delete(reviews.doc(doc.id));
      pending.delete(doc.id);
      ops++;
    }
    batch.delete(beans.doc(doc.id));
    ops++;
    deleted++;
    if (ops >= 400) await commit();
  }
  for (const { id, row } of writes) {
    if (!isDeepStrictEqual(queue.get(id), pending.get(id))) {
      if (queue.has(id)) batch.set(reviews.doc(id), queue.get(id));
      else batch.delete(reviews.doc(id));
      ops++;
    }
    pending.delete(id);
    batch.set(beans.doc(id), row.updatedAt ? { ...row, hash: catalogHash(row) } : row);
    ops++;
    if (ops >= 400) await commit();
  }
  for (const id of pending.keys()) {
    batch.delete(reviews.doc(id));
    if (++ops >= 400) await commit();
  }
  if (ops) await commit();
  if (process.env.GITHUB_STEP_SUMMARY && writes.length) {
    const products = writes.map(write => write.row);
    const previous = existingDocs.map(doc => doc.data());
    const gaps = catalogGaps(products, previous);
    const line = `- ${products[0].brand} · ${products.length}개 중 누락 — 중량 ${gaps.weight}, 품종 ${gaps.variety}, 가공법 ${gaps.process}, 향미 ${gaps.notes} · 기존 상품에서 사라진 값 ${gaps.lost}건 · 신규 평가 ${assessed}건, 신규 검토 ${flagged}건, 검토 대기 ${queue.size}건`;
    console.log(line);
    try {
      const brand = products[0].brand.replace(/[^a-zA-Z0-9가-힣_-]+/g, '_');
      mkdirSync('reports/review', { recursive: true });
      writeFileSync(`reports/review/${brand}.json`, JSON.stringify([...queue.values()], null, 2));
      appendFileSync(process.env.GITHUB_STEP_SUMMARY, line + '\n');
    } catch (error) {
      console.warn('Catalog summary unavailable', error.message);
    }
  }
  return { batches, deleted };
}
