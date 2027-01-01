import SwiftUI
import CoreText

// The look, shared with the dashboard (friday/dashboard/static/tokens.css) and the concept video.
// evals/test_look.py fails if the colors drift apart.

extension Color {
    init(hex: UInt32) {
        self.init(.sRGB, red: Double((hex >> 16) & 0xFF) / 255, green: Double((hex >> 8) & 0xFF) / 255,
                  blue: Double(hex & 0xFF) / 255, opacity: 1)
    }

    static let loupeBg = Color(hex: 0x0A0A0A)
    static let loupePanel = Color(hex: 0x121110)
    static let loupeAmber = Color(hex: 0xFFB000)
    static let loupeInk = Color(hex: 0xECE7DC)
    static let loupeMuted = Color(hex: 0xA29C91)
    static let loupeLine = Color(hex: 0x2B2824)
    static let loupeWarm = Color(hex: 0x1D1607)
    static let loupeFail = Color(hex: 0xEC6A5E)
}

// Fonts are copied from the dashboard by project.yml. If one is missing, iOS falls back to the system font.
extension Font {
    /// Fraunces: the name, headings, what is said.
    static func loupeSerif(_ size: CGFloat, weight: CGFloat = 500) -> Font {
        variable("Fraunces-9ptBlack", size, [0x77676874: weight, 0x6F70737A: min(max(size, 9), 144)])
    }

    /// IBM Plex Sans: everything else.
    static func loupeSans(_ size: CGFloat, weight: CGFloat = 400) -> Font {
        variable("IBMPlexSans-Regular", size, [0x77676874: weight])
    }

    /// IBM Plex Mono: numbers, states, small labels.
    static func loupeMono(_ size: CGFloat, bold: Bool = false) -> Font {
        .custom(bold ? "IBMPlexMono-SemiBold" : "IBMPlexMono-Regular", size: size)
    }

    // Axis tags are four-letter codes: 0x77676874 is "wght", 0x6F70737A is "opsz".
    private static func variable(_ name: String, _ size: CGFloat, _ axes: [Int: CGFloat]) -> Font {
        let key = UIFontDescriptor.AttributeName(rawValue: kCTFontVariationAttribute as String)
        let font = UIFont(descriptor: UIFontDescriptor(fontAttributes: [.name: name, key: axes]), size: size)
        return Font(UIFontMetrics.default.scaledFont(for: font))
    }
}

/// The mark: a jeweler's loupe with an amber lens. The ring draws itself in once.
struct LoupeMark: View {
    var size: CGFloat = 96
    @State private var drawn = false
    @Environment(\.accessibilityReduceMotion) private var reduceMotion

    var body: some View {
        let unit = size / 200
        ZStack(alignment: .topLeading) {
            Circle()
                .fill(RadialGradient(colors: [Color(hex: 0xFFD98A), .loupeAmber, Color(hex: 0x5A3D00)],
                                     center: UnitPoint(x: 0.4, y: 0.35), startRadius: 0, endRadius: 73 * unit))
                .frame(width: 104 * unit, height: 104 * unit)
                .offset(x: 36 * unit, y: 36 * unit)
                .opacity(drawn ? 1 : 0)
            Circle()
                .trim(from: 0, to: drawn ? 1 : 0)
                .stroke(Color.loupeInk, lineWidth: 9 * unit)
                .rotationEffect(.degrees(45))
                .frame(width: 136 * unit, height: 136 * unit)
                .offset(x: 20 * unit, y: 20 * unit)
            Path { path in
                path.move(to: CGPoint(x: 136 * unit, y: 136 * unit))
                path.addLine(to: CGPoint(x: 178 * unit, y: 178 * unit))
            }
            .stroke(Color.loupeInk, style: StrokeStyle(lineWidth: 14 * unit, lineCap: .round))
            .opacity(drawn ? 1 : 0)
        }
        .frame(width: size, height: size)
        .accessibilityHidden(true)
        .onAppear {
            withAnimation(reduceMotion ? nil : .easeInOut(duration: 0.9)) { drawn = true }
        }
    }
}

/// The ring that spreads from the mic button while it listens.
struct PulseRing: View {
    @State private var out = false
    @Environment(\.accessibilityReduceMotion) private var reduceMotion

    var body: some View {
        Circle()
            .stroke(Color.loupeAmber.opacity(0.6), lineWidth: 2)
            .scaleEffect(out ? 1.35 : 1)
            .opacity(out ? 0 : 1)
            .onAppear {
                guard !reduceMotion else { return }
                withAnimation(.easeOut(duration: 1.4).repeatForever(autoreverses: false)) { out = true }
            }
    }
}

extension View {
    /// A status pill: dark, one thin line, amber when live.
    func loupePill(live: Bool = false) -> some View {
        self
            .padding(.horizontal, 12)
            .padding(.vertical, 8)
            .background(Color.loupeBg.opacity(0.78), in: Capsule())
            .overlay(Capsule().strokeBorder(live ? Color.loupeAmber : Color.loupeLine, lineWidth: 1))
    }
}
