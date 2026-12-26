import CoreGraphics
import Foundation

/// Reads a bean name and weight out of the text lines on a photographed bag.
struct BagLabel {
    let lines: [String]

    /// Joins words read separately on one printed line ("배드" + "블러드"), which would otherwise cut the name short.
    /// Boxes are in pixels. Only neighbours of the same size and height with a word space between them are joined.
    /// A weight, notice, roaster or blend ratio stays apart, because `name` skips the whole line it is on.
    static func joinedLines(_ pieces: [(text: String, box: CGRect)]) -> [String] {
        func isNamePart(_ text: String) -> Bool {
            text.contains(where: \.isLetter) && Bean.packageWeight(in: text) == nil
                && !isNotice(text) && !isRoaster(text) && !isDetail(text)
        }
        var result: [(text: String, box: CGRect)] = []
        for piece in pieces {
            guard let last = result.last else { result.append(piece); continue }
            let small = min(last.box.height, piece.box.height), large = max(last.box.height, piece.box.height)
            let overlap = min(last.box.maxY, piece.box.maxY) - max(last.box.minY, piece.box.minY)
            let gap = piece.box.minX - last.box.maxX
            let joined = last.text + " " + piece.text
            if last.text != piece.text, [last.text, piece.text, joined].allSatisfy(isNamePart),
               small > large * 0.7, overlap > small * 0.6, gap > -small * 0.5, gap < small * 0.8 {
                result[result.count - 1] = (joined, last.box.union(piece.box))
            } else {
                result.append(piece)
            }
        }
        return result.map(\.text)
    }

    /// Reads the whole label at once, so a dose or a multipack next to the net weight stays ambiguous
    /// and is left for the user to enter.
    var grams: Int? { Bean.packageWeight(in: lines.joined(separator: " ")) }

    /// Bags often split the name over lines ("ETHIOPIA" / "GEDEB DANCHE" / "WASHED"), in any order,
    /// among opening instructions, the roaster, blend ratios and tasting notes.
    var name: String {
        let candidates = lines.filter { line in
            Bean.packageWeight(in: line) == nil && !Self.isNotice(line)
                && Self.words(line).contains { !Self.generic.contains($0) }
        }
        let roaster = Set(candidates.filter(Self.isRoaster).flatMap(Self.words)).union(Self.generic)
        let titles = candidates.filter { !Self.isDetail($0) && !Set(Self.words($0)).isSubset(of: roaster) }

        func identifying(_ line: String) -> [String] {
            Self.words(line).filter { !roaster.contains($0) && !Self.common.contains($0) }
        }
        // Short codes such as "SIN.W" or "DTR" are used only when nothing longer is printed.
        func identifies(_ line: String) -> Bool {
            let found = identifying(line)
            return found.count > 1 || found.contains { $0.count > 3 || !Self.isLatin($0) }
        }
        var parts = Array(titles.filter { CoffeeVocabulary.origin(in: $0) != nil }.prefix(1))
        // "LOWKEY" / "BLEND" is a whole name, even though the first line is the roaster.
        func isComplete(_ line: String) -> Bool {
            Self.words(line).contains { !Self.generic.contains($0) && !Self.common.contains($0) }
        }
        if parts.isEmpty, let line = titles.first(where: { Self.words($0).contains("블렌드") }) {
            if !isComplete(line), let index = candidates.firstIndex(of: line) {
                let above = candidates[..<index]
                let named = above.last { titles.contains($0) && identifies($0) }
                if let title = named ?? above.last.flatMap({ Self.isRoaster($0) || Self.isDetail($0) ? nil : $0 }) {
                    parts.append(title)
                }
            }
            parts.append(line)
        }
        if !parts.contains(where: isComplete) {
            let named = titles.filter { !parts.contains($0) && identifies($0) }
            let rest = named.isEmpty ? titles.filter { !parts.contains($0) && !identifying($0).isEmpty } : named
            if let line = rest.first(where: { CoffeeVocabulary.process(in: $0) != nil }) ?? rest.first { parts.append(line) }
        }
        // A lone "HONEY" is usually a tasting note, so only the other processes are added by themselves.
        if !parts.isEmpty, !parts.contains(where: { CoffeeVocabulary.process(in: $0) != nil }),
           let line = titles.first(where: { identifying($0).isEmpty && ["워시드", "내추럴"].contains(CoffeeVocabulary.process(in: $0)) }) {
            parts.append(line)
        }
        return parts.isEmpty ? titles.first ?? candidates.first ?? "" : parts.joined(separator: " ")
    }

    /// Opening instructions, addresses and legal text.
    private static func isNotice(_ line: String) -> Bool {
        line.range(of: #"(?i)\bopen\b|zipper|net\s*wt|뜯어|www\.|https?:|@|\.(com|kr)\b|(커피|원두)\s*\d+\s*%"#,
                   options: .regularExpression) != nil
    }

