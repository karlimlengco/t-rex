import SwiftUI

struct IndicatorBadge: View {
    let indicator: IndicatorResult

    var body: some View {
        Text(String(indicator.name.prefix(3)))
            .font(.system(size: 9, weight: .medium, design: .monospaced))
            .foregroundStyle(color)
    }

    private var color: Color {
        switch indicator.signal {
        case .buy: return .green
        case .sell: return .red
        case .neutral: return .gray
        }
    }
}
