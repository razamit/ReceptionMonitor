import Foundation

/// Reads HTTP/1.1 responses from a `ByteConnection` and counts the bytes moved.
/// Used by one task at a time (the client keeps one per connection).
final class HTTP1Stream: @unchecked Sendable {
    static let maxHeadBytes = 16 * 1024
    static let readSize = 64 * 1024

    let connection: ByteConnection
    private var buffer = Data()
    private(set) var bytesSent = 0
    private(set) var bytesReceived = 0

    init(connection: ByteConnection) {
        self.connection = connection
    }

    var wireBytes: Int { bytesSent + bytesReceived }

    func send(_ data: Data) async throws {
        try await connection.send(data)
        bytesSent += data.count
    }

    /// Reads the status line and headers. Skips 1xx interim responses.
    func readHead() async throws -> HTTPResponseHead {
        while true {
            let raw = try await readUntilBlankLine()
            let head = try HTTPResponseHead.parse(raw)
            if (100..<200).contains(head.status) && head.status != 101 { continue }
            return head
        }
    }

    /// Reads and discards a body, calling `progress` with the running count of body bytes.
    /// `limit` caps the body for responses that should be small.
    func discardBody(_ framing: HTTPResponseHead.Framing, limit: Int = .max, progress: (Int) -> Void = { _ in }) async throws {
        var total = 0
        func count(_ n: Int) throws {
            total += n
            if total > limit { throw HTTPMalformed(reason: "body too large") }
            progress(total)
        }
        switch framing {
        case .none:
            return
        case .length(let length):
            var left = length
            while left > 0 {
                let got = try await take(max: left, eofIsError: true)
                left -= got
                try count(got)
            }
        case .chunked:
            while true {
                let line = try await readLine()
                let sizeText = line.split(separator: ";", maxSplits: 1).first.map(String.init) ?? ""
                let trimmed = sizeText.trimmingCharacters(in: CharacterSet(charactersIn: " \t"))
                guard !trimmed.isEmpty, trimmed.count <= 15, let size = Int(trimmed, radix: 16), size >= 0 else {
                    throw HTTPMalformed(reason: "chunk size")
                }
                if size == 0 {
                    while try await !readLine().isEmpty {}  // trailers
                    return
                }
                var left = size
                while left > 0 {
                    let got = try await take(max: left, eofIsError: true)
                    left -= got
                    try count(got)
                }
                guard try await readLine().isEmpty else { throw HTTPMalformed(reason: "chunk end") }
            }
        case .untilClose:
            while true {
                let got = try await take(max: Self.readSize, eofIsError: false)
                if got == 0 { return }
                try count(got)
            }
        }
    }

    /// Consumes up to `max` bytes from the buffer or the connection; returns how many.
    private func take(max: Int, eofIsError: Bool) async throws -> Int {
        if buffer.isEmpty {
            let data = try await connection.receive(maxBytes: Self.readSize)
            if data.isEmpty {
                if eofIsError { throw ConnectionFailure.closed }
                return 0
            }
            bytesReceived += data.count
            buffer.append(data)
        }
        let n = min(max, buffer.count)
        buffer.removeFirst(n)
        return n
    }

    private func fill() async throws {
        let data = try await connection.receive(maxBytes: Self.readSize)
        if data.isEmpty { throw ConnectionFailure.closed }
        bytesReceived += data.count
        buffer.append(data)
    }

    private func readUntilBlankLine() async throws -> Data {
        let marker = Data("\r\n\r\n".utf8)
        var searchFrom = 0
        while true {
            if let range = buffer.range(of: marker, in: buffer.startIndex + searchFrom..<buffer.endIndex) {
                let head = buffer.subdata(in: buffer.startIndex..<range.lowerBound)
                buffer.removeSubrange(buffer.startIndex..<range.upperBound)
                return head
            }
            if buffer.count > Self.maxHeadBytes { throw HTTPMalformed(reason: "head too large") }
            searchFrom = max(0, buffer.count - 3)
            try await fill()
        }
    }

    private func readLine() async throws -> String {
        let marker = Data("\r\n".utf8)
        while true {
            if let range = buffer.range(of: marker) {
                let line = buffer.subdata(in: buffer.startIndex..<range.lowerBound)
                buffer.removeSubrange(buffer.startIndex..<range.upperBound)
                return String(decoding: line, as: UTF8.self)
            }
            if buffer.count > Self.maxHeadBytes { throw HTTPMalformed(reason: "line too long") }
            try await fill()
        }
    }

    /// True when bytes of a next response are already waiting (the peer sent extra).
    var hasBufferedBytes: Bool { !buffer.isEmpty }
}
