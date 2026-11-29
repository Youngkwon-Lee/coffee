import type { Metadata } from "next";
import Link from "next/link";
import { ChevronLeft, Coffee, MapPin, Radar, ShieldCheck } from "lucide-react";

const SITE_URL = "https://coffee-omega-lovat.vercel.app";
const SLUG = "/guides/geisha-bean";
const HEADLINE = "게이샤 원두 가격, 어디서 시작할까 — 국내 로스터리 6곳 13종";
const SEO_TITLE = `${HEADLINE} (2026년 11월)`;
const DESCRIPTION =
  "국내 로스터리 6곳이 지금 판매 중인 게이샤 원두 13종의 가격을 2026년 11월 29일 기준으로 모았습니다. 1만 5천 원대 입문 로트부터 6만 원대 파나마 로트까지, 산지와 가공방식까지 같이 정리했습니다.";
const COLLECTED_LABEL = "2026년 11월 29일 수집 기준";
const COLLECTED_DATE = "2026년 11월 29일";
const PUBLISHED = "2026-11-30T06:00:00+09:00";

/**
 * 가격 표의 값은 2026-11-29 수집분(Firestore `beans` 213종) 가운데
 * 이름에 게이샤/Geisha/Gesha가 들어간 13종을 판매가 순으로 정리한 것이다.
 * 증정(0원) 이벤트 상품 1건은 가격 비교 대상이 아니라 제외했다.
 *
 * 표시 가격은 판매처 페이지의 금액 그대로이며 용량(100g·200g·1kg)이
 * 상품마다 달라 단가 비교가 아니다. 이 사실은 표 아래에서 따로 고지한다.
 */
type GeishaBean = {
  brand: string;
  name: string;
  origin: string;
  process: string;
  price: number;
};

const beans: GeishaBean[] = [
  {
    brand: "벙커컴퍼니",
    name: "Peru La Huaca Geisha Anaerobic Washed",
    origin: "페루",
    process: "무산소 워시드",
    price: 15400,
  },
  {
    brand: "디폴트벨류",
    name: "과테말라 엘 인헤르또 레전더리 게이샤 라스 밀파스",
    origin: "과테말라",
    process: "워시드",
    price: 19000,
  },
  {
    brand: "벙커컴퍼니",
    name: "Costa Rica Hacienda Copey ITADAKI Geisha",
    origin: "코스타리카",
    process: "무산소 내추럴",
    price: 22000,
  },
  {
    brand: "엘카페커피로스터스",
    name: "페루 라 루쿠마 게이샤",
    origin: "페루",
    process: "워시드",
    price: 23000,
  },
  {
    brand: "벙커컴퍼니",
    name: "Colombia Inmaculada Fellow Farms Geisha",
    origin: "콜롬비아",
    process: "내추럴",
    price: 23100,
  },
  {
    brand: "벙커컴퍼니",
    name: "Colombia Las Marías Geisha Entre Montañas",
    origin: "콜롬비아",
    process: "내추럴",
    price: 24500,
  },
  {
    brand: "모모스커피",
    name: "과테말라 엘 인헤르토 게이샤 클래식",
    origin: "과테말라",
    process: "워시드",
    price: 32000,
  },
  {
    brand: "엘카페커피로스터스",
    name: "과테말라 엘 인헤르또 게이샤",
    origin: "과테말라",
    process: "워시드",
    price: 40000,
  },
  {
    brand: "벙커컴퍼니",
    name: "Colombia Las Margaritas Geisha Anaerobic Natural",
    origin: "콜롬비아",
    process: "무산소 내추럴",
    price: 41800,
  },
  {
    brand: "테라로사",
    name: "과테말라 우에우에테낭고 알레한드로 게이샤",
    origin: "과테말라",
    process: "워시드",
    price: 49000,
  },
  {
    brand: "테라로사",
    name: "파나마 보케테 호세 게이샤",
    origin: "파나마",
    process: "워시드",
    price: 49000,
  },
  {
    brand: "벙커컴퍼니",
    name: "Panama Finca Lorayne Geisha Natural River Flow",
    origin: "파나마",
    process: "내추럴",
    price: 51150,
  },
  {
    brand: "센터커피",
    name: "Panama Chevas Geisha Washed Dark Room Lot#0016",
    origin: "파나마",
    process: "워시드",
    price: 66000,
  },
];

