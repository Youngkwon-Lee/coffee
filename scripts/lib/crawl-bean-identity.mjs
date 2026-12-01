import { createHash } from 'node:crypto';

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

export function crawlBeanWrites(rows, existingDocs) {
  const bonanzaIds = new Map();
  for (const doc of existingDocs) {
    const number = bonanzaNumber(doc.data());
    if (number !== null) bonanzaIds.set(number, doc.id);
  }

  return rows.map((row) => {
    const number = bonanzaNumber(row);
    const key = number === null
      ? `${row.name || ''}_${row.brand || ''}_${row.url || row.link || ''}`
      : `bonanza:${number}`;
    const existingId = bonanzaIds.get(number);
    const id = existingId || createHash('md5').update(key).digest('hex').slice(0, 16);
    return { id, row, existingId };
  });
}
