import Foundation

struct ConfigResponse: Codable {
    let pairs: [PairConfig]
    let profiles: [ProfileConfig]
    let timeframes: [String]
}

struct PairConfig: Codable, Identifiable {
    var id: String { key }

    let key: String
    let display: String
    let defaultChecked: Bool

    enum CodingKeys: String, CodingKey {
        case key, display
        case defaultChecked = "default_checked"
    }
}

struct ProfileConfig: Codable, Identifiable {
    var id: String { name }

    let name: String
    let display: String
    let timeframes: [String]
    let defaultTf: String
    let refresh: [String: Int]

    enum CodingKeys: String, CodingKey {
        case name, display, timeframes
        case defaultTf = "default_tf"
        case refresh
    }
}
