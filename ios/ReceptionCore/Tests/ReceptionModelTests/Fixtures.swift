import Foundation
@testable import ReceptionModel

/// Loads the shared contract fixtures from `schema/fixtures/v1` of the repo.
enum Fixtures {
    static let repoRoot: URL = {
        if let env = ProcessInfo.processInfo.environment["RC_REPO_ROOT"] {
            return URL(fileURLWithPath: env)
        }
        var dir = URL(fileURLWithPath: #filePath).deletingLastPathComponent()
        while dir.path != "/" {
            if FileManager.default.fileExists(atPath: dir.appendingPathComponent("schema/fixtures/v1").path) {
                return dir
            }
            dir = dir.deletingLastPathComponent()
        }
        fatalError("schema/fixtures/v1 not found above \(#filePath)")
    }()

    static func dir(_ schema: String, _ kind: String) -> URL {
        repoRoot.appendingPathComponent("schema/fixtures/v1/\(schema)/\(kind)")
    }

    static func files(_ schema: String, _ kind: String) -> [String] {
        let names = (try? FileManager.default.contentsOfDirectory(atPath: dir(schema, kind).path)) ?? []
        return names.filter { $0.hasSuffix(".json") && !$0.hasPrefix("_") }.sorted()
    }

    static func data(_ schema: String, _ kind: String, _ name: String) throws -> Data {
        try Data(contentsOf: dir(schema, kind).appendingPathComponent(name))
    }

    struct Expectation: Decodable {
        let keyword: String
        let instancePath: String
    }

    static func expectations(_ schema: String) throws -> [String: Expectation] {
        let data = try Data(contentsOf: dir(schema, "invalid").appendingPathComponent("_expect.json"))
        return try JSONDecoder().decode([String: Expectation].self, from: data)
    }

    static func params() throws -> Data {
        try Data(contentsOf: repoRoot.appendingPathComponent("schema/params.json"))
    }

    static func tree(_ data: Data) throws -> JSONValue {
        try JSONDecoder().decode(JSONValue.self, from: data)
    }
}

/// Decodes and validates one document of a schema, returning every violation found.
enum ContractCheck {
    static let schemas = ["ride", "sample", "chunk", "finish", "delete"]

    static func check(_ schema: String, _ data: Data) -> (encoded: Data?, violations: [ContractViolation]) {
        do {
            switch schema {
            case "ride":
                let value = try ContractCoding.decodeRide(data)
                return (try ContractCoding.encode(value), ContractValidator.validate(value))
            case "sample":
                let value = try ContractCoding.decodeSample(data)
                return (try ContractCoding.encode(value), ContractValidator.validate(value))
            case "chunk":
                let value = try ContractCoding.decodeChunk(data)
                return (try ContractCoding.encode(value), ContractValidator.validate(value))
            case "finish":
                let value = try ContractCoding.decodeFinish(data)
                return (try ContractCoding.encode(value), ContractValidator.validate(value))
            case "delete":
                let value = try ContractCoding.decodeDelete(data)
                return (try ContractCoding.encode(value), ContractValidator.validate(value))
            default:
                fatalError("unknown schema \(schema)")
            }
        } catch let violation as ContractViolation {
            return (nil, [violation])
        } catch {
            return (nil, [ContractViolation("", "encode", "\(error)")])
        }
    }
}
