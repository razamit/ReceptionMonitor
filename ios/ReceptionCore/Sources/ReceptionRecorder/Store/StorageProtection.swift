import Foundation

/// Applies the platform's protection to the store's folders: excluded from iCloud backup
/// and device transfer, and readable while the phone is locked during a ride.
public protocol StorageProtection: Sendable {
    func protect(directory: URL) throws
}

/// For platforms without backups (Linux tests).
public struct NoStorageProtection: StorageProtection {
    public init() {}
    public func protect(directory: URL) throws {}
}

#if os(iOS)
/// Sets `isExcludedFromBackup` (which also covers the folder's contents) and
/// `completeUntilFirstUserAuthentication`, because ticks are written with the screen
/// locked. Not built or run on a device yet.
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
}
#endif
