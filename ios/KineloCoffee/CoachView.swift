import SwiftUI

// Chat home in the Kinelo Coach style: ask in words, get an answer card. Everything runs on this device.

struct WatchRequest {
    let id: UUID
    let previous: BeanQuery?
    let query: BeanQuery?

    var title: String {
        if query == nil { return "추적을 종료할까요?" }
        return previous == nil ? "원두를 추적할까요?" : "추적 조건을 변경할까요?"
    }
}

enum CoachAction: Hashable {
    case log(beanID: String?)
    case ask(String)
    case pantry
}

struct CoachCard {
    var title: String
    var lines: [String] = []
    var beans: [Bean] = []
    var reasons: [String: String] = [:]
    var actions: [(title: String, action: CoachAction)] = []
    var selectionID: UUID?
    var needsAttention = false
}

struct CoachMessage: Identifiable {
    let id = UUID()
    let question: String?
    let card: CoachCard
}

enum CoachIntent {
    case log, history, saved, help, recommend

    init(_ text: String) {
        let q = text.lowercased().replacingOccurrences(of: " ", with: "")
        func has(_ words: [String]) -> Bool { words.contains { q.contains($0) } }
        let asksToSee = has(["보여", "목록", "통계", "어땠", "알려", "분석", "취향은"])
        if has(["기록해", "기록할", "기록하기", "마셨어", "마셨다", "먹었어", "입력"]) && !asksToSee { self = .log }
        else if has(["추천", "골라", "찾아"]) { self = .recommend }
        else if has(["기록", "마신", "먹은", "취향"]) { self = .history }
        else if has(["보관", "즐겨찾", "찜"]) { self = .saved }
        else if has(["도움", "뭐할수", "사용법", "어떻게써"]) { self = .help }
        else { self = .recommend }
    }
}

@MainActor
@Observable
final class CoachModel {
    private(set) var messages: [CoachMessage] = []
    var logRequest: LogRequest?
    var pendingWatch: WatchRequest?
    var pendingSave: Bean?
    private var lastQuery: BeanQuery?
    private var shown = Set<String>()
    private(set) var currentSelectionID: UUID?
    private var selection: [Bean] = []

    func send(_ raw: String, store: CoffeeStore) {
        let text = raw.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !text.isEmpty else { return }
        let compact = text.replacingOccurrences(of: " ", with: "")
        if compact.contains("추적") || compact.contains("알림등록") ||
            (compact.contains("알려") && ["나오면", "뜨면", "입고되면", "발견하면"].contains(where: { compact.contains($0) })) {
            if let card = watchCard(compact, store: store) {
                messages.append(CoachMessage(question: text, card: card))
            }
            return
        }
        if ["남은원두", "보유원두", "원두잔량", "원두얼마남", "소진예상", "재구매", "봉투등록"].contains(where: { compact.contains($0) }) {
            let rows = store.bags.map { bag in
                let left = bag.remaining(store.logs)
                var row = "\(bag.name) · \(left)g"
                if let days = bag.daysLeft(store.logs) {
                    row += days == 0 ? " · 소진" : " · 약 \(days)일 남음"
                    if days <= 3 { row += " · 재구매 확인" }
                }
                return row
            }
            let card = CoachCard(title: rows.isEmpty ? "등록한 원두가 없어요" : "보유 원두 \(rows.count)봉",
                                 lines: rows, actions: [("보유 원두 관리", .pantry)])
            messages.append(CoachMessage(question: text, card: card))
            return
        }
        let positions = [["첫번째", "첫째", "1번"], ["두번째", "둘째", "2번"], ["세번째", "셋째", "3번"]]
        if ["저장", "찜", "담아", "보관해"].contains(where: { compact.contains($0) }),
           let index = positions.firstIndex(where: { group in group.contains { compact.hasPrefix($0) } }) {
            guard selection.indices.contains(index) else {
                messages.append(CoachMessage(question: text, card: CoachCard(title: "최근 추천에 해당 번호가 없어요",
                    actions: [("다시 추천받기", .ask("원두 추천해줘"))])))
                return
            }
            pendingSave = selection[index]
            return
        }
        let card: CoachCard
        switch CoachIntent(text) {
        case .log:
            logRequest = LogRequest(beanID: nil)
            card = CoachCard(title: "어떤 커피를 마셨나요?",
                             lines: ["원두를 고르고 점수를 남겨 주세요. 점수가 다음 추천에 반영돼요."],
                             actions: [("기록 열기", .log(beanID: nil))])
        case .history: card = historyCard(store)
        case .saved: card = savedCard(store)
        case .help: card = helpCard()
        case .recommend: card = recommendCard(text, store: store)
        }
        messages.append(CoachMessage(question: text, card: card))
    }

