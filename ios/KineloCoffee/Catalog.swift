import Foundation

struct Catalog: Codable {
    let beans: [Bean]
    let checkedAt: Date

    var latestUpdate: Date? { beans.compactMap(\.updated).max() }
}

struct CatalogClient {
    private static let endpoint = "https://firestore.googleapis.com/v1/projects/coffee-37b81/databases/(default)/documents/beans"

    func load() async throws -> Catalog {
        var beans: [Bean] = []
        var visitedTokens: Set<String> = []
        var token: String?
        repeat {
            var components = URLComponents(string: Self.endpoint)!
            components.queryItems = [URLQueryItem(name: "pageSize", value: "500")]
            if let token { components.queryItems?.append(URLQueryItem(name: "pageToken", value: token)) }
            guard let url = components.url else { throw URLError(.badURL) }
            let request = URLRequest(url: url, cachePolicy: .reloadIgnoringLocalCacheData, timeoutInterval: 12)
            let (data, response) = try await URLSession.shared.data(for: request)
            guard let http = response as? HTTPURLResponse, http.statusCode == 200 else {
                throw URLError(.badServerResponse)
            }
            let decoded = try JSONDecoder().decode(Page.self, from: data)
            beans.append(contentsOf: (decoded.documents ?? []).compactMap(\.bean))
            token = decoded.nextPageToken.flatMap { $0.isEmpty ? nil : $0 }
            if let token, !visitedTokens.insert(token).inserted {
                throw URLError(.cannotParseResponse)
            }
        } while token != nil

        let unique = Dictionary(beans.map { ($0.id, $0) }, uniquingKeysWith: { first, _ in first })
        guard !unique.isEmpty else { throw URLError(.cannotParseResponse) }
        let sorted = unique.values.sorted {
            ($0.brand, $0.name, $0.id) < ($1.brand, $1.name, $1.id)
        }
        return Catalog(beans: sorted, checkedAt: .now)
    }

    private struct Page: Decodable {
        let documents: [Document]?
        let nextPageToken: String?
    }

    private struct Document: Decodable {
        let name: String
        let fields: [String: Field]

        var bean: Bean? {
            let legacyPrice = fields["price"]?.text.flatMap {
                Int($0.replacingOccurrences(of: #"[,₩원\s]"#, with: "", options: .regularExpression))
            }
            let prices = [fields["price_krw"]?.integer, fields["price"]?.integer, legacyPrice]
            guard fields["isSample"]?.booleanValue != true,
                  fields["isActive"]?.booleanValue != false,
                  fields["active"]?.booleanValue != false,
                  let brand = fields["brand"]?.text, let title = fields["name"]?.text,
                  let price = prices.compactMap({ $0 }).first(where: { $0 > 0 }),
                  let id = name.split(separator: "/").last.map(String.init) else { return nil }
            let url = (fields["link"]?.text ?? fields["url"]?.text).flatMap(URL.init(string:))
            let link = url.flatMap {
                fields["linkStatus"]?.text?.lowercased() != "dead" &&
                $0.scheme == "https" && $0.host != nil && $0.user == nil ? $0 : nil
            }
            let stamp = fields["lastUpdated"]?.timestampValue
            let date = stamp.flatMap { try? Date.ISO8601FormatStyle(includingFractionalSeconds: true).parse($0) }
                ?? stamp.flatMap { try? Date.ISO8601FormatStyle().parse($0) }
            let listedWeight = fields["weight_g"]?.integer.flatMap { (1...20000).contains($0) ? $0 : nil }
            let image = (fields["image"]?.text ?? fields["images"]?.firstText).flatMap(URL.init(string:)).flatMap {
                $0.scheme == "https" && $0.host != nil ? $0 : nil
            }
            // Use one Korean spelling; fall back to the product name when the field is missing or not a place.
            let origin = fields["origin"]?.text.flatMap(CoffeeVocabulary.origin(in:)) ?? CoffeeVocabulary.origin(in: title)
            let process = fields["process"]?.text.flatMap(CoffeeVocabulary.process(in:)) ?? CoffeeVocabulary.process(in: title)
            return Bean(id: id, name: title, brand: brand, price: price,
                        weight: listedWeight ?? Bean.packageWeight(in: title),
                        origin: origin, process: process,
                        link: link, updated: date, image: image,
                        flavorNotes: fields["flavor_notes"]?.text, variety: fields["variety"]?.text)
        }
    }

    private struct Field: Decodable {
        struct ArrayValue: Decodable { let values: [Field]? }

        let stringValue: String?
        let integerValue: String?
        let doubleValue: Double?
        let booleanValue: Bool?
        let timestampValue: String?
        let arrayValue: ArrayValue?

        var firstText: String? { arrayValue?.values?.lazy.compactMap(\.text).first }

        var text: String? {
            guard let value = stringValue?.trimmingCharacters(in: .whitespacesAndNewlines),
                  !value.isEmpty else { return nil }
            return value
        }

        var integer: Int? {
            if let integerValue, let value = Int(integerValue) { return value }
            if let doubleValue, let value = Int(exactly: doubleValue) { return value }
            return text.flatMap(Int.init)
        }
    }
}
