package systems.fluxo.player

import android.graphics.Bitmap

internal sealed interface PlayerCommand {
    data object ReadSettings : PlayerCommand
    data class SetLabel(val label: String) : PlayerCommand
    data class SetStartUrl(val url: String) : PlayerCommand
    class SetPin(val pin: String) : PlayerCommand
    data object Reload : PlayerCommand
    data object RestartPlayback : PlayerCommand
    data object Screenshot : PlayerCommand
}

internal sealed interface PlayerCommandResult {
    data object Accepted : PlayerCommandResult
    data class Rejected(val message: Int, val arguments: List<Any> = emptyList()) : PlayerCommandResult
    data class Settings(val deviceId: String?, val label: String, val startUrl: String?) : PlayerCommandResult
    data class Captured(val bitmap: Bitmap) : PlayerCommandResult
}