    private func watchCard(_ text: String, store: CoffeeStore) -> CoachCard? {
        let help = "‘에티오피아 게이샤 3만원 이하 나오면 알려줘’로 시작해 보세요. 변경은 ‘1번 추적 2만원으로 변경’, 종료는 ‘1번 추적 종료’라고 입력하세요."
        let digits = text.prefix(while: { $0.isNumber })
        let number = text.dropFirst(digits.count).hasPrefix("번") ? Int(digits) : nil
        let stopping = ["종료", "취소", "그만", "삭제", "중지"].contains { text.contains($0) }
        let editing = ["변경", "바꿔", "수정"].contains { text.contains($0) }
        if number == nil && !stopping && !editing && (text == "추적" || text.contains("목록") || text.contains("추적중") || text.contains("보여")) {
            let rows = store.watches.enumerated().map { index, watch in
                "\(index + 1)번 · \(watch.query.summary) · 현재 \(store.matches(watch.query).count)개"
            }
            var lines = rows + [help]
            if !rows.isEmpty { lines.append("‘1번 추적 보여줘’로 일치하는 원두를 볼 수 있어요.") }
            if !BeanAlerts.isEnabled { lines.append("알림을 받으려면 보관함에서 관심 원두 알림을 켜 주세요.") }
            let recent = store.recentWatchIDs.compactMap { store.bean(id: $0) }
            if !recent.isEmpty { lines.append("최근 알림에 포함된 원두") }
            return CoachCard(title: "추적 조건 \(rows.count)개", lines: lines, beans: recent)
        }
        var previous: BeanWatch?
        if stopping || editing || number != nil {
            guard let number, number > 0, number <= store.watches.count else {
                return CoachCard(title: "추적 번호를 확인해 주세요", actions: [("추적 목록", .ask("추적 목록"))])
            }
            previous = store.watches[number - 1]
            if stopping {
                pendingWatch = WatchRequest(id: store.watches[number - 1].id, previous: previous?.query, query: nil)
                return nil
            }
            if !editing, let previous {
                return CoachCard(title: previous.query.summary, beans: store.matches(previous.query))
            }
        }
        guard let beans = store.catalog?.beans, !beans.isEmpty else {
            return CoachCard(title: "원두 목록을 불러온 뒤 다시 시도해 주세요")
        }
        let brands = Array(Set(beans.map(\.brand))).filter { $0.count >= 2 }
        var query = BeanQuery(text: text, brands: brands)
        guard !query.isEmpty, !text.contains("이상"), !text.contains("미만"), !text.contains("초과"),
              query.maxPrice != nil || text.range(of: #"[0-9](?:천|만|원)"#, options: .regularExpression) == nil else {
            return CoachCard(title: "산지, 가공법, 종류 또는 상한 가격을 입력해 주세요", lines: [help])
        }
        if let old = previous?.query {
            query.origin = query.origin ?? old.origin
            query.process = query.process ?? old.process
            query.brand = query.brand ?? old.brand
            query.maxPrice = query.maxPrice ?? old.maxPrice
            if query.categories.isEmpty { query.categories = old.categories }
        }
        pendingWatch = WatchRequest(id: previous?.id ?? UUID(), previous: previous?.query, query: query)
        return nil
    }

    func confirmWatch(_ request: WatchRequest, store: CoffeeStore) {
        let result = store.updateWatch(id: request.id, query: request.query, creating: request.previous == nil)
        var lines = [request.query?.summary ?? request.previous?.summary ?? ""]
        if request.query != nil && !BeanAlerts.isEnabled {
            lines.append("보관함에서 ‘관심 원두 알림’을 켜야 알림을 받을 수 있어요.")
        }
        messages.append(CoachMessage(question: nil, card: CoachCard(title: result, lines: lines,
            actions: [("추적 목록", .ask("추적 목록"))])))
    }

