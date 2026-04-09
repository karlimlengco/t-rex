import Foundation

actor APIClient {
    let baseURL: URL

    init(baseURL: URL) {
        self.baseURL = baseURL
    }

    private func url(_ path: String) -> URL {
        URL(string: baseURL.absoluteString + path)!
    }

    // MARK: - Config

    func fetchConfig() async throws -> ConfigResponse {
        try await get("/api/config")
    }

    // MARK: - Scan

    func scan(strategy: String, timeframe: String, pairs: [String]) async throws -> ScanResponse {
        var components = URLComponents(url: url("/api/scan"), resolvingAgainstBaseURL: false)!
        components.queryItems = [
            URLQueryItem(name: "strategy", value: strategy),
            URLQueryItem(name: "tf", value: timeframe),
            URLQueryItem(name: "pairs", value: pairs.joined(separator: ",")),
        ]
        let (data, response) = try await URLSession.shared.data(from: components.url!)
        try validate(response)
        return try JSONDecoder().decode(ScanResponse.self, from: data)
    }

    // MARK: - History

    func fetchHistory(limit: Int = 50, pair: String? = nil) async throws -> [HistoryEntry] {
        var components = URLComponents(url: url("/api/history"), resolvingAgainstBaseURL: false)!
        var items = [URLQueryItem(name: "limit", value: "\(limit)")]
        if let pair { items.append(URLQueryItem(name: "pair", value: pair)) }
        components.queryItems = items
        let response: HistoryResponse = try await get(components)
        return response.entries
    }

    func fetchStats() async throws -> StatsResponse {
        try await get("/api/history/stats")
    }

    // MARK: - Outcome

    func recordOutcome(signalId: String, outcome: String, notes: String? = nil) async throws {
        let body = OutcomeRequest(id: signalId, outcome: outcome, notes: notes)
        var request = URLRequest(url: url("/api/outcome"))
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.httpBody = try JSONEncoder().encode(body)
        let (_, response) = try await URLSession.shared.data(for: request)
        try validate(response)
    }

    // MARK: - Helpers

    private func get<T: Codable>(_ path: String) async throws -> T {
        let (data, response) = try await URLSession.shared.data(from: url(path))
        try validate(response)
        return try JSONDecoder().decode(T.self, from: data)
    }

    private func get<T: Codable>(_ components: URLComponents) async throws -> T {
        let (data, response) = try await URLSession.shared.data(from: components.url!)
        try validate(response)
        return try JSONDecoder().decode(T.self, from: data)
    }

    private func validate(_ response: URLResponse) throws {
        guard let http = response as? HTTPURLResponse, (200...299).contains(http.statusCode) else {
            let code = (response as? HTTPURLResponse)?.statusCode ?? -1
            throw APIError.httpError(code)
        }
    }
}

enum APIError: LocalizedError {
    case httpError(Int)

    var errorDescription: String? {
        switch self {
        case .httpError(let code): return "HTTP \(code)"
        }
    }
}
