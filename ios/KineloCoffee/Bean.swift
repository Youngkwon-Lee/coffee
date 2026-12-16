import Foundation

struct Bean: Identifiable, Codable, Hashable {
    let id: String
    let name: String
    let brand: String
    let price: Int
    let weight: Int?
    let origin: String?
    let process: String?
    let link: URL?
    let updated: Date?
    var image: URL? = nil
    var flavorNotes: String? = nil
    var variety: String? = nil

    var pricePer100Grams: Int? {
        guard let weight, weight > 0 else { return nil }
        return Int((Double(price) * 100 / Double(weight)).rounded())
    }

    var details: String {
        [origin, process, weight.map { "\($0)g" }].compactMap { $0 }.joined(separator: " · ")
    }

    /// Lowercased text used for keyword matching (name, notes, origin, process, variety).
    var searchText: String {
        [name, flavorNotes, origin, process, variety].compactMap { $0 }.joined(separator: " ").lowercased()
    }

    static func packageWeight(in title: String) -> Int? {
        // Ignore multi-pack quantities and descriptions such as 100g × 2.
        guard title.range(of: #"(?i)(?:[x×*]\s*\d|\d\s*[x×*]|\d+\s*(?:개입|팩|봉))"#, options: .regularExpression) == nil,
              let expression = try? NSRegularExpression(pattern: #"(?i)(?<![\d.])(\d+(?:[.,]\d+)?)\s*(kg|g|그램|킬로그램)(?![\w])"#) else {
            return nil
        }
        let matches = expression.matches(in: title, range: NSRange(title.startIndex..., in: title))
        guard matches.count == 1,
              let match = matches.first,
              let numberRange = Range(match.range(at: 1), in: title),
              let unitRange = Range(match.range(at: 2), in: title),
              !title[numberRange].contains(",") || title[numberRange].split(separator: ",").last?.count == 3,
              let number = Double(title[numberRange].replacingOccurrences(of: ",", with: "")) else { return nil }
        let unit = title[unitRange].lowercased()
        let grams = (unit == "kg" || unit == "킬로그램") ? number * 1000 : number
        guard grams.isFinite, (1...20000).contains(grams) else { return nil }
        return Int(grams.rounded())
    }
}

/// Origins and processes in one Korean spelling, so filters and taste profiles line up.
enum CoffeeVocabulary {
    static let origins: [(name: String, aliases: [String])] = [
        ("에티오피아", ["ethiopia", "예가체프", "yirgacheffe", "시다모", "sidamo", "구지", "guji"]),
        ("콜롬비아", ["colombia"]), ("케냐", ["kenya"]), ("과테말라", ["guatemala"]),
        ("브라질", ["brazil", "brasil"]), ("코스타리카", ["costa rica"]), ("온두라스", ["honduras"]),
        ("인도네시아", ["indonesia", "만델링", "mandheling", "수마트라", "sumatra"]), ("파나마", ["panama"]),
        ("르완다", ["rwanda"]), ("엘살바도르", ["el salvador"]), ("멕시코", ["mexico"]),
        ("탄자니아", ["tanzania"]), ("예멘", ["yemen"]), ("부룬디", ["burundi"]), ("니카라과", ["nicaragua"]),
        ("페루", ["peru"]), ("볼리비아", ["bolivia"]), ("에콰도르", ["ecuador"]), ("우간다", ["uganda"]),
        ("중국", ["china", "윈난", "yunnan"]), ("베트남", ["vietnam"]), ("파푸아뉴기니", ["papua new guinea"]),
    ]

    static let processes: [(name: String, aliases: [String])] = [
        ("워시드", ["washed", "수세식"]), ("내추럴", ["natural", "내츄럴", "건식"]),
        ("허니", ["honey"]), ("무산소 발효", ["anaerobic", "애너로빅", "언에어로빅", "무산소"]),
    ]

    static func origin(in text: String) -> String? { match(text, in: origins) }
    static func process(in text: String) -> String? { match(text, in: processes) }

    static func isAnaerobic(_ text: String) -> Bool {
        match(text, in: processes.filter { $0.name == "무산소 발효" }) != nil
    }

    private static func match(_ text: String, in table: [(name: String, aliases: [String])]) -> String? {
        let lowered = text.lowercased()
        return table.first { entry in
            lowered.contains(entry.name) || entry.aliases.contains { lowered.contains($0) }
        }?.name
    }
}

enum BeanCategory: String, CaseIterable, Identifiable, Codable {
    case fruity = "과일·산미"
    case nutty = "고소·초콜릿"
    case single = "싱글 오리진"
    case blend = "블렌드"
    case decaf = "디카페인"
    case geisha = "게이샤"
    case value = "가성비"

    var id: String { rawValue }

    var symbol: String {
        switch self {
        case .fruity: "leaf"
        case .nutty: "cup.and.saucer"
        case .single: "mappin.and.ellipse"
        case .blend: "circle.hexagongrid"
        case .decaf: "moon"
        case .geisha: "sparkles"
        case .value: "wonsign.circle"
        }
    }

    var keywords: [String] {
        switch self {
        case .fruity: ["과일", "산미", "상큼", "베리", "체리", "자두", "복숭아", "시트러스", "레몬", "오렌지", "자몽", "포도",
                       "꽃", "플로럴", "자스민", "와이니", "berry", "fruit", "citrus", "floral", "jasmine", "winy"]
        case .nutty: ["고소", "견과", "넛", "초콜릿", "초콜렛", "카카오", "캐러멜", "카라멜", "다크", "쌉쌀", "묵직", "토피",
                      "nut", "chocolate", "cocoa", "caramel", "toffee"]
        case .single: ["싱글"]
        case .blend: ["블렌드", "blend"]
        case .decaf: ["디카페인", "decaf"]
        case .geisha: ["게이샤", "geisha", "gesha"]
        case .value: ["가성비", "저렴", "싼", "싸게"]
        }
    }

    /// `valueLimit` is the 100g price at or under which a bean counts as good value.
    func matches(_ bean: Bean, valueLimit: Int?) -> Bool {
        let text = bean.searchText
        let isBlend = BeanCategory.blend.keywords.contains { text.contains($0) }
        switch self {
        case .value:
            guard let limit = valueLimit, let unit = bean.pricePer100Grams else { return false }
            return unit <= limit
        case .single:
            return !isBlend && (bean.origin != nil || text.contains("싱글"))
        case .fruity:
            // Dried fruit reads as sweetness in roasty notes, not as acidity.
            let notes = text.replacingOccurrences(of: "건과일", with: "")
            return keywords.contains { notes.contains($0) } || bean.process == "내추럴" || bean.process == "무산소 발효"
        default:
            return keywords.contains { text.contains($0) }
        }
    }
}
