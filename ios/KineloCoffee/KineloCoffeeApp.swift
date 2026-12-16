import SwiftUI
import UserNotifications

enum AppTab: Hashable { case home, explore, logs, compare, saved }

@main
struct KineloCoffeeApp: App {
    @State private var store = CoffeeStore()
    @State private var tab = AppTab.home
    @Environment(\.scenePhase) private var scenePhase
    private let presenter = NotificationPresenter()

    init() {
        UNUserNotificationCenter.current().delegate = presenter
    }

    var body: some Scene {
        WindowGroup {
            TabView(selection: $tab) {
                CoachView()
                    .tabItem { Label("홈", systemImage: "house") }
                    .tag(AppTab.home)
                ExploreView()
                    .tabItem { Label("탐색", systemImage: "magnifyingglass") }
                    .tag(AppTab.explore)
                LogListView()
                    .tabItem { Label("기록", systemImage: "cup.and.saucer") }
                    .tag(AppTab.logs)
                CompareView()
                    .tabItem { Label("비교", systemImage: "chart.bar.xaxis") }
                    .badge(store.compared.count)
                    .tag(AppTab.compare)
                SavedView()
                    .tabItem { Label("보관함", systemImage: "bookmark") }
                    .tag(AppTab.saved)
            }
            .environment(store)
            .preferredColorScheme(.dark)
            .onOpenURL { url in
                if url.scheme == WidgetSnapshot.savedURL.scheme, url.host == "saved" { tab = .saved }
            }
            .task {
                store.updateWidget()
                await store.refresh()
            }
        }
        .onChange(of: scenePhase) { _, phase in
            if phase == .background { BeanAlerts.scheduleRefresh() }
        }
        .backgroundTask(.appRefresh(BeanAlerts.refreshTaskID)) {
            await BeanAlerts.scheduleRefresh()
            await store.refresh()
        }
    }
}

enum Palette {
    static let background = Color(red: 18/255, green: 15/255, blue: 13/255)
    static let surface = Color(red: 30/255, green: 25/255, blue: 22/255)
    static let gold = Color(red: 197/255, green: 168/255, blue: 128/255)
    static let line = Color.white.opacity(0.08)
    static let warning = Color(red: 0.97, green: 0.73, blue: 0.62)
}

/// Product photo from the roastery's shop, with a quiet placeholder while loading or when missing.
struct BeanThumbnail: View {
    let url: URL?
    var size: CGFloat

    var body: some View {
        AsyncImage(url: url, transaction: Transaction(animation: .easeOut(duration: 0.2))) { phase in
            if let image = phase.image {
                image.resizable().scaledToFill()
            } else {
                Image(systemName: "cup.and.saucer")
                    .font(.system(size: size * 0.32))
                    .foregroundStyle(Palette.gold.opacity(0.55))
            }
        }
        .frame(width: size, height: size)
        .background(Palette.background)
        .clipShape(RoundedRectangle(cornerRadius: size * 0.2, style: .continuous))
        .accessibilityHidden(true)
    }
}

private enum BeanOrder: String, CaseIterable {
    case brand = "로스터리순"
    case price = "낮은 가격순"
    case unitPrice = "100g당 낮은 가격순"

    func value(_ bean: Bean) -> Int {
        switch self {
        case .brand: 0
        case .price: bean.price
        case .unitPrice: bean.pricePer100Grams ?? Int.max
        }
    }
}

private struct ExploreView: View {
    @Environment(CoffeeStore.self) private var store
    @State private var search = ""
    @State private var brand: String?
    @State private var category: BeanCategory?
    @State private var order = BeanOrder.brand

    private var allBeans: [Bean] { store.catalog?.beans ?? [] }
    private var brands: [String] { Array(Set(allBeans.map(\.brand))).sorted() }

    private var visibleBeans: [Bean] {
        let keyword = search.trimmingCharacters(in: .whitespacesAndNewlines)
        let filtered = allBeans.filter { bean in
            (brand == nil || bean.brand == brand)
            && (category == nil || category!.matches(bean, valueLimit: store.valueLimit))
            && (keyword.isEmpty || [bean.name, bean.brand, bean.origin, bean.process]
                .compactMap { $0 }.contains { $0.localizedStandardContains(keyword) })
        }
        guard order != .brand else { return filtered }
        return filtered.sorted {
            (order.value($0), $0.brand, $0.name) < (order.value($1), $1.brand, $1.name)
        }
    }