    func confirmSave(_ bean: Bean, store: CoffeeStore) {
        let title: String
        if store.isSaved(bean) {
            title = "이미 보관함에 있어요"
        } else if let current = store.bean(id: bean.id) {
            store.toggleSaved(current)
            title = "보관함에 담았어요"
        } else {
            title = "현재 목록에 없어 저장하지 못했어요"
        }
        messages.append(CoachMessage(question: nil, card: CoachCard(title: title, lines: [bean.name],
            actions: [("보관함 보기", .ask("보관함 보여줘"))])))
    }

    func didSave(_ log: CoffeeLog, store: CoffeeStore) {
        var card = CoachCard(title: "기록했어요",
                             lines: ["\(log.name) · \(log.brew.rawValue) · \(log.rating)점"])
        let profile = TasteProfile(logs: store.logs, catalog: store.bean(id:))
        if let origin = profile.favoriteOrigin {
            card.lines.append("지금까지는 \(origin) 원두를 가장 좋게 평가했어요.")
        }
        card.actions = [("비슷한 원두 추천", .ask("내 취향에 맞는 원두 추천해줘"))]
        messages.append(CoachMessage(question: nil, card: card))
    }

    private func recommendCard(_ text: String, store: CoffeeStore) -> CoachCard {
        guard let beans = store.catalog?.beans, !beans.isEmpty else {
            return CoachCard(title: "원두 목록을 아직 불러오지 못했어요",
                             lines: ["인터넷 연결을 확인한 뒤 다시 물어봐 주세요."], needsAttention: true)
        }
        let brands = Array(Set(beans.map(\.brand))).filter { $0.count >= 2 }
        let compact = text.replacingOccurrences(of: " ", with: "")
        let more = ["다른원두더보여줘", "더보여줘", "다른원두", "다른원두보여줘"].contains(compact)
        var query = BeanQuery(text: text, brands: brands)
        if let previous = lastQuery, more || compact.hasPrefix("그중") || compact.hasPrefix("여기서") {
            query.categories.formUnion(previous.categories)
            query.origin = query.origin ?? previous.origin
            query.process = query.process ?? previous.process
            query.brand = query.brand ?? previous.brand
            query.maxPrice = query.maxPrice ?? previous.maxPrice
        }
        if !more { shown.removeAll() }
        lastQuery = query
        currentSelectionID = nil
        selection = []
        let profile = TasteProfile(logs: store.logs, catalog: store.bean(id:))
        let picks = Recommender.pick(from: beans.filter { !shown.contains($0.id) }, query: query,
                                     profile: profile, valueLimit: store.valueLimit, limit: 3)
        guard !picks.isEmpty else {
            return CoachCard(title: more ? "같은 조건의 원두를 모두 보여드렸어요" : "조건에 맞는 원두를 찾지 못했어요",
                             lines: ["\(query.summary) 조건을 조금 넓혀서 다시 물어봐 주세요."],
                             actions: [("조건 없이 추천", .ask("원두 추천해줘"))], needsAttention: true)
        }
        var card = CoachCard(title: query.isEmpty
                             ? (profile.isEmpty ? "처음이라면 이 원두부터 보세요" : "취향에 맞춰 골랐어요")
                             : "\(query.summary) 원두를 골랐어요")
        if profile.isEmpty {
            card.lines = ["사진과 향미 정보, 100g당 가격을 고려했어요. 마신 커피를 기록하면 취향을 반영해요."]
        }
        selection = picks
        shown.formUnion(picks.map(\.id))
        currentSelectionID = UUID()
        card.selectionID = currentSelectionID
        card.beans = picks
        card.reasons = Dictionary(uniqueKeysWithValues: picks.compactMap { bean in
            profile.reason(for: bean).map { (bean.id, $0) }
        })
        card.lines.append("‘2번 저장해줘’라고 하거나 ‘그중 2만 원 이하로’처럼 조건을 더해 보세요.")
        card.actions = [("같은 조건으로 더 보기", .ask("다른 원두 더 보여줘")),
                        ("새로 추천", .ask("원두 추천해줘"))]
        return card
    }

