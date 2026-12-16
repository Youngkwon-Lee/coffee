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

export async function applyCrawlBeanWrites(db, rows, existingDocs) {
  // Read and validate the review snapshot before scheduling any deletes.
  rows = await protectReviewedRows(db, rows);
  const existingIds = existingBonanzaIds(existingDocs);
  const incomingNumbers = new Set(rows.map(bonanzaNumber));
  const retiredIds = await loadRetiredIds(db, rows, existingIds);
  const writes = crawlBeanWrites(rows, existingDocs, retiredIds);
  const retainedIds = new Set(writes.map(({ id }) => id));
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
    batch.delete(beans.doc(doc.id));
    ops++;
    deleted++;
    if (ops >= 400) await commit();
  }
  for (const { id, row } of writes) {
    batch.set(beans.doc(id), row.updatedAt ? { ...row, hash: catalogHash(row) } : row);
    ops++;
    if (ops >= 400) await commit();
  }
  if (ops) await commit();
  return { batches, deleted };
}
