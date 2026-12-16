import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';

const config = JSON.parse(readFileSync(new URL('../../config/verified_ocr.json', import.meta.url), 'utf8'));
const key = (row) => JSON.stringify([row.brand, row.name, row.link || row.url]);

// Keep the reviewed values independent of the live listing's lifetime. A renamed
// or reused product page must not inherit the previous coffee's annotations.
export async function protectReviewedRows(db, rows) {
  if (!rows.some(row => config.brands.includes(row.brand))) return rows;
  const snapshot = await db.doc(config.document).get();
  const payload = snapshot.data()?.payload;
  if (!payload || createHash('sha256').update(payload).digest('hex') !== config.sha256) {
    throw new Error('Missing or changed verified coffee data. Refusing catalog replacement.');
  }
  return mergeReviewedRows(rows, JSON.parse(payload));
}

export function mergeReviewedRows(rows, records) {
  const reviews = new Map(records.map(review => [key(review), review]));
  return rows.map(row => {
    const review = reviews.get(key(row));
    if (!review) return row;
    const next = { ...row };
    if (review.weight_g && !next.weight_g && !next.weight_options_g?.length) {
      next.weight_g = review.weight_g;
    }
    delete next.flavor_notes_image_pending;
    for (const field of config.fields) {
      if (field === 'variety' && !(field in review)) continue;
      if (review[field]) next[field] = review[field];
      else if (review.hold || (field === 'processing' && review.process)) delete next[field];
    }
    return next;
  });
}
