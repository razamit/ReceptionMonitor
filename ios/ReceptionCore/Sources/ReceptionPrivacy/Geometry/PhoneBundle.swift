import Foundation

/// `phone_bundle.json` as stored (SPEC.md section 1, "Geometry bundle").
public struct PhoneBundle: Decodable, Sendable, Equatable {
    public struct Line: Decodable, Sendable, Equatable {
        public let id: String
        public let length_m: Double
        /// Vertices `[lon, lat, m]`.
        public let v: [[Double]]
        public let tunnels_m: [[Double]]?
    }

    public struct StationOn: Decodable, Sendable, Equatable {
        public let line: String
        public let m: Double
        public let zone_m: [Double]
        public let carried: Bool?
    }

    public struct Station: Decodable, Sendable, Equatable {
        public let id: String
        public let underground: Bool
        public let on: [StationOn]
    }

    public struct Junction: Decodable, Sendable, Equatable {
        public let a: String
        public let a_m: Double
        public let b: String
        public let b_m: Double
    }

    public let format: Int
    public let geom_version: String
    public let lines: [Line]
    public let stations: [Station]
    public let junctions: [Junction]

    public static func decode(_ data: Data) throws -> PhoneBundle {
        try JSONDecoder().decode(PhoneBundle.self, from: data)
    }

    /// The phone geometry shipped inside this package (`Resources/phone_bundle.json`, a
    /// copy of `schema/geometry/<LATEST>/phone_bundle.json`; a test keeps them equal).
    public static func bundled() throws -> PhoneBundle {
        guard let url = bundledURL else { throw TrackGeometry.Failure.bundleMissing }
        return try decode(Data(contentsOf: url))
    }

    public static var bundledURL: URL? {
        Bundle.module.url(forResource: "phone_bundle", withExtension: "json")
    }
}
