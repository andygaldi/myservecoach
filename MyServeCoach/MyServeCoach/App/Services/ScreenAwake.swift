import UIKit

protocol ScreenAwakeKeeping {
    func keepAwake(_ awake: Bool)
}

/// While the idle timer is off and this app is in front, Auto-Lock does not turn the screen off.
/// The side button still locks the phone.
struct IdleTimerScreenAwake: ScreenAwakeKeeping {
    func keepAwake(_ awake: Bool) {
        UIApplication.shared.isIdleTimerDisabled = awake
    }
}
