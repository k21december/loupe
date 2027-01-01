import AppIntents

/// "Start Loupe": connect to Claude and the glasses without opening the app.
/// Runs from Shortcuts, the Action Button or Control Center (via a shortcut).
struct StartLoupeIntent: AppIntent, ForegroundContinuableIntent {
    static var title: LocalizedStringResource = "Start Loupe"
    static var description = IntentDescription("Connect the glasses and start Friday mode.")
    static var openAppWhenRun = false

    @MainActor
    func perform() async throws -> some IntentResult & ProvidesDialog {
        let session = SessionViewModel.shared
        if !session.isConnected {
            await session.connect()
        }
        // connect() only opens the socket; wait up to 8 s for the Mac to answer.
        // Once it does, the app starts the glasses and the mic by itself.
        for _ in 0..<32 where !session.isConnected {
            try await Task.sleep(nanoseconds: 250_000_000)
        }
        guard session.isConnected else {
            return .result(dialog: "Loupe could not reach the Mac.")
        }
        for _ in 0..<32 where !session.speechManager.isListening {
            try await Task.sleep(nanoseconds: 250_000_000)
        }
        guard session.speechManager.isListening else {
            // iOS can refuse to start the microphone from the background.
            throw needsToContinueInForegroundError("Open Loupe to finish starting.")
        }
        return .result(dialog: "Loupe is on.")
    }
}

struct LoupeShortcuts: AppShortcutsProvider {
    static var appShortcuts: [AppShortcut] {
        AppShortcut(
            intent: StartLoupeIntent(),
            phrases: ["Start \(.applicationName)"],
            shortTitle: "Start Loupe",
            systemImageName: "eyeglasses"
        )
    }
}
