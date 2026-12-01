import { createHash } from 'node:crypto';
import { PREMIUM_PRICE_KRW, PREMIUM_PERIOD_DAYS, DAY_MS, premiumUntilMillis } from '../../src/lib/premium.ts';

export { PREMIUM_PRICE_KRW, PREMIUM_PERIOD_DAYS };
export const PILOT_CAPACITY = 5;
export function paymentDocumentId(reference) {
  if (typeof reference !== 'string' || reference.trim() !== reference || reference.length < 3 || reference.length > 160) {
    throw new Error('입금 reference는 공백 없는 양끝, 3~160자의 고유 거래 식별값이어야 합니다.');
  }
  return createHash('sha256').update(reference).digest('hex');
}

export function calculateExpiry(profile, now) {
  const until = premiumUntilMillis(profile);
  if (until !== null && !Number.isFinite(until)) throw new Error('기존 만료일이 유효하지 않습니다. 먼저 운영자가 확인해야 합니다.');
  if (String(profile.plan ?? '').toLowerCase() === 'premium' && until === null) {
    throw new Error('만료 없는 수동 권한은 자동 변환하지 않습니다. 기간을 먼저 확인하세요.');
  }
  const base = String(profile.plan ?? '').toLowerCase() === 'premium' && until > now.getTime() ? until : now.getTime();
  return new Date(base + PREMIUM_PERIOD_DAYS * DAY_MS);
}

function validateInput(input, now) {
  for (const key of ['uid', 'requestId']) {
    if (typeof input[key] !== 'string' || !input[key] || input[key].includes('/')) throw new Error(`${key}가 올바르지 않습니다.`);
  }
  paymentDocumentId(input.reference);
  if (input.amount !== PREMIUM_PRICE_KRW || input.currency !== 'KRW') throw new Error('금액/통화가 2,900 KRW와 일치해야 합니다.');
  if (!(input.confirmedAt instanceof Date) || !Number.isFinite(input.confirmedAt.getTime()) || input.confirmedAt > now) {
    throw new Error('confirmed-at은 미래가 아닌 유효한 입금 확인 시각이어야 합니다.');
  }
}

function validateProduct(request) {
  if (request.priceKrw !== PREMIUM_PRICE_KRW || request.periodDays !== PREMIUM_PERIOD_DAYS || request.currency !== 'KRW') {
    throw new Error('신청 상품 조건이 현재 파일럿과 다릅니다.');
  }
}

function validIdentifier(value) {
  return typeof value === 'string' && value.length > 0 && !value.includes('/');
}

// The private roster serializes reservations, even when two operators start from an empty cohort.
async function readPilot(tx, db) {
  const ref = db.collection('premium_pilot').doc('first_cohort');
  const roster = await tx.get(ref);
  const members = new Map();
  if (roster.exists) {
    const saved = roster.data().members;
    if (!Array.isArray(saved) || saved.some(member => !member || !validIdentifier(member.uid)
        || !validIdentifier(member.requestId) || typeof member.paid !== 'boolean')) {
      throw new Error('파일럿 참가 명단을 확인해야 합니다.');
    }
    for (const member of saved) members.set(member.uid, member);
    if (members.size !== saved.length) throw new Error('파일럿 참가 명단에 중복 계정이 있습니다.');
  } else {
    // Preserve earlier payment records and pending bank transfers when the roster is initialized.
    const [payments, awaiting] = await Promise.all([
      tx.get(db.collection('premium_payments').where('verification', '==', 'operator_confirmed').select('uid', 'requestId')),
      tx.get(db.collection('premium_requests').where('status', '==', 'awaiting_payment').select('uid', 'requestId')),
    ]);
    for (const row of payments.docs) {
      const { uid, requestId } = row.data();
      if (!validIdentifier(uid) || !validIdentifier(requestId)) throw new Error('기존 입금 원장의 계정과 신청을 확인해야 합니다.');
      members.set(uid, { uid, requestId, paid: true });
    }
    for (const row of awaiting.docs) {
      const { uid, requestId } = row.data();
      if (uid !== row.id || !validIdentifier(requestId)) throw new Error('기존 입금 대기 신청을 확인해야 합니다.');
      if (!members.has(uid)) members.set(uid, { uid, requestId, paid: false });
    }
  }
  return { ref, members };
}

export async function inspectPilot(db) {
  return db.runTransaction(async tx => {
    const { members } = await readPilot(tx, db);
    const paid = [...members.values()].filter(member => member.paid).length;
    return { capacity: PILOT_CAPACITY, paid, awaitingPayment: members.size - paid,
      available: Math.max(0, PILOT_CAPACITY - members.size) };
  });
}

