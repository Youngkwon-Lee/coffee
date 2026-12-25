import { createHash } from "crypto";

/**
 * 비용이 드는 API(OpenAI, Vision, OCR)를 위한 서버 전용 가드.
 * - Authorization: Bearer <Firebase ID 토큰>이 있으면 검증해 사용자로 식별한다.
 * - 없으면 IP 해시로 식별하는 게스트다(원본 IP는 저장하지 않는다).
 * - 호출 횟수는 Firestore(Admin SDK)에 기록한다. Admin 자격이 없으면
 *   인스턴스 메모리로 대체하며, 이때는 서버리스 인스턴스마다 따로 센다.
 */

export type GuardOptions = {
  /** 카운터를 구분하는 이름. 같은 이름은 한도를 공유한다. */
  name: string;
  /** true면 로그인하지 않은 호출을 401로 거절한다. */
  requireAuth?: boolean;
  /** 로그인 사용자의 창(window)당 허용 횟수. */
  userLimit: number;
  /** 게스트(IP)의 창당 허용 횟수. requireAuth면 쓰이지 않는다. */
  guestLimit?: number;
  /** 창 길이(초). 기본 하루. */
  windowSec?: number;
};

export type GuardResult =
  | { ok: true; uid: string | null; store: "firestore" | "memory" }
  | { ok: false; status: 401 | 429; error: string; retryAfterSec?: number };

type HeaderSource = { authorization?: string | null; forwardedFor?: string | null; realIp?: string | null };

const DAY_SEC = 24 * 60 * 60;
const memoryCounters = new Map<string, { count: number; windowStart: number }>();
let warnedMemoryFallback = false;
// Firestore 카운터가 실패하면 잠시 동안 다시 시도하지 않아 요청 지연을 막는다.
let firestoreRetryAtSec = 0;
const FIRESTORE_RETRY_SEC = 300;
const FIRESTORE_TIMEOUT_MS = 3000;

function withTimeout<T>(promise: Promise<T>, ms: number): Promise<T> {
  return new Promise<T>((resolve, reject) => {
    const timer = setTimeout(() => reject(new Error("Firestore 카운터 시간 초과")), ms);
    promise.then(
      (value) => {
        clearTimeout(timer);
        resolve(value);
      },
      (error) => {
        clearTimeout(timer);
        reject(error);
      }
    );
  });
}

function getProjectId() {
  return (
    process.env.FIREBASE_PROJECT_ID ||
    process.env.GOOGLE_CLOUD_PROJECT ||
    process.env.GCLOUD_PROJECT ||
    process.env.NEXT_PUBLIC_FIREBASE_PROJECT_ID ||
    "coffee-37b81"
  );
}

// app/api/telegram-webhook/route.ts와 동일한 초기화 패턴
async function ensureAdminApp() {
  const adminApp = await import("firebase-admin/app");
  if (adminApp.getApps().length === 0) {
    const projectId = getProjectId();
    const serviceAccount = process.env.FIREBASE_SERVICE_ACCOUNT_KEY;
    adminApp.initializeApp({
      credential: serviceAccount
        ? adminApp.cert(JSON.parse(serviceAccount))
        : adminApp.applicationDefault(),
      projectId,
    });
  }
}

async function verifyUid(authorization?: string | null): Promise<string | null> {
  const match = authorization?.match(/^Bearer\s+(.+)$/i);
  if (!match) return null;
  try {
    await ensureAdminApp();
    const { getAuth } = await import("firebase-admin/auth");
    const decoded = await getAuth().verifyIdToken(match[1]);
    return decoded.uid;
  } catch {
    return null;
  }
}

function clientIp(source: HeaderSource) {
  const forwarded = source.forwardedFor?.split(",")[0]?.trim();
  return forwarded || source.realIp?.trim() || "unknown";
}

function hashKey(value: string) {
  return createHash("sha256").update(value).digest("hex").slice(0, 32);
}

