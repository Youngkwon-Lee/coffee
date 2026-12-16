import BackgroundTasks
import Foundation
import UserNotifications

/// A change in a saved bean worth telling the user about.
enum BeanChange: Equatable {
    case priceDrop(Bean, from: Int)
    case relisted(Bean)

    var bean: Bean {
        switch self {
        case .priceDrop(let bean, _), .relisted(let bean): bean
        }
    }
}

/// Local alerts for saved beans: no account, no server push. The app checks the public catalog
/// when iOS gives it background time and notifies on this device only.
enum BeanAlerts {
    static let refreshTaskID = "kr.co.kinelo.coffee.refresh"
    static let enabledKey = "coffee.alerts.enabled"

    static var isEnabled: Bool { UserDefaults.standard.bool(forKey: enabledKey) }

    /// Compares each saved bean's stored snapshot with the newly loaded catalog.
    /// `previouslyListed` is nil when there was no earlier catalog, so nothing counts as relisted.
    static func changes(saved: [Bean], current: [String: Bean], previouslyListed: Set<String>?) -> [BeanChange] {
        saved.compactMap { old in
            guard let now = current[old.id] else { return nil }
            if let previouslyListed, !previouslyListed.contains(old.id) { return .relisted(now) }
            if now.price < old.price { return .priceDrop(now, from: old.price) }
            return nil
        }
    }

    static func content(for change: BeanChange) -> UNMutableNotificationContent {
        let content = UNMutableNotificationContent()
        let bean = change.bean
        switch change {
        case .priceDrop(_, let from):
            content.title = "보관한 원두 가격이 내려갔어요"
            content.body = "\(bean.brand) \(bean.name) · ₩\(from.formatted()) → ₩\(bean.price.formatted())"
        case .relisted:
            content.title = "보관한 원두를 다시 판매해요"
            content.body = "\(bean.brand) \(bean.name) · ₩\(bean.price.formatted())"
        }
        content.sound = .default
        content.threadIdentifier = "saved-beans"
        return content
    }

    static func requestPermission() async -> Bool {
        (try? await UNUserNotificationCenter.current().requestAuthorization(options: [.alert, .sound])) ?? false
    }

    static func notify(_ changes: [BeanChange]) async {
        guard isEnabled, !changes.isEmpty, await canNotify() else { return }
        let center = UNUserNotificationCenter.current()
        // Up to five alerts; past that, four alerts and one summary, so no change goes unmentioned
        // (snapshots are already updated, so a dropped change would never be detected again).
        let shown = changes.count > maxAlerts ? Array(changes.prefix(maxAlerts - 1)) : changes
        for change in shown {
            let id = "bean-\(change.bean.id)-\(change.bean.price)"
            try? await center.add(UNNotificationRequest(identifier: id, content: content(for: change), trigger: nil))
        }
        let rest = changes.dropFirst(shown.count)
        guard !rest.isEmpty else { return }
        let summary = summaryContent(for: Array(rest))
        try? await center.add(UNNotificationRequest(identifier: "bean-summary-\(UUID().uuidString)",
                                                    content: summary, trigger: nil))
    }

    static func notifyMatches(_ beans: [Bean]) async -> Bool {
        guard let first = beans.first, await canNotify(), isEnabled else { return false }
        let content = UNMutableNotificationContent()
        content.title = "추적 조건에 맞는 원두가 \(beans.count)개 나왔어요"
        let extra = beans.count > 1 ? " 외 \(beans.count - 1)개" : ""
        content.body = "\(first.brand) \(first.name) · ₩\(first.price.formatted())\(extra) · 홈에서 ‘추적 목록’을 확인하세요."
        content.sound = .default
        content.threadIdentifier = "coffee-watches"
        do {
            try await UNUserNotificationCenter.current().add(
                UNNotificationRequest(identifier: "watch-\(UUID())", content: content, trigger: nil))
            return true
        } catch { return false }
    }

    static let maxAlerts = 5

    static func summaryContent(for changes: [BeanChange]) -> UNMutableNotificationContent {
        let content = UNMutableNotificationContent()
        let names = changes.prefix(2).map { "\($0.bean.brand) \($0.bean.name)" }.joined(separator: ", ")
        let extra = changes.count > 2 ? " 외 \(changes.count - 2)개" : ""
        content.title = "보관한 원두 \(changes.count)개에 변동이 있어요"
        content.body = "\(names)\(extra). 보관함에서 확인해 보세요."
        content.sound = .default
        content.threadIdentifier = "saved-beans"
        return content
    }

    /// Shows what an alert looks like, a few seconds from now, using a saved bean.
    static func sendSample(for bean: Bean) async {
        guard await canNotify() else { return }
        let sample = Bean(id: bean.id, name: bean.name, brand: bean.brand,
                          price: Int((Double(bean.price) * 0.9 / 100).rounded()) * 100,
                          weight: bean.weight, origin: bean.origin, process: bean.process,
                          link: bean.link, updated: bean.updated)
        let content = content(for: .priceDrop(sample, from: bean.price))
        content.title = "알림 예시 · " + content.title
        let trigger = UNTimeIntervalNotificationTrigger(timeInterval: 3, repeats: false)
        try? await UNUserNotificationCenter.current()
            .add(UNNotificationRequest(identifier: "sample", content: content, trigger: trigger))
    }

    /// Asks iOS for background time to check the catalog again. iOS decides when it runs.
    static func scheduleRefresh() {
        guard isEnabled else { return }
        let request = BGAppRefreshTaskRequest(identifier: refreshTaskID)
        request.earliestBeginDate = Date(timeIntervalSinceNow: 4 * 60 * 60)
        try? BGTaskScheduler.shared.submit(request)
    }

    private static func canNotify() async -> Bool {
        let status = await UNUserNotificationCenter.current().notificationSettings().authorizationStatus
        return status == .authorized || status == .provisional
    }
}

/// Shows alerts as banners while the app is open, too.
final class NotificationPresenter: NSObject, UNUserNotificationCenterDelegate {
    func userNotificationCenter(_ center: UNUserNotificationCenter,
                                willPresent notification: UNNotification) async -> UNNotificationPresentationOptions {
        [.banner, .list, .sound]
    }
}
