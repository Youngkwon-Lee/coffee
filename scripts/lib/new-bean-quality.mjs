// These are review signals, not a probability or a claim about seller disclosure.
const present = value => !!String(value ?? '').trim() &&
  !/^(?:[-–—]+|unknown|n\/?a|null|없음|미상|미기재|정보\s*없음)$/i.test(String(value).trim());
const positive = value => typeof value === 'number' && Number.isFinite(value) && value > 0;

export function assessBean(row) {
  const errors = [], gaps = [];
  if (!present(row.name)) errors.push('상품명 확인');
  if (!positive(row.price)) errors.push('가격 확인');
  try {
    if (!['https:', 'http:'].includes(new URL(row.link || row.url).protocol)) errors.push('링크 확인');
  } catch {
    errors.push('링크 확인');
  }
  const options = row.weight_options_g ?? [];
  if ((row.weight_g != null && !positive(row.weight_g)) ||
      !Array.isArray(options) || !options.every(positive)) errors.push('중량 오류');
  else if (!row.weight_g && !options.length) gaps.push('중량 누락');
  if (!present(row.flavor_notes)) gaps.push('향미 누락');
  const method = present(row.process) ? row.process : row.processing;
  if (/^\d{4}[./-]\d{1,2}[./-]\d{1,2}$/.test(method)) errors.push('가공법에 날짜 표기');
  if (/^(시다모|예가체프|구지|Sidamo|Yirgacheffe|Guji)$/i.test(row.variety)) errors.push('품종에 산지 표기 의심');
  if (!present(method) && !present(row.variety) &&
      /싱글\s*오리진|single\s*origin/i.test(row.name) && !/블[렌랜]드|blend/i.test(row.name)) {
    gaps.push('싱글오리진 품종·가공법 누락');
  }
  return { status: errors.length ? '오류 의심' : gaps.length ? '정보 부족' : '통과', reasons: [...errors, ...gaps] };
}

function identity(row) {
  return JSON.stringify([row.brand, row.link || row.url, String(row.name).replace(/블랜드/g, '블렌드').replace(/\s+/g, '')]);
}

export function planQuality(writes, existingDocs, pendingDocs, retiredIds = new Map(), now = new Date().toISOString()) {
  const known = new Set([...existingDocs.map(doc => doc.id), ...retiredIds.values()]);
  const previous = new Set(existingDocs.map(doc => identity(doc.data())));
  const pending = new Map(pendingDocs.map(doc => [doc.id, doc.data()]));
  const byProduct = new Map([...pending.values()].map(item => [identity(item), item]));
  const queue = new Map();
  let assessed = 0, flagged = 0;
  for (const { id, row } of writes) {
    const key = identity(row);
    const open = pending.get(id) || byProduct.get(key);
    if (!open && (known.has(id) || previous.has(key))) continue;
    if (!open) assessed++;
    const result = assessBean(row);
    if (!result.reasons.length) continue;
    if (!open) flagged++;
    queue.set(id, { beanId: id, brand: row.brand, name: row.name || '', link: row.link || row.url || '',
      detectedAt: open?.detectedAt || now, ...result });
  }
  return { assessed, flagged, queue, pending };
}
