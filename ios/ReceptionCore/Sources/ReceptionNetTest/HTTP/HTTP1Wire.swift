import Foundation

/// A malformed or oversized HTTP response.
public struct HTTPMalformed: Error, Sendable, Equatable {
    public var reason: String
}

/// Status line and headers of a response. Header names are lowercased.
public struct HTTPResponseHead: Sendable, Equatable {
    public enum Framing: Sendable, Equatable {
        case none
        case length(Int)
        case chunked
        /// No length: the body runs until the peer closes, so the connection is not reusable.
        case untilClose
    }

    public var version: String
    public var status: Int
    public var headers: [(name: String, value: String)]

    public static func == (a: HTTPResponseHead, b: HTTPResponseHead) -> Bool {
        a.version == b.version && a.status == b.status
            && a.headers.map(\.name) == b.headers.map(\.name) && a.headers.map(\.value) == b.headers.map(\.value)
    }

    public func value(_ name: String) -> String? {
        let key = name.lowercased()
        return headers.first { $0.name == key }?.value
    }

    /// RFC 9112 section 6.3, for a response to GET or POST.
    public func framing() throws -> Framing {
        if (100..<200).contains(status) || status == 204 || status == 304 { return .none }
        if let te = value("transfer-encoding") {
            let codings = te.lowercased().split(separator: ",").map { $0.trimmingCharacters(in: .whitespaces) }
            return codings.last == "chunked" ? .chunked : .untilClose
        }
        if let cl = value("content-length") {
            // Repeated equal values ("5, 5") are allowed; anything else is malformed.
            let parts = Set(cl.split(separator: ",").map { $0.trimmingCharacters(in: .whitespaces) })
            guard parts.count == 1, let only = parts.first, !only.isEmpty, only.allSatisfy(\.isASCIIDigit),
                  only.count <= 15, let length = Int(only)
            else { throw HTTPMalformed(reason: "content-length") }
            return .length(length)
        }
        return .untilClose
    }

    /// True when the connection may carry the next request after this response.
    public var allowsReuse: Bool {
        let tokens = (value("connection") ?? "").lowercased().split(separator: ",")
            .map { $0.trimmingCharacters(in: .whitespaces) }
        if tokens.contains("close") { return false }
        if version == "HTTP/1.1" { return true }
        return tokens.contains("keep-alive")
    }

    /// Parses the bytes of the head without the final empty line.
    public static func parse(_ bytes: Data) throws -> HTTPResponseHead {
        guard let text = String(data: bytes, encoding: .isoLatin1) else { throw HTTPMalformed(reason: "encoding") }
        var lines = text.components(separatedBy: "\r\n")
        guard !lines.isEmpty else { throw HTTPMalformed(reason: "empty") }
        let statusLine = lines.removeFirst()
        let parts = statusLine.split(separator: " ", maxSplits: 2, omittingEmptySubsequences: false)
        guard parts.count >= 2, parts[0] == "HTTP/1.1" || parts[0] == "HTTP/1.0", parts[1].count == 3,
              parts[1].allSatisfy(\.isASCIIDigit), let status = Int(parts[1]), status >= 100
        else { throw HTTPMalformed(reason: "status line") }
        var headers: [(name: String, value: String)] = []
        for line in lines {
            guard let colon = line.firstIndex(of: ":") else { throw HTTPMalformed(reason: "header line") }
            let name = line[..<colon]
            guard !name.isEmpty, name.allSatisfy(Self.isTokenChar) else { throw HTTPMalformed(reason: "header name") }
            let value = line[line.index(after: colon)...].trimmingCharacters(in: CharacterSet(charactersIn: " \t"))
            headers.append((name.lowercased(), value))
        }
        return HTTPResponseHead(version: String(parts[0]), status: status, headers: headers)
    }

    private static func isTokenChar(_ c: Character) -> Bool {
        guard c.isASCII, let v = c.asciiValue, v > 32, v < 127 else { return false }
        return !"()<>@,;:\\\"/[]?={}".contains(c)
    }
}

extension Character {
    var isASCIIDigit: Bool { ("0"..."9").contains(self) }
}

/// Builds request heads. No cookies, no device details: a fixed User-Agent.
public enum HTTPRequestBuilder {
    public static let userAgent = "ReceptionMonitor/1"

    public static func head(method: String, path: String, host: String, contentLength: Int? = nil) -> Data {
        var text = "\(method) \(path) HTTP/1.1\r\nHost: \(host)\r\nUser-Agent: \(userAgent)\r\nAccept: */*\r\n"
        text += "Cache-Control: no-cache\r\n"
        if let contentLength {
            text += "Content-Type: application/octet-stream\r\nContent-Length: \(contentLength)\r\n"
        }
        text += "\r\n"
        return Data(text.utf8)
    }

    /// A query that defeats caches on the path. Query strings are ignored by the Worker.
    public static func cacheBuster<G: RandomNumberGenerator>(using generator: inout G) -> String {
        "?r=" + String(UInt64.random(in: 0...UInt64.max, using: &generator), radix: 36)
    }
}
