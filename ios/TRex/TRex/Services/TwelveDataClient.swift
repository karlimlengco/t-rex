import Foundation

actor TwelveDataClient {
    private let apiKey: String
    private let baseURL = "https://api.twelvedata.com"

    init(apiKey: String) {
        self.apiKey = apiKey
    }

    func fetchTimeSeries(symbol: String, interval: String, outputsize: Int) async throws -> [OHLCVBar] {
        var components = URLComponents(string: "\(baseURL)/time_series")!
        components.queryItems = [
            URLQueryItem(name: "symbol", value: symbol),
            URLQueryItem(name: "interval", value: interval),
            URLQueryItem(name: "outputsize", value: "\(outputsize)"),
            URLQueryItem(name: "timezone", value: "UTC"),
            URLQueryItem(name: "apikey", value: apiKey),
        ]

        let (data, response) = try await URLSession.shared.data(from: components.url!)
        guard let http = response as? HTTPURLResponse, (200...299).contains(http.statusCode) else {
            throw TDError.httpError((response as? HTTPURLResponse)?.statusCode ?? -1)
        }

        let decoded = try JSONDecoder().decode(TDTimeSeriesResponse.self, from: data)

        if let code = decoded.code, code != 200 {
            throw TDError.apiError(decoded.message ?? "Unknown API error")
        }

        guard let values = decoded.values, values.count >= 10 else {
            throw TDError.noData
        }

        // TD returns newest first — reverse to chronological
        return values.reversed().compactMap { bar in
            guard let o = Double(bar.open),
                  let h = Double(bar.high),
                  let l = Double(bar.low),
                  let c = Double(bar.close) else { return nil }
            let v = Double(bar.volume ?? "0") ?? 0
            return OHLCVBar(open: o, high: h, low: l, close: c, volume: v)
        }
    }

    func fetchPrice(symbol: String) async throws -> Double {
        var components = URLComponents(string: "\(baseURL)/price")!
        components.queryItems = [
            URLQueryItem(name: "symbol", value: symbol),
            URLQueryItem(name: "apikey", value: apiKey),
        ]

        let (data, response) = try await URLSession.shared.data(from: components.url!)
        guard let http = response as? HTTPURLResponse, (200...299).contains(http.statusCode) else {
            throw TDError.httpError((response as? HTTPURLResponse)?.statusCode ?? -1)
        }

        let decoded = try JSONDecoder().decode(TDPriceResponse.self, from: data)
        guard let priceStr = decoded.price, let price = Double(priceStr) else {
            throw TDError.noData
        }
        return price
    }
}

enum TDError: LocalizedError {
    case httpError(Int)
    case apiError(String)
    case noData

    var errorDescription: String? {
        switch self {
        case .httpError(let code): return "HTTP \(code)"
        case .apiError(let msg): return msg
        case .noData: return "No data returned"
        }
    }
}
