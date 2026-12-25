// 커피 기록 폼의 드롭다운 선택지와, AI가 읽은 자유 형식 값을 그 선택지로 맞추는 함수.
// AI는 "내추럴 (Natural)", "워시드", "Medium Light"처럼 선택지와 다른 표기로 돌려주므로
// 그대로 폼에 넣으면 <select>가 "선택하세요"로 남는다.

export const PROCESSING_OPTIONS = ["Natural", "Washed", "Honey", "Anaerobic", "Semi-washed", "기타"] as const;
export type ProcessingOption = (typeof PROCESSING_OPTIONS)[number];

export const ROASTING_OPTIONS = ["Light", "Medium-Light", "Medium", "Medium-Dark", "Dark", "French"] as const;
export type RoastingOption = (typeof ROASTING_OPTIONS)[number];

const compact = (value: string) => value.toLowerCase().replace(/[\s\-_·./()]+/g, "");

// 순서가 뜻을 가진다: 더 구체적인 표현을 먼저 본다.
// (예: "Anaerobic Natural"은 Anaerobic, "Semi-washed"는 Washed보다 먼저)
const PROCESSING_RULES: Array<[ProcessingOption, string[]]> = [
  ["Anaerobic", ["anaerobic", "무산소", "애너로빅", "아나에어로빅", "carbonic", "카보닉"]],
  ["Semi-washed", ["semiwashed", "세미워시드", "wethulled", "웻헐", "길링바사"]],
  ["Honey", ["honey", "허니", "pulpednatural", "펄프드내추럴", "펄프드내츄럴"]],
  ["Washed", ["washed", "워시드", "수세", "습식"]],
  ["Natural", ["natural", "내추럴", "내츄럴", "네추럴", "네츄럴", "건식"]],
];

/** AI가 읽은 가공방식을 드롭다운 선택지로 맞춘다. 값이 없으면 "", 알 수 없는 방식이면 "기타". */
export function toProcessingOption(value: string | null | undefined): ProcessingOption | "" {
  if (!value || !value.trim()) return "";
  const text = compact(value);
  if (!text) return "";
  for (const [option, keywords] of PROCESSING_RULES) {
    if (keywords.some((keyword) => text.includes(keyword))) return option;
  }
  return "기타";
}

const ROASTING_RULES: Array<[RoastingOption, string[]]> = [
  ["Medium-Light", ["mediumlight", "lightmedium", "미디엄라이트", "라이트미디엄", "중약배전", "약중배전"]],
  ["Medium-Dark", ["mediumdark", "darkmedium", "미디엄다크", "다크미디엄", "중강배전", "풀시티", "fullcity"]],
  ["French", ["french", "프렌치", "italian", "이탈리안"]],
  ["Light", ["light", "라이트", "약배전", "시나몬", "cinnamon"]],
  ["Dark", ["dark", "다크", "강배전"]],
  ["Medium", ["medium", "미디엄", "중배전", "시티", "city"]],
];

/** AI가 읽은 로스팅 단계를 드롭다운 선택지로 맞춘다. 맞는 선택지가 없으면 "". */
export function toRoastingOption(value: string | null | undefined): RoastingOption | "" {
  if (!value || !value.trim()) return "";
  const text = compact(value);
  for (const [option, keywords] of ROASTING_RULES) {
    if (keywords.some((keyword) => text.includes(keyword))) return option;
  }
  return "";
}
