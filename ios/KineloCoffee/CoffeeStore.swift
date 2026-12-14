import Foundation
import Observation
import WidgetKit

@MainActor
@Observable
final class CoffeeStore {
    private(set) var catalog: Catalog?
    private(set) var isLoading = false
    private(set) var isOffline = false
    private(set) var didFail = false
    private(set) var saved: [Bean] = []
    private(set) var compared: [Bean] = []
    private(set) var logs: [CoffeeLog] = []

    static let compareLimit = 3
    private let defaults = UserDefaults.standard
    private let client = CatalogClient()
    private let cache: URL?
    private static let savedKey = "coffee.saved.v1"
    private static let logsKey = "coffee.logs.v1"

    init() {
        cache = FileManager.default.urls(for: .cachesDirectory, in: .userDomainMask).first?
            .appending(path: "coffee-catalog-v1.json")
        if let cache, let data = try? Data(contentsOf: cache) {
            catalog = try? JSONDecoder().decode(Catalog.self, from: data)
        }
        if let data = defaults.data(forKey: Self.savedKey) {
            saved = (try? JSONDecoder().decode([Bean].self, from: data)) ?? []
        }
        if let data = defaults.data(forKey: Self.logsKey) {
            logs = (try? JSONDecoder().decode([CoffeeLog].self, from: data)) ?? []
        }
    }

    func refresh() async {
        guard !isLoading else { return }
        isLoading = true
        defer { isLoading = false }
        let previouslyListed = catalog.map { Set($0.beans.map(\.id)) }
        do {
            let response = try await client.load()
            catalog = response
            isOffline = false
            didFail = false
            let current = Dictionary(uniqueKeysWithValues: response.beans.map { ($0.id, $0) })
            let changes = BeanAlerts.changes(saved: saved, current: current, previouslyListed: previouslyListed)
            saved = saved.map { current[$0.id] ?? $0 }
            compared = compared.compactMap { current[$0.id] }
            persistFavorites()
            updateWidget()
            if let cache, let data = try? JSONEncoder().encode(response) {
                try? data.write(to: cache, options: .atomic)
            }
            await BeanAlerts.notify(changes)
        } catch {
            guard !Task.isCancelled else { return }
            isOffline = catalog != nil
            didFail = catalog == nil
        }
    }

    func isSaved(_ bean: Bean) -> Bool { saved.contains { $0.id == bean.id } }
    func isCompared(_ bean: Bean) -> Bool { compared.contains { $0.id == bean.id } }

    func isListed(_ bean: Bean) -> Bool {
        guard let catalog else { return false }
        return catalog.beans.contains { $0.id == bean.id }
    }

    func toggleSaved(_ bean: Bean) {
        if isSaved(bean) { saved.removeAll { $0.id == bean.id } }
        else { saved.insert(bean, at: 0) }
        persistFavorites()
        updateWidget()
    }

    func toggleCompared(_ bean: Bean) {
        if isCompared(bean) { compared.removeAll { $0.id == bean.id } }
        else if compared.count < Self.compareLimit && isListed(bean) { compared.append(bean) }
    }

    /// 100g price at the cheapest quarter of the catalog; beans at or under it count as good value.
    var valueLimit: Int? {
        let prices = (catalog?.beans ?? []).compactMap(\.pricePer100Grams).sorted()
        guard prices.count >= 8 else { return nil }
        return prices[prices.count / 4]
    }

    func bean(id: String?) -> Bean? {
        guard let id else { return nil }
        return catalog?.beans.first { $0.id == id }
    }

    func addLog(_ log: CoffeeLog) {
        logs.removeAll { $0.id == log.id }
        logs.append(log)
        logs.sort { $0.date > $1.date }
        persistLogs()
    }

    func deleteLog(_ log: CoffeeLog) {
        logs.removeAll { $0.id == log.id }
        persistLogs()
    }

    /// Writes saved beans for the home screen widget and asks WidgetKit to redraw it.
    func updateWidget() {
        let listed = catalog.map { Set($0.beans.map(\.id)) }
        let items = saved.prefix(3).map {
            WidgetSnapshot.Item(id: $0.id, brand: $0.brand, name: Self.widgetName($0), price: $0.price,
                                pricePer100Grams: $0.pricePer100Grams, isListed: listed?.contains($0.id) ?? true)
        }
        WidgetSnapshot(items: items, savedCount: saved.count, checkedAt: catalog?.checkedAt).save()
        WidgetCenter.shared.reloadTimelines(ofKind: WidgetSnapshot.widgetKind)
    }

    /// Drops a leading "[로스터리 …]" tag, since the widget already shows the brand.
    private static func widgetName(_ bean: Bean) -> String {
        guard bean.name.hasPrefix("["), let close = bean.name.firstIndex(of: "]"),
              bean.name[..<close].contains(bean.brand) else { return bean.name }
        let rest = bean.name[bean.name.index(after: close)...].trimmingCharacters(in: .whitespaces)
        return rest.isEmpty ? bean.name : rest
    }

    private func persistLogs() {
        if let data = try? JSONEncoder().encode(logs) { defaults.set(data, forKey: Self.logsKey) }
    }

    private func persistFavorites() {
        if let data = try? JSONEncoder().encode(saved) { defaults.set(data, forKey: Self.savedKey) }
    }
}