/**
 * FAQ는 화면과 FAQPage 구조화 데이터가 같은 배열을 쓴다.
 * 한쪽만 고쳐서 검색 결과와 본문이 어긋나는 일을 막기 위해서다.
 */
const faqs = [
  {
    question: "게이샤는 무조건 비싼가요?",
    answer:
      "아닙니다. 이번 조사에서도 15,400원 로트가 있었습니다. 파나마 경매 로트처럼 희소성이 붙은 것만 가격이 크게 뜁니다.",
  },
  {
    question: "파나마 게이샤가 왜 제일 비싼가요?",
    answer:
      "게이샤 품종이 세계에 알려진 계기가 파나마의 경매였고, 이후에도 파나마 로트가 경매 시장에서 가격을 형성해 왔기 때문입니다. 다만 같은 파나마라도 농장·로트에 따라 가격 차가 큽니다.",
  },
  {
    question: "어떤 로스팅이 어울리나요?",
    answer:
      "향을 살리는 라이트~미디엄 로스팅이 일반적입니다. 다크로 갈수록 게이샤 고유의 향은 줄고 바디가 올라옵니다.",
  },
];

function won(value: number): string {
  return `${value.toLocaleString("ko-KR")}원`;
}

const priceLow = beans[0].price;
const priceHigh = beans[beans.length - 1].price;
const priceMedian = beans[Math.floor(beans.length / 2)].price;

export const metadata: Metadata = {
  // 사이트 공통 템플릿(%s | Kinelo Coffee)을 붙이면 제목이 잘려 검색어가 묻힌다.
  // 이 글은 검색 유입이 목적이라 제목을 그대로 내보낸다.
  title: { absolute: SEO_TITLE },
  description: DESCRIPTION,
  keywords: [
    "게이샤 원두",
    "게이샤 원두 가격",
    "파나마 게이샤",
    "게이샤 커피 추천",
    "게이샤 원두 추천",
  ],
  alternates: { canonical: SLUG },
  openGraph: {
    type: "article",
    locale: "ko_KR",
    url: SLUG,
    siteName: "Kinelo Coffee",
    title: HEADLINE,
    description: DESCRIPTION,
    images: [
      {
        url: "/og-image.png",
        width: 1200,
        height: 630,
        alt: "게이샤 원두 가격 비교 — Kinelo Coffee",
      },
    ],
    publishedTime: PUBLISHED,
    modifiedTime: PUBLISHED,
    section: "커피 가이드",
  },
  twitter: {
    card: "summary_large_image",
    title: HEADLINE,
    description: DESCRIPTION,
    images: ["/og-image.png"],
  },
  robots: { index: true, follow: true },
};

