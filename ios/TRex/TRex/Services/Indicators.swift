import Foundation

// MARK: - Indicator Calculations

enum Indicators {

    // MARK: - RSI

    static func rsi(_ bars: [OHLCVBar], period: Int = 14) -> IndicatorResult {
        let closes = bars.map(\.close)
        guard closes.count >= period + 1 else {
            return IndicatorResult(name: "rsi", signal: .neutral, strength: 0, value: [:])
        }

        var gains: [Double] = []
        var losses: [Double] = []
        for i in 1..<closes.count {
            let delta = closes[i] - closes[i - 1]
            gains.append(delta > 0 ? delta : 0)
            losses.append(delta < 0 ? -delta : 0)
        }

        // Wilder's smoothing (EWM with alpha = 1/period)
        let alpha = 1.0 / Double(period)
        let avgGains = ewm(gains, alpha: alpha, minPeriods: period)
        let avgLosses = ewm(losses, alpha: alpha, minPeriods: period)

        guard let lastGain = avgGains.last, let lastLoss = avgLosses.last else {
            return IndicatorResult(name: "rsi", signal: .neutral, strength: 0, value: [:])
        }

        let rs = lastLoss > 0 ? lastGain / lastLoss : 100
        let currentRSI = 100 - (100 / (1 + rs))

        let prevIdx = avgGains.count - 2
        let prevRSI: Double
        if prevIdx >= 0 {
            let prs = avgLosses[prevIdx] > 0 ? avgGains[prevIdx] / avgLosses[prevIdx] : 100
            prevRSI = 100 - (100 / (1 + prs))
        } else {
            prevRSI = currentRSI
        }

        var signal = Direction.neutral
        var strength = 0.0

        if currentRSI < 30 {
            signal = .buy; strength = min(1.0, (30 - currentRSI) / 20)
        } else if prevRSI < 30 && currentRSI >= 30 {
            signal = .buy; strength = 0.7
        } else if currentRSI > 70 {
            signal = .sell; strength = min(1.0, (currentRSI - 70) / 20)
        } else if prevRSI > 70 && currentRSI <= 70 {
            signal = .sell; strength = 0.7
        } else if currentRSI < 45 {
            signal = .buy; strength = 0.3 + (45 - currentRSI) * 0.02
        } else if currentRSI > 55 {
            signal = .sell; strength = 0.3 + (currentRSI - 55) * 0.02
        }

        return IndicatorResult(name: "rsi", signal: signal, strength: strength,
                               value: ["rsi": currentRSI])
    }

    // MARK: - MACD

    static func macd(_ bars: [OHLCVBar], fast: Int = 12, slow: Int = 26, sig: Int = 9) -> IndicatorResult {
        let closes = bars.map(\.close)
        guard closes.count >= slow + sig else {
            return IndicatorResult(name: "macd", signal: .neutral, strength: 0, value: [:])
        }

        let emaFast = emaSpan(closes, span: fast)
        let emaSlow = emaSpan(closes, span: slow)
        let macdLine = zip(emaFast, emaSlow).map { $0 - $1 }
        let signalLine = emaSpan(macdLine, span: sig)

        guard macdLine.count == signalLine.count else {
            return IndicatorResult(name: "macd", signal: .neutral, strength: 0, value: [:])
        }

        let histogram = zip(macdLine, signalLine).map { $0 - $1 }
        guard histogram.count >= 2 else {
            return IndicatorResult(name: "macd", signal: .neutral, strength: 0, value: [:])
        }

        let currHist = histogram.last!
        let prevHist = histogram[histogram.count - 2]

        let tail = Array(histogram.suffix(50))
        let histRange = tail.map { abs($0) }.max() ?? 1
        let normStrength = histRange > 0 ? min(1.0, abs(currHist) / histRange) : 0

        var signal = Direction.neutral
        var strength = 0.0

        if prevHist <= 0 && currHist > 0 {
            signal = .buy; strength = max(0.6, normStrength)
        } else if prevHist >= 0 && currHist < 0 {
            signal = .sell; strength = max(0.6, normStrength)
        } else if currHist > 0 && currHist > prevHist {
            signal = .buy; strength = max(0.5, normStrength * 0.9)
        } else if currHist < 0 && currHist < prevHist {
            signal = .sell; strength = max(0.5, normStrength * 0.9)
        } else if currHist > 0 {
            signal = .buy; strength = max(0.3, normStrength * 0.5)
        } else if currHist < 0 {
            signal = .sell; strength = max(0.3, normStrength * 0.5)
        }

        return IndicatorResult(name: "macd", signal: signal, strength: strength,
                               value: ["histogram": currHist])
    }

