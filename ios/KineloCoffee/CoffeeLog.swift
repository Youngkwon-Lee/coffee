import Foundation

/// One cup the user drank. Stored only on this device.
struct CoffeeLog: Identifiable, Codable, Hashable {
    var id = UUID()
    var date: Date
    var beanID: String?
    var name: String
    var brand: String?
    var origin: String?
    var process: String?
    var rating: Int
    var brew: BrewMethod
    var note: String
    var bagID: UUID?
    var dose: Int?
    var recipe: String?

    init(date: Date = .now, bean: Bean? = nil, name: String = "", brand: String? = nil,
         rating: Int = 4, brew: BrewMethod = .handDrip, note: String = "") {
        self.date = date
        self.beanID = bean?.id
        self.name = bean?.name ?? name
        self.brand = bean?.brand ?? brand
        self.origin = bean?.origin ?? CoffeeVocabulary.origin(in: name)
        self.process = bean?.process ?? CoffeeVocabulary.process(in: name)
        self.rating = rating
        self.brew = brew
        self.note = note
    }

    /// The log as a bean-shaped value, so categories can be read from logs typed by hand.
    var asBean: Bean {
        Bean(id: beanID ?? id.uuidString, name: name, brand: brand ?? "", price: 0, weight: nil,
             origin: origin, process: process, link: nil, updated: date, flavorNotes: note)
    }
}

enum BrewMethod: String, CaseIterable, Codable, Identifiable {
    case handDrip = "핸드드립"
    case espresso = "에스프레소"
    case latte = "라떼"
    case coldBrew = "콜드브루"
    case other = "기타"

    var id: String { rawValue }
}

struct CoffeeBag: Identifiable, Codable {
    let id: UUID
    let name: String
    let brand: String
    let grams: Int
    let beanID: String?

    func remaining(_ logs: [CoffeeLog]) -> Int {
        max(0, grams - logs.filter { $0.bagID == id }.compactMap(\.dose).reduce(0, +))
    }

    // Require observations on two separate days before estimating a daily rate.
    func daysLeft(_ logs: [CoffeeLog], now: Date = .now) -> Int? {
        let left = remaining(logs)
        if left == 0 { return 0 }
        let calendar = Calendar.current
        let today = calendar.startOfDay(for: now)
        guard let start = calendar.date(byAdding: .day, value: -6, to: today) else { return nil }
        let recent = logs.filter { $0.bagID == id && $0.date >= start && $0.date <= now }
        guard let first = recent.map({ calendar.startOfDay(for: $0.date) }).min(),
              recent.contains(where: { calendar.startOfDay(for: $0.date) > first }),
              let span = calendar.dateComponents([.day], from: first, to: today).day else { return nil }
        let used = recent.compactMap(\.dose).reduce(0, +)
        guard used > 0 else { return nil }
        return Int(ceil(Double(left * (span + 1)) / Double(used)))
    }
}
