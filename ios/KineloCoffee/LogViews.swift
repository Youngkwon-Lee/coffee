import SwiftUI

struct LogEntryView: View {
    @Environment(CoffeeStore.self) private var store
    @Environment(\.dismiss) private var dismiss
    @State private var log: CoffeeLog
    @State private var bean: Bean?
    let onSave: (CoffeeLog) -> Void

    init(bean: Bean?, onSave: @escaping (CoffeeLog) -> Void) {
        _log = State(initialValue: CoffeeLog(bean: bean))
        _bean = State(initialValue: bean)
        self.onSave = onSave
    }

    private var canSave: Bool { !log.name.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty }

    var body: some View {
        NavigationStack {
            Form {
                Section("원두") {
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
                Section("평가") {
                    RatingPicker(rating: $log.rating)
                    Picker("추출 방법", selection: $log.brew) {
                        ForEach(BrewMethod.allCases) { Text($0.rawValue).tag($0) }
                    }
                    DatePicker("마신 날", selection: $log.date, in: ...Date.now, displayedComponents: .date)
                }
                Section {
                    TextField("향미나 느낌 (예: 산미가 밝고 깔끔함)", text: $log.note, axis: .vertical)
                        .lineLimit(2...5)
                } header: {
                    Text("메모")
                } footer: {
                    Text("기록은 이 iPhone에만 저장되고, 추천에만 쓰여요.")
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
                HStack(spacing: 12) {
                    BeanThumbnail(url: bean.image, size: 44)
                    VStack(alignment: .leading, spacing: 2) {
                        Text(bean.brand).font(.caption).foregroundStyle(Palette.gold)
                        Text(bean.name).font(.subheadline).foregroundStyle(.primary).lineLimit(2)
                    }
                }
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

struct LogListView: View {
    @Environment(CoffeeStore.self) private var store
    @State private var request: LogRequest?

    var body: some View {
        NavigationStack {
            List {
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
            .toolbar {
                ToolbarItem(placement: .topBarTrailing) {
                    Button { request = LogRequest(beanID: nil) } label: { Label("기록 추가", systemImage: "plus") }
                }
            }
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
                Text([log.brand, log.brew.rawValue].compactMap { $0 }.joined(separator: " · "))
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
                if !log.note.isEmpty {
                    Text(log.note).font(.caption).foregroundStyle(.secondary).lineLimit(2)
                }
            }
        }
        .padding(.vertical, 4)
        .listRowBackground(Palette.surface)
    }
}