function countInMemory(key: string, limit: number, windowSec: number, nowSec: number) {
  const entry = memoryCounters.get(key);
  if (!entry || nowSec - entry.windowStart >= windowSec) {
    memoryCounters.set(key, { count: 1, windowStart: nowSec });
    return { allowed: true, retryAfterSec: 0 };
  }
  if (entry.count >= limit) {
    return { allowed: false, retryAfterSec: entry.windowStart + windowSec - nowSec };
  }
  entry.count += 1;
  return { allowed: true, retryAfterSec: 0 };
}

async function countInFirestore(key: string, limit: number, windowSec: number, nowSec: number) {
  await ensureAdminApp();
  const { getFirestore } = await import("firebase-admin/firestore");
  const db = getFirestore();
  const ref = db.collection("api_rate_limits").doc(key);

  return db.runTransaction(async (tx) => {
    const snap = await tx.get(ref);
    const data = snap.data() as { count?: number; windowStart?: number } | undefined;
    const windowStart = data?.windowStart ?? 0;
    const count = data?.count ?? 0;

    if (!snap.exists || nowSec - windowStart >= windowSec) {
      tx.set(ref, { count: 1, windowStart: nowSec });
      return { allowed: true, retryAfterSec: 0 };
    }
    if (count >= limit) {
      return { allowed: false, retryAfterSec: windowStart + windowSec - nowSec };
    }
    tx.update(ref, { count: count + 1 });
    return { allowed: true, retryAfterSec: 0 };
  });
}

export async function checkAccess(source: HeaderSource, options: GuardOptions): Promise<GuardResult> {
  const windowSec = options.windowSec ?? DAY_SEC;
  const uid = await verifyUid(source.authorization);

  if (!uid && options.requireAuth) {
    return { ok: false, status: 401, error: "로그인이 필요합니다." };
  }

  const limit = uid ? options.userLimit : options.guestLimit ?? 0;
  const identity = uid ? `u:${uid}` : `ip:${clientIp(source)}`;
  const key = `${options.name}_${hashKey(identity)}`;
  const nowSec = Math.floor(Date.now() / 1000);

  let store: "firestore" | "memory" = "firestore";
  let outcome: { allowed: boolean; retryAfterSec: number };
  try {
    if (nowSec < firestoreRetryAtSec) throw new Error("Firestore 카운터 일시 중지 중");
    outcome = await withTimeout(countInFirestore(key, limit, windowSec, nowSec), FIRESTORE_TIMEOUT_MS);
  } catch (error) {
    store = "memory";
    if (nowSec >= firestoreRetryAtSec) firestoreRetryAtSec = nowSec + FIRESTORE_RETRY_SEC;
    if (!warnedMemoryFallback) {
      warnedMemoryFallback = true;
      console.warn(
        "apiGuard: Firestore 카운터를 쓸 수 없어 메모리 카운터로 대체합니다.",
        error instanceof Error ? error.message : error
      );
    }
    outcome = countInMemory(key, limit, windowSec, nowSec);
  }

  if (!outcome.allowed) {
    return {
      ok: false,
      status: 429,
      error: uid
        ? "오늘 사용 가능한 횟수를 모두 썼습니다. 내일 다시 시도해 주세요."
        : "체험 횟수를 모두 썼습니다. 로그인하면 더 이용할 수 있어요.",
      retryAfterSec: outcome.retryAfterSec,
    };
  }

  return { ok: true, uid, store };
}

/** App Router용: 거절이면 Response를, 통과면 null을 돌려준다. */
export async function guardRequest(req: Request, options: GuardOptions): Promise<Response | null> {
  const result = await checkAccess(
    {
      authorization: req.headers.get("authorization"),
      forwardedFor: req.headers.get("x-forwarded-for"),
      realIp: req.headers.get("x-real-ip"),
    },
    options
  );
  if (result.ok) return null;

  const headers: Record<string, string> = { "Content-Type": "application/json" };
  if (result.retryAfterSec) headers["Retry-After"] = String(result.retryAfterSec);
  return new Response(JSON.stringify({ error: result.error }), { status: result.status, headers });
}
