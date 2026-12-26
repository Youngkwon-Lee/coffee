import SwiftUI
import Vision
import VisionKit
import AVFoundation

struct LogEntryView: View {
    @Environment(CoffeeStore.self) private var store
    @Environment(\.dismiss) private var dismiss
    @State private var log: CoffeeLog
    @State private var bean: Bean?
    let onSave: (CoffeeLog) -> Void

    @State private var dose = "18"
    @State private var recipe = ""

    init(bean: Bean?, bag: CoffeeBag? = nil, remaining: Int? = nil, onSave: @escaping (CoffeeLog) -> Void) {
        var initial = CoffeeLog(bean: bean, name: bag?.name ?? "", brand: bag?.brand)
        if let bag { _dose = State(initialValue: String(min(18, remaining ?? bag.grams))) }
        initial.bagID = bag?.id
        initial.beanID = bag?.beanID ?? bean?.id
        _log = State(initialValue: initial)
        _bean = State(initialValue: bean)
        self.onSave = onSave
    }

    private var selectedBag: CoffeeBag? { store.bags.first { $0.id == log.bagID } }

    private var canSave: Bool {
        guard !log.name.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty else { return false }
        if log.bagID == nil { return true }
        guard let bag = selectedBag, let grams = Int(dose) else { return false }
        return grams > 0 && grams <= bag.remaining(store.logs)
    }

    var body: some View {
        NavigationStack {
            Form {
                Section("원두") {
                    if let bag = selectedBag {
                        Text(bag.name)
                        LabeledContent("남은 원두", value: "\(bag.remaining(store.logs))g")
                        HStack {
                            Text("사용량")
                            TextField("그램", text: $dose).accessibilityLabel("사용량 (g)").keyboardType(.numberPad).multilineTextAlignment(.trailing)
                            Text("g")
                        }
                        if !canSave { Text("잔량 이내의 양을 정수로 입력해 주세요.").foregroundStyle(Palette.warning) }
                        Button("보유 원두 연결 해제") { log.bagID = nil }
                    } else {
                        if !store.bags.isEmpty {
                            Menu("보유 원두에서 선택") {
                                ForEach(store.bags) { bag in
                                    Button("\(bag.brand) \(bag.name) · \(bag.remaining(store.logs))g") {
                                        bean = store.bean(id: bag.beanID)
                                        log = CoffeeLog(date: log.date, bean: bean, name: bag.name, brand: bag.brand,
                                                        rating: log.rating, brew: log.brew, note: log.note)
                                        log.beanID = bag.beanID
                                        dose = String(min(18, bag.remaining(store.logs)))
                                        log.bagID = bag.id
                                    }.disabled(bag.remaining(store.logs) == 0)
                                }
                            }
                        }
                        NavigationLink {
                            BeanPicker { picked in
                                bean = picked
                                log = CoffeeLog(date: log.date, bean: picked, rating: log.rating, brew: log.brew, note: log.note)
                            }
                        } label: {
                            if let bean {
                                HStack(spacing: 12) {
                                    BeanThumbnail(url: bean.image, size: 44)
                                    VStack(alignment: .leading) {
                                        Text(bean.brand).font(.caption).foregroundStyle(Palette.gold)
                                        Text(bean.name).font(.subheadline).lineLimit(2)
                                    }
                                }
                            } else {
                                Label("목록에서 원두 고르기", systemImage: "magnifyingglass")
                            }
                        }
                        if bean == nil {
                            TextField("직접 입력: 원두 또는 메뉴 이름", text: $log.name)
                            TextField("로스터리·카페 (선택)", text: Binding(
                                get: { log.brand ?? "" },
                                set: { log.brand = $0.isEmpty ? nil : $0 }))
                        } else {
                            Button("직접 입력으로 바꾸기") {
                                bean = nil
                                log = CoffeeLog(date: log.date, rating: log.rating, brew: log.brew, note: log.note)
                            }
                        }
                    }
                }
                Section("평가") {
                    RatingPicker(rating: $log.rating)
                    Picker("추출 방법", selection: $log.brew) {
                        ForEach(BrewMethod.allCases) { Text($0.rawValue).tag($0) }
                    }
                    TextField("레시피 (예: 물 270g · 92°C · 2분 30초)", text: $recipe, axis: .vertical)
                    DatePicker("마신 날", selection: $log.date, in: ...Date.now, displayedComponents: .date)
                }
                Section {
                    TextField("향미나 느낌 (예: 산미가 밝고 깔끔함)", text: $log.note, axis: .vertical)
                        .lineLimit(2...5)
                } header: {
                    Text("메모")
                } footer: {
                    Text("기록은 이 iPhone에만 저장되고, 추천과 잔량 계산에 쓰여요.")
                }
            }
            .scrollContentBackground(.hidden)
            .background(Palette.background)
            .navigationTitle("마신 커피 기록")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) { Button("취소") { dismiss() } }
                ToolbarItem(placement: .confirmationAction) {
                    Button("저장") {
                        var saved = log
                        saved.recipe = recipe.isEmpty ? nil : recipe
                        saved.dose = selectedBag == nil ? nil : Int(dose)
                        saved.name = saved.name.trimmingCharacters(in: .whitespacesAndNewlines)
                        if bean == nil {
                            saved.origin = CoffeeVocabulary.origin(in: saved.name + " " + saved.note)
                            saved.process = CoffeeVocabulary.process(in: saved.name + " " + saved.note)
                        }
                        onSave(saved)
                        dismiss()
                    }
                    .disabled(!canSave)
                }
            }
        }
    }
}

