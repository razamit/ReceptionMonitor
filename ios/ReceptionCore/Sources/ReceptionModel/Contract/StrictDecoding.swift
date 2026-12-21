import Foundation

/// A parsed JSON value. Used to check what `JSONDecoder` silently accepts: unknown keys
/// and nulls, both of which the v1 schemas reject.
public enum JSONValue: Codable, Sendable, Equatable {
    case null
    case bool(Bool)
    case number(Double)
    case string(String)
    case array([JSONValue])
    case object([String: JSONValue])

    public init(from decoder: Decoder) throws {
        let container = try decoder.singleValueContainer()
        if container.decodeNil() {
            self = .null
        } else if let value = try? container.decode(Bool.self) {
            self = .bool(value)
        } else if let value = try? container.decode(Double.self) {
            self = .number(value)
        } else if let value = try? container.decode(String.self) {
            self = .string(value)
        } else if let value = try? container.decode([JSONValue].self) {
            self = .array(value)
        } else {
            self = .object(try container.decode([String: JSONValue].self))
        }
    }

    public func encode(to encoder: Encoder) throws {
        var container = encoder.singleValueContainer()
        switch self {
        case .null: try container.encodeNil()
        case .bool(let value): try container.encode(value)
        case .number(let value): try container.encode(value)
        case .string(let value): try container.encode(value)
        case .array(let value): try container.encode(value)
        case .object(let value): try container.encode(value)
        }
    }
}

/// The allowed keys of a contract object, and the shapes of its nested objects.
indirect enum KeyShape: Sendable {
    case leaf
    /// `integers` are the keys whose schema type is integer: a fraction there is a type
    /// error (Linux Foundation reports it without a coding path, so it is checked here).
    case object(keys: Set<String>, nested: [String: KeyShape], integers: Set<String>)
    case array(KeyShape)

    static func object(_ keys: [String], nested: [String: KeyShape] = [:], integers: [String] = []) -> KeyShape {
        .object(keys: Set(keys), nested: nested, integers: Set(integers))
    }
}

/// One way a document breaks the contract. `instancePath` is a JSON Pointer and
/// `keyword` names the JSON Schema keyword, so results compare with Ajv's.
public struct ContractViolation: Error, Sendable, Equatable, CustomStringConvertible {
    public enum Origin: Sendable, Equatable {
        /// Found while parsing or decoding (types, enums, required keys, unknown keys).
        case decoding
        /// Found by `ContractValidator` (ranges, patterns, conditional rules).
        case rule
    }

    public var instancePath: String
    public var keyword: String
    public var message: String
    public var origin: Origin

    public init(_ instancePath: String, _ keyword: String, _ message: String, origin: Origin = .rule) {
        self.instancePath = instancePath
        self.keyword = keyword
        self.message = message
        self.origin = origin
    }

    public var description: String { "\(instancePath.isEmpty ? "/" : instancePath) \(keyword): \(message)" }
}

/// Encoder and strict decoder for the v1 contract.
public enum ContractCoding {
    /// Sorted keys so that equal content gives equal bytes (content hashes, attestation).
    public static func encoder() -> JSONEncoder {
        let encoder = JSONEncoder()
        encoder.outputFormatting = [.sortedKeys, .withoutEscapingSlashes]
        return encoder
    }

    public static func encode<T: Encodable>(_ value: T) throws -> Data {
        try encoder().encode(value)
    }

    public static func decodeRide(_ data: Data) throws -> RideHeader {
        try decode(RideHeader.self, shape: RideHeader.keyShape, from: data)
    }

    public static func decodeSample(_ data: Data) throws -> Sample {
        try decode(Sample.self, shape: Sample.keyShape, from: data)
    }

    public static func decodeChunk(_ data: Data) throws -> ChunkRequest {
        try decode(ChunkRequest.self, shape: ChunkRequest.keyShape, from: data)
    }

    public static func decodeFinish(_ data: Data) throws -> FinishRequest {
        try decode(FinishRequest.self, shape: FinishRequest.keyShape, from: data)
    }

    public static func decodeDelete(_ data: Data) throws -> DeleteRequest {
        try decode(DeleteRequest.self, shape: DeleteRequest.keyShape, from: data)
    }

    /// Rejects nulls and unknown keys first, then decodes. Every failure is thrown as a
    /// `ContractViolation` with origin `.decoding`.
    static func decode<T: Decodable>(_ type: T.Type, shape: KeyShape, from data: Data) throws -> T {
        let tree: JSONValue
        do {
            tree = try JSONDecoder().decode(JSONValue.self, from: data)
        } catch {
            throw ContractViolation("", "json", "not valid JSON", origin: .decoding)
        }
        if let violation = firstShapeViolation(tree, shape: shape, path: "") {
            throw violation
        }
        do {
            return try JSONDecoder().decode(type, from: data)
        } catch let error as DecodingError {
            throw violation(from: error)
        }
    }

    static func firstShapeViolation(_ value: JSONValue, shape: KeyShape, path: String) -> ContractViolation? {
        switch (value, shape) {
        case (.null, _):
            return ContractViolation(path, "type", "null is not allowed; omit the field", origin: .decoding)
        case (.object(let members), .object(let keys, let nested, let integers)):
            for key in members.keys.sorted() where !keys.contains(key) {
                return ContractViolation(path, "additionalProperties", "unknown field \(key)", origin: .decoding)
            }
            for key in members.keys.sorted() where integers.contains(key) {
                if case .number(let n) = members[key]!, n.rounded() != n || !n.isFinite {
                    return ContractViolation(path + "/" + key, "type", "must be an integer", origin: .decoding)
                }
            }
            for key in members.keys.sorted() {
                let child = members[key]!
                if let violation = firstShapeViolation(child, shape: nested[key] ?? .leaf, path: path + "/" + key) {
                    return violation
                }
            }
            return nil
        case (.array(let items), .array(let itemShape)):
            for (index, item) in items.enumerated() {
                if let violation = firstShapeViolation(item, shape: itemShape, path: path + "/\(index)") {
                    return violation
                }
            }
            return nil
        case (.array(let items), .leaf):
            for (index, item) in items.enumerated() {
                if let violation = firstShapeViolation(item, shape: .leaf, path: path + "/\(index)") {
                    return violation
                }
            }
            return nil
        default:
            // Wrong container types are reported by the typed decode that follows.
            return nil
        }
    }

    static func violation(from error: DecodingError) -> ContractViolation {
        switch error {
        case .keyNotFound(let key, let context):
            return ContractViolation(pointer(context.codingPath), "required",
                                     "missing \(key.stringValue)", origin: .decoding)
        case .typeMismatch(_, let context):
            return ContractViolation(pointer(context.codingPath), "type",
                                     context.debugDescription, origin: .decoding)
        case .valueNotFound(_, let context):
            return ContractViolation(pointer(context.codingPath), "type",
                                     context.debugDescription, origin: .decoding)
        case .dataCorrupted(let context):
            return ContractViolation(pointer(context.codingPath), "enum",
                                     context.debugDescription, origin: .decoding)
        @unknown default:
            return ContractViolation("", "decoding", "\(error)", origin: .decoding)
        }
    }

    static func pointer(_ path: [CodingKey]) -> String {
        path.map { key in "/" + (key.intValue.map(String.init) ?? key.stringValue) }.joined()
    }
}