    var body: some View {
        NavigationStack {
            List {
                if let catalog = store.catalog {
                    Section {
                        categoryChips
                            .listRowInsets(EdgeInsets(top: 4, leading: 0, bottom: 4, trailing: 0))
                            .listRowBackground(Color.clear)
                    }
                    Section {
                        HStack {
                            Label("\(visibleBeans.count)개 원두", systemImage: "leaf")
                                .font(.subheadline.weight(.semibold))
                                .foregroundStyle(Palette.gold)
                            Spacer()
                            if let update = catalog.latestUpdate {
                                Text(update.formatted(.dateTime.month().day().hour().minute()))
                                    .font(.caption)
                                    .foregroundStyle(.secondary)
                                    .accessibilityLabel(Text("최근 수집 \(update.formatted())"))
                            }
                        }
                        if store.isOffline {
                            Label("저장된 원두 목록입니다. 연결이 되면 새로 확인해 주세요.", systemImage: "wifi.slash")
                                .font(.footnote)
                        }
                    }
                    .listRowBackground(Palette.surface)

                    if visibleBeans.isEmpty {
                        ContentUnavailableView.search
                            .listRowBackground(Color.clear)
                    } else {
                        Section {
                            ForEach(visibleBeans) { BeanLink(bean: $0) }
                        }
                    }
                } else if store.didFail {
                    ContentUnavailableView {
                        Label("원두 목록을 불러오지 못했어요", systemImage: "wifi.slash")
                    } description: {
                        Text("네트워크를 확인한 뒤 다시 시도해 주세요.")
                    } actions: {
                        Button("다시 불러오기") { Task { await store.refresh() } }
                    }
                    .listRowBackground(Color.clear)
                } else {
                    ProgressView("원두 목록 불러오는 중")
                        .listRowBackground(Color.clear)
                }
            }
            .scrollContentBackground(.hidden)
            .background(Palette.background)
            .navigationTitle("원두 탐색")
            .searchable(text: $search, placement: .navigationBarDrawer(displayMode: .always),
                        prompt: "원두, 로스터리, 원산지")
            .toolbar {
                ToolbarItem(placement: .topBarTrailing) {
                    Menu {
                        Picker("로스터리", selection: $brand) {
                            Text("전체 로스터리").tag(nil as String?)
                            ForEach(brands, id: \.self) { Text($0).tag(Optional($0)) }
                        }
                        Picker("정렬", selection: $order) {
                            ForEach(BeanOrder.allCases, id: \.self) { Text($0.rawValue).tag($0) }
                        }
                    } label: {
                        Label("필터 및 정렬", systemImage: brand == nil ? "line.3.horizontal.decrease.circle" : "line.3.horizontal.decrease.circle.fill")
                    }
                    .disabled(allBeans.isEmpty)
                }
            }
            .refreshable { await store.refresh() }
        }
    }

    private var categoryChips: some View {
        ScrollView(.horizontal, showsIndicators: false) {
            HStack(spacing: 8) {
                chip("전체", symbol: "square.grid.2x2", selected: category == nil) { category = nil }
                ForEach(BeanCategory.allCases) { item in
                    chip(item.rawValue, symbol: item.symbol, selected: category == item) {
                        category = category == item ? nil : item
                    }
                }
            }
            .padding(.horizontal, 16)
        }
    }

    private func chip(_ title: String, symbol: String, selected: Bool, action: @escaping () -> Void) -> some View {
        Button(action: action) {
            HStack(spacing: 6) {
                Image(systemName: symbol).imageScale(.small).accessibilityHidden(true)
                Text(title)
            }
                .font(.subheadline.weight(.semibold))
                .foregroundStyle(selected ? Palette.background : .primary)
                .padding(.horizontal, 14)
                .frame(minHeight: 40)
                .background(selected ? Palette.gold : Palette.surface, in: Capsule())
                .overlay(Capsule().stroke(Palette.line))
        }
        .buttonStyle(.plain)
        .accessibilityAddTraits(selected ? .isSelected : [])
    }
}

struct BeanLink: View {
    let bean: Bean
    var archived = false

    var body: some View {
        NavigationLink {
            BeanDetail(bean: bean)
        } label: {
            HStack(spacing: 12) {
                BeanThumbnail(url: bean.image, size: 64)
                VStack(alignment: .leading, spacing: 5) {
                    Text(bean.brand)
                        .font(.caption.weight(.semibold))
                        .foregroundStyle(Palette.gold)
                    Text(bean.name)
                        .font(.body.weight(.semibold))
                    ViewThatFits(in: .horizontal) {
                        HStack(spacing: 9) { values }
                        VStack(alignment: .leading, spacing: 4) { values }
                    }
                }
            }
            .padding(.vertical, 5)
        }
        .listRowBackground(Palette.surface)
    }

    @ViewBuilder private var values: some View {
        if archived {
            Text("마지막 확인 가격 \(bean.price.formatted(.currency(code: "KRW")))")
                .font(.subheadline)
        } else {
            Text(bean.price.formatted(.currency(code: "KRW")))
                .font(.subheadline.monospacedDigit().weight(.semibold))
        }
        if !bean.details.isEmpty {
            Text(bean.details)
                .font(.caption)
                .foregroundStyle(.secondary)
        }
    }
}