private struct RatingPicker: View {
    @Binding var rating: Int

    var body: some View {
        HStack {
            Text("점수")
            Spacer()
            ForEach(1...5, id: \.self) { value in
                Button {
                    rating = value
                } label: {
                    Image(systemName: value <= rating ? "star.fill" : "star")
                        .foregroundStyle(value <= rating ? Palette.gold : .secondary)
                        .frame(width: 36, height: 44)
                }
                .buttonStyle(.borderless)
                .accessibilityHidden(true)
            }
        }
        .accessibilityElement(children: .ignore)
        .accessibilityLabel("점수")
        .accessibilityValue("\(rating)점, 5점 만점")
        .accessibilityAdjustableAction { direction in
            switch direction {
            case .increment: rating = min(5, rating + 1)
            case .decrement: rating = max(1, rating - 1)
            @unknown default: break
            }
        }
    }
}

private struct BeanPicker: View {
    @Environment(CoffeeStore.self) private var store
    @Environment(\.dismiss) private var dismiss
    @State private var search = ""
    let onPick: (Bean) -> Void

    init(search: String = "", onPick: @escaping (Bean) -> Void) {
        _search = State(initialValue: search)
        self.onPick = onPick
    }

    private var results: [Bean] {
        let beans = store.catalog?.beans ?? []
        let keyword = search.trimmingCharacters(in: .whitespacesAndNewlines)
        let matches = keyword.isEmpty ? beans : beans.filter {
            [$0.name, $0.brand, $0.origin].compactMap { $0 }.contains { $0.localizedStandardContains(keyword) }
        }
        return Array(matches.prefix(100))
    }

    var body: some View {
        List(results) { bean in
            Button {
                onPick(bean)
                dismiss()
            } label: {
                BeanChoiceRow(bean: bean)
            }
            .buttonStyle(.plain)
            .listRowBackground(Palette.surface)
        }
        .overlay {
            if store.catalog == nil { ProgressView("원두 목록 불러오는 중") }
            else if results.isEmpty { ContentUnavailableView.search }
        }
        .scrollContentBackground(.hidden)
        .background(Palette.background)
        .searchable(text: $search, placement: .navigationBarDrawer(displayMode: .always), prompt: "원두, 로스터리, 원산지")
        .navigationTitle("원두 고르기")
        .navigationBarTitleDisplayMode(.inline)
    }
}

