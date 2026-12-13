import SwiftUI
import SwiftData

@main
struct MyServeCoachApp: App {
    let container: ModelContainer

    init() {
        DisplayFont.register()
        ThemeAppearance.apply()
        do {
            container = try ModelContainer(for: ServeSession.self, GoalSession.self)
        } catch {
            fatalError("Failed to create ModelContainer: \(error)")
        }
    }

    var body: some Scene {
        WindowGroup {
            ContentView()
        }
        .modelContainer(container)
    }
}
