import { extractCatalogOrigin } from "./originMapping";

type BeanTasteFields = {
  name?: unknown;
  origin?: unknown;
  originCountry?: unknown;
  process?: unknown;
  processing?: unknown;
  flavor_notes?: unknown;
  flavors?: unknown;
  flavor?: unknown;
  flavor_note?: unknown;
};

const PROCESSING = [
  ["웻헐", /웻\s*헐|길링\s*바사|\b(?:wet[ -]?hulled|giling basah)\b/i],
  ["펄프드 내추럴", /펄프드\s*내[추츄]럴|\bpulped[ -]+natural\b/i],
  ["세미워시드", /세미[ -]?워[시쉬]드|\bsemi[ -]?washed\b/i],
  ["워시드", /워[시쉬]드|수세식|\b(?:washed|wet process)\b/i],
  ["내추럴", /내[추츄]럴|건식\s*가공|\b(?:natural|dry process)\b/i],
  ["허니", /허니(?!서클|듀|부쉬)|\bhoney\b/i],
  ["무산소 발효", /무산소|\b(?:anaerobic|carbonic maceration)\b/i],
] as const;

const FLAVOR_GROUPS = [
  ["티라이크", /티[ -]?라이크|홍차|녹차|백차|황차|우롱|얼그레이|다즐링|센차|블랙\s*티|잉글리[시쉬]\s*블랙퍼스트\s*티|\b(?:tea[ -]?like|(?:black|green|white|oolong|jasmine) tea|earl gr[ae]y|darjeeling|sencha)\b/i],
  ["와이니", /와이니|와인|포도주|샴페인|\b(?:wine(?:y|[ -]?like)?|champagne)\b/i],
  ["꽃향", /꽃\s*(?:향|내음)|플로럴|자스민|재스민|아카시아|\b(?:floral|jasmine|blossom)\b/i],
  ["과일향", /과일|복숭아|살구|포도|자두|사과|딸기|블루베리|오렌지|레몬|자몽|체리|석류|망고|\b(?:fruity|fruit|peach|apricot|grapes?|plum|apple|berries|blueberry|strawberry|orange|lemon|citrus|cherry|lychee|mango)\b/i],
  ["초콜릿", /초콜[릿렛]|카카오|코코아|\b(?:chocolate|cacao|cocoa)\b/i],
  ["견과류", /견과|아몬드|헤이즐넛|호두|땅콩|캐슈|\b(?:nutty|almonds?|hazelnuts?|walnuts?|peanuts?|cashews?)\b/i],
] as const;

export type BeanFlavorGroup = (typeof FLAVOR_GROUPS)[number][0];
export const BEAN_FLAVOR_GROUPS = FLAVOR_GROUPS.map(([label]) => label);

function text(value: unknown): string {
  if (Array.isArray(value)) return value.filter((part) => typeof part === "string").join(", ").trim();
  return typeof value === "string" ? value.trim() : "";
}

export function readBeanTaste(bean: BeanTasteFields) {
  const origin = extractCatalogOrigin(text(bean.originCountry))
    ?? extractCatalogOrigin(text(bean.origin))
    ?? extractCatalogOrigin(text(bean.name));
  const processing = [bean.process, bean.processing, bean.name]
    .map(text)
    .map((value) => PROCESSING.find(([, pattern]) => pattern.test(value))?.[0])
    .find(Boolean) ?? null;
  const notes = [bean.flavor_notes, bean.flavors, bean.flavor, bean.flavor_note]
    .map((value) => text(value)
      .replace(/^[\s\uFEFF]*(?:컵\s*노트|(?:cup|tasting|flavou?r)\s*notes?)\s*[:：﹕-]\s*/i, "")
      .replace(/\s+(?:용량|내용량|중량)\s*[:：].*$/, "")
      .replace(/\uFEFF/g, "")
      .trim())
    .find(Boolean) ?? "";
  const tastingText = notes.replace(
    /(?:레드\s*|화이트\s*)?와인\s*(?:효모|이스트|배럴|숙성)|\b(?:(?:red|white) )?wine[ -]+(?:yeast|barrel|fermentation)\b/gi,
    "",
  );
  const flavorGroups = FLAVOR_GROUPS.filter(([, pattern]) => pattern.test(tastingText)).map(([label]) => label);
  return { origin, processing, notes, flavorGroups };
}

export type BeanTaste = ReturnType<typeof readBeanTaste>;

export function getBeanDescription(value: unknown, notes: string): string {
  const description = text(value);
  if (description === notes) return "";
  const tail = description.slice(notes.length).trim();
  if (notes && description.startsWith(notes) && /^(?:용량|내용량|중량)\s*[:：]/.test(tail)) return tail;
  return description;
}

export function matchesBeanFlavor(taste: BeanTaste, selected: readonly BeanFlavorGroup[]) {
  return selected.length === 0 || selected.some((group) => taste.flavorGroups.includes(group));
}
