import SwiftUI

struct PairRow: View {
    let pair: PairScanResult

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            // Top line: pair name, price, change
            HStack {
                Text(pair.pair)
                    .font(.headline)

                Spacer()

                Text(formatPrice(pair.price, pair: pair.pair))
                    .font(.system(.body, design: .monospaced))

                Text(String(format: "%+.2f%%", pair.changePct))
                    .font(.caption).bold()
                    .foregroundStyle(pair.changePct >= 0 ? .green : .red)
            }

            // Middle line: bid/ask/spread + source
            HStack(spacing: 12) {
                Label(formatPrice(pair.bid, pair: pair.pair), systemImage: "arrow.down")
                    .font(.caption)
                    .foregroundStyle(.secondary)

                Label(formatPrice(pair.ask, pair: pair.pair), systemImage: "arrow.up")
                    .font(.caption)
                    .foregroundStyle(.secondary)

                Text(String(format: "%.1f pip", pair.spreadPips))
                    .font(.caption2)
                    .foregroundStyle(.tertiary)

                Spacer()

                Text(sourceLabel)
                    .font(.caption2)
                    .foregroundStyle(.tertiary)
            }

            // Bottom line: bias + indicator dots
            HStack(spacing: 4) {
                BiasLabel(bias: pair.bias)

                Text("\(pair.buyCount)/\(pair.sellCount)")
                    .font(.caption2)
                    .foregroundStyle(.secondary)

                Spacer()

                ForEach(pair.indicators) { ind in
                    IndicatorBadge(indicator: ind)
                }
            }
        }
        .padding(.vertical, 4)
    }

    private var sourceLabel: String {
        switch pair.dataSource {
        case "twelvedata": return "TD"
        case "yahoo": return "YF"
        default: return "TD"
        }
    }
}

struct BiasLabel: View {
    let bias: String

    var body: some View {
        Text(bias)
            .font(.caption).bold()
            .padding(.horizontal, 6)
            .padding(.vertical, 2)
            .background(biasColor.opacity(0.2))
            .foregroundStyle(biasColor)
            .clipShape(Capsule())
    }

    private var biasColor: Color {
        switch bias {
        case "BUY": return .green
        case "SELL": return .red
        default: return .gray
        }
    }
}

func formatPrice(_ value: Double, pair: String) -> String {
    if value == 0 { return "--" }
    if pair.contains("JPY") { return String(format: "%.3f", value) }
    if pair.contains("BTC") { return String(format: "%.2f", value) }
    return String(format: "%.5f", value)
}
