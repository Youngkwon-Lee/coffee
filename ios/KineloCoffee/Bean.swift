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

    var pricePer100Grams: Int? {
        guard let weight, weight > 0 else { return nil }
        return Int((Double(price) * 100 / Double(weight)).rounded())
    }

    var details: String {
        [origin, process, weight.map { "\($0)g" }].compactMap { $0 }.joined(separator: " · ")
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
