import SwiftUI

struct SignalHistoryTab: View {
    @EnvironmentObject var vm: TRexViewModel
    @State private var showOutcomeSheet = false
    @State private var selectedSignalId: String?

    var body: some View {
        NavigationStack {
            VStack(spacing: 0) {
                // Stats bar
                if let s = vm.stats, s.total > 0 {
                    HStack(spacing: 16) {
                        StatBadge(label: "Trades", value: "\(s.total)")
                        StatBadge(label: "Wins", value: "\(s.wins)", color: .green)
                        StatBadge(label: "Losses", value: "\(s.losses)", color: .red)
                        StatBadge(label: "Rate", value: String(format: "%.0f%%", s.winRate), color: s.winRate >= 50 ? .green : .orange)
                        StatBadge(label: "Pending", value: "\(s.pending)")
                    }
                    .padding(.horizontal)
                    .padding(.vertical, 8)
                    .background(.ultraThinMaterial)
                }

                // History list
                List {
                    ForEach(vm.historyEntries) { entry in
                        HistoryRow(entry: entry) {
                            selectedSignalId = entry.id
                            showOutcomeSheet = true
                        }
                    }
                }
                .listStyle(.plain)
                .overlay {
                    if vm.historyEntries.isEmpty && !vm.isLoadingHistory {
                        ContentUnavailableView(
                            "No History",
                            systemImage: "clock",
                            description: Text("Run scans to generate signal history.")
                        )
                    }
                }
            }
            .navigationTitle("History")
            .toolbar {
                ToolbarItem(placement: .topBarTrailing) {
                    Button { Task { await vm.loadHistory() } } label: {
                        Label("Refresh", systemImage: "arrow.clockwise")
                    }
                }
            }
            .refreshable {
                await vm.loadHistory()
            }
            .task {
                await vm.loadHistory()
            }
            .sheet(isPresented: $showOutcomeSheet) {
                if let id = selectedSignalId {
                    OutcomeSheet(signalId: id)
                }
            }
        }
    }
}

// MARK: - History Row

struct HistoryRow: View {
    let entry: HistoryEntry
    let onRecordTap: () -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            HStack {
                Text(entry.pair)
                    .font(.headline)

                Text(entry.direction)
                    .font(.caption).bold()
                    .foregroundStyle(entry.direction == "BUY" ? .green : .red)

                Text(String(format: "%.0f%%", entry.confidence))
                    .font(.caption)
                    .foregroundStyle(.secondary)

                Spacer()

                outcomeLabel
            }

            HStack(spacing: 12) {
                Text("Entry: \(formatPrice(entry.entryPrice, pair: entry.pair))")
                    .font(.caption).foregroundStyle(.secondary)
                Text("SL: \(formatPrice(entry.stopLoss, pair: entry.pair))")
                    .font(.caption).foregroundStyle(.red)
            }

            HStack {
                Text(formatTimestamp(entry.timestamp))
                    .font(.caption2)
                    .foregroundStyle(.tertiary)

                Text(entry.timeframe)
                    .font(.caption2)
                    .foregroundStyle(.tertiary)

                Spacer()

                if entry.outcome == nil {
                    Button("Record", action: onRecordTap)
                        .font(.caption)
                        .buttonStyle(.bordered)
                        .controlSize(.mini)
                }
            }
        }
        .padding(.vertical, 2)
    }

    @ViewBuilder
    private var outcomeLabel: some View {
        let text = entry.outcome ?? "PENDING"
        Text(text)
            .font(.caption).bold()
            .padding(.horizontal, 6).padding(.vertical, 2)
            .background(outcomeColor.opacity(0.2))
            .foregroundStyle(outcomeColor)
            .clipShape(Capsule())
    }

    private var outcomeColor: Color {
        switch entry.outcome {
        case "WIN_2R", "WIN_3R", "BREAKEVEN": return .green
        case "STOPPED_OUT": return .red
        case "EXPIRED": return .orange
        default: return .gray
        }
    }

    private func formatTimestamp(_ ts: String) -> String {
        String(ts.prefix(19)).replacingOccurrences(of: "T", with: " ")
    }
}

// MARK: - Stats Badge

struct StatBadge: View {
    let label: String
    let value: String
    var color: Color = .primary

    var body: some View {
        VStack(spacing: 1) {
            Text(value)
                .font(.system(.caption, design: .monospaced, weight: .bold))
                .foregroundStyle(color)
            Text(label)
                .font(.system(size: 9))
                .foregroundStyle(.secondary)
        }
    }
}

// MARK: - Outcome Sheet

struct OutcomeSheet: View {
    @EnvironmentObject var vm: TRexViewModel
    @Environment(\.dismiss) var dismiss
    let signalId: String

    let outcomes = [
        ("WIN_2R", "Win 1:2", Color.green),
        ("WIN_3R", "Win 1:3", Color.green),
        ("BREAKEVEN", "Breakeven", Color.orange),
        ("STOPPED_OUT", "Stopped Out", Color.red),
        ("EXPIRED", "Expired", Color.red),
    ]

    var body: some View {
        NavigationStack {
            VStack(spacing: 16) {
                Text("Signal: \(signalId)")
                    .font(.headline)
                    .padding(.top)

                ForEach(outcomes, id: \.0) { outcome, label, color in
                    Button {
                        Task {
                            await vm.recordOutcome(signalId: signalId, outcome: outcome)
                            dismiss()
                        }
                    } label: {
                        Text(label)
                            .frame(maxWidth: .infinity)
                            .padding()
                            .background(color.opacity(0.15))
                            .foregroundStyle(color)
                            .clipShape(RoundedRectangle(cornerRadius: 10))
                    }
                }

                Spacer()
            }
            .padding()
            .navigationTitle("Record Outcome")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button("Cancel") { dismiss() }
                }
            }
        }
        .presentationDetents([.medium])
    }
}
