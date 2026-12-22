import Foundation

/// Reads a bean name and weight out of the text lines on a photographed bag.
struct BagLabel {
    let lines: [String]

    var grams: Int? {
        lines.lazy.compactMap { Bean.packageWeight(in: $0) }.first
            ?? Bean.packageWeight(in: lines.joined(separator: " "))
    }

    /// Bags often split the name over lines ("ETHIOPIA" / "GEDEB DANCHE WASHED"), in any order.
    var name: String {
        let candidates = lines.filter { line in
            Bean.packageWeight(in: line) == nil && Self.words(line).contains { !Self.generic.contains($0) }
        }
        let origins = candidates.filter { CoffeeVocabulary.origin(in: $0) != nil }.prefix(1)
        // A lone "HONEY" is usually a tasting note, so a process line needs another word.
        let processes = candidates.filter {
            !origins.contains($0) && CoffeeVocabulary.process(in: $0) != nil && Self.words($0).count > 1
        }.prefix(1)
        let parts = Array(origins) + Array(processes)
        return parts.isEmpty ? candidates.first ?? "" : parts.joined(separator: " ")
    }

    /// Listed beans whose name words appear on the bag, best first. Rare words count for more, and
    /// origin or process words alone only match when the roaster is printed too. Roasters sell beans with near-identical
    /// names, so these are for the user to confirm, not to link silently.
    func suggestions(in beans: [Bean]) -> [Bean] {
        let label = Set(lines.flatMap(Self.words))
        let flat = lines.joined().lowercased().filter { !$0.isWhitespace }
        let names = beans.map { bean in
            let brand = Set(Self.words(bean.brand))
            return Set(Self.words(bean.name)).subtracting(brand).subtracting(Self.generic)
        }
        var counts: [String: Int] = [:]
        for word in names.joined() { counts[word, default: 0] += 1 }

        let ranked = zip(beans, names).compactMap { bean, words -> (bean: Bean, score: Double)? in
            let found = words.intersection(label)
            let brand = bean.brand.lowercased().filter { !$0.isWhitespace }
            let hasBrand = brand.count > 1 && flat.contains(brand)
            guard found.contains(where: { hasBrand || !Self.common.contains($0) }) else { return nil }
            func weight(_ set: Set<String>) -> Double {
                set.reduce(0) { $0 + log(Double(beans.count + 1) / Double(counts[$1] ?? 1)) }
            }
            let coverage = weight(found) / weight(words)
            guard coverage >= 0.5 else { return nil }
            var score = weight(found) * coverage
            if hasBrand { score *= 1.5 }
            if let grams, grams == bean.weight { score *= 1.1 }
            return (bean, score)
        }.sorted { ($1.score, $0.bean.id) < ($0.score, $1.bean.id) }

        return ranked.prefix(3).map(\.bean)
    }

    private static let generic: Set<String> = [
        "커피", "원두", "커피원두", "로스터스", "로스터리", "싱글", "오리진",
        "coffee", "coffees", "bean", "beans", "whole", "roasters", "roastery", "single", "origin", "specialty",
    ]

    /// Words shared by many beans, which do not identify one.
    private static let common = Set(CoffeeVocabulary.origins.map(\.name) + CoffeeVocabulary.processes.map(\.name)
        + ["무산소", "발효", "블렌드", "블랜드", "blend", "디카페인", "decaf"])

    /// Lowercased words, with countries and processes in one Korean spelling.
    private static func words(_ text: String) -> [String] {
        var text = text.lowercased()
        for entry in CoffeeVocabulary.origins {
            if let country = entry.aliases.first { text = text.replacingOccurrences(of: country, with: " \(entry.name) ") }
        }
        for entry in CoffeeVocabulary.processes {
            for alias in entry.aliases { text = text.replacingOccurrences(of: alias, with: " \(entry.name) ") }
        }
        return text.split { !$0.isLetter && !$0.isNumber }.map(String.init)
            .filter { word in word.count > 1 && word.contains(where: \.isLetter) &&
                word.range(of: #"^\d+(g|kg)$"#, options: .regularExpression) == nil }
    }
}