    /// "FRITZ COFFEE COMPANY" names the roaster, unless it also names an origin, a process or a blend.
    private static func isRoaster(_ line: String) -> Bool {
        line.range(of: #"(?i)coff?ee|roast|company|커피|로스터"#, options: .regularExpression) != nil
            && !words(line).contains(where: common.contains)
    }

    /// Blend ratios, origin lists and tasting notes: "Colombia 80%, India 20%" or "Plum, Honey, Silky".
    private static func isDetail(_ line: String) -> Bool {
        line.contains("%") || line.contains("#") || (line.contains(",") && !words(line).contains("블렌드"))
    }

    /// Listed beans whose name words appear on the bag, best first. Rare words count for more, and
    /// origin or process words alone only match when the roaster is printed too. Roasters sell beans with near-identical
    /// names, so these are for the user to confirm, not to link silently.
    func suggestions(in beans: [Bean]) -> [Bean] {
        let label = Set(lines.flatMap(Self.words))
        let sounds = Dictionary(grouping: label, by: Self.isLatin).mapValues { Set($0.compactMap(Self.sound)) }
        let flat = lines.joined().lowercased().filter { !$0.isWhitespace }
        // Neighbouring words without the space, so "배드 블러드" on a bag meets "배드블러드" in a listing.
        let pairs = Set(lines.flatMap { line in
            let words = Self.words(line)
            return zip(words, words.dropFirst()).map { $0 + $1 }
        })
        let printed = label.union(pairs)
        let weights = Set(lines.compactMap { Bean.packageWeight(in: $0) })
        let names = beans.map { bean in
            let brand = Set(Self.words(bean.brand))
            return Set(Self.words(bean.name)).subtracting(brand).subtracting(Self.generic)
        }
        var counts: [String: Int] = [:]
        for word in names.joined() { counts[word, default: 0] += 1 }

        let ranked = zip(beans, names).compactMap { bean, words -> (bean: Bean, score: Double)? in
            let found = words.filter { word in
                printed.contains(word) || Self.sound(word).map { sounds[!Self.isLatin(word)]?.contains($0) == true } == true
            }
            let brand = bean.brand.lowercased().filter { !$0.isWhitespace }
            let hasBrand = brand.count > 1 && flat.contains(brand)
            // One word that only sounds alike is weak evidence, unless the origin or process matches too.
            guard hasBrand && !found.isEmpty || found.contains(where: { printed.contains($0) && !Self.common.contains($0) })
                || found.count > 1 && !found.isSubset(of: Self.common) else { return nil }
            func weight(_ set: Set<String>) -> Double {
                // A fixed order keeps the sum, and so the ranking of near-ties, the same on every scan.
                set.sorted().reduce(0) { $0 + log(Double(beans.count + 1) / Double(counts[$1] ?? 1)) }
            }
            let coverage = weight(found) / weight(words)
            guard coverage >= 0.5 else { return nil }
            // Spelling beats sound when both beans fit.
            var score = (weight(found) + weight(found.intersection(printed))) / 2 * coverage
            if hasBrand { score *= 1.5 }
            if let listed = bean.weight, weights.contains(listed) { score *= 1.1 }
            return (bean, score)
        }.sorted { ($1.score, $0.bean.id) < ($0.score, $1.bean.id) }

        return ranked.prefix(3).map(\.bean)
    }

    private static let generic: Set<String> = [
        "커피", "원두", "커피원두", "로스터스", "로스터리", "싱글", "오리진", "싱글오리진",
        "coffee", "coffees", "bean", "beans", "whole", "roasters", "roastery", "single", "origin", "specialty",
        "process", "processed", "가공", "signature", "시그니처", "the",
    ]

    /// Words shared by many beans, which do not identify one.
    private static let common = Set(CoffeeVocabulary.origins.map(\.name) + CoffeeVocabulary.processes.map(\.name)
        + ["무산소", "발효", "블렌드", "디카페인", "게이샤"])

    private static let spellings: [(name: String, aliases: [String])] = [
        ("블렌드", ["blending", "blend", "블랜딩", "블렌딩", "블랜드"]),
        ("디카페인", ["decaffeinated", "decaf"]), ("게이샤", ["geisha", "gesha"]),
    ]

    private static func isLatin(_ word: String) -> Bool { word.allSatisfy(\.isASCII) }

    /// Consonants of a word, so "DANCHE" on a bag meets "단체" in a listing. Short words are too alike to compare.
    private static func sound(_ word: String) -> String? {
        let initials = Array("kknttlmppss jjcktp ")
        let finals = Array(" kkknnntllllllllmppttnjcktp ")
        var key = ""
        for scalar in word.unicodeScalars where (0xAC00...0xD7A3).contains(scalar.value) {
            let index = Int(scalar.value - 0xAC00)
            key.append(initials[index / 588]); key.append(finals[index % 28])
        }
        if key.isEmpty {
            key = word
            for (from, to) in [("tz", "C"), ("ch", "C"), ("sh", "s"), ("ph", "p"), ("ng", "n"), ("ce", "s"), ("ci", "s"),
                               ("x", "ks"), ("c", "k"), ("q", "k"), ("g", "k"), ("b", "p"), ("v", "p"), ("f", "p"),
                               ("d", "t"), ("r", "l"), ("z", "s")] { key = key.replacingOccurrences(of: from, with: to) }
            key = key.lowercased()
        }
        var result = ""
        for letter in key where "kntlmpsjc".contains(letter) && result.last != letter { result.append(letter) }
        return result.count > 2 ? result : nil
    }

    /// Lowercased words, with countries and processes in one Korean spelling.
    private static func words(_ text: String) -> [String] {
        var text = text.lowercased()
        for entry in CoffeeVocabulary.origins {
            if let country = entry.aliases.first { text = text.replacingOccurrences(of: country, with: " \(entry.name) ") }
        }
        for entry in CoffeeVocabulary.processes {
            for alias in entry.aliases { text = text.replacingOccurrences(of: alias, with: " \(entry.name) ") }
        }
        for entry in spellings {
            for alias in entry.aliases { text = text.replacingOccurrences(of: alias, with: " \(entry.name) ") }
        }
        return text.split { !$0.isLetter && !$0.isNumber }.map(String.init)
            .filter { word in word.count > 1 && word.contains(where: \.isLetter) &&
                word.range(of: #"^\d+(g|kg)$"#, options: .regularExpression) == nil }
    }
}
