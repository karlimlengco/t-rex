import Foundation

enum SignalScorer {

    static func score(
        pair: PairConfig,
        timeframe: String,
        indicators: [IndicatorResult],
        currentPrice: Double,
        atr: Double,
        support: Double?,
        resistance: Double?,
        profile: StrategyProfile
    ) -> Signal? {
        guard !indicators.isEmpty, atr > 0 else { return nil }

        var buyWeight = 0.0
        var sellWeight = 0.0
        var buyIndicators: [IndicatorResult] = []
        var sellIndicators: [IndicatorResult] = []
        var neutralCount = 0

        // Track available weights — skip unavailable indicators
        var availableWeights: [String: Double] = [:]
        var unavailableWeight = 0.0

        for ind in indicators {
            let weight = profile.indicatorWeights[ind.name] ?? 0
            if ind.strength == 0 && ind.signal == .neutral {
                if ind.value["available"] == 0 {
                    unavailableWeight += weight
                    continue
                }
            }
            availableWeights[ind.name] = weight
        }

        // Redistribute unavailable weight
        if unavailableWeight > 0 && !availableWeights.isEmpty {
            let totalAvailable = availableWeights.values.reduce(0, +)
            if totalAvailable > 0 {
                for name in availableWeights.keys {
                    availableWeights[name]! *= (1.0 / totalAvailable)
                }
            }
        }

        // Score each indicator
        for ind in indicators {
            let weight = availableWeights[ind.name] ?? 0
            guard weight > 0 else { continue }

            let weighted = weight * ind.strength
            switch ind.signal {
            case .buy:
                buyWeight += weighted
                buyIndicators.append(ind)
            case .sell:
                sellWeight += weighted
                sellIndicators.append(ind)
            case .neutral:
                neutralCount += 1
            }
        }

        // Determine dominant direction
        let direction: Direction
        let dominantWeight: Double
        let opposingWeight: Double
        let agreeing: Int
        let opposingIndicators: [IndicatorResult]

        if buyWeight > sellWeight && buyWeight > 0 {
            direction = .buy
            dominantWeight = buyWeight
            opposingWeight = sellWeight
            agreeing = buyIndicators.count
            opposingIndicators = sellIndicators
        } else if sellWeight > buyWeight && sellWeight > 0 {
            direction = .sell
            dominantWeight = sellWeight
            opposingWeight = buyWeight
            agreeing = sellIndicators.count
            opposingIndicators = buyIndicators
        } else {
            return nil
        }

        let totalActive = agreeing + opposingIndicators.count
        let totalAvailableCount = totalActive + neutralCount

        // Component 1: Dominance ratio
        let totalDirectional = dominantWeight + opposingWeight
        let dominance = totalDirectional > 0 ? (dominantWeight - opposingWeight) / totalDirectional : 0

        // Component 2: Average strength
        let agreeingInds = direction == .buy ? buyIndicators : sellIndicators
        let avgStrength = agreeing > 0 ? agreeingInds.map(\.strength).reduce(0, +) / Double(agreeing) : 0

        // Component 3: Breadth
        let breadth = totalAvailableCount > 0 ? Double(agreeing) / Double(totalAvailableCount) : 0

        // Combine: 40% dominance + 35% avgStrength + 25% breadth
        var rawScore = dominance * 0.40 + avgStrength * 0.35 + breadth * 0.25

        // Confluence bonus
        if agreeing >= profile.confluenceBonusMin {
            rawScore = min(1.0, rawScore * profile.confluenceBonusMultiplier)
        }

        // Opposing penalty
        if opposingIndicators.count >= profile.opposingPenaltyThreshold {
            rawScore *= profile.opposingPenaltyMultiplier
        }

        // Trend alignment penalty
        if profile.trendPenaltyMultiplier < 1.0 {
            if let emaLong = indicators.first(where: { $0.name == "ema_long" }),
               emaLong.signal != .neutral && emaLong.signal != direction {
                rawScore *= profile.trendPenaltyMultiplier
            }
        }

        let confidence = rawScore * 100
        guard confidence >= profile.minConfidence else { return nil }

        // Calculate risk levels
        let levels = calculateLevels(
            direction: direction, entry: currentPrice, atr: atr,
            support: support, resistance: resistance,
            pipSize: pair.pipSize, profile: profile
        )

        return Signal(
            pair: pair.display,
            direction: direction,
            entryPrice: round5(currentPrice),
            stopLoss: levels.sl,
            takeProfit2r: levels.tp2r,
            takeProfit3r: levels.tp3r,
            confidence: (confidence * 10).rounded() / 10,
            timeframe: timeframe,
            timestamp: Date(),
            indicators: indicators
        )
    }

    // MARK: - Risk Levels

    private static func calculateLevels(
        direction: Direction, entry: Double, atr: Double,
        support: Double?, resistance: Double?,
        pipSize: Double, profile: StrategyProfile
    ) -> (sl: Double, tp2r: Double, tp3r: Double) {
        let atrStopDist = atr * profile.atrSlMultiplier
        let minStopDist = atr * profile.minSlAtrFraction
        let buffer = pipSize * 5

        var sl: Double
        let risk: Double

        if direction == .buy {
            let atrSL = entry - atrStopDist
            if let sup = support, sup < entry, (entry - sup) < atrStopDist * 1.5 {
                sl = sup - buffer
            } else {
                sl = atrSL
            }
            if (entry - sl) < minStopDist { sl = entry - minStopDist }
            risk = entry - sl
            let tp2r = entry + risk * profile.rrRatios.0
            let tp3r = entry + risk * profile.rrRatios.1
            return (round5(sl), round5(tp2r), round5(tp3r))
        } else {
            let atrSL = entry + atrStopDist
            if let res = resistance, res > entry, (res - entry) < atrStopDist * 1.5 {
                sl = res + buffer
            } else {
                sl = atrSL
            }
            if (sl - entry) < minStopDist { sl = entry + minStopDist }
            risk = sl - entry
            let tp2r = entry - risk * profile.rrRatios.0
            let tp3r = entry - risk * profile.rrRatios.1
            return (round5(sl), round5(tp2r), round5(tp3r))
        }
    }

    private static func round5(_ v: Double) -> Double {
        (v * 100000).rounded() / 100000
    }
}