    private func historyCard(_ store: CoffeeStore) -> CoachCard {
        guard !store.logs.isEmpty else {
            return CoachCard(title: "아직 기록이 없어요", lines: ["오늘 마신 커피부터 남겨 보세요."],
                             actions: [("마신 커피 기록", .log(beanID: nil))])
        }
        let logs = store.logs
        let average = Double(logs.map(\.rating).reduce(0, +)) / Double(logs.count)
        let profile = TasteProfile(logs: logs, catalog: store.bean(id:))
        var card = CoachCard(title: "지금까지 \(logs.count)잔을 기록했어요")
        card.lines.append("평균 \(average.formatted(.number.precision(.fractionLength(1))))점")
        let likes = [profile.favoriteOrigin, profile.favoriteProcess, profile.favoriteCategory?.rawValue].compactMap { $0 }
        if !likes.isEmpty { card.lines.append("좋게 평가한 특징: \(likes.joined(separator: ", "))") }
        for log in logs.prefix(3) {
            card.lines.append("\(log.date.formatted(.dateTime.month().day())) · \(log.name) · \(log.rating)점")
        }
        card.actions = [("추적 목록", .ask("추적 목록")), ("취향 추천", .ask("내 취향에 맞는 원두 추천해줘")), ("마신 커피 기록", .log(beanID: nil))]
        return card
    }

    private func savedCard(_ store: CoffeeStore) -> CoachCard {
        guard !store.saved.isEmpty else {
            return CoachCard(title: "보관한 원두가 없어요", lines: ["원두 상세에서 보관함에 저장할 수 있어요."])
        }
        return CoachCard(title: "보관한 원두 \(store.saved.count)개", beans: Array(store.saved.prefix(5)))
    }

    private func helpCard() -> CoachCard {
        CoachCard(title: "이렇게 물어보세요",
                  lines: ["\"과일향 나는 에티오피아 추천해줘\"", "\"2만원 이하 고소한 원두\"", "\"디카페인 추천\"",
                          "\"오늘 마신 커피 기록할래\"", "\"내 기록 보여줘\""])
    }
}

struct LogRequest: Identifiable {
    let id = UUID()
    let beanID: String?
}

struct CoachView: View {
    @Environment(CoffeeStore.self) private var store
    @State private var model = CoachModel()
    @State private var draft = ""
    @State private var showPantry = false
    @FocusState private var focused: Bool

    private static let quickRequests: [(label: String, request: String)] = [
        ("추적 목록", "추적 목록"), ("취향 추천", "내 취향에 맞는 원두 추천해줘"), ("마신 커피 기록", "오늘 마신 커피 기록할래"),
        ("내 기록", "내 기록 보여줘"), ("과일·산미", "과일향 산미 있는 원두 추천해줘"),
        ("고소·초콜릿", "고소한 초콜릿 원두 추천해줘"), ("디카페인", "디카페인 원두 추천해줘"),
        ("가성비", "가성비 좋은 원두 추천해줘"), ("2만원 이하", "2만원 이하 원두 추천해줘"),
    ]

    var body: some View {
        NavigationStack {
            VStack(spacing: 0) {
                ScrollViewReader { proxy in
                    ScrollView {
                        LazyVStack(alignment: .leading, spacing: 14) {
                            CoffeeBriefing(perform: perform)
                            ForEach(model.messages) { message in
                                CoachMessageView(message: message, perform: perform).id(message.id)
                            }
                        }
                        .padding(.horizontal, 16)
                        .padding(.vertical, 12)
                    }
                    .refreshable { await store.refresh() }
                    .scrollDismissesKeyboard(.interactively)
                    .onChange(of: model.messages.count) {
                        if let last = model.messages.last?.id {
                            withAnimation(.easeOut(duration: 0.2)) { proxy.scrollTo(last, anchor: .top) }
                        }
                    }
                }
                suggestions
                composer
            }
            .environment(model)
            .background(Palette.background)
            .navigationTitle("커피 코치")
            .navigationBarTitleDisplayMode(.inline)
            .navigationDestination(isPresented: $showPantry) { CoffeePantry() }
            .navigationDestination(for: Bean.self) { BeanDetail(bean: $0) }
            .alert(model.pendingWatch?.title ?? "추적 조건", isPresented: Binding(
                get: { model.pendingWatch != nil },
                set: { if !$0 { model.pendingWatch = nil } }
            ), presenting: model.pendingWatch) { request in
                Button(request.query == nil ? "종료" : "확인", role: request.query == nil ? .destructive : nil) {
                    model.confirmWatch(request, store: store)
                }
                Button("취소", role: .cancel) {}
            } message: { request in
                if let query = request.query {
                    Text("\(query.summary)\n현재 일치하는 \(store.matches(query).count)개를 제외하고, 이후 새로 일치하는 원두를 알려드려요. 확인 시각은 iOS가 정해요.")
                } else {
                    Text(request.previous?.summary ?? "")
                }
            }
            .alert("보관함에 담을까요?", isPresented: Binding(
                get: { model.pendingSave != nil },
                set: { if !$0 { model.pendingSave = nil } }
            ), presenting: model.pendingSave) { bean in
                Button("저장") { model.confirmSave(bean, store: store) }
                Button("취소", role: .cancel) {}
            } message: { bean in
                Text("\(bean.brand) · \(bean.name) · \(bean.price.formatted(.currency(code: "KRW")))")
            }
            .sheet(item: $model.logRequest) { request in
                LogEntryView(bean: store.bean(id: request.beanID)) { log in
                    store.addLog(log)
                    model.didSave(log, store: store)
                }
            }
            .sensoryFeedback(.impact(weight: .light), trigger: model.messages.count)
        }
    }

