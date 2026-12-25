import { createHash } from "crypto";

/**
 * 비용이 드는 API(OpenAI, Vision, OCR)를 위한 서버 전용 가드.
 * - Authorization: Bearer <Firebase ID 토큰>이 있으면 검증해 사용자로 식별한다.
 * - 없으면 IP 해시로 식별하는 게스트다(원본 IP는 저장하지 않는다).
 * - 호출 횟수는 Firestore(Admin SDK)에 기록한다. Firestore를 쓸 수 없으면
 *   인스턴스 메모리로 대체하며, 이때는 서버리스 인스턴스마다 따로 센다.
 * - ai: true인 경로는 개인 한도와 함께 모든 호출자가 나눠 쓰는 하루 전체 상한도 센다.
 *   운영에서 Firestore를 쓸 수 없으면 상한을 지킬 수 없으므로 503으로 거절한다.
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
  /** 유료 AI를 부르는 경로. 하루 전체 상한을 함께 세고, 셀 수 없으면 거절한다. */
  ai?: boolean;
};

export type GuardDenied = {
  ok: false;
  status: 401 | 429 | 503;
  /** auth: 로그인 필요, personal: 개인 한도, ai-budget: 전체 상한, unavailable: 횟수 확인 불가 */
  reason: "auth" | "personal" | "ai-budget" | "unavailable";
  error: string;
  retryAfterSec?: number;
};

export type GuardResult =
  | { ok: true; uid: string | null; store: "firestore" | "memory" }
  | GuardDenied;

type HeaderSource = { authorization?: string | null; forwardedFor?: string | null; realIp?: string | null };

const DAY_SEC = 24 * 60 * 60;
const memoryCounters = new Map<string, { count: number; windowStart: number }>();
let warnedMemoryFallback = false;
// Firestore 카운터가 실패하면 잠시 동안 다시 시도하지 않아 요청 지연을 막는다.
let firestoreRetryAtSec = 0;
const FIRESTORE_RETRY_SEC = 300;
const FIRESTORE_TIMEOUT_MS = 3000;
// AI 경로는 시간 초과가 곧 거절이라, 콜드 스타트(약 2~3초)를 넘길 여유를 둔다.
const AI_FIRESTORE_TIMEOUT_MS = 8000;
const AI_GLOBAL_KEY = "ai-global";
const DEFAULT_AI_DAILY_LIMIT = 300;

function aiDailyLimit() {
  const configured = Number(process.env.AI_DAILY_LIMIT);
  return Number.isInteger(configured) && configured > 0 ? configured : DEFAULT_AI_DAILY_LIMIT;
}

type Counter = { key: string; limit: number; reason: "personal" | "ai-budget" };
type CountOutcome =
  | { allowed: true }
  | { allowed: false; reason: Counter["reason"]; retryAfterSec: number };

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

function countInMemory(counters: Counter[], windowSec: number, nowSec: number): CountOutcome {
  const active = counters.map(({ key }) => {
    const entry = memoryCounters.get(key);
    return entry && nowSec - entry.windowStart < windowSec ? entry : { count: 0, windowStart: nowSec };
  });
  for (const [i, { limit, reason }] of counters.entries()) {
    if (active[i].count >= limit) {
      return { allowed: false, reason, retryAfterSec: active[i].windowStart + windowSec - nowSec };
    }
  }
  counters.forEach(({ key }, i) => {
    memoryCounters.set(key, { count: active[i].count + 1, windowStart: active[i].windowStart });
  });
  return { allowed: true };
}

// 모든 한도를 한 트랜잭션에서 확인한 뒤에만 함께 올린다. 거절된 호출은 어느 쪽도 쓰지 않는다.
async function countInFirestore(counters: Counter[], windowSec: number, nowSec: number): Promise<CountOutcome> {
  await ensureAdminApp();
  const { getFirestore } = await import("firebase-admin/firestore");
  const db = getFirestore();
  const refs = counters.map(({ key }) => db.collection("api_rate_limits").doc(key));

  return db.runTransaction(async (tx) => {
    const snaps = await tx.getAll(...refs);
    const active = snaps.map((snap) => {
      const data = snap.data() as { count?: number; windowStart?: number } | undefined;
      const windowStart = data?.windowStart ?? 0;
      return nowSec - windowStart < windowSec
        ? { count: data?.count ?? 0, windowStart }
        : { count: 0, windowStart: nowSec };
    });
    for (const [i, { limit, reason }] of counters.entries()) {
      if (active[i].count >= limit) {
        return { allowed: false, reason, retryAfterSec: active[i].windowStart + windowSec - nowSec };
      }
    }
    refs.forEach((ref, i) => {
      tx.set(ref, { count: active[i].count + 1, windowStart: active[i].windowStart });
    });
    return { allowed: true };
  });
}

