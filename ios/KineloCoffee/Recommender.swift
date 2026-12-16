import Foundation

/// What the user has liked, learned from their ratings. Ratings of 4–5 pull toward a trait, 1–2 push away.
struct TasteProfile {
    private(set) var origins: [String: Double] = [:]
    private(set) var processes: [String: Double] = [:]
    private(set) var categories: [BeanCategory: Double] = [:]
    private(set) var brands: [String: Double] = [:]
    let triedIDs: Set<String>
    let count: Int

    init(logs: [CoffeeLog], catalog: (String?) -> Bean?) {
        triedIDs = Set(logs.compactMap(\.beanID))
        count = logs.count
        for log in logs {
            let weight = Double(log.rating - 3)
            guard weight != 0 else { continue }
            let bean = catalog(log.beanID) ?? log.asBean
            if let origin = bean.origin { origins[origin, default: 0] += weight }
            if let process = bean.process { processes[process, default: 0] += weight }
            if !bean.brand.isEmpty { brands[bean.brand, default: 0] += weight }
            for category in BeanCategory.allCases where category != .value && category.matches(bean, valueLimit: nil) {
                categories[category, default: 0] += weight
            }
        }
    }

    var isEmpty: Bool { origins.isEmpty && processes.isEmpty && categories.isEmpty && brands.isEmpty }

    var favoriteOrigin: String? { top(origins) }
    var favoriteProcess: String? { top(processes) }
    var favoriteCategory: BeanCategory? { top(categories) }

    func score(_ bean: Bean) -> Double {
        var total = 0.0
        if let origin = bean.origin { total += origins[origin] ?? 0 }
        if let process = bean.process { total += processes[process] ?? 0 }
        total += 0.5 * (brands[bean.brand] ?? 0)
        for (category, weight) in categories where category.matches(bean, valueLimit: nil) { total += 0.7 * weight }
        return total
    }

    /// Plain-language reason for a pick, from the strongest matching liked trait.
    func reason(for bean: Bean) -> String? {
        if let origin = bean.origin, (origins[origin] ?? 0) > 0 { return "좋게 평가한 \(origin) 원두와 같은 산지" }
        if let process = bean.process, (processes[process] ?? 0) > 0 { return "높게 평가한 \(process) 가공" }
        if let category = categories.filter({ $0.value > 0 }).max(by: { $0.value < $1.value })?.key,
           category.matches(bean, valueLimit: nil) { return "즐겨 마신 \(category.rawValue) 계열" }
        if (brands[bean.brand] ?? 0) > 0 { return "좋아한 \(bean.brand)의 다른 원두" }
        return nil
    }

    private func top<Key>(_ table: [Key: Double]) -> Key? {
        table.filter { $0.value > 0 }.max { $0.value < $1.value }?.key
    }
}

/// Filters read from a chat message, such as "2만원 이하 에티오피아 내추럴".
struct BeanQuery: Equatable, Codable {
    var categories: Set<BeanCategory> = []
    var origin: String?
    var process: String?
    var brand: String?
    var maxPrice: Int?

    var isEmpty: Bool { categories.isEmpty && origin == nil && process == nil && brand == nil && maxPrice == nil }

    init(categories: Set<BeanCategory> = [], origin: String? = nil, process: String? = nil) {
        self.categories = categories
        self.origin = origin
        self.process = process
    }

    init(text: String, brands: [String]) {
        let lowered = text.lowercased()
        let compact = lowered.replacingOccurrences(of: " ", with: "")
        for category in BeanCategory.allCases where category.keywords.contains(where: { compact.contains($0) }) {
            categories.insert(category)
        }
        if compact.contains("비싼") { categories.remove(.value) }
        origin = CoffeeVocabulary.origin(in: lowered)
        process = CoffeeVocabulary.process(in: lowered)
        if let base = process, base != "무산소 발효", CoffeeVocabulary.isAnaerobic(lowered) {
            process = "무산소 " + base
        }
        brand = brands.filter { compact.contains($0.lowercased().replacingOccurrences(of: " ", with: "")) }
            .max { $0.count < $1.count }
        maxPrice = Self.price(in: compact)
    }

    var summary: String {
        var parts = categories.sorted { $0.rawValue < $1.rawValue }.map(\.rawValue)
        if let origin { parts.append(origin) }
        if let process { parts.append(process) }
        if let brand { parts.append(brand) }
        if let maxPrice { parts.append("\(maxPrice.formatted(.currency(code: "KRW"))) 이하") }
        return parts.joined(separator: " · ")
    }

    func matches(_ bean: Bean, valueLimit: Int?) -> Bool {
        (origin == nil || bean.origin == origin)
        && matchesProcess(bean)
        && (brand == nil || bean.brand == brand)
        && (maxPrice == nil || bean.price <= maxPrice!)
        && categories.allSatisfy { $0.matches(bean, valueLimit: valueLimit) }
    }

    private func matchesProcess(_ bean: Bean) -> Bool {
        guard let process else { return true }
        if process.hasPrefix("무산소 ") {
            guard bean.process == "무산소 발효" || CoffeeVocabulary.isAnaerobic(bean.name) else { return false }
            if process == "무산소 발효" { return true }
            let base = String(process.dropFirst("무산소 ".count))
            return bean.process == base || CoffeeVocabulary.process(in: bean.name) == base
        }
        return bean.process == process
    }

    private static func price(in text: String) -> Int? {
        if let range = text.range(of: #"(\d+(?:\.\d+)?)만(?:원)?"#, options: .regularExpression),
           let value = Double(text[range].filter { $0.isNumber || $0 == "." }) {
            guard value > 0, value <= 100_000 else { return nil }
            return Int(value * 10_000)
        }
        if let range = text.range(of: #"(\d{1,3}(?:,\d{3})+|\d{4,6})원"#, options: .regularExpression) {
            return Int(text[range].filter(\.isNumber))
        }
        return nil
    }
}

enum Recommender {
    /// Best beans for the query and taste, at most one per roastery first so the list is varied.
    static func pick(from beans: [Bean], query: BeanQuery, profile: TasteProfile,
                     valueLimit: Int?, limit: Int = 5) -> [Bean] {
        let candidates = beans.filter { query.matches($0, valueLimit: valueLimit) && !profile.triedIDs.contains($0.id) }
        let ranked = candidates.sorted { a, b in
            let (sa, sb) = (profile.score(a), profile.score(b))
            if sa != sb { return sa > sb }
            if (a.image != nil) != (b.image != nil) { return a.image != nil }
            if (a.flavorNotes != nil) != (b.flavorNotes != nil) { return a.flavorNotes != nil }
            let (ua, ub) = (a.pricePer100Grams ?? Int.max, b.pricePer100Grams ?? Int.max)
            if ua != ub { return ua < ub }
            return a.id < b.id
        }
        var picks: [Bean] = []
        var seenBrands = Set<String>()
        for bean in ranked where picks.count < limit && seenBrands.insert(bean.brand).inserted { picks.append(bean) }
        for bean in ranked where picks.count < limit && !picks.contains(bean) { picks.append(bean) }
        return picks
    }
}