    private var suggestions: some View {
        ScrollView(.horizontal, showsIndicators: false) {
            HStack(spacing: 8) {
                ForEach(Self.quickRequests, id: \.label) { item in
                    Button(item.label) {
                        focused = false
                        model.send(item.request, store: store)
                    }
                        .accessibilityHint(item.request)
                        .font(.subheadline.weight(.semibold))
                        .foregroundStyle(.primary)
                        .padding(.horizontal, 14)
                        .frame(minHeight: 44)
                        .background(Palette.surface, in: Capsule())
                        .overlay(Capsule().stroke(Palette.line))
                        .buttonStyle(.plain)
                }
            }
            .padding(.horizontal, 16)
        }
        .padding(.top, 6)
    }

    private var composer: some View {
        HStack(spacing: 8) {
            TextField("원두 추천이나 기록을 말해 주세요", text: $draft, axis: .vertical)
                .accessibilityLabel("코치에게 보낼 내용")
                .lineLimit(1...4)
                .focused($focused)
                .padding(.leading, 16)
                .padding(.vertical, 12)
                .submitLabel(.send)
                .onSubmit(submit)
            Button(action: submit) {
                Image(systemName: "arrow.up")
                    .font(.system(size: 17, weight: .bold))
                    .foregroundStyle(Palette.background)
                    .frame(width: 40, height: 40)
                    .background(Palette.gold, in: Circle())
            }
            .buttonStyle(.plain)
            .disabled(draft.trimmingCharacters(in: .whitespaces).isEmpty)
            .opacity(draft.trimmingCharacters(in: .whitespaces).isEmpty ? 0.45 : 1)
            .accessibilityLabel("보내기")
            .padding(.trailing, 5)
        }
        .background(Palette.surface, in: RoundedRectangle(cornerRadius: 24, style: .continuous))
        .overlay(RoundedRectangle(cornerRadius: 24, style: .continuous).stroke(Palette.line))
        .padding(.horizontal, 16)
        .padding(.vertical, 8)
    }

    private func submit() {
        guard !draft.trimmingCharacters(in: .whitespaces).isEmpty else { return }
        focused = false
        model.send(draft, store: store)
        draft = ""
    }

    private func perform(_ action: CoachAction) {
        switch action {
        case .pantry: showPantry = true
        case let .log(beanID): model.logRequest = LogRequest(beanID: beanID)
        case let .ask(text): model.send(text, store: store)
        }
    }
}