private struct BeanChoiceRow: View {
    let bean: Bean

    var body: some View {
        HStack(spacing: 12) {
            BeanThumbnail(url: bean.image, size: 44)
            VStack(alignment: .leading, spacing: 2) {
                Text(bean.brand).font(.caption).foregroundStyle(Palette.gold)
                Text(bean.name).font(.subheadline).foregroundStyle(.primary).lineLimit(2)
            }
            Spacer(minLength: 0)
        }
        .contentShape(Rectangle())
    }
}

struct LogListView: View {
    @Environment(CoffeeStore.self) private var store
    @State private var request: LogRequest?
    @State private var addingBag = false

    var body: some View {
        NavigationStack {
            List {
                if !store.bags.isEmpty {
                    PantryLink(showsChevron: false).listRowBackground(Palette.surface)
                }
                if store.logs.isEmpty {
                    ContentUnavailableView {
                        Label("마신 커피를 기록해 보세요", systemImage: "cup.and.saucer")
                    } description: {
                        Text("점수를 남기면 커피 코치가 취향에 맞는 원두를 골라 드려요.")
                    } actions: {
                        Button("첫 기록 남기기") { request = LogRequest(beanID: nil) }
                            .buttonStyle(.borderedProminent)
                            .tint(Palette.gold)
                    }
                    .listRowBackground(Color.clear)
                } else {
                    ForEach(store.logs) { log in
                        LogRow(log: log, bean: store.bean(id: log.beanID))
                            .swipeActions {
                                Button("삭제", role: .destructive) { store.deleteLog(log) }
                            }
                    }
                }
            }
            .scrollContentBackground(.hidden)
            .background(Palette.background)
            .navigationTitle("내 커피 기록")
            .contentMargins(.bottom, 88, for: .scrollContent)
            .overlay(alignment: .bottomTrailing) {
                Menu {
                    Button { request = LogRequest(beanID: nil) } label: { Label("마신 커피 기록", systemImage: "cup.and.saucer") }
                    Button { addingBag = true } label: { Label("원두 봉투 등록", systemImage: "camera") }
                } label: {
                    Image(systemName: "plus")
                        .font(.title2.weight(.semibold))
                        .foregroundStyle(Palette.background)
                        .frame(width: 56, height: 56)
                        .background(Palette.gold, in: Circle())
                        .shadow(color: .black.opacity(0.35), radius: 8, y: 4)
                }
                .menuOrder(.fixed)
                .accessibilityLabel("추가")
                .padding(20)
            }
            .sheet(isPresented: $addingBag) { BagRegistration() }
            .sheet(item: $request) { request in
                LogEntryView(bean: store.bean(id: request.beanID)) { store.addLog($0) }
            }
        }
    }
}

private struct LogRow: View {
    let log: CoffeeLog
    let bean: Bean?

    var body: some View {
        HStack(spacing: 12) {
            BeanThumbnail(url: bean?.image, size: 52)
            VStack(alignment: .leading, spacing: 3) {
                Text([log.brand, log.brew.rawValue].compactMap { $0 }.filter { !$0.isEmpty }.joined(separator: " · "))
                    .font(.caption.weight(.semibold)).foregroundStyle(Palette.gold)
                Text(log.name).font(.subheadline.weight(.semibold)).lineLimit(2)
                HStack(spacing: 2) {
                    ForEach(1...5, id: \.self) { value in
                        Image(systemName: value <= log.rating ? "star.fill" : "star")
                            .font(.caption2)
                            .foregroundStyle(value <= log.rating ? Palette.gold : .secondary)
                    }
                    Text(log.date.formatted(.dateTime.month().day())).font(.caption).foregroundStyle(.secondary)
                        .padding(.leading, 6)
                }
                .accessibilityElement(children: .ignore)
                .accessibilityLabel("\(log.rating)점, \(log.date.formatted(.dateTime.month().day()))")
                if let recipe = log.recipe { Text(recipe).font(.caption) }
                if let dose = log.dose { Text("사용량 \(dose)g").font(.caption) }
                if !log.note.isEmpty {
                    Text(log.note).font(.caption).foregroundStyle(.secondary).lineLimit(2)
                }
            }
        }
        .padding(.vertical, 4)
        .listRowBackground(Palette.surface)
    }
}