struct BeanDetail: View {
    @Environment(CoffeeStore.self) private var store
    @State private var logging = false
    let bean: Bean

    private var current: Bean { store.catalog?.beans.first { $0.id == bean.id } ?? bean }
    private var canCompare: Bool {
        store.isCompared(bean) || (store.isListed(bean) && store.compared.count < CoffeeStore.compareLimit)
    }

    var body: some View {
        List {
            if let image = current.image {
                Section {
                    AsyncImage(url: image) { phase in
                        if let picture = phase.image {
                            picture.resizable().scaledToFit()
                        } else {
                            ProgressView().frame(maxWidth: .infinity, minHeight: 240)
                        }
                    }
                    .frame(maxWidth: .infinity, maxHeight: 340)
                    .clipShape(RoundedRectangle(cornerRadius: 16, style: .continuous))
                    .accessibilityLabel("\(current.name) 상품 사진")
                    .listRowInsets(EdgeInsets())
                    .listRowBackground(Color.clear)
                }
            }
            Section {
                VStack(alignment: .leading, spacing: 10) {
                    Text(current.brand)
                        .font(.subheadline.weight(.semibold))
                        .foregroundStyle(Palette.gold)
                    Text(current.name)
                        .font(.title2.bold())
                        .accessibilityAddTraits(.isHeader)
                    Text(current.price.formatted(.currency(code: "KRW")))
                        .font(.title3.monospacedDigit().weight(.semibold))
                    if let unit = current.pricePer100Grams {
                        Text("100g당 \(unit.formatted(.currency(code: "KRW")))")
                            .font(.subheadline)
                            .foregroundStyle(.secondary)
                    }
                }
                .padding(.vertical, 10)
                if let origin = current.origin { LabeledContent("원산지", value: origin) }
                if let process = current.process { LabeledContent("가공", value: process) }
                if let variety = current.variety { LabeledContent("품종", value: variety) }
                if let weight = current.weight { LabeledContent("표시 중량", value: "\(weight)g") }
                if let notes = current.flavorNotes {
                    VStack(alignment: .leading, spacing: 4) {
                        Text("향미 노트").font(.subheadline).foregroundStyle(.secondary)
                        Text(notes)
                    }
                    .accessibilityElement(children: .combine)
                }
            } footer: {
                if store.catalog != nil && !store.isListed(bean) {
                    Text("현재 수집 목록에서 확인되지 않습니다. 표시 가격은 마지막 확인 가격입니다.")
                }
            }
            .listRowBackground(Palette.surface)

            Section {
                Button {
                    logging = true
                } label: {
                    Label("마신 커피로 기록", systemImage: "cup.and.saucer")
                }
                Button {
                    store.toggleSaved(current)
                } label: {
                    Label(store.isSaved(bean) ? "보관함에서 제거" : "보관함에 저장",
                          systemImage: store.isSaved(bean) ? "bookmark.fill" : "bookmark")
                }
                Button {
                    store.toggleCompared(current)
                } label: {
                    Label(store.isCompared(bean) ? "비교에서 제거" : "비교에 추가",
                          systemImage: store.isCompared(bean) ? "checkmark.circle.fill" : "chart.bar.xaxis")
                }
                .disabled(!canCompare)
                if let link = current.link {
                    Link(destination: link) { Label("판매처 열기", systemImage: "arrow.up.right.square") }
                }
            } footer: {
                Text("가격·중량·재고는 판매처에서 확인해 주세요.")
            }
            .listRowBackground(Palette.surface)
        }
        .scrollContentBackground(.hidden)
        .background(Palette.background)
        .navigationBarTitleDisplayMode(.inline)
        .navigationTitle("원두 상세")
        .sheet(isPresented: $logging) {
            LogEntryView(bean: current) { store.addLog($0) }
        }
    }
}

private struct CompareView: View {
    @Environment(CoffeeStore.self) private var store

