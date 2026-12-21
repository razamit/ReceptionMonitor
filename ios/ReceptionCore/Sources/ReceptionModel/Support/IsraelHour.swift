import Foundation

/// `started_hour`: the hour in Israel time (Asia/Jerusalem, never the phone's own zone)
/// that contains a moment, with the Israel offset of that moment (plan section 2, F9).
public enum IsraelHour {
    public static let timeZoneIdentifier = "Asia/Jerusalem"

    public enum Failure: Error, Equatable {
        case timeZoneMissing
        case outOfRange
    }

    /// Fails closed (F11) when the zone database has no Asia/Jerusalem.
    public static func string(containing date: Date) throws -> String {
        guard let zone = TimeZone(identifier: timeZoneIdentifier) else { throw Failure.timeZoneMissing }
        var calendar = Calendar(identifier: .gregorian)
        calendar.timeZone = zone
        let parts = calendar.dateComponents([.year, .month, .day, .hour], from: date)
        guard let year = parts.year, let month = parts.month, let day = parts.day, let hour = parts.hour,
              (2020...2099).contains(year)
        else { throw Failure.outOfRange }
        let offsetHours = zone.secondsFromGMT(for: date) / 3600
        guard offsetHours == 2 || offsetHours == 3 else { throw Failure.outOfRange }
        return "\(year)-\(pad(month))-\(pad(day))T\(pad(hour)):00:00+0\(offsetHours):00"
    }

    private static func pad(_ value: Int) -> String { value < 10 ? "0\(value)" : "\(value)" }
}
