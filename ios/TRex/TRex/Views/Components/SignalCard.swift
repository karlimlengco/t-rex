import SwiftUI

struct SignalCard: View {
    let pair: PairScanResult

    var signal: SignalData { pair.signal! }

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            // Header: pair, direction, confidence
            HStack {
                Text(pair.pair)
                    .font(.title3).bold()

                Text(signal.direction)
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
                LevelCell(label: "Entry", value: formatPrice(signal.entryPrice, pair: pair.pair), color: .primary)
                LevelCell(label: "Stop", value: formatPrice(signal.stopLoss, pair: pair.pair), color: .red)
                LevelCell(label: "TP 1:2", value: formatPrice(signal.takeProfit2r, pair: pair.pair), color: .green)
                LevelCell(label: "TP 1:3", value: formatPrice(signal.takeProfit3r, pair: pair.pair), color: .green)
            }

            // Indicators
            HStack(spacing: 6) {
                ForEach(pair.indicators) { ind in
                    VStack(spacing: 2) {
                        Text(String(ind.name.prefix(3)))
                            .font(.system(size: 9, design: .monospaced))
                            .foregroundStyle(.secondary)
                        Text(ind.available ? arrow(ind.signal) : "n/a")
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
        signal.direction == "BUY" ? .green : .red
    }

    private var confidenceColor: Color {
        if signal.confidence >= 75 { return .green }
        if signal.confidence >= 65 { return .yellow }
        return .orange
    }

    private func arrow(_ sig: String) -> String {
        switch sig {
        case "BUY": return "▲"
        case "SELL": return "▼"
        default: return "—"
        }
    }

    private func indicatorColor(_ ind: IndicatorData) -> Color {
        guard ind.available else { return .gray }
        switch ind.signal {
        case "BUY": return .green
        case "SELL": return .red
        default: return .gray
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
