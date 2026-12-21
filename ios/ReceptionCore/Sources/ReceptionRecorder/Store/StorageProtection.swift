import Foundation

/// Applies the platform's protection to the store's folders and files: excluded from
/// iCloud backup and device transfer, and readable while the phone is locked during a
/// ride. Files get the class themselves rather than relying on the folder's, because
/// atomic writes create their temporary file elsewhere.
public protocol StorageProtection: Sendable {
    func protect(directory: URL) throws
    /// Called after each file the store creates or rewrites.
    func protect(file: URL) throws
    /// Extra options for whole-file writes (meta.json); `.atomic` is always added.
    var writeOptions: Data.WritingOptions { get }
    /// Attributes for files the store creates empty (ticks.jsonl).
    var fileAttributes: [FileAttributeKey: Any]? { get }
}

public extension StorageProtection {
    func protect(file: URL) throws {}
    var writeOptions: Data.WritingOptions { [] }
    var fileAttributes: [FileAttributeKey: Any]? { nil }
}

/// For platforms without backups (Linux tests).
public struct NoStorageProtection: StorageProtection {
    public init() {}
    public func protect(directory: URL) throws {}
}

#if os(iOS)
/// Sets `isExcludedFromBackup` (which also covers the folder's contents) and
/// `completeUntilFirstUserAuthentication` on folders and on every file, because ticks
/// are written with the screen locked. Not built or run on a device yet.
public struct AppleStorageProtection: StorageProtection {
    public init() {}

    public func protect(directory: URL) throws {
        var url = directory
        var values = URLResourceValues()
        values.isExcludedFromBackup = true
        try url.setResourceValues(values)
        try FileManager.default.setAttributes(
            [.protectionKey: FileProtectionType.completeUntilFirstUserAuthentication],
            ofItemAtPath: directory.path
        )
    }

    public func protect(file: URL) throws {
        try FileManager.default.setAttributes(
            [.protectionKey: FileProtectionType.completeUntilFirstUserAuthentication],
            ofItemAtPath: file.path
        )
    }

    public var writeOptions: Data.WritingOptions { .completeFileProtectionUntilFirstUserAuthentication }

    public var fileAttributes: [FileAttributeKey: Any]? {
        [.protectionKey: FileProtectionType.completeUntilFirstUserAuthentication]
    }
}
#endif