    var body: some View {
        NavigationStack {
            List {
                if store.compared.isEmpty {
                    ContentUnavailableView("비교할 원두를 골라 주세요", systemImage: "chart.bar.xaxis",
                                           description: Text("원두 상세에서 최대 3개까지 추가할 수 있어요."))
                        .listRowBackground(Color.clear)
                } else {
                    Section {
                        ForEach(store.compared) { bean in
                            VStack(alignment: .leading, spacing: 9) {
                                HStack(alignment: .top) {
                                    VStack(alignment: .leading, spacing: 4) {
                                        Text(bean.brand).font(.caption).foregroundStyle(Palette.gold)
                                        Text(bean.name).font(.headline)
                                    }
                                    Spacer(minLength: 12)
                                    Button { store.toggleCompared(bean) } label: {
                                        Image(systemName: "xmark")
                                            .frame(width: 44, height: 44)
                                    }
                                    .accessibilityLabel("비교에서 \(bean.name) 제거")
                                    .buttonStyle(.borderless)
                                }
                                LabeledContent("상품 가격", value: bean.price.formatted(.currency(code: "KRW")))
                                LabeledContent("중량", value: bean.weight.map { "\($0)g" } ?? "미표기")
                                LabeledContent("100g당", value: bean.pricePer100Grams?.formatted(.currency(code: "KRW")) ?? "—")
                            }
                            .padding(.vertical, 6)
                            .listRowBackground(Palette.surface)
                        }
                    } header: {
                        Text("\(store.compared.count) / \(CoffeeStore.compareLimit)개")
                    } footer: {
                        Text("중량이 확인되는 상품만 100g당 가격을 표시합니다.")
                    }
                }
            }
            .scrollContentBackground(.hidden)
            .background(Palette.background)
            .navigationTitle("원두 비교")
        }
    }
}

private struct SavedView: View {
    @Environment(CoffeeStore.self) private var store
    @State private var showInfo = false
    @State private var showDenied = false
    @AppStorage(BeanAlerts.enabledKey) private var alertsOn = false

    private var alertsToggle: Binding<Bool> {
        Binding(get: { alertsOn }, set: { wanted in
            guard wanted else { alertsOn = false; return }
            Task {
                let allowed = await BeanAlerts.requestPermission()
                alertsOn = allowed
                showDenied = !allowed
                BeanAlerts.scheduleRefresh()
            }
        })
    }

    var body: some View {
        NavigationStack {
            List {
                Section {
                    Toggle(isOn: alertsToggle) {
                        Label("관심 원두 알림", systemImage: "bell.badge")
                    }
                    .tint(Palette.gold)
                    if alertsOn, let first = store.saved.first {
                        Button {
                            Task { await BeanAlerts.sendSample(for: first) }
                        } label: {
                            Label("알림 예시 보내기", systemImage: "paperplane")
                        }
                    }
                } footer: {
                    Text("추적 조건에 맞는 새 원두가 나오거나 보관한 원두의 가격이 내려가거나 재판매되면 이 iPhone에 알려 드려요. 로스터리 정보는 하루 한 번 수집하고, 확인 시각은 iOS가 정해서 알림이 늦을 수 있어요.")
                }
                if store.saved.isEmpty {
                    ContentUnavailableView("보관한 원두가 없어요", systemImage: "bookmark",
                                           description: Text("원두 상세에서 마음에 드는 원두를 저장해 보세요."))
                        .listRowBackground(Color.clear)
                } else {
                    ForEach(store.saved) { bean in
                        BeanLink(bean: bean, archived: store.catalog != nil && !store.isListed(bean))
                            .swipeActions {
                                Button("삭제", role: .destructive) { store.toggleSaved(bean) }
                            }
                    }
                }
            }
            .scrollContentBackground(.hidden)
            .background(Palette.background)
            .navigationTitle("보관함")
            .toolbar {
                ToolbarItem(placement: .topBarTrailing) {
                    Button { showInfo = true } label: {
                        Label("앱 정보", systemImage: "info.circle")
                    }
                }
            }
            .alert("알림이 꺼져 있어요", isPresented: $showDenied) {
                Button("설정 열기") {
                    if let url = URL(string: UIApplication.openSettingsURLString) { UIApplication.shared.open(url) }
                }
                Button("닫기", role: .cancel) {}
            } message: {
                Text("설정 > Kinelo Coffee > 알림에서 허용하면 보관한 원두 소식을 받을 수 있어요.")
            }
            .sheet(isPresented: $showInfo) {
                NavigationStack {
                    List {
                        Section {
                            Text("즐겨찾기와 마신 커피 기록은 이 기기에만 저장됩니다.")
                            Text("가격은 마지막 수집 시점 기준이며 최종 가격과 재고는 판매처에서 확인해 주세요.")
                            Text("관심 원두 알림은 서버 없이 이 iPhone에서 공개 원두 목록을 확인해 보냅니다.")
                        }
                        Section {
                            Link("개인정보처리방침", destination: URL(string: "https://coffee-omega-lovat.vercel.app/privacy")!)
                            Link("문의 및 지원", destination: URL(string: "https://coffee-omega-lovat.vercel.app/privacy#officer")!)
                        }
                    }
                    .navigationTitle("앱 정보")
                    .navigationBarTitleDisplayMode(.inline)
                    .toolbar {
                        ToolbarItem(placement: .confirmationAction) { Button("닫기") { showInfo = false } }
                    }
                }
            }
        }
    }
}
