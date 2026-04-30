import AudioToolbox
import UIKit

enum SignalAlerter {
    // System sound 1304 = "Tweet" — short, distinctive, ships with iOS.
    private static let alertSoundID: SystemSoundID = 1304

    static func alert() {
        AudioServicesPlaySystemSound(alertSoundID)
        let generator = UINotificationFeedbackGenerator()
        generator.prepare()
        generator.notificationOccurred(.success)
    }
}
