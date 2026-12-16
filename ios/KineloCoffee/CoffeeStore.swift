import Foundation
import Observation
import WidgetKit

struct BeanWatch: Identifiable, Codable {
    let id: UUID
    var query: BeanQuery
    var seen: Set<String>
}

struct SavedMovement: Codable {
    let date: Date
    let previousPrice: Int?
}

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

    private static let watchKey = "coffee.watches.v1"
    private static let recentKey = "coffee.watch.recent.v1"
    private(set) var recentWatchIDs: [String] = []
    private(set) var watches: [BeanWatch] = []

    func matches(_ query: BeanQuery) -> [Bean] {
        let limit = valueLimit
        return catalog?.beans.filter { query.matches($0, valueLimit: limit) } ?? []
    }

    private func persistWatches() {
        if let data = try? JSONEncoder().encode(watches) {
            defaults.set(data, forKey: Self.watchKey)
        }
    }

    func updateWatch(id: UUID, query: BeanQuery?, creating: Bool) -> String {
        let index = watches.firstIndex { $0.id == id }
        guard creating == (index == nil) else { return "추적 목록을 다시 확인해 주세요" }
        defer { persistWatches() }
        guard let query else {
            watches.removeAll { $0.id == id }
            if watches.isEmpty {
                recentWatchIDs = []
                defaults.removeObject(forKey: Self.recentKey)
            }
            return "추적을 종료했어요"
        }
        guard !watches.contains(where: { $0.query == query && $0.id != id }) else {
            return "이미 추적 중인 조건이에요"
        }
        let baseline = Set(matches(query).map(\.id))
        if let index {
            watches[index].query = query
            watches[index].seen.formUnion(baseline)
            return "추적 조건을 변경했어요"
        }
        watches.append(BeanWatch(id: id, query: query, seen: baseline))
        return "원두 추적을 시작했어요"
    }

    private func checkWatches() async {
        guard !watches.isEmpty, BeanAlerts.isEnabled else { return }
        var fresh = [String: Bean]()
        var pending = [UUID: Set<String>]()
        let seen = watches.reduce(into: Set<String>()) { $0.formUnion($1.seen) }
        for watch in watches {
            for bean in matches(watch.query) where !watch.seen.contains(bean.id) {
                pending[watch.id, default: []].insert(bean.id)
                if !seen.contains(bean.id) { fresh[bean.id] = bean }
            }
        }
        guard !pending.isEmpty else { return }
        if !fresh.isEmpty {
            let batch = fresh.values.sorted { $0.id < $1.id }
            guard await BeanAlerts.notifyMatches(batch), !watches.isEmpty else { return }
            recentWatchIDs = batch.map(\.id)
            defaults.set(recentWatchIDs, forKey: Self.recentKey)
        }
        for index in watches.indices {
            let id = watches[index].id
            if let ids = pending[id] { watches[index].seen.formUnion(ids) }
        }
        persistWatches()
    }

    private static let movementKey = "coffee.saved.movements.v1"
    private(set) var movements: [String: SavedMovement] = [:]

    private func remember(_ changes: [BeanChange], at date: Date, current: [String: Bean]) {
        var next = movements.filter { id, movement in
            guard Calendar.current.isDate(movement.date, inSameDayAs: date),
                  let bean = current[id] else { return false }
            return movement.previousPrice.map { bean.price < $0 } ?? true
        }
        for change in changes {
            switch change {
            case .priceDrop(let bean, let from):
                let price = next[bean.id]?.previousPrice ?? from
                next[bean.id] = SavedMovement(date: date, previousPrice: price)
            case .relisted(let bean):
                next[bean.id] = SavedMovement(date: date, previousPrice: nil)
            }
        }
        movements = next
        persistMovements()
    }

    private func persistMovements() {
        if let data = try? JSONEncoder().encode(movements) {
            defaults.set(data, forKey: Self.movementKey)
        }
    }

    static let compareLimit = 3
    private let defaults = UserDefaults.standard
    private let client = CatalogClient()
    private let cache: URL?
    private static let savedKey = "coffee.saved.v1"
    private static let bagsKey = "coffee.bags.v1"
    private(set) var bags: [CoffeeBag] = []

    func addBag(_ bag: CoffeeBag) {
        bags.insert(bag, at: 0)
        persistBags()
    }

    func removeBag(_ bag: CoffeeBag) {
        bags.removeAll { $0.id == bag.id }
        persistBags()
    }

    private func persistBags() {
        if let data = try? JSONEncoder().encode(bags) { defaults.set(data, forKey: Self.bagsKey) }
    }

    private static let logsKey = "coffee.logs.v1"

    init() {
        if let data = defaults.data(forKey: Self.movementKey) {
            movements = (try? JSONDecoder().decode([String: SavedMovement].self, from: data)) ?? [:]
        }
        recentWatchIDs = defaults.stringArray(forKey: Self.recentKey) ?? []
        if let data = defaults.data(forKey: Self.watchKey) {
            watches = (try? JSONDecoder().decode([BeanWatch].self, from: data)) ?? []
        }
        cache = FileManager.default.urls(for: .cachesDirectory, in: .userDomainMask).first?
            .appending(path: "coffee-catalog-v1.json")
        if let cache, let data = try? Data(contentsOf: cache) {
            catalog = try? JSONDecoder().decode(Catalog.self, from: data)
        }
        if let data = defaults.data(forKey: Self.savedKey) {
            saved = (try? JSONDecoder().decode([Bean].self, from: data)) ?? []
        }
        if let data = defaults.data(forKey: Self.bagsKey) {
            bags = (try? JSONDecoder().decode([CoffeeBag].self, from: data)) ?? []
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
            remember(changes, at: response.checkedAt, current: current)
            saved = saved.map { current[$0.id] ?? $0 }
            compared = compared.compactMap { current[$0.id] }
            persistFavorites()
            updateWidget()
            if let cache, let data = try? JSONEncoder().encode(response) {
                try? data.write(to: cache, options: .atomic)
            }
            await BeanAlerts.notify(changes)
            await checkWatches()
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
        if isSaved(bean) {
            saved.removeAll { $0.id == bean.id }
            movements.removeValue(forKey: bean.id)
            persistMovements()
        }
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
