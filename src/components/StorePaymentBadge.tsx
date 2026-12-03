// The two official product pages showed the Naver Pay buy button on 2026-12-03.
const NAVER_PAY_PRODUCTS = new Set([
  "anthracitecoffee.com/shop?idx=73",
  "centercoffee.co.kr/67?idx=220",
]);

function supportsNaverPay(storeUrl: string | null | undefined): boolean {
  if (!storeUrl) return false;

  try {
    const url = new URL(storeUrl);
    const productIds = url.searchParams.getAll("idx");
    if (url.protocol !== "https:" || url.port || productIds.length !== 1) return false;

    const host = url.hostname.replace(/^www\./, "");
    const path = url.pathname.replace(/\/$/, "");
    return NAVER_PAY_PRODUCTS.has(`${host}${path}?idx=${productIds[0]}`);
  } catch {
    return false;
  }
}

export function StorePaymentBadge({ storeUrl }: { storeUrl?: string | null }) {
  return supportsNaverPay(storeUrl) ? <span className="kc-badge">네이버페이 가능</span> : null;
}