export default function GeishaBeanGuidePage() {
  const articleJsonLd = {
    "@context": "https://schema.org",
    "@type": "Article",
    headline: HEADLINE,
    description: DESCRIPTION,
    datePublished: PUBLISHED,
    dateModified: PUBLISHED,
    inLanguage: "ko-KR",
    mainEntityOfPage: { "@type": "WebPage", "@id": `${SITE_URL}${SLUG}` },
    image: [`${SITE_URL}/og-image.png`],
    articleSection: "커피 가이드",
    keywords: "게이샤 원두, 게이샤 원두 가격, 파나마 게이샤, 게이샤 커피 추천",
    author: { "@type": "Organization", name: "Kinelo Coffee", url: SITE_URL },
    publisher: {
      "@type": "Organization",
      name: "Kinelo Coffee",
      url: SITE_URL,
      logo: { "@type": "ImageObject", url: `${SITE_URL}/icon-192.png` },
    },
  };

  const faqJsonLd = {
    "@context": "https://schema.org",
    "@type": "FAQPage",
    mainEntity: faqs.map((faq) => ({
      "@type": "Question",
      name: faq.question,
      acceptedAnswer: { "@type": "Answer", text: faq.answer },
    })),
  };

  return (
    <main className="kc-page max-w-3xl text-coffee-light">
      <script
        type="application/ld+json"
        // 정적 문자열이라 위험은 없지만, 본문에 꺾쇠가 들어가도 스크립트가 끊기지 않게 이스케이프한다.
        dangerouslySetInnerHTML={{
          __html: JSON.stringify([articleJsonLd, faqJsonLd]).replace(/</g, "\\u003c"),
        }}
      />

      <nav aria-label="현재 위치" className="mb-5 flex flex-wrap items-center gap-1.5 text-sm text-coffee-latte">
        <Link
          href="/"
          className="inline-flex min-h-11 items-center gap-1.5 hover:text-coffee-gold"
        >
          <ChevronLeft className="h-4 w-4" aria-hidden="true" />
          홈
        </Link>
        <span aria-hidden="true">·</span>
        <span>커피 가이드</span>
      </nav>

      <article>
        <header className="kc-page-heading">
          <p className="kc-eyebrow">COFFEE GUIDE · 게이샤</p>
          <h1>{HEADLINE}</h1>
          <p className="mt-3 text-sm leading-7 text-coffee-latte">
            &ldquo;게이샤 한 번 마셔보고 싶은데, 얼마부터 잡아야 하나.&rdquo;
            <br />
            {COLLECTED_LABEL}으로 판매 중인 게이샤 원두는 <strong className="text-coffee-light">13종</strong>이었습니다.
            가장 낮은 로트가 <strong className="text-coffee-light">{won(priceLow)}</strong>, 가장 높은 로트가{" "}
            <strong className="text-coffee-light">{won(priceHigh)}</strong>, 중간값은{" "}
            <strong className="text-coffee-light">{won(priceMedian)}</strong>입니다. 같은 게이샤인데 4배 넘게
            차이가 납니다.
          </p>
          <p className="mt-2 text-xs text-coffee-latte">가격 수집 {COLLECTED_DATE} · Kinelo Coffee</p>
        </header>

        <section aria-labelledby="summary" className="mb-10">
          <h2 id="summary" className="sr-only">
            가격 요약
          </h2>
          <dl className="grid grid-cols-3 gap-2.5 sm:gap-4">
            {[
              { label: "가장 낮은 로트", value: won(priceLow) },
              { label: "중간값", value: won(priceMedian) },
              { label: "가장 높은 로트", value: won(priceHigh) },
            ].map((item) => (
              <div
                key={item.label}
                className="rounded-2xl border border-[var(--kc-line)] bg-coffee-medium px-3 py-4 text-center sm:px-5"
              >
                <dt className="text-[11px] leading-5 text-coffee-latte sm:text-xs">{item.label}</dt>
                <dd className="mt-1 text-base font-bold tabular-nums sm:text-xl">{item.value}</dd>
              </div>
            ))}
          </dl>
        </section>

        <section aria-labelledby="table" className="mb-10">
          <h2 id="table" className="text-xl font-bold">
            13종 가격 한눈에 보기
          </h2>
          <div className="mt-4 overflow-x-auto rounded-2xl border border-[var(--kc-line)] bg-coffee-medium">
            <table className="w-full min-w-[38rem] border-collapse text-left text-sm">
              <caption className="sr-only">
                국내 로스터리 6곳이 {COLLECTED_LABEL}으로 판매 중인 게이샤 원두 13종의 산지·가공·가격
              </caption>
              <thead>
                <tr className="border-b border-[var(--kc-line)] text-xs text-coffee-latte">
                  <th scope="col" className="px-4 py-3 font-semibold">로스터리</th>
                  <th scope="col" className="px-4 py-3 font-semibold">원두</th>
                  <th scope="col" className="px-4 py-3 font-semibold">산지</th>
                  <th scope="col" className="px-4 py-3 font-semibold">가공</th>
                  <th scope="col" className="px-4 py-3 text-right font-semibold">가격</th>
                </tr>
              </thead>
              <tbody>
                {beans.map((bean) => (
                  <tr
                    key={`${bean.brand}-${bean.name}`}
                    className="border-b border-[var(--kc-line)] align-top last:border-b-0"
                  >
                    <th scope="row" className="whitespace-nowrap px-4 py-3 font-medium">
                      {bean.brand}
                    </th>
                    <td className="px-4 py-3 text-coffee-light">{bean.name}</td>
                    <td className="whitespace-nowrap px-4 py-3 text-coffee-latte">{bean.origin}</td>
                    <td className="whitespace-nowrap px-4 py-3 text-coffee-latte">{bean.process}</td>
                    <td className="whitespace-nowrap px-4 py-3 text-right font-semibold tabular-nums">
                      {won(bean.price)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="mt-3 text-xs leading-6 text-coffee-latte">
            ※ 표의 금액은 각 로스터리 판매 페이지에 표시된 가격입니다. <strong className="text-coffee-light">용량(100g·200g·1kg)이 상품마다 달라</strong>{" "}
            이 금액만으로 단가를 비교할 수는 없습니다. 실제로 살 때는 <strong className="text-coffee-light">100g당 가격</strong>으로 환산해서 보세요.
            (예: 22,000원/200g = 100g당 11,000원)
          </p>
        </section>

        <section aria-labelledby="why" className="mb-10">
          <h2 id="why" className="text-xl font-bold">
            같은 게이샤인데 왜 4배 차이가 날까
          </h2>
          <ol className="mt-4 list-decimal space-y-3 pl-5 text-sm leading-7 text-coffee-latte">
            <li>
              <strong className="text-coffee-light">경매 로트인가, 일반 로트인가.</strong> 파나마 게이샤는 최고가
              경매(Best of Panama)에서 이름이 알려진 뒤 로트별 가격이 따로 움직입니다. 표에서도 파나마 로트(49,000~66,000원)가
              상단을 차지합니다.
            </li>
            <li>
              <strong className="text-coffee-light">가공 방식.</strong> 워시드는 깔끔하게 떨어지고, 내추럴·무산소(Anaerobic)는
              발효 향이 크게 올라옵니다. 같은 농장이라도 가공이 다르면 가격대가 갈립니다.
            </li>
            <li>
              <strong className="text-coffee-light">농장·품종 표기.</strong> &lsquo;엘 인헤르또&rsquo;, &lsquo;라스
              마리아스&rsquo;처럼 농장 이름이 붙으면 로트 단위 관리 비용이 붙습니다.
            </li>
          </ol>
        </section>

        <section aria-labelledby="buy" className="mb-10">
          <h2 id="buy" className="text-xl font-bold">
            처음 살 때 보는 세 가지
          </h2>
          <ul className="mt-4 space-y-3 text-sm leading-7 text-coffee-latte">
            <li>
              <strong className="text-coffee-light">가공부터 고르기.</strong> 게이샤 특유의 자스민·베르가못 쪽 향을
              기대한다면 <strong className="text-coffee-light">워시드</strong>, 발효과·열대과일 쪽이면{" "}
              <strong className="text-coffee-light">내추럴/무산소</strong>를 고르세요. 입문 가격대(1만 5천~2만 원대)는 두 방향이
              다 있습니다.
            </li>
            <li>
              <strong className="text-coffee-light">100g당 단가로 환산.</strong> 위에 적었듯 표시 가격만으로는 비교가
              안 됩니다.
            </li>
            <li>
              <strong className="text-coffee-light">배전일 확인.</strong> 게이샤는 향이 빠르게 도망갑니다. 로스팅일로부터
              2~3주 안쪽 상품을 고르는 게 안전합니다.
            </li>
          </ul>
        </section>

        <section aria-labelledby="faq" className="mb-10">
          <h2 id="faq" className="text-xl font-bold">
            자주 묻는 질문
          </h2>
          <div className="mt-4 space-y-3">
            {faqs.map((faq) => (
              <div
                key={faq.question}
                className="rounded-2xl border border-[var(--kc-line)] bg-coffee-medium p-5"
              >
                <h3 className="text-base font-semibold">Q. {faq.question}</h3>
                <p className="mt-2 text-sm leading-7 text-coffee-latte">{faq.answer}</p>
              </div>
            ))}
          </div>
        </section>

        <section aria-labelledby="method" className="mb-10">
          <h2 id="method" className="text-xl font-bold">
            이 숫자는 어떻게 모았나
          </h2>
          <p className="mt-3 text-sm leading-7 text-coffee-latte">
            Kinelo Coffee는 국내 로스터리 17곳의 판매 페이지를 2주마다 자동 수집해 원두 이름·가격·링크를 데이터베이스로
            관리합니다. 이 글의 가격은 <strong className="text-coffee-light">2026년 11월 29일 수집분 213종</strong> 가운데 게이샤
            로트 13종을 뽑아 정리한 것입니다. 가격은 수집 시점 기준이며, 판매처에서 수시로 바뀝니다.
          </p>
        </section>

        <section aria-labelledby="next" className="mb-6">
          <h2 id="next" className="text-xl font-bold">
            다음에 볼 곳
          </h2>
          <div className="mt-4 grid gap-3 sm:grid-cols-3">
            <Link
              href="/beans"
              className="card-coffee flex min-h-24 flex-col justify-between gap-3 p-5 hover:border-[var(--kc-line-strong)]"
            >
              <Coffee className="h-5 w-5 text-coffee-gold" aria-hidden="true" />
              <span>
                <strong className="block text-sm font-semibold">원두 전체 보기</strong>
                <small className="mt-1 block text-xs leading-5 text-coffee-latte">
                  지금 판매 중인 원두와 가격
                </small>
              </span>
            </Link>
            <Link
              href="/cafes"
              className="card-coffee flex min-h-24 flex-col justify-between gap-3 p-5 hover:border-[var(--kc-line-strong)]"
            >
              <MapPin className="h-5 w-5 text-coffee-gold" aria-hidden="true" />
              <span>
                <strong className="block text-sm font-semibold">카페 목록</strong>
                <small className="mt-1 block text-xs leading-5 text-coffee-latte">
                  로스터리별 매장 정보
                </small>
              </span>
            </Link>
            <Link
              href="/changes"
              className="card-coffee flex min-h-24 flex-col justify-between gap-3 p-5 hover:border-[var(--kc-line-strong)]"
            >
              <Radar className="h-5 w-5 text-coffee-gold" aria-hidden="true" />
              <span>
                <strong className="block text-sm font-semibold">가격 변동</strong>
                <small className="mt-1 block text-xs leading-5 text-coffee-latte">
                  최근 7일 새 원두·가격 변동
                </small>
              </span>
            </Link>
          </div>
        </section>
      </article>

      <footer className="mt-8 flex flex-wrap items-center gap-x-4 gap-y-2 border-t border-[var(--kc-line)] pt-5 text-xs text-coffee-latte">
        <p>
          Kinelo Coffee · 가격은 {COLLECTED_LABEL}이며 판매처에서 수시로 바뀝니다. 재고·배송 조건은 각 판매처 기준입니다.
        </p>
        <Link
          href="/privacy"
          className="inline-flex min-h-11 items-center gap-1.5 text-coffee-gold underline underline-offset-2"
        >
          <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
          개인정보처리방침
        </Link>
      </footer>
    </main>
  );
}