    // MARK: - Bollinger Bands

    static func bollinger(_ bars: [OHLCVBar], period: Int = 20, stdDev: Double = 2.0) -> IndicatorResult {
        let closes = bars.map(\.close)
        guard closes.count >= period + 1 else {
            return IndicatorResult(name: "bollinger", signal: .neutral, strength: 0, value: [:])
        }

        let tail = Array(closes.suffix(period))
        let sma = tail.reduce(0, +) / Double(period)
        let variance = tail.map { pow($0 - sma, 2) }.reduce(0, +) / Double(period)
        let std = sqrt(variance)

        let upper = sma + std * stdDev
        let lower = sma - std * stdDev
        let bandRange = upper - lower

        let currClose = closes.last!
        let prevClose = closes[closes.count - 2]

        let pctB = bandRange > 0 ? (currClose - lower) / bandRange : 0.5

        // Previous bands (approximate with same sma/std for simplicity)
        let prevTail = Array(closes.suffix(period + 1).prefix(period))
        let prevSma = prevTail.reduce(0, +) / Double(period)
        let prevVar = prevTail.map { pow($0 - prevSma, 2) }.reduce(0, +) / Double(period)
        let prevStd = sqrt(prevVar)
        let prevUpper = prevSma + prevStd * stdDev
        let prevLower = prevSma - prevStd * stdDev

        var signal = Direction.neutral
        var strength = 0.0

        if currClose <= lower {
            signal = .buy
            strength = bandRange > 0 ? min(1.0, 0.7 + (lower - currClose) / (bandRange * 0.1)) : 0.7
        } else if prevClose <= prevLower && currClose > lower {
            signal = .buy; strength = 0.8
        } else if currClose >= upper {
            signal = .sell
            strength = bandRange > 0 ? min(1.0, 0.7 + (currClose - upper) / (bandRange * 0.1)) : 0.7
        } else if prevClose >= prevUpper && currClose < upper {
            signal = .sell; strength = 0.8
        } else if pctB < 0.3 {
            signal = .buy; strength = 0.3
        } else if pctB > 0.7 {
            signal = .sell; strength = 0.3
        }

        return IndicatorResult(name: "bollinger", signal: signal, strength: strength,
                               value: ["upper": upper, "lower": lower, "pct_b": pctB])
    }

    // MARK: - EMA Crossover

    static func emaShort(_ bars: [OHLCVBar]) -> IndicatorResult {
        emaCrossover(bars, fastPeriod: 9, slowPeriod: 21, name: "ema_short")
    }

    static func emaLong(_ bars: [OHLCVBar]) -> IndicatorResult {
        emaCrossover(bars, fastPeriod: 50, slowPeriod: 200, name: "ema_long")
    }

    private static func emaCrossover(_ bars: [OHLCVBar], fastPeriod: Int, slowPeriod: Int, name: String) -> IndicatorResult {
        let closes = bars.map(\.close)
        guard closes.count >= slowPeriod + 1 else {
            return IndicatorResult(name: name, signal: .neutral, strength: 0, value: [:])
        }

        let fast = emaSpan(closes, span: fastPeriod)
        let slow = emaSpan(closes, span: slowPeriod)

        let currFast = fast.last!
        let currSlow = slow.last!
        let prevFast = fast[fast.count - 2]
        let prevSlow = slow[slow.count - 2]

        let distPct = abs(currFast - currSlow) / currSlow * 100

        var signal = Direction.neutral
        var strength = 0.0

        if prevFast <= prevSlow && currFast > currSlow {
            signal = .buy; strength = min(1.0, 0.7 + distPct * 2)
        } else if prevFast >= prevSlow && currFast < currSlow {
            signal = .sell; strength = min(1.0, 0.7 + distPct * 2)
        } else if currFast > currSlow {
            signal = .buy; strength = min(0.6, 0.2 + distPct)
        } else if currFast < currSlow {
            signal = .sell; strength = min(0.6, 0.2 + distPct)
        }

        return IndicatorResult(name: name, signal: signal, strength: strength,
                               value: ["fast_ema": currFast, "slow_ema": currSlow])
    }

    // MARK: - Support / Resistance

