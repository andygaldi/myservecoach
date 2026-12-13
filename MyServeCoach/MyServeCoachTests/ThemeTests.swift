import Testing
import UIKit
@testable import MyServeCoach

@Suite("Retro tennis theme")
struct ThemeTests {

    private func luminance(_ color: UIColor) -> Double {
        var r: CGFloat = 0, g: CGFloat = 0, b: CGFloat = 0, a: CGFloat = 0
        color.getRed(&r, green: &g, blue: &b, alpha: &a)
        func channel(_ c: CGFloat) -> Double {
            let v = Double(c)
            return v <= 0.03928 ? v / 12.92 : pow((v + 0.055) / 1.055, 2.4)
        }
        return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b)
    }

    private func contrast(_ a: UInt32, _ b: UInt32) -> Double {
        let la = luminance(Theme.hex(a)), lb = luminance(Theme.hex(b))
        return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)
    }

    @Test("MYSE-32 approved plan: text on the day and night backgrounds and cards reads at 4.5:1 or better")
    func textContrast() {
        #expect(contrast(0x1B2A1F, 0xF3EDDA) >= 4.5)
        #expect(contrast(0x1B2A1F, 0xFBF7EA) >= 4.5)
        #expect(contrast(0x5A6656, 0xFBF7EA) >= 4.5)
        #expect(contrast(0xEFE8D2, 0x0E2217) >= 4.5)
        #expect(contrast(0xA3B09F, 0x163222) >= 4.5)
        #expect(contrast(0xFBF7EA, 0x1F5135) >= 4.5)
        #expect(contrast(0x0E2217, 0xDDE25A) >= 4.5)
    }

    @Test("MYSE-32 approved plan: the display font is Fraunces once registered")
    func fraunces() throws {
        DisplayFont.register()
        let font = try #require(DisplayFont.uiFont(size: 34))
        #expect(font.familyName == "Fraunces")
        #expect(font.pointSize == 34)
    }

    @Test("MYSE-32 approved plan: severity colors and scoreboard digits stay readable on their surfaces")
    func severityAndScoreboardContrast() {
        // major / minor / good on the card, day then night (plan floor for severity dots is 3.7:1).
        #expect(contrast(0xB23A2A, 0xFBF7EA) >= 3.7)
        #expect(contrast(0xB86E0C, 0xFBF7EA) >= 3.7)
        #expect(contrast(0x2E7A48, 0xFBF7EA) >= 3.7)
        #expect(contrast(0xEE7A66, 0x163222) >= 3.7)
        #expect(contrast(0xE9A93A, 0x163222) >= 3.7)
        #expect(contrast(0x6CC48A, 0x163222) >= 3.7)
        #expect(contrast(0xE4E86A, 0x1F5135) >= 4.5)
        #expect(contrast(0xDDE25A, 0x163222) >= 4.5)
    }
}
