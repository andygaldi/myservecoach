import SwiftUI
import UIKit
import CoreText

/// Retro tennis look, "Grass court" palette. Every color is a day/night pair that follows the phone's appearance.
enum Theme {
    static let background = dynamic(light: 0xF3EDDA, dark: 0x0E2217)
    static let card = dynamic(light: 0xFBF7EA, dark: 0x163222)
    static let text = dynamic(light: 0x1B2A1F, dark: 0xEFE8D2)
    static let secondaryText = dynamic(light: 0x5A6656, dark: 0xA3B09F)
    static let courtLine = dynamic(light: 0xD3C9AB, dark: 0x2B4A37)
    static let primary = dynamic(light: 0x1F5135, dark: 0xDDE25A)
    static let onPrimary = dynamic(light: 0xFBF7EA, dark: 0x0E2217)
    static let ball = dynamic(light: 0xD4DA3A, dark: 0xDDE25A)
    static let scoreboard = dynamic(light: 0xE4E86A, dark: 0xDDE25A)
    static let major = dynamic(light: 0xB23A2A, dark: 0xEE7A66)
    static let minor = dynamic(light: 0xB86E0C, dark: 0xE9A93A)
    static let scoreboardPlate = dynamic(light: 0x1F5135, dark: 0x163222)
    static let scoreboardText = dynamic(light: 0xE4E86A, dark: 0xDDE25A)
    static let good = dynamic(light: 0x2E7A48, dark: 0x6CC48A)

    static func hex(_ value: UInt32) -> UIColor {
        UIColor(
            red: CGFloat((value >> 16) & 0xFF) / 255,
            green: CGFloat((value >> 8) & 0xFF) / 255,
            blue: CGFloat(value & 0xFF) / 255,
            alpha: 1
        )
    }

    static func dynamic(light: UInt32, dark: UInt32) -> Color {
        Color(uiColor: uiDynamic(light: light, dark: dark))
    }

    static func uiDynamic(light: UInt32, dark: UInt32) -> UIColor {
        UIColor { $0.userInterfaceStyle == .dark ? hex(dark) : hex(light) }
    }
}

/// Fraunces is one variable font file. Weight and the soft-corners axis are set per instance.
enum DisplayFont {
    static let family = "Fraunces"
    static let weightAxis = 0x77676874   // 'wght'
    static let softAxis = 0x534F4654     // 'SOFT'
    static let opticalSizeAxis = 0x6F70737A // 'opsz'
    static let heavyWeight: CGFloat = 800

    /// Registers the bundled font with Core Text. Safe to call more than once.
    static func register(bundle: Bundle = .main) {
        guard let url = bundle.url(forResource: "Fraunces", withExtension: "ttf") else { return }
        CTFontManagerRegisterFontsForURL(url as CFURL, .process, nil)
    }

    /// Returns nil when the font is not registered; callers fall back to the system font.
    static func uiFont(size: CGFloat, weight: CGFloat = heavyWeight) -> UIFont? {
        let axes: [Int: CGFloat] = [
            weightAxis: weight,
            softAxis: 100,
            opticalSizeAxis: min(max(size, 9), 144)
        ]
        let descriptor = UIFontDescriptor(fontAttributes: [
            .family: family,
            UIFontDescriptor.AttributeName(rawValue: "NSCTFontVariationAttribute"): axes
        ])
        let font = UIFont(descriptor: descriptor, size: size)
        return font.familyName == family ? font : nil
    }

    static func font(_ style: UIFont.TextStyle, weight: CGFloat = heavyWeight) -> Font {
        let base = UIFont.preferredFont(forTextStyle: style).pointSize
        guard let custom = uiFont(size: base, weight: weight) else {
            return .system(Font.TextStyle(style), design: .serif).weight(.heavy)
        }
        return Font(UIFontMetrics(forTextStyle: style).scaledFont(for: custom))
    }
}

private extension Font.TextStyle {
    init(_ style: UIFont.TextStyle) {
        switch style {
        case .largeTitle: self = .largeTitle
        case .title1: self = .title
        case .title2: self = .title2
        case .title3: self = .title3
        case .headline: self = .headline
        default: self = .body
        }
    }
}

extension Font {
    static let displayLargeTitle = DisplayFont.font(.largeTitle)
    static let displayTitle = DisplayFont.font(.title2)
    static let displayHeadline = DisplayFont.font(.headline)
    static let displayTitle3 = DisplayFont.font(.title3)
}

/// Double court-line border: a card with a second thin line set inside the first.
struct CourtCardStyle: ViewModifier {
    var cornerRadius: CGFloat = 14

    func body(content: Content) -> some View {
        content
            .background(Theme.card, in: RoundedRectangle(cornerRadius: cornerRadius))
            .overlay(
                RoundedRectangle(cornerRadius: cornerRadius)
                    .strokeBorder(Theme.courtLine, lineWidth: 1.5)
            )
            .overlay(
                RoundedRectangle(cornerRadius: max(cornerRadius - 4, 0))
                    .strokeBorder(Theme.courtLine, lineWidth: 1)
                    .padding(4)
            )
    }
}