export async function checkAccess(source: HeaderSource, options: GuardOptions): Promise<GuardResult> {
  const windowSec = options.windowSec ?? DAY_SEC;
  const uid = await verifyUid(source.authorization);

  if (!uid && options.requireAuth) {
    return { ok: false, status: 401, reason: "auth", error: "로그인이 필요합니다." };
  }

  const limit = uid ? options.userLimit : options.guestLimit ?? 0;
  const identity = uid ? `u:${uid}` : `ip:${clientIp(source)}`;
  const counters: Counter[] = [
    { key: `${options.name}_${hashKey(identity)}`, limit, reason: "personal" },
  ];
  if (options.ai) counters.push({ key: AI_GLOBAL_KEY, limit: aiDailyLimit(), reason: "ai-budget" });
  const nowSec = Math.floor(Date.now() / 1000);

  let store: "firestore" | "memory" = "firestore";
  let outcome: CountOutcome;
  try {
    if (!options.ai && nowSec < firestoreRetryAtSec) throw new Error("Firestore 카운터 일시 중지 중");
    outcome = await withTimeout(
      countInFirestore(counters, windowSec, nowSec),
      options.ai ? AI_FIRESTORE_TIMEOUT_MS : FIRESTORE_TIMEOUT_MS
    );
  } catch (error) {
    // 로컬 개발에는 Admin 자격이 없으므로 운영 빌드에서만 거절한다.
    if (options.ai && process.env.NODE_ENV === "production") {
      console.error(
        "apiGuard: 횟수를 셀 수 없어 AI 호출을 거절합니다.",
        error instanceof Error ? error.message : error
      );
      return {
        ok: false,
        status: 503,
        reason: "unavailable",
        error: "지금은 AI 분석을 쓸 수 없어요. 잠시 후 다시 시도하거나 직접 입력해 주세요.",
      };
    }
    store = "memory";
    if (nowSec >= firestoreRetryAtSec) firestoreRetryAtSec = nowSec + FIRESTORE_RETRY_SEC;
    if (!warnedMemoryFallback) {
      warnedMemoryFallback = true;
      console.warn(
        "apiGuard: Firestore 카운터를 쓸 수 없어 메모리 카운터로 대체합니다.",
        error instanceof Error ? error.message : error
      );
    }
    outcome = countInMemory(counters, windowSec, nowSec);
  }

  if (!outcome.allowed) {
    if (outcome.reason === "ai-budget") {
      console.warn("apiGuard: AI 하루 전체 상한에 도달했습니다.");
      return {
        ok: false,
        status: 429,
        reason: "ai-budget",
        error: "오늘 준비된 AI 분석을 모두 썼어요. 내일 다시 시도하거나 직접 입력해 주세요.",
        retryAfterSec: outcome.retryAfterSec,
      };
    }
    return {
      ok: false,
      status: 429,
      reason: "personal",
      error: uid
        ? "오늘 사용 가능한 횟수를 모두 썼습니다. 내일 다시 시도해 주세요."
        : "체험 횟수를 모두 썼습니다. 로그인하면 더 이용할 수 있어요.",
      retryAfterSec: outcome.retryAfterSec,
    };
  }

  return { ok: true, uid, store };
}

/** App Router용: 거절 이유에 따라 다르게 처리해야 할 때 쓴다. */
export function checkRequest(req: Request, options: GuardOptions): Promise<GuardResult> {
  return checkAccess(
    {
      authorization: req.headers.get("authorization"),
      forwardedFor: req.headers.get("x-forwarded-for"),
      realIp: req.headers.get("x-real-ip"),
    },
    options
  );
}

export function deniedResponse(result: GuardDenied): Response {
  const headers: Record<string, string> = { "Content-Type": "application/json" };
  if (result.retryAfterSec) headers["Retry-After"] = String(result.retryAfterSec);
  return new Response(JSON.stringify({ error: result.error }), { status: result.status, headers });
}

/** App Router용: 거절이면 Response를, 통과면 null을 돌려준다. */
export async function guardRequest(req: Request, options: GuardOptions): Promise<Response | null> {
  const result = await checkRequest(req, options);
  return result.ok ? null : deniedResponse(result);
}