struct PantryLink: View {
    @Environment(CoffeeStore.self) private var store
    /// A list row already draws its own disclosure arrow.
    var showsChevron = true

    var body: some View {
        let low = store.bags.filter { ($0.daysLeft(store.logs, now: .now) ?? Int.max) <= 3 }
        NavigationLink {
            CoffeePantry()
        } label: {
            HStack {
                Label(store.bags.isEmpty ? "원두 봉투 등록" : "보유 원두 \(store.bags.count)봉", systemImage: "bag")
                Spacer()
                if !low.isEmpty { Text("재구매 확인 \(low.count)봉").font(.caption.bold()) }
                if showsChevron { Image(systemName: "chevron.right").font(.caption) }
            }
            .foregroundStyle(Palette.gold)
            .frame(minHeight: 44)
        }
    }
}

struct CoffeePantry: View {
    @Environment(CoffeeStore.self) private var store
    @State private var adding = false
    @State private var drinking: CoffeeBag?
    @State private var removing: CoffeeBag?

    var body: some View {
        List {
            Button { adding = true } label: {
                Label("봉투 촬영 또는 직접 등록", systemImage: "camera")
            }
            .listRowBackground(Palette.surface)
            ForEach(store.bags) { bag in
                Section {
                    let left = bag.remaining(store.logs)
                    let days = bag.daysLeft(store.logs)
                    VStack(alignment: .leading, spacing: 6) {
                        if !bag.brand.isEmpty { Text(bag.brand).font(.caption).foregroundStyle(Palette.gold) }
                        Text(bag.name).font(.headline)
                        ProgressView(value: Double(left), total: Double(bag.grams)).tint(Palette.gold)
                        Text("\(left)g 남음 / \(bag.grams)g").monospacedDigit()
                        if let days {
                            Text(days == 0 ? "모두 사용했어요" : "약 \(days)일 후 소진 예상")
                                .foregroundStyle(days <= 3 ? Palette.warning : Color.secondary)
                        } else {
                            Text("최근 7일 중 이틀 이상 기록하면 소진일을 예상해요.").font(.caption)
                        }
                    }
                    if left > 0 {
                        Button("이 원두로 마신 커피 기록") { drinking = bag }
                    }
                    if let days, days <= 3 {
                        if let current = store.bean(id: bag.beanID) {
                            NavigationLink {
                                BeanDetail(bean: current)
                            } label: {
                                Text("같은 원두 재구매 확인 · ₩\(current.price.formatted())")
                            }
                        } else {
                            let profile = TasteProfile(logs: store.logs, catalog: store.bean(id:))
                            let origin = CoffeeVocabulary.origin(in: bag.name)
                            let candidates = store.catalog?.beans ?? []
                            let suggestion = Recommender.pick(from: candidates, query: BeanQuery(origin: origin),
                                                              profile: profile, valueLimit: store.valueLimit, limit: 1).first
                            if let suggestion {
                                NavigationLink {
                                    BeanDetail(bean: suggestion)
                                } label: {
                                    VStack(alignment: .leading) {
                                        Text(origin.map { "같은 산지의 다른 원두 · " + $0 } ?? "다음 원두 추천").font(.caption)
                                        Text(suggestion.name)
                                    }
                                }
                            } else {
                                Text("현재 목록에 추천할 원두가 없어요.").font(.caption)
                            }
                        }
                    }
                    Button("보유 목록에서 삭제", role: .destructive) { removing = bag }
                }
                .listRowBackground(Palette.surface)
            }
            Section {
                Text("최근 7일 내 첫 사용일부터 오늘까지 하루 평균 사용량으로 계산해요. 예상 잔량이 3일 이하이면 재구매할 원두를 보여드려요.")
                    .font(.footnote).foregroundStyle(.secondary)
            }
            .listRowBackground(Palette.surface)
        }
        .scrollContentBackground(.hidden)
        .background(Palette.background)
        .navigationTitle("보유 원두")
        .sheet(isPresented: $adding) { BagRegistration() }
        .sheet(item: $drinking) { bag in
            LogEntryView(bean: store.bean(id: bag.beanID), bag: bag, remaining: bag.remaining(store.logs)) { store.addLog($0) }
        }
        .alert("보유 목록에서 삭제할까요?", isPresented: Binding(
            get: { removing != nil }, set: { if !$0 { removing = nil } }
        ), presenting: removing) { bag in
            Button("삭제", role: .destructive) { store.removeBag(bag) }
            Button("취소", role: .cancel) {}
        } message: { bag in Text("\(bag.name) · 마신 커피 기록은 유지돼요.") }
    }
}