private struct CoffeeBriefing: View {
    @Environment(CoffeeStore.self) private var store
    @State private var day = Date.now
    let perform: (CoachAction) -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            Text("오늘의 커피 브리핑").font(.title2.bold()).accessibilityAddTraits(.isHeader)
            PantryLink()
            if let catalog = store.catalog {
                HStack {
                    if store.isLoading { ProgressView().controlSize(.small) }
                    Text(store.isOffline ? "오프라인 · 저장된 목록" : "목록 확인")
                    Text(catalog.checkedAt.formatted(date: .abbreviated, time: .shortened))
                }
                .font(.caption)
                .foregroundStyle(.secondary)
                if catalog.beans.isEmpty {
                    Text("현재 표시할 원두가 없어요.")
                } else {
                    highlights(catalog)
                }
            } else if store.didFail {
                Button("원두 목록 다시 불러오기") { Task { await store.refresh() } }
            } else {
                ProgressView("원두 목록을 확인하고 있어요")
            }
            Button("마신 커피 기록") { perform(.log(beanID: nil)) }
                .frame(minHeight: 44)
                .foregroundStyle(Palette.gold)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .onReceive(NotificationCenter.default.publisher(for: .NSCalendarDayChanged)) { _ in
            day = .now
        }
        .onAppear { day = .now }
    }

    @ViewBuilder
    private func highlights(_ catalog: Catalog) -> some View {
        let limit = store.valueLimit
        let savedIDs = Set(store.saved.map(\.id))
        let moved = catalog.beans.filter { bean in
            guard savedIDs.contains(bean.id), let movement = store.movements[bean.id] else { return false }
            return Calendar.current.isDate(movement.date, inSameDayAs: day)
        }
        let watched = catalog.beans.filter { bean in
            store.watches.contains { $0.query.matches(bean, valueLimit: limit) }
        }
        let recent = Set(store.recentWatchIDs)
        let movedIDs = Set(moved.map(\.id))
        let available = watched.filter { !movedIDs.contains($0.id) }
        let featured = available.first { recent.contains($0.id) } ?? available.first
        let profile = TasteProfile(logs: store.logs, catalog: store.bean(id:))
        let picks = Recommender.pick(from: catalog.beans.filter {
            !savedIDs.contains($0.id) && $0.id != featured?.id
        }, query: BeanQuery(), profile: profile, valueLimit: limit, limit: 1)

        if !moved.isEmpty {
            Text("오늘 보관함 변동 · \(moved.count)개").font(.headline)
            if let first = moved.first { movementRow(first) }
            if moved.count > 1 {
                DisclosureGroup("나머지 \(moved.count - 1)개 보기") {
                    ForEach(moved.dropFirst()) { bean in movementRow(bean) }
                }.tint(Palette.gold)
            }
        }
        if !store.watches.isEmpty {
            Button {
                perform(.ask("추적 목록"))
            } label: {
                HStack {
                    Text("추적 조건에 맞는 원두 · \(watched.count)개")
                    Spacer()
                    Image(systemName: "chevron.right")
                }.frame(minHeight: 44)
            }.foregroundStyle(Palette.gold)
            if let featured {
                row(featured, recent.contains(featured.id) ? "최근 알림에 포함된 원두" : "현재 추적 조건과 일치")
            }
        }
        if let pick = picks.first {
            let reason = profile.reason(for: pick)
            Text(reason == nil ? "오늘 둘러볼 원두" : "내 취향에 맞는 원두").font(.headline)
            row(pick, reason ?? (store.logs.isEmpty ? "마신 커피에 별점을 남기면 추천에 반영해요" : pick.flavorNotes))
        }
        if store.watches.isEmpty {
            Button("원두 추적 시작하기") { perform(.ask("추적 목록")) }
                .foregroundStyle(Palette.gold).frame(minHeight: 44)
        }
    }

    private func movementRow(_ bean: Bean) -> some View {
        let reason = (store.movements[bean.id]?.previousPrice).map {
            "₩\($0.formatted())에서 ₩\(($0 - bean.price).formatted()) 내렸어요"
        } ?? "판매 목록에 다시 올라왔어요"
        return row(bean, reason)
    }

    private func row(_ bean: Bean, _ reason: String?) -> some View {
        NavigationLink(value: bean) { CoachBeanRow(bean: bean, reason: reason) }
            .buttonStyle(.plain)
    }
}

private struct CoachMessageView: View {
    let message: CoachMessage
    let perform: (CoachAction) -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            if let question = message.question {
                Text(question)
                    .font(.subheadline.weight(.medium))
                    .foregroundStyle(Palette.background)
                    .padding(.horizontal, 14)
                    .padding(.vertical, 10)
                    .background(Palette.gold, in: RoundedRectangle(cornerRadius: 18, style: .continuous))
                    .frame(maxWidth: .infinity, alignment: .trailing)
            }
            CoachCardView(card: message.card, perform: perform)
        }
    }
}