/** All reads precede writes; Firestore retries concurrent extensions safely. */
export async function activatePayment(db, input, { apply = false, now = new Date() } = {}) {
  validateInput(input, now);
  const paymentRef = db.collection('premium_payments').doc(paymentDocumentId(input.reference));
  const userRef = db.collection('users').doc(input.uid);
  const requestRef = db.collection('premium_requests').doc(input.uid);
  const configRef = db.collection('premium_config').doc('pilot');
  return db.runTransaction(async (tx) => {
    const [payment, user, request, config] = await Promise.all([paymentRef, userRef, requestRef, configRef].map(ref => tx.get(ref)));
    if (payment.exists) {
      const existing = payment.data();
      if (existing.uid !== input.uid || existing.requestId !== input.requestId || existing.amount !== input.amount || existing.currency !== input.currency) {
        throw new Error('이미 다른 사용자/신청/금액에 사용된 입금 reference입니다.');
      }
      return { duplicate: true, applied: false, expiresAt: existing.expiresAt };
    }
    if (!user.exists || !user.data().telegramChatId) throw new Error('사용자와 텔레그램 연결을 먼저 확인하세요.');
    if (!config.exists || config.data().salesEnabled !== true) throw new Error('유료 파일럿의 판매 준비 확인이 아직 완료되지 않았습니다.');
    const req = request.data();
    if (!req || req.requestId !== input.requestId || req.uid !== input.uid || req.status !== 'awaiting_payment') {
      throw new Error('일치하는 awaiting_payment 신청이 필요합니다.');
    }
    validateProduct(req);
    const expiresAt = calculateExpiry(user.data(), now);
    const pilot = await readPilot(tx, db);
    const seat = pilot.members.get(input.uid);
    if (!seat || (!seat.paid && seat.requestId !== input.requestId)) {
      throw new Error('이 신청에 배정된 파일럿 자리가 없습니다.');
    }
    if (apply) {
      if (!seat.paid) {
        pilot.members.set(input.uid, { ...seat, paid: true });
        tx.set(pilot.ref, { members: [...pilot.members.values()] });
      }
      tx.create(paymentRef, {
        uid: input.uid, requestId: input.requestId, reference: input.reference,
        amount: input.amount, currency: input.currency, periodDays: PREMIUM_PERIOD_DAYS,
        confirmedAt: input.confirmedAt, recordedAt: now, expiresAt,
        verification: 'operator_confirmed',
      });
      tx.update(userRef, { plan: 'premium', premium_until: expiresAt, premium_updated_at: now });
      tx.update(requestRef, { status: 'activated', processedAt: now, paymentId: paymentRef.id });
    }
    return { duplicate: false, applied: apply, expiresAt };
  });
}

export async function transitionRequest(db, uid, requestId, status, { apply = false, now = new Date() } = {}) {
  if (!validIdentifier(uid) || !validIdentifier(requestId) || !['awaiting_payment', 'declined', 'cancelled'].includes(status)) throw new Error('신청 전이 인수가 올바르지 않습니다.');
  const ref = db.collection('premium_requests').doc(uid);
  return db.runTransaction(async tx => {
    const [snap, config] = await Promise.all([tx.get(ref), tx.get(db.collection('premium_config').doc('pilot'))]);
    const current = snap.data();
    if (!current || current.uid !== uid || current.requestId !== requestId) throw new Error('신청 ID가 일치하지 않습니다.');
    if (current.status === status && status !== 'awaiting_payment') return { duplicate: true, applied: false };
    if (!['pending', 'awaiting_payment'].includes(current.status)) throw new Error('이미 종료된 신청입니다.');
    const pilot = await readPilot(tx, db);
    const seat = pilot.members.get(uid);
    let rosterChanged = false;
    if (status === 'awaiting_payment') {
      if (!config.exists || config.data().salesEnabled !== true) throw new Error('판매 준비가 완료되지 않았습니다.');
      validateProduct(current);
      const user = await tx.get(db.collection('users').doc(uid));
      if (!user.exists || !user.data().telegramChatId) throw new Error('사용자와 텔레그램 연결을 먼저 확인하세요.');
      calculateExpiry(user.data(), now);
      if (seat && !seat.paid && seat.requestId !== requestId) throw new Error('다른 신청이 이미 이 계정의 자리를 사용 중입니다.');
      if (!seat) {
        if (pilot.members.size >= PILOT_CAPACITY) throw new Error('유료 파일럿 5자리가 모두 배정되었습니다.');
        pilot.members.set(uid, { uid, requestId, paid: false });
        rosterChanged = true;
      }
    } else if (seat && !seat.paid && seat.requestId === requestId) {
      pilot.members.delete(uid);
      rosterChanged = true;
    }
    if (current.status === status && !rosterChanged) return { duplicate: true, applied: false };
    if (apply) {
      if (rosterChanged) tx.set(pilot.ref, { members: [...pilot.members.values()] });
      if (current.status !== status) tx.update(ref, { status, processedAt: now });
    }
    return { duplicate: false, applied: apply, status };
  });
}