struct BagRegistration: View {
    @Environment(CoffeeStore.self) private var store
    @Environment(\.dismiss) private var dismiss
    @State private var name = ""
    @State private var brand = ""
    @State private var grams = ""
    @State private var selected: Bean?
    @State private var scanning = false
    @State private var reading = false
    @State private var feedback = ""
    @State private var lines: [String] = []
    @State private var suggestions: [Bean] = []

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    if VNDocumentCameraViewController.isSupported {
                        Button {
                            Task {
                                if await AVCaptureDevice.requestAccess(for: .video) { scanning = true }
                                else { feedback = "카메라 권한이 없어요. 직접 입력하거나 설정에서 허용해 주세요." }
                            }
                        } label: {
                            Label("봉투 앞면 촬영", systemImage: "camera")
                        }
                    }
                    if reading { ProgressView("봉투 글자 읽는 중") }
                    if !feedback.isEmpty { Text(feedback).font(.footnote) }
                    if !lines.isEmpty {
                        Menu("읽은 문구에서 이름 선택") {
                            ForEach(lines, id: \.self) { line in
                                Button(line) { selected = nil; name = line }
                            }
                        }
                    }
                } footer: {
                    Text("첫 장의 글자를 기기에서 읽어요. 사진은 저장하거나 전송하지 않아요.")
                }
                if selected == nil, !suggestions.isEmpty {
                    Section("이 원두인가요?") {
                        ForEach(suggestions) { bean in
                            Button { link(bean) } label: { BeanChoiceRow(bean: bean) }
                                .buttonStyle(.plain)
                                .accessibilityHint("판매 목록의 이 원두로 연결")
                        }
                    }
                }
                Section("원두 정보") {
                    NavigationLink {
                        BeanPicker(search: suggestions.isEmpty ? name : "", onPick: link)
                    } label: { Text("판매 목록에서 원두 연결") }
                    if let selected {
                        Text("\(selected.brand) · \(selected.name)")
                        Button("연결 해제") { self.selected = nil }
                    } else {
                        TextField("원두 이름", text: $name).accessibilityLabel("원두 이름")
                        TextField("로스터리 (선택)", text: $brand).accessibilityLabel("로스터리")
                    }
                    LabeledContent("현재 보유량 (g)") {
                        TextField("예: 200", text: $grams).keyboardType(.numberPad).multilineTextAlignment(.trailing)
                    }
                }
                Section {
                    Text("판매 목록에 연결하면 소진 전에 같은 원두를 다시 확인할 수 있어요. 이름과 실제 남은 중량을 확인하고 등록하세요.")
                }
            }
            .scrollContentBackground(.hidden)
            .background(Palette.background)
            .disabled(reading)
            .navigationTitle("원두 봉투 등록")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) { Button("취소") { dismiss() } }
                ToolbarItem(placement: .confirmationAction) {
                    Button("등록") {
                        guard let weight = Int(grams), (1...20000).contains(weight) else { return }
                        store.addBag(CoffeeBag(id: UUID(), name: name.trimmingCharacters(in: .whitespacesAndNewlines),
                                               brand: brand, grams: weight, beanID: selected?.id))
                        dismiss()
                    }.disabled(reading || name.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty ||
                               !(1...20000).contains(Int(grams) ?? 0))
                }
            }
            .fullScreenCover(isPresented: $scanning) {
                BagScanner { image, failed in
                    scanning = false
                    if failed { feedback = "촬영하지 못했어요. 다시 촬영하거나 직접 입력해 주세요." }
                    if let image { read(image) }
                }.ignoresSafeArea()
            }
        }
    }

    private func read(_ image: CGImage) {
        reading = true
        Task {
            let result = await Task.detached(priority: .userInitiated) {
                BagScanner.recognize(image)
            }.value
            reading = false
            lines = result
            suggestions = []
            guard !result.isEmpty else {
                feedback = "글자를 읽지 못했어요. 직접 입력하거나 다시 촬영해 주세요."
                return
            }
            selected = nil
            brand = ""
            let label = BagLabel(lines: result)
            name = label.name
            grams = label.grams.map { String($0) } ?? ""
            suggestions = label.suggestions(in: store.catalog?.beans ?? [])
            feedback = !suggestions.isEmpty ? "판매 목록에서 비슷한 원두를 찾았어요. 맞는 원두를 눌러 주세요."
                : name.isEmpty ? "이름을 찾지 못했어요. 읽은 문구에서 고르거나 직접 입력해 주세요."
                : "읽은 이름과 중량을 확인해 주세요."
        }
    }

    private func link(_ bean: Bean) {
        selected = bean
        name = bean.name
        brand = bean.brand
        if grams.isEmpty, let weight = bean.weight { grams = String(weight) }
    }
}

