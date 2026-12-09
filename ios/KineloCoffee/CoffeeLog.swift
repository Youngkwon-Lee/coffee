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
