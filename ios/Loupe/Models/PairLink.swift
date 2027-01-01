import Foundation

/// claudevision://pair?host=…&port=…&token=…&away=… from the QR code `friday.pair` shows on the Mac.
struct PairLink {
    let host: String
    let port: Int
    let token: String
    let away: String

    init?(_ url: URL) {
        guard url.scheme == "claudevision", url.host == "pair",
              let items = URLComponents(url: url, resolvingAgainstBaseURL: false)?.queryItems else { return nil }
        func value(_ name: String) -> String { items.first { $0.name == name }?.value ?? "" }
        let host = value("host")
        let away = value("away")
        let token = value("token")
        guard Self.isPrivate(host), away.isEmpty || Self.isPrivate(away), !token.isEmpty,
              let port = Int(value("port")), (1...65535).contains(port) else { return nil }
        self.host = host
        self.port = port
        self.token = token
        self.away = away
    }

    /// Home-network and Tailscale addresses only, so a stranger's code can't point the app at the internet.
    static func isPrivate(_ host: String) -> Bool {
        let parts = host.split(separator: ".", omittingEmptySubsequences: false).compactMap { UInt8($0) }
        guard parts.count == 4, host.split(separator: ".", omittingEmptySubsequences: false).count == 4 else {
            return false
        }
        switch (parts[0], parts[1]) {
        case (10, _), (192, 168), (172, 16...31), (100, 64...127): return true
        default: return false
        }
    }

    @MainActor
    func apply(to session: SessionViewModel) {
        session.disconnect()
        var config = session.config
        config.gatewayHost = host
        config.gatewayPort = port
        config.channelToken = token
        config.awayHost = away
        session.config = config // saves and updates the connection settings
        Task { await session.connect() }
    }
}