    static func supportResistance(_ bars: [OHLCVBar], lookback: Int = 100) -> IndicatorResult {
        let atr = calculateATR(bars)
        guard atr > 0 else {
            return IndicatorResult(name: "support_resistance", signal: .neutral, strength: 0,
                                   value: ["atr": 0])
        }

        let tolerance = atr * 0.3
        let data = Array(bars.suffix(lookback))
        var pivots: [Double] = []

        for i in 2..<(data.count - 2) {
            let h = data[i].high
            if h > data[i-1].high && h > data[i-2].high && h > data[i+1].high && h > data[i+2].high {
                pivots.append(h)
            }
            let l = data[i].low
            if l < data[i-1].low && l < data[i-2].low && l < data[i+1].low && l < data[i+2].low {
                pivots.append(l)
            }
        }

        let levels = clusterLevels(pivots, tolerance: tolerance)

        let currPrice = bars.last!.close
        let supportLevels = levels.filter { $0.level < currPrice }
        let resistanceLevels = levels.filter { $0.level > currPrice }

        let nearestSupport = supportLevels.max(by: { $0.level < $1.level })?.level
        let nearestResistance = resistanceLevels.min(by: { $0.level < $1.level })?.level

        var signal = Direction.neutral
        var strength = 0.0

        if let sup = nearestSupport, abs(currPrice - sup) <= atr {
            signal = .buy
            let proximity = 1.0 - abs(currPrice - sup) / atr
            let touchCount = Double(supportLevels.filter { abs($0.level - sup) < tolerance }.map(\.count).max() ?? 2)
            strength = min(1.0, proximity * 0.6 + min(touchCount / 5, 0.4))
        } else if let res = nearestResistance, abs(currPrice - res) <= atr {
            signal = .sell
            let proximity = 1.0 - abs(currPrice - res) / atr
            let touchCount = Double(resistanceLevels.filter { abs($0.level - res) < tolerance }.map(\.count).max() ?? 2)
            strength = min(1.0, proximity * 0.6 + min(touchCount / 5, 0.4))
        }

        return IndicatorResult(name: "support_resistance", signal: signal, strength: strength,
                               value: ["atr": atr, "support": nearestSupport ?? 0, "resistance": nearestResistance ?? 0])
    }

    // MARK: - Volume

    static func volume(_ bars: [OHLCVBar], period: Int = 20) -> IndicatorResult {
        let volumes = bars.map(\.volume)
        let totalVol = volumes.reduce(0, +)

        if totalVol == 0 {
            return IndicatorResult(name: "volume", signal: .neutral, strength: 0,
                                   value: ["available": 0])
        }

        let tail = Array(volumes.suffix(period))
        let volMA = tail.reduce(0, +) / Double(period)

        guard volMA > 0, let currVol = volumes.last else {
            return IndicatorResult(name: "volume", signal: .neutral, strength: 0,
                                   value: ["available": 0])
        }

        let ratio = currVol / volMA
        let currClose = bars.last!.close
        let currOpen = bars.last!.open
        let isBullish = currClose > currOpen
        let isBearish = currClose < currOpen

        var signal = Direction.neutral
        var strength = 0.0

        if ratio > 1.5 {
            if isBullish { signal = .buy; strength = min(1.0, (ratio - 1.0) * 0.5) }
            else if isBearish { signal = .sell; strength = min(1.0, (ratio - 1.0) * 0.5) }
        } else if ratio > 1.0 {
            if isBullish { signal = .buy; strength = (ratio - 1.0) * 0.5 }
            else if isBearish { signal = .sell; strength = (ratio - 1.0) * 0.5 }
        }

        return IndicatorResult(name: "volume", signal: signal, strength: strength,
                               value: ["available": 1, "ratio": ratio])
    }

    // MARK: - Candlestick Patterns

