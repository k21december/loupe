import SwiftUI
import MWDATCore

@main
struct LoupeApp: App {
    @State private var pairing: PairLink?

    init() {
        do {
            try Wearables.configure()
            print("[App] DAT SDK configured")
        } catch {
            print("[App] DAT SDK configuration failed: \(error)")
        }
    }

    var body: some Scene {
        WindowGroup {
            ContentView()
                .preferredColorScheme(.dark)
                .alert("Pair with this Mac?", isPresented: Binding(get: { pairing != nil },
                                                                   set: { if !$0 { pairing = nil } }),
                       presenting: pairing) { link in
                    Button("Pair") { link.apply(to: SessionViewModel.shared) }
                    Button("Cancel", role: .cancel) {}
                } message: { link in
                    Text("Loupe will send what it hears and sees to \(link.host). Only pair with a code your own Mac is showing.")
                }
                .onOpenURL { url in
                    if let link = PairLink(url) {
                        pairing = link
                        return
                    }

                    // Handle Meta AI callback after registration/permission
                    guard let components = URLComponents(url: url, resolvingAgainstBaseURL: false),
                          components.queryItems?.contains(where: { $0.name == "metaWearablesAction" }) == true
                    else {
                        return // Not a DAT SDK callback
                    }

                    print("[App] Received DAT SDK callback (\(url.host ?? "action"))")
                    Task {
                        do {
                            _ = try await Wearables.shared.handleUrl(url)
                            print("[App] DAT SDK URL handled successfully")
                        } catch {
                            print("[App] DAT SDK URL error: \(error)")
                        }
                    }
                }
        }
    }
}
