import SwiftUI

struct IndicatorBadge: View {
    let indicator: IndicatorData

    var body: some View {
        Text(String(indicator.name.prefix(3)))
            .font(.system(size: 9, weight: .medium, design: .monospaced))
            .foregroundStyle(color)
    }

    private var color: Color {
        if !indicator.available { return .gray.opacity(0.4) }
        switch indicator.signal {
        case "BUY": return .green
        case "SELL": return .red
        default: return .gray
        }
    }
}