private struct CoachCardView: View {
    @Environment(CoffeeStore.self) private var store
    @Environment(CoachModel.self) private var model
    let card: CoachCard
    let perform: (CoachAction) -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            Text(card.title)
                .font(.headline)
                .foregroundStyle(card.needsAttention ? Palette.warning : .primary)
                .fixedSize(horizontal: false, vertical: true)
                .accessibilityAddTraits(.isHeader)
            ForEach(Array(card.lines.enumerated()), id: \.offset) { _, line in
                Text(line).font(.subheadline).foregroundStyle(.secondary)
                    .fixedSize(horizontal: false, vertical: true)
            }
            if !card.beans.isEmpty {
                VStack(spacing: 8) {
                    ForEach(Array(card.beans.enumerated()), id: \.element.id) { index, bean in
                        VStack(alignment: .leading, spacing: 0) {
                            if card.selectionID != nil {
                                HStack {
                                    Text("\(index + 1)번").font(.caption.bold())
                                    Spacer()
                                    let saved = store.isSaved(bean)
                                    Button { model.pendingSave = bean } label: {
                                        Label(saved ? "저장됨" : "저장", systemImage: saved ? "bookmark.fill" : "bookmark")
                                            .font(.subheadline).frame(minHeight: 44)
                                    }
                                    .disabled(saved)
                                    .accessibilityLabel("\(bean.name) " + (saved ? "저장됨" : "저장"))
                                }
                                .foregroundStyle(Palette.gold)
                            }
                            NavigationLink(value: bean) { CoachBeanRow(bean: bean, reason: card.reasons[bean.id]) }
                                .buttonStyle(.plain)
                        }
                    }
                }
            }
            if !card.actions.isEmpty, card.selectionID == nil || card.selectionID == model.currentSelectionID {
                ViewThatFits(in: .horizontal) {
                    HStack(spacing: 8) { actionButtons }
                    VStack(alignment: .leading, spacing: 8) { actionButtons }
                }
                .padding(.top, 2)
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(16)
        .background(Palette.surface, in: RoundedRectangle(cornerRadius: 20, style: .continuous))
        .overlay(RoundedRectangle(cornerRadius: 20, style: .continuous).stroke(Palette.line))
    }

    @ViewBuilder private var actionButtons: some View {
        ForEach(Array(card.actions.enumerated()), id: \.offset) { index, item in
            Button(item.title) { perform(item.action) }
                .font(.subheadline.weight(.semibold))
                .foregroundStyle(index == 0 ? Palette.background : Palette.gold)
                .padding(.horizontal, 14)
                .frame(minHeight: 44)
                .background(index == 0 ? Palette.gold : Color.clear, in: Capsule())
                .overlay(Capsule().stroke(Palette.gold, lineWidth: index == 0 ? 0 : 1))
                .buttonStyle(.plain)
        }
    }
}

private struct CoachBeanRow: View {
    let bean: Bean
    let reason: String?

    var body: some View {
        HStack(spacing: 12) {
            BeanThumbnail(url: bean.image, size: 60)
            VStack(alignment: .leading, spacing: 3) {
                Text(bean.brand).font(.caption.weight(.semibold)).foregroundStyle(Palette.gold)
                Text(bean.name).font(.footnote.weight(.semibold)).lineLimit(2)
                    .fixedSize(horizontal: false, vertical: true)
                HStack(spacing: 6) {
                    Text(bean.price.formatted(.currency(code: "KRW")))
                        .font(.footnote.monospacedDigit().weight(.semibold))
                    if let unit = bean.pricePer100Grams {
                        Text("100g당 \(unit.formatted(.currency(code: "KRW")))").font(.caption).foregroundStyle(.secondary)
                    }
                }
                if let note = reason ?? bean.flavorNotes {
                    Text(note).font(.caption).foregroundStyle(.secondary).lineLimit(1)
                }
            }
            Spacer(minLength: 0)
            Image(systemName: "chevron.right").font(.caption.weight(.semibold)).foregroundStyle(.tertiary)
                .accessibilityHidden(true)
        }
        .padding(10)
        .background(Palette.background.opacity(0.6), in: RoundedRectangle(cornerRadius: 14, style: .continuous))
        .contentShape(Rectangle())
        .accessibilityElement(children: .combine)
    }
}
