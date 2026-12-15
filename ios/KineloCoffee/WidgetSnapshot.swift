import Foundation

/// Saved beans as the home screen widget shows them. The app writes it to the shared App Group
/// container; the widget only reads it, so the widget needs no network or account.
struct WidgetSnapshot: Codable {
    struct Item: Codable, Hashable {
        let id: String
        let brand: String
        let name: String
        let price: Int
        let pricePer100Grams: Int?
        let isListed: Bool
    }

    let items: [Item]
    let savedCount: Int
    let checkedAt: Date?

    static let appGroup = "group.kr.co.kinelo.coffee"
    static let widgetKind = "SavedBeansWidget"
    static let savedURL = URL(string: "kinelocoffee://saved")!

    private static var fileURL: URL? {
        FileManager.default.containerURL(forSecurityApplicationGroupIdentifier: appGroup)?
            .appending(path: "widget-saved-v1.json")
    }

    static func load() -> WidgetSnapshot? {
        guard let fileURL, let data = try? Data(contentsOf: fileURL) else { return nil }
        return try? JSONDecoder().decode(WidgetSnapshot.self, from: data)
    }

    func save() {
        guard let url = Self.fileURL, let data = try? JSONEncoder().encode(self) else { return }
        try? data.write(to: url, options: .atomic)
    }
}
