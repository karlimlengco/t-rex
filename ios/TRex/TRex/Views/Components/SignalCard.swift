import SwiftUI

struct SignalCard: View {
    let result: PairScanResult

    var signal: Signal { result.signal! }

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            // Header
            HStack {
                Text(result.pair.display)
                    .font(.title3).bold()

                Text(signal.direction.rawValue)
                    .font(.caption).bold()
                    .padding(.horizontal, 8).padding(.vertical, 3)
                    .background(directionColor.opacity(0.2))
                    .foregroundStyle(directionColor)
                    .clipShape(Capsule())

                Spacer()

                Text(String(format: "%.0f%%", signal.confidence))
                    .font(.title2).bold()
                    .foregroundStyle(confidenceColor)
            }

            // Price levels
            HStack(spacing: 0) {
                LevelCell(label: "Entry", value: formatPrice(signal.entryPrice, pair: result.pair.display), color: .primary)
                LevelCell(label: "Stop", value: formatPrice(signal.stopLoss, pair: result.pair.display), color: .red)
                LevelCell(label: "TP 1:2", value: formatPrice(signal.takeProfit2r, pair: result.pair.display), color: .green)
                LevelCell(label: "TP 1:3", value: formatPrice(signal.takeProfit3r, pair: result.pair.display), color: .green)
            }

            // Indicators
            HStack(spacing: 6) {
                ForEach(result.indicators) { ind in
                    VStack(spacing: 2) {
                        Text(String(ind.name.prefix(3)))
                            .font(.system(size: 9, design: .monospaced))
                            .foregroundStyle(.secondary)
                        Text(arrow(ind.signal))
                            .font(.system(size: 11))
                            .foregroundStyle(indicatorColor(ind))
                        Text(String(format: "%.1f", ind.strength))
                            .font(.system(size: 9, design: .monospaced))
                            .foregroundStyle(.secondary)
                    }
                    .frame(maxWidth: .infinity)
                }
            }
            .padding(.top, 4)
        }
        .padding()
        .background(directionColor.opacity(0.05))
        .clipShape(RoundedRectangle(cornerRadius: 12))
        .overlay(
            RoundedRectangle(cornerRadius: 12)
                .stroke(directionColor.opacity(0.3), lineWidth: 1)
        )
    }

    private var directionColor: Color {
        signal.direction == .buy ? .green : .red
    }

    private var confidenceColor: Color {
        if signal.confidence >= 75 { return .green }
        if signal.confidence >= 65 { return .yellow }
        return .orange
    }

    private func arrow(_ sig: Direction) -> String {
        switch sig {
        case .buy: return "▲"
        case .sell: return "▼"
        case .neutral: return "—"
        }
    }

    private func indicatorColor(_ ind: IndicatorResult) -> Color {
        switch ind.signal {
        case .buy: return .green
        case .sell: return .red
        case .neutral: return .gray
        }
    }
}

struct LevelCell: View {
    let label: String
    let value: String
    let color: Color

    var body: some View {
        VStack(spacing: 2) {
            Text(label)
                .font(.caption2)
                .foregroundStyle(.secondary)
            Text(value)
                .font(.system(.caption, design: .monospaced))
                .foregroundStyle(color)
        }
        .frame(maxWidth: .infinity)
    }
}