    static func candlestick(_ bars: [OHLCVBar]) -> IndicatorResult {
        guard bars.count >= 6 else {
            return IndicatorResult(name: "candlestick", signal: .neutral, strength: 0, value: [:])
        }

        let b1 = bars[bars.count - 1]
        let b2 = bars[bars.count - 2]
        let b3 = bars[bars.count - 3]

        let body1 = abs(b1.close - b1.open)
        let body2 = abs(b2.close - b2.open)
        let range1 = max(b1.high - b1.low, 1e-10)
        let body3 = abs(b3.close - b3.open)

        let upperWick1 = b1.high - max(b1.open, b1.close)
        let lowerWick1 = min(b1.open, b1.close) - b1.low

        let bullish1 = b1.close > b1.open
        let bearish1 = b1.close < b1.open
        let bullish2 = b2.close > b2.open
        let bearish2 = b2.close < b2.open

        var patterns: [(String, Direction, Double)] = []

        // Hammer
        if lowerWick1 >= body1 * 2 && upperWick1 < body1 * 0.5 && body1 > 0 {
            if bars[bars.count - 6].close > b2.close {
                patterns.append(("hammer", .buy, 0.7))
            }
        }

        // Shooting Star
        if upperWick1 >= body1 * 2 && lowerWick1 < body1 * 0.5 && body1 > 0 {
            if bars[bars.count - 6].close < b2.close {
                patterns.append(("shooting_star", .sell, 0.7))
            }
        }

        // Bullish Engulfing
        if bearish2 && bullish1 && b1.open <= b2.close && b1.close >= b2.open && body1 > body2 {
            patterns.append(("bullish_engulfing", .buy, 0.8))
        }

        // Bearish Engulfing
        if bullish2 && bearish1 && b1.open >= b2.close && b1.close <= b2.open && body1 > body2 {
            patterns.append(("bearish_engulfing", .sell, 0.8))
        }

        // Doji
        if body1 < range1 * 0.1 {
            patterns.append(("doji", .neutral, 0.3))
        }

        // Morning Star
        if b3.close < b3.open && body2 < body3 * 0.3 && bullish1 && b1.close > (b3.open + b3.close) / 2 {
            patterns.append(("morning_star", .buy, 0.85))
        }

        // Evening Star
        if b3.close > b3.open && body2 < body3 * 0.3 && bearish1 && b1.close < (b3.open + b3.close) / 2 {
            patterns.append(("evening_star", .sell, 0.85))
        }

        // Three White Soldiers
        if b3.close > b3.open && b2.close > b2.open && b1.close > b1.open
            && b1.close > b2.close && b2.close > b3.close {
            patterns.append(("three_white_soldiers", .buy, 0.75))
        }

        // Three Black Crows
        if b3.close < b3.open && b2.close < b2.open && b1.close < b1.open
            && b1.close < b2.close && b2.close < b3.close {
            patterns.append(("three_black_crows", .sell, 0.75))
        }

        guard !patterns.isEmpty else {
            return IndicatorResult(name: "candlestick", signal: .neutral, strength: 0, value: [:])
        }

        patterns.sort { $0.2 > $1.2 }
        var (bestName, bestDir, bestStrength) = patterns[0]

        let agreeing = patterns.filter { $0.1 == bestDir && $0.0 != bestName }
        if !agreeing.isEmpty { bestStrength = min(1.0, bestStrength + 0.1) }

        return IndicatorResult(name: "candlestick", signal: bestDir, strength: bestStrength, value: [:])
    }

    // MARK: - ATR

    static func calculateATR(_ bars: [OHLCVBar], period: Int = 14) -> Double {
        guard bars.count >= period + 1 else { return 0 }

        var trValues: [Double] = []
        for i in 1..<bars.count {
            let tr1 = bars[i].high - bars[i].low
            let tr2 = abs(bars[i].high - bars[i - 1].close)
            let tr3 = abs(bars[i].low - bars[i - 1].close)
            trValues.append(max(tr1, tr2, tr3))
        }

        let tail = Array(trValues.suffix(period))
        return tail.reduce(0, +) / Double(tail.count)
    }

    // MARK: - Helpers

    private static func ewm(_ values: [Double], alpha: Double, minPeriods: Int) -> [Double] {
        guard values.count >= minPeriods else { return [] }
        var result: [Double] = []
        var avg = values.prefix(minPeriods).reduce(0, +) / Double(minPeriods)
        result.append(avg)
        for i in minPeriods..<values.count {
            avg = alpha * values[i] + (1 - alpha) * avg
            result.append(avg)
        }
        return result
    }

    private static func emaSpan(_ values: [Double], span: Int) -> [Double] {
        guard values.count >= span else { return values }
        let alpha = 2.0 / Double(span + 1)
        var result: [Double] = Array(repeating: 0, count: values.count)
        result[span - 1] = values.prefix(span).reduce(0, +) / Double(span)
        for i in span..<values.count {
            result[i] = alpha * values[i] + (1 - alpha) * result[i - 1]
        }
        // Return from span-1 onwards
        return Array(result.suffix(from: span - 1))
    }

    private struct LevelCluster { let level: Double; let count: Int }

    private static func clusterLevels(_ pivots: [Double], tolerance: Double) -> [LevelCluster] {
        guard !pivots.isEmpty else { return [] }
        let sorted = pivots.sorted()
        var clusters: [LevelCluster] = []
        var current = [sorted[0]]

        for p in sorted.dropFirst() {
            if abs(p - current[0]) <= tolerance {
                current.append(p)
            } else {
                let avg = current.reduce(0, +) / Double(current.count)
                clusters.append(LevelCluster(level: avg, count: current.count))
                current = [p]
            }
        }
        let avg = current.reduce(0, +) / Double(current.count)
        clusters.append(LevelCluster(level: avg, count: current.count))

        return clusters.filter { $0.count >= 2 }
    }
}
