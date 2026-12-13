import Foundation

/// Turns a transport failure into a message that names the cause and the fix. A failure that is
/// not a connectivity problem (bad status, undecodable body) returns nil so callers keep their
/// generic message.
enum BackendReachability {
    // iOS reports a denied Local Network permission as an ordinary connectivity failure
    // (cannotConnectToHost / notConnectedToInternet), indistinguishable from a server that is
    // down, so the message has to name both fixes.
    static let unreachableMessage =
        "Can't reach the analysis server. Check that it is running and that your phone is on the "
        + "same Wi-Fi, and that Local Network access is on for MyServeCoach in Settings."

    private static let connectivityCodes: Set<URLError.Code> = [
        .cannotConnectToHost, .cannotFindHost, .dnsLookupFailed, .notConnectedToInternet,
        .networkConnectionLost, .timedOut, .internationalRoamingOff, .dataNotAllowed
    ]

    static func isUnreachable(_ error: Error) -> Bool {
        guard let urlError = error as? URLError else { return false }
        return connectivityCodes.contains(urlError.code)
    }
}
