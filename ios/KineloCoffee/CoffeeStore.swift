import Foundation
import Observation

@MainActor
@Observable
final class CoffeeStore {
    private(set) var catalog: Catalog?
    private(set) var isLoading = false
    private(set) var isOffline = false
    private(set) var didFail = false
    private(set) var saved: [Bean] = []
    private(set) var compared: [Bean] = []

    static let compareLimit = 3
    private let defaults = UserDefaults.standard
    private let client = CatalogClient()
    private let cache: URL?
    private static let savedKey = "coffee.saved.v1"

    init() {
        cache = FileManager.default.urls(for: .cachesDirectory, in: .userDomainMask).first?
            .appending(path: "coffee-catalog-v1.json")
        if let cache, let data = try? Data(contentsOf: cache) {
            catalog = try? JSONDecoder().decode(Catalog.self, from: data)
        }
        if let data = defaults.data(forKey: Self.savedKey) {
            saved = (try? JSONDecoder().decode([Bean].self, from: data)) ?? []
        }
    }

    func refresh() async {
        guard !isLoading else { return }
        isLoading = true
        defer { isLoading = false }
        do {
            let response = try await client.load()
            catalog = response
            isOffline = false
            didFail = false
            let current = Dictionary(uniqueKeysWithValues: response.beans.map { ($0.id, $0) })
            saved = saved.map { current[$0.id] ?? $0 }
            compared = compared.compactMap { current[$0.id] }
            persistFavorites()
            if let cache, let data = try? JSONEncoder().encode(response) {
                try? data.write(to: cache, options: .atomic)
            }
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
    }

    func toggleCompared(_ bean: Bean) {
        if isCompared(bean) { compared.removeAll { $0.id == bean.id } }
        else if compared.count < Self.compareLimit && isListed(bean) { compared.append(bean) }
    }

    private func persistFavorites() {
        if let data = try? JSONEncoder().encode(saved) { defaults.set(data, forKey: Self.savedKey) }
    }
}
