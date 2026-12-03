import type { Metadata } from "next";
import Link from "next/link";
import { TrackedExternalLink } from "@/components/CoffeeFunnelActions";
import { StorePaymentBadge } from "@/components/StorePaymentBadge";
import { getBeanDescription, readBeanTaste } from "@/utils/beanTaste";
import { notFound } from "next/navigation";

/**
 * 원두 상세 — 검색 유입용 페이지.
 *
 * 목록만 색인되면 "프릳츠 원두 재입고" 같은 질의에 닿지 않는다. 원두 하나하나가
 * 자기 URL과 제목을 가져야 검색 결과에 걸린다.
 *
 * beans는 firestore.rules에서 공개 읽기라 REST로 서버에서 직접 읽는다.
 */

const PROJECT_ID = process.env.NEXT_PUBLIC_FIREBASE_PROJECT_ID || "coffee-37b81";

type Bean = {
  name?: string;
  brand?: string;
  price?: string | number;
  flavor?: string | string[];
  flavors?: string[];
  flavor_notes?: string;
  origin?: string;
  originCountry?: string;
  process?: string;
  processing?: string;
  roast?: string;
  desc?: string;
  description?: string;
  link?: string;
  url?: string;
  image?: string;
  lastUpdated?: string;
};

/**
 * Next.js 15 App Router는 params에 **이미 퍼센트 인코딩된** 원본 세그먼트를 넘긴다.
 * 그대로 encodeURIComponent를 걸면 이중 인코딩되어("%EB%B9%84" → "%25EB%25B9%2584")
 * Firestore가 404를 준다. 한글 문서 ID를 쓰는 카페 28곳이 전부 이 경로로 404였다.
 * 잘못된 인코딩(%zz)이면 decodeURIComponent가 던지므로 원본을 그대로 쓴다.
 */
function decodeParam(raw: string): string {
  try {
    return decodeURIComponent(raw);
  } catch {
    return raw;
  }
}

function val(f: Record<string, unknown> | undefined): unknown {
  if (!f) return undefined;
  const o = f as Record<string, unknown>;
  if ("stringValue" in o) return o.stringValue;
  if ("integerValue" in o) return Number(o.integerValue);
  if ("doubleValue" in o) return o.doubleValue;
  if ("timestampValue" in o) return o.timestampValue;
  if ("arrayValue" in o) {
    const av = o.arrayValue as { values?: Record<string, unknown>[] };
    return (av.values ?? []).map((v) => val(v));
  }
  return undefined;
}

async function getBean(rawId: string): Promise<Bean | null> {
  const id = decodeParam(rawId);
  const url = `https://firestore.googleapis.com/v1/projects/${PROJECT_ID}/databases/(default)/documents/beans/${encodeURIComponent(id)}`;
  const res = await fetch(url, { next: { revalidate: 3600 } });
  if (!res.ok) return null;
  const json = (await res.json()) as { fields?: Record<string, Record<string, unknown>> };
  if (!json.fields) return null;
  const out: Record<string, unknown> = {};
  for (const [k, v] of Object.entries(json.fields)) out[k] = val(v);
  return out as Bean;
}

function priceText(p: Bean["price"]): string {
  if (p === undefined || p === null || p === "") return "가격 문의";
  const n = Number(String(p).replace(/[^\d]/g, ""));
  return Number.isFinite(n) && n > 0 ? `${n.toLocaleString("ko-KR")}원` : String(p);
}

export async function generateMetadata({
  params,
}: {
  params: Promise<{ id: string }>;
}): Promise<Metadata> {
  const { id } = await params;
  const bean = await getBean(id);
  if (!bean?.name) return { title: "원두를 찾을 수 없습니다" };

  const brand = bean.brand ? `${bean.brand} ` : "";
  const title = `${brand}${bean.name}`;
  const bits = [
    bean.brand,
    priceText(bean.price),
    readBeanTaste(bean).notes,
    bean.roast,
  ].filter(Boolean);

  return {
    title,
    description: `${title} — ${bits.join(" · ")}. 재입고와 가격 변동을 알림으로 받아보세요.`,
    openGraph: {
      title: `${title} | Kinelo Coffee · 원두레이더`,
      description: bits.join(" · "),
      images: bean.image ? [{ url: bean.image }] : undefined,
    },
    alternates: { canonical: `/beans/${encodeURIComponent(decodeParam(id))}` },
  };
}

export default async function BeanDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  const bean = await getBean(id);
  if (!bean?.name) notFound();

  const buyUrl = bean.link || bean.url;
  const { origin, processing, notes } = readBeanTaste(bean);
  const description = getBeanDescription(bean.desc || bean.description, notes);

  // 구조화 데이터(JSON-LD)는 넣지 않는다. 원두명·설명은 외부 로스터리 사이트에서
  // 크롤한 값이라 script 태그에 주입하면 XSS 경로가 된다. 제목·설명 메타데이터로
  // 얻는 효과가 대부분이고, 굳이 넣으려면 별도 이스케이프 계층이 먼저 필요하다.

  return <main className="kc-page">
    <nav aria-label="현재 위치" className="kc-caption mb-5"><Link href="/beans" className="kc-text-link">원두 탐색</Link><span aria-hidden="true"> / </span>{bean.brand || "원두"}</nav>
    <article className="card-coffee kc-product">
      <div>{bean.image ? <img src={bean.image} alt={bean.name} width={480} height={480} className="kc-product-image" loading="lazy" /> : <div className="kc-product-image flex items-center justify-center"><span className="kc-muted">원두 정보</span></div>}</div>
      <div>
        <header>
          <p className="kc-eyebrow">{bean.brand || "KINELO COFFEE"}</p>
          <h1>{bean.name}</h1>
          <div className="flex flex-wrap items-center gap-2">
            <p className="kc-price">{priceText(bean.price)}</p>
            <StorePaymentBadge storeUrl={buyUrl} />
          </div>
        </header>
        <dl>
          {origin && <div><dt>원산지</dt><dd>{origin}</dd></div>}
          {processing && <div><dt>가공 방식</dt><dd>{processing}</dd></div>}
          {notes && <div><dt>컵노트</dt><dd>{notes}</dd></div>}
          {bean.roast && <div><dt>로스팅</dt><dd>{bean.roast}</dd></div>}
        </dl>
        {description && <p className="kc-muted text-sm leading-7 mb-6">{description}</p>}
        <div className="kc-actions">{buyUrl && <TrackedExternalLink event="bean_store_open" href={buyUrl} target="_blank" rel="noopener noreferrer" className="kc-button kc-button-primary">공식몰에서 구매</TrackedExternalLink>}
          <Link href="/beans" className="kc-button kc-button-secondary">다른 원두 보기</Link></div>
        <p className="kc-caption mt-5">최종 가격·중량·재고는 판매처에서 확인해주세요. 관심 원두는 원두 탐색 화면에서 찜할 수 있습니다.</p>
      </div>
    </article>
  </main>;
}
