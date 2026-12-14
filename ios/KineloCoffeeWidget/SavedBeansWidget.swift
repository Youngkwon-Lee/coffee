import SwiftUI
import WidgetKit

private enum WidgetPalette {
    static let background = Color(red: 18/255, green: 15/255, blue: 13/255)
    static let gold = Color(red: 197/255, green: 168/255, blue: 128/255)
}

struct SavedBeansEntry: TimelineEntry {
    let date: Date
    let snapshot: WidgetSnapshot?
}

struct SavedBeansProvider: TimelineProvider {
    func placeholder(in context: Context) -> SavedBeansEntry {
        SavedBeansEntry(date: .now, snapshot: .preview)
    }

    func getSnapshot(in context: Context, completion: @escaping (SavedBeansEntry) -> Void) {
        let stored = WidgetSnapshot.load()
        completion(SavedBeansEntry(date: .now, snapshot: context.isPreview && (stored?.items.isEmpty ?? true) ? .preview : stored))
    }

    func getTimeline(in context: Context, completion: @escaping (Timeline<SavedBeansEntry>) -> Void) {
        // The app reloads the widget whenever saved beans or their prices change.
        completion(Timeline(entries: [SavedBeansEntry(date: .now, snapshot: WidgetSnapshot.load())], policy: .never))
    }
}

struct SavedBeansView: View {
    @Environment(\.widgetFamily) private var family
    let entry: SavedBeansEntry

    private var items: [WidgetSnapshot.Item] {
        Array((entry.snapshot?.items ?? []).prefix(family == .systemSmall ? 1 : 3))
    }

    var body: some View {
        VStack(alignment: .leading, spacing: family == .systemSmall ? 6 : 10) {
            HStack(spacing: 4) {
                Image(systemName: "bookmark.fill")
                Text("보관한 원두")
                Spacer(minLength: 0)
                if let count = entry.snapshot?.savedCount, count > 0 {
                    Text("\(count)개").monospacedDigit()
                }
            }
            .font(.caption2.weight(.semibold))
            .foregroundStyle(WidgetPalette.gold)

            if items.isEmpty {
                Spacer(minLength: 0)
                Text("보관함에 원두를 저장하면 가격이 여기에 보여요.")
                    .font(.footnote)
                    .foregroundStyle(.secondary)
                Spacer(minLength: 0)
            } else {
                ForEach(items, id: \.id) { row($0) }
                Spacer(minLength: 0)
            }
        }
        .containerBackground(WidgetPalette.background, for: .widget)
        .widgetURL(WidgetSnapshot.savedURL)
    }

    @ViewBuilder
    private func row(_ item: WidgetSnapshot.Item) -> some View {
        if family == .systemSmall {
            VStack(alignment: .leading, spacing: 2) {
                Text(item.brand)
                    .font(.caption2)
                    .foregroundStyle(WidgetPalette.gold)
                    .lineLimit(1)
                Text(item.name)
                    .font(.subheadline.weight(.semibold))
                    .foregroundStyle(.white)
                    .lineLimit(3)
                price(item)
                if item.isListed, let unit = item.pricePer100Grams {
                    Text("100g \(unit.formatted(.currency(code: "KRW")))")
                        .font(.caption2)
                        .foregroundStyle(.secondary)
                        .monospacedDigit()
                }
            }
            .accessibilityElement(children: .combine)
        } else {
            HStack(alignment: .firstTextBaseline, spacing: 8) {
                (Text(item.brand + "  ").foregroundStyle(WidgetPalette.gold) + Text(item.name).foregroundStyle(.white))
                    .font(.footnote)
                    .lineLimit(1)
                Spacer(minLength: 0)
                price(item)
            }
            .accessibilityElement(children: .combine)
        }
    }

    private func price(_ item: WidgetSnapshot.Item) -> some View {
        Group {
            if item.isListed {
                Text(item.price, format: .currency(code: "KRW")).foregroundStyle(.white)
            } else {
                Text("판매 중 아님").foregroundStyle(.secondary)
            }
        }
        .font(.caption.weight(.semibold))
        .monospacedDigit()
        .lineLimit(1)
        .layoutPriority(1)
    }
}

struct SavedBeansWidget: Widget {
    var body: some WidgetConfiguration {
        StaticConfiguration(kind: WidgetSnapshot.widgetKind, provider: SavedBeansProvider()) { entry in
            SavedBeansView(entry: entry)
        }
        .configurationDisplayName("보관한 원두")
        .description("보관함에 저장한 원두의 현재 가격을 보여 줘요.")
        .supportedFamilies([.systemSmall, .systemMedium])
    }
}

@main
struct KineloCoffeeWidgets: WidgetBundle {
    var body: some Widget { SavedBeansWidget() }
}

private extension WidgetSnapshot {
    static let preview = WidgetSnapshot(items: [
        Item(id: "a", brand: "모모스커피", name: "에티오피아 구지 내추럴 200g", price: 21000, pricePer100Grams: 10500, isListed: true),
        Item(id: "b", brand: "프릳츠커피", name: "올드 독 블렌드 200g", price: 16000, pricePer100Grams: 8000, isListed: true),
        Item(id: "c", brand: "센터커피", name: "콜롬비아 워시드 200g", price: 19000, pricePer100Grams: 9500, isListed: true),
    ], savedCount: 3, checkedAt: nil)
}
