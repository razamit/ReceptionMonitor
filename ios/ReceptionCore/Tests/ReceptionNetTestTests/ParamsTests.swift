import Foundation
import Testing
import ReceptionModel
@testable import ReceptionNetTest

/// Finds the repo root (the folder holding `schema/params.json`).
enum RepoFiles {
    static let root: URL = {
        if let env = ProcessInfo.processInfo.environment["RC_REPO_ROOT"] { return URL(fileURLWithPath: env) }
        var dir = URL(fileURLWithPath: #filePath).deletingLastPathComponent()
        while dir.path != "/" {
            if FileManager.default.fileExists(atPath: dir.appendingPathComponent("schema/params.json").path) { return dir }
            dir = dir.deletingLastPathComponent()
        }
        fatalError("schema/params.json not found above \(#filePath)")
    }()

    static func params() throws -> Data { try Data(contentsOf: root.appendingPathComponent("schema/params.json")) }
}

@Suite struct NetTestParamsTests {
    @Test func defaultsEqualParamsFile() throws {
        let loaded = try NetTestParams(paramsJSON: RepoFiles.params())
        #expect(loaded == NetTestParams())
        #expect(loaded.budget(.light) == .light)
        #expect(loaded.budget(.detailed) == .detailed)
    }

    @Test func everyBudgetDownloadHasAWorkerObject() {
        for profile in BudgetProfile.allCases {
            let budget = NetTestParams().budget(profile)
            #expect(NetTestEndpoint.downloadPath(forBytes: budget.downBytes) != nil)
            #expect(budget.upBytes <= NetTestEndpoint.maxUploadBytes)
        }
    }

    @Test func endpointParsing() throws {
        let local = try #require(NetTestEndpoint(baseURL: "http://127.0.0.1:8799"))
        #expect(local.scheme == .http && local.port == 8799 && local.hostHeader == "127.0.0.1:8799" && !local.useTLS)
        let prod = try #require(NetTestEndpoint(baseURL: "https://rm-test.rzailabs.com"))
        #expect(prod.port == 443 && prod.hostHeader == "rm-test.rzailabs.com" && prod.useTLS)
        #expect(NetTestEndpoint(baseURL: "ftp://x") == nil)
        #expect(NetTestEndpoint(baseURL: "https://x/path") == nil)
        #expect(NetTestEndpoint.placeholder.url("/ping").absoluteString == "https://rm-test.rzailabs.com/ping")
    }
}