extension View {
    func courtCard(cornerRadius: CGFloat = 14) -> some View {
        modifier(CourtCardStyle(cornerRadius: cornerRadius))
    }
}

/// Three thin stripes: green, ball yellow, green.
struct StripeDivider: View {
    var width: CGFloat = 112

    var body: some View {
        VStack(spacing: 3) {
            Capsule().fill(Theme.primary).frame(height: 3)
            Capsule().fill(Theme.ball).frame(height: 3)
            Capsule().fill(Theme.primary).frame(height: 3)
        }
        .frame(width: width)
        .accessibilityHidden(true)
    }
}

/// Tennis ball: yellow disc with two cream seam arcs.
struct BallEmblem: View {
    var size: CGFloat = 104

    var body: some View {
        ZStack {
            Circle().fill(Theme.ball)
            Circle().strokeBorder(Theme.text.opacity(0.25), lineWidth: 1.5)
            Seam().stroke(Color(Theme.hex(0xFBF7EA)), style: StrokeStyle(lineWidth: size * 0.05, lineCap: .round))
            Seam().stroke(Color(Theme.hex(0xFBF7EA)), style: StrokeStyle(lineWidth: size * 0.05, lineCap: .round))
                .scaleEffect(x: -1, y: 1)
        }
        .frame(width: size, height: size)
        .accessibilityHidden(true)
    }

    private struct Seam: Shape {
        func path(in rect: CGRect) -> Path {
            var path = Path()
            let w = rect.width, h = rect.height
            path.move(to: CGPoint(x: rect.minX + w * 0.2, y: rect.minY + h * 0.16))
            path.addQuadCurve(
                to: CGPoint(x: rect.minX + w * 0.2, y: rect.minY + h * 0.84),
                control: CGPoint(x: rect.minX + w * 0.42, y: rect.midY)
            )
            return path
        }
    }
}

/// Cream screen background. Lists and forms also drop their grouped-background so the cream shows through.
struct ThemedScreenStyle: ViewModifier {
    func body(content: Content) -> some View {
        content
            .scrollContentBackground(.hidden)
            .background(Theme.background.ignoresSafeArea())
    }
}

/// Scoreboard panel: a dark green plate with ball-yellow digits, for counts.
struct ScoreboardStyle: ViewModifier {
    func body(content: Content) -> some View {
        content
            .foregroundStyle(Theme.scoreboardText)
            .padding(.horizontal, 12)
            .padding(.vertical, 8)
            .background(Theme.scoreboardPlate, in: RoundedRectangle(cornerRadius: 10))
    }
}

extension View {
    func themedScreen() -> some View { modifier(ThemedScreenStyle()) }
    func scoreboard() -> some View { modifier(ScoreboardStyle()) }
    /// List rows sit on a court-line card color with court-line separators.
    func themedRow() -> some View {
        listRowBackground(Theme.card).listRowSeparatorTint(Theme.courtLine)
    }
}

/// Native segmented controls and tab bar cannot take SwiftUI colors, so they are themed once at launch.
enum ThemeAppearance {
    static func apply() {
        let primary = Theme.uiDynamic(light: 0x1F5135, dark: 0xDDE25A)
        let onPrimary = Theme.uiDynamic(light: 0xFBF7EA, dark: 0x0E2217)
        let text = Theme.uiDynamic(light: 0x1B2A1F, dark: 0xEFE8D2)
        let card = Theme.uiDynamic(light: 0xFBF7EA, dark: 0x163222)
        let background = Theme.uiDynamic(light: 0xF3EDDA, dark: 0x0E2217)

        let segmented = UISegmentedControl.appearance()
        segmented.selectedSegmentTintColor = primary
        segmented.backgroundColor = card
        segmented.setTitleTextAttributes([.foregroundColor: onPrimary], for: .selected)
        segmented.setTitleTextAttributes([.foregroundColor: text], for: .normal)

        let tab = UITabBarAppearance()
        tab.configureWithOpaqueBackground()
        tab.backgroundColor = card
        tab.shadowColor = Theme.uiDynamic(light: 0xD3C9AB, dark: 0x2B4A37)
        UITabBar.appearance().standardAppearance = tab
        UITabBar.appearance().scrollEdgeAppearance = tab
        UITabBar.appearance().tintColor = primary

        let nav = UINavigationBarAppearance()
        nav.configureWithTransparentBackground()
        nav.backgroundColor = background
        if let title = DisplayFont.uiFont(size: 17) {
            nav.titleTextAttributes = [.font: title, .foregroundColor: text]
        }
        UINavigationBar.appearance().standardAppearance = nav
        UINavigationBar.appearance().scrollEdgeAppearance = nav
    }
}