private struct BagScanner: UIViewControllerRepresentable {
    let finish: (CGImage?, Bool) -> Void

    nonisolated static func recognize(_ image: CGImage) -> [String] {
        let request = VNRecognizeTextRequest()
        request.recognitionLevel = .accurate
        request.recognitionLanguages = ["ko-KR", "en-US"]
        do {
            try VNImageRequestHandler(cgImage: image, options: [:]).perform([request])
            var seen = Set<String>()
            let pieces = (request.results ?? []).compactMap { result in
                result.topCandidates(1).first.map {
                    (text: $0.string, box: VNImageRectForNormalizedRect(result.boundingBox, image.width, image.height))
                }
            }
            return BagLabel.joinedLines(pieces)
                .filter { !$0.isEmpty && seen.insert($0).inserted }
        } catch { return [] }
    }

    func makeCoordinator() -> Coordinator { Coordinator(finish) }
    func makeUIViewController(context: Context) -> VNDocumentCameraViewController {
        let camera = VNDocumentCameraViewController()
        camera.delegate = context.coordinator
        return camera
    }
    func updateUIViewController(_ controller: VNDocumentCameraViewController, context: Context) {}

    final class Coordinator: NSObject, VNDocumentCameraViewControllerDelegate {
        let finish: (CGImage?, Bool) -> Void
        init(_ finish: @escaping (CGImage?, Bool) -> Void) { self.finish = finish }
        func documentCameraViewControllerDidCancel(_ controller: VNDocumentCameraViewController) {
            finish(nil, false)
        }
        func documentCameraViewController(_ controller: VNDocumentCameraViewController, didFailWithError error: Error) {
            finish(nil, true)
        }
        func documentCameraViewController(_ controller: VNDocumentCameraViewController, didFinishWith scan: VNDocumentCameraScan) {
            let image = scan.pageCount > 0 ? scan.imageOfPage(at: 0).cgImage : nil
            finish(image, image == nil)
        }
    }
}
