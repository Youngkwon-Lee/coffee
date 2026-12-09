import SwiftUI

// Chat home in the Kinelo Coach style: ask in words, get an answer card. Everything runs on this device.

enum CoachAction: Hashable {
    case log(beanID: String?)
    case ask(String)
}

struct CoachCard {
    var title: String
    var lines: [String] = []
    var beans: [Bean] = []
    var reasons: [String: String] = [:]
    var actions: [(title: String, action: CoachAction)] = []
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
    private var greeted = false

    func greet(_ store: CoffeeStore) {
        guard !greeted else { return }
        greeted = true
        let hour = Calendar.current.component(.hour, from: .now)
        let hello = hour < 11 ? "좋은 아침이에요." : hour < 18 ? "안녕하세요." : "오늘 하루 수고 많았어요."
        var card = CoachCard(title: "\(hello) 오늘은 어떤 커피를 마셨나요?")
        if let last = store.logs.first {
            card.lines = ["최근에 \(last.name)을(를) \(last.rating)점으로 기록했어요. 비슷한 원두를 골라 볼까요?"]
        } else {
            card.lines = ["마신 커피를 기록하면 평가를 배워서 다음 원두를 골라 드려요. 기록은 이 iPhone에만 저장돼요."]
        }
        card.actions = [("마신 커피 기록", .log(beanID: nil)), ("원두 추천 받기", .ask("내 취향에 맞는 원두 추천해줘"))]
        messages.append(CoachMessage(question: nil, card: card))
    }

    func send(_ raw: String, store: CoffeeStore) {
        let text = raw.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !text.isEmpty else { return }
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
        let query = BeanQuery(text: text, brands: brands)
        let profile = TasteProfile(logs: store.logs, catalog: store.bean(id:))
        let picks = Recommender.pick(from: beans, query: query, profile: profile, valueLimit: store.valueLimit)
        guard !picks.isEmpty else {
            return CoachCard(title: "조건에 맞는 원두를 찾지 못했어요",
                             lines: ["\(query.summary) 조건을 조금 넓혀서 다시 물어봐 주세요."],
                             actions: [("조건 없이 추천", .ask("원두 추천해줘"))], needsAttention: true)
        }
        var card = CoachCard(title: query.isEmpty
                             ? (profile.isEmpty ? "처음이라면 이 원두부터 보세요" : "취향에 맞춰 골랐어요")
                             : "\(query.summary) 원두를 골랐어요")
        if profile.isEmpty {
            card.lines = ["향미 정보가 있는 원두를 100g당 가격이 낮은 순으로 골랐어요. 마신 커피를 기록하면 취향을 반영해요."]
        }
        card.beans = picks
        card.reasons = Dictionary(uniqueKeysWithValues: picks.compactMap { bean in
            profile.reason(for: bean).map { (bean.id, $0) }
        })
        card.actions = [("다른 조건으로", .ask("도움말"))]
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
        card.actions = [("취향 추천", .ask("내 취향에 맞는 원두 추천해줘")), ("마신 커피 기록", .log(beanID: nil))]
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
    @FocusState private var focused: Bool

    private static let quickRequests: [(label: String, request: String)] = [
        ("취향 추천", "내 취향에 맞는 원두 추천해줘"), ("마신 커피 기록", "오늘 마신 커피 기록할래"),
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
                            ForEach(model.messages) { message in
                                CoachMessageView(message: message, perform: perform).id(message.id)
                            }
                        }
                        .padding(.horizontal, 16)
                        .padding(.vertical, 12)
                    }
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
            .background(Palette.background)
            .navigationTitle("커피 코치")
            .navigationBarTitleDisplayMode(.inline)
            .navigationDestination(for: Bean.self) { BeanDetail(bean: $0) }
            .onAppear { model.greet(store) }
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
                    Button(item.label) { model.send(item.request, store: store) }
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
        model.send(draft, store: store)
        draft = ""
    }

    private func perform(_ action: CoachAction) {
        switch action {
        case let .log(beanID): model.logRequest = LogRequest(beanID: beanID)
        case let .ask(text): model.send(text, store: store)
        }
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
                    ForEach(card.beans) { bean in
                        NavigationLink(value: bean) { CoachBeanRow(bean: bean, reason: card.reasons[bean.id]) }
                            .buttonStyle(.plain)
                    }
                }
            }
            if !card.actions.isEmpty {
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
