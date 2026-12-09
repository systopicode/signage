package systems.fluxo.player

import android.app.Activity
import android.annotation.SuppressLint
import android.app.AlertDialog
import android.content.Context
import android.content.res.Configuration
import android.graphics.Bitmap
import android.graphics.Color
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.text.InputType
import android.view.MotionEvent
import android.view.PixelCopy
import android.view.View
import android.view.WindowInsets
import android.view.WindowInsetsController
import android.view.WindowManager
import android.view.inputmethod.InputMethodManager
import android.widget.EditText
import android.widget.FrameLayout
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.Toast
import android.window.OnBackInvokedDispatcher
import java.util.concurrent.Executors
import kotlin.math.roundToInt

class PlayerActivity : Activity() {
    private lateinit var root: FrameLayout
    private lateinit var videoLayer: FrameLayout
    private lateinit var panelLayer: FrameLayout
    private lateinit var panels: PlayerPanels
    private lateinit var settings: PlayerSettings
    private lateinit var kiosk: KioskMode
    private val handler = Handler(Looper.getMainLooper())
    private val pinWorker = Executors.newSingleThreadExecutor()
    private val certificateWorker = Executors.newSingleThreadExecutor()
    private var playback: PlaybackView? = null
    private var screen = Screen.Setup
    private var dialog: AlertDialog? = null
    private var lastCornerTap = 0L
    private var cornerTaps = 0
    private var lastBackPress = 0L
    private var backPresses = 0
    private var foreground = false
    private var retrySeconds = 2L
    private var retryAddress: StartAddress? = null
    private var playbackStatus = R.string.state_ready
    private var playbackMessage: String? = null
    private var preparingPin = false
    private var settingsUnlocked = false
    private var pending: PendingStart? = null
    private var playbackTimeout: Runnable? = null
    private val retry = Runnable {
        val address = retryAddress
        if (foreground && screen == Screen.Error && dialog == null && address != null) {
            play(address, reconnecting = true)
        }
    }

    private enum class Screen { Setup, Playback, Settings, Checking, Error }
    private data class SetupCredentials(val id: String, val label: String, val pin: PinCredential)
    private data class PendingStart(
        val setup: SetupCredentials? = null,
        val result: ((PlayerCommandResult) -> Unit)? = null,
    )

    @Suppress("DEPRECATION") // API 30–34 needs an explicit edge-to-edge window for the player.
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        panels = PlayerPanels(this)
        settings = PlayerSettings(this)
        kiosk = KioskMode(this)
        if (kiosk.ownsDevice && settings.deviceId != null) setTurnScreenOn(true)
        root = FrameLayout(this).apply { setBackgroundColor(getColor(R.color.fluxo_petrol)) }
        videoLayer = FrameLayout(this).apply { setBackgroundColor(Color.BLACK) }
        panelLayer = FrameLayout(this)
        root.addView(panelLayer)
        setContentView(root)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            if (Build.VERSION.SDK_INT < Build.VERSION_CODES.VANILLA_ICE_CREAM) window.setDecorFitsSystemWindows(false)
            root.setOnApplyWindowInsetsListener { _, insets ->
                val safe = insets.getInsets(WindowInsets.Type.systemBars() or WindowInsets.Type.displayCutout())
                val keyboard = insets.getInsets(WindowInsets.Type.ime()).bottom
                panelLayer.setPadding(safe.left, safe.top, safe.right, maxOf(safe.bottom, keyboard))
                insets
            }
        }
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            onBackInvokedDispatcher.registerOnBackInvokedCallback(OnBackInvokedDispatcher.PRIORITY_DEFAULT) {
                handleBack()
            }
        }
        settings.startAddress?.let { play(it) } ?: showSetup()
    }

    private fun showSetup(idValue: String = "", urlValue: String = "", labelValue: String = "") {
        show(Screen.Setup, panels.page(R.string.setup, getString(R.string.setup_intro)) {
            panels.button(this, R.string.open_demo) { play(demoAddress) }
            val id = panels.field(this, R.string.device_id, R.string.device_id_hint, InputType.TYPE_CLASS_NUMBER, 4)
            val label = panels.field(this, R.string.device_label, R.string.device_label_hint, InputType.TYPE_CLASS_TEXT, 80)
            val url = panels.field(this, R.string.start_url, R.string.start_url_hint, URL_INPUT)
            val pin = panels.field(this, R.string.pin, R.string.pin_hint, PlayerPanels.PIN_INPUT, 10)
            val repeat = panels.field(this, R.string.confirm_pin, R.string.pin_hint, PlayerPanels.PIN_INPUT, 10)
            id.setText(idValue)
            label.setText(labelValue)
            url.setText(urlValue)
            val save = panels.button(this, R.string.save_start, primary = true) save@{
                val deviceId = id.text.toString()
                if (deviceId.length != 4 || (deviceId.toIntOrNull() ?: 0) < 1001) {
                    id.error = getString(R.string.device_id_invalid)
                    return@save
                }
                val address = addressFrom(url) ?: return@save
                val value = validatedPin(pin, repeat) ?: return@save
                val location = label.text.toString()
                createPin(value) {
                    hideKeyboard(repeat)
                    play(address, PendingStart(SetupCredentials(deviceId, location, it)))
                }
            }
            panels.button(this, R.string.cert_title) { showCertificateCheck(url.text.toString()) }
            save.requestFocus()
        })
    }

    private fun showSettings() {
        if (!settingsUnlocked) {
            requestMenu()
            return
        }
        val profile = DeviceProfile.read(this)
        show(Screen.Settings, panels.page(R.string.settings, playbackMessage ?: getString(playbackStatus)) {
            panels.body(this, getString(R.string.app_version, profile.playerVersion))
            panels.body(this, "${getString(R.string.device_id)} ${settings.deviceId.orEmpty()}")
            panels.body(this, getString(if (kiosk.locked) R.string.kiosk_active else R.string.kiosk_unmanaged))
            if (kiosk.locked) panels.body(this, getString(
                if (kiosk.staysAwakeOnPower) R.string.kiosk_power_active else R.string.kiosk_power_foreground,
            ))
            val label = panels.field(this, R.string.device_label, R.string.device_label_hint, InputType.TYPE_CLASS_TEXT, 80)
            label.setText(settings.label)
            panels.button(this, R.string.save_label) {
                executeCommand(PlayerCommand.SetLabel(label.text.toString()), ::showCommandError)
                label.setText(settings.label)
                hideKeyboard(label)
                Toast.makeText(this@PlayerActivity, R.string.label_saved, Toast.LENGTH_SHORT).show()
            }
            val url = panels.field(this, R.string.start_url, R.string.start_url_hint, URL_INPUT)
            url.setText(settings.startAddress?.url.orEmpty())
            val apply = panels.button(this, R.string.apply_url, primary = true) {
                addressFrom(url)?.let {
                    hideKeyboard(url)
                    executeCommand(PlayerCommand.SetStartUrl(it.url), ::showCommandError)
                }
            }
            panels.button(this, R.string.cert_title) { showCertificateCheck(url.text.toString()) }
            panels.button(this, R.string.return_playback) { returnToPlayback() }
            panels.button(this, R.string.reload) { executeCommand(PlayerCommand.Reload, ::showCommandError) }
            panels.button(this, R.string.restart_playback) { executeCommand(PlayerCommand.RestartPlayback, ::showCommandError) }
            panels.button(this, R.string.screenshot) { previewScreenshot() }
            panels.button(this, R.string.save_pin) { changePin() }
            panels.button(this, R.string.exit_playback) { confirmExit() }
            panels.section(this, R.string.device_details)
            val browser = listOfNotNull(profile.webViewPackage, profile.webViewVersion).joinToString(" · ")
            panels.body(this, getString(
                R.string.device_profile, "${profile.manufacturer} ${profile.model}", profile.androidVersion,
                profile.androidApi, browser.ifEmpty { getString(R.string.unknown) },
                profile.displayWidth, profile.displayHeight, "%.1f".format(profile.displayRefreshHz),
            ))
            panels.body(this, getString(R.string.patch_level, profile.securityPatch.ifEmpty { getString(R.string.unknown) }))
            if (profile.television) panels.body(this, getString(R.string.tv_mode))
            panels.body(this, getString(R.string.menu_hint))
            panels.section(this, R.string.legal)
            panels.body(this, getString(R.string.legal_attribution))
            apply.requestFocus()
        })
    }

    private fun showCertificateCheck(input: String) {
        val address = StartAddress.parse(input)?.takeUnless { it.allows(PlaybackView.DEMO_URL) }
        val contents = android.widget.LinearLayout(this).apply {
            orientation = android.widget.LinearLayout.VERTICAL
            setPadding(panels.dp(24), panels.dp(4), panels.dp(24), panels.dp(16))
        }
        panels.body(contents, getString(R.string.cert_help))
        val status = panels.body(contents, if (address == null) getString(R.string.cert_enter_url) else "")
        status.accessibilityLiveRegion = View.ACCESSIBILITY_LIVE_REGION_POLITE
        val scroll = android.widget.ScrollView(this).apply { addView(contents) }
        val prompt = AlertDialog.Builder(this).setTitle(R.string.cert_title).setView(scroll)
            .setNegativeButton(R.string.close_dialog, null)
            .apply { if (address != null) setPositiveButton(R.string.cert_check, null) }.create()
        openDialog(prompt)
        if (address == null) return
        prompt.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener { button ->
            button.isEnabled = false
            status.setText(R.string.cert_checking)
            certificateWorker.execute {
                val result = ServerCertificateCheck.check(address)
                handler.post {
                    if (dialog === prompt) {
                        status.setText(result)
                        button.isEnabled = true
                    }
                }
            }
        }
    }

    internal fun executeCommand(command: PlayerCommand, reply: (PlayerCommandResult) -> Unit) {
        when (command) {
            PlayerCommand.ReadSettings -> reply(PlayerCommandResult.Settings(
                settings.deviceId, settings.label, settings.startAddress?.url,
            ))
            is PlayerCommand.SetLabel -> {
                if (command.label.length > 80) reply(PlayerCommandResult.Rejected(R.string.label_too_long))
                else {
                    settings.setLabel(command.label)
                    reply(PlayerCommandResult.Accepted)
                }
            }
            is PlayerCommand.SetStartUrl -> {
                val address = StartAddress.parse(command.url)?.takeUnless { it.allows(PlaybackView.DEMO_URL) }
                when {
                    address == null -> reply(PlayerCommandResult.Rejected(R.string.start_url_invalid))
                    pending != null -> reply(PlayerCommandResult.Rejected(R.string.command_busy))
                    settings.deviceId == null -> reply(PlayerCommandResult.Rejected(R.string.command_no_playback))
                    else -> play(address, PendingStart(result = reply))
                }
            }
            is PlayerCommand.SetPin -> {
                if (settings.deviceId == null || !PinCredential.accepts(command.pin)) {
                    reply(PlayerCommandResult.Rejected(R.string.pin_invalid))
                } else if (preparingPin) {
                    reply(PlayerCommandResult.Rejected(R.string.state_checking))
                } else createPin(command.pin, requireSameScreen = false) {
                    settings.setPin(it)
                    reply(PlayerCommandResult.Accepted)
                }
            }
            PlayerCommand.Reload, PlayerCommand.RestartPlayback -> {
                val address = settings.startAddress
                if (pending != null) reply(PlayerCommandResult.Rejected(R.string.command_busy))
                else if (address == null) reply(PlayerCommandResult.Rejected(R.string.command_no_playback))
                else {
                    val current = playback
                    if (command == PlayerCommand.Reload && current != null) {
                        showPlaying()
                        current.reload()
                    } else play(address)
                    reply(PlayerCommandResult.Accepted)
                }
            }
            PlayerCommand.Screenshot -> captureScreenshot(reply)
        }
    }

    private fun showCommandError(result: PlayerCommandResult) {
        if (result is PlayerCommandResult.Rejected) {
            Toast.makeText(this, getString(result.message, *result.arguments.toTypedArray()), Toast.LENGTH_LONG).show()
        }
    }

    private fun previewScreenshot() {
        if (!settingsUnlocked || playback == null) {
            showCommandError(PlayerCommandResult.Rejected(R.string.screenshot_failed))
            return
        }
        show(Screen.Playback)
        root.postOnAnimation {
            root.postOnAnimation {
                executeCommand(PlayerCommand.Screenshot) { result ->
                    if (settingsUnlocked && screen == Screen.Playback && dialog == null) {
                        showSettings()
                        if (result is PlayerCommandResult.Captured) {
                            val preview = ImageView(this).apply {
                                setImageBitmap(result.bitmap)
                                adjustViewBounds = true
                                maxHeight = root.height * 2 / 3
                                scaleType = ImageView.ScaleType.FIT_CENTER
                                contentDescription = getString(R.string.screenshot)
                            }
                            openDialog(AlertDialog.Builder(this).setTitle(R.string.screenshot).setView(preview)
                                .setPositiveButton(R.string.close_dialog, null).create())
                        } else showCommandError(result)
                    } else if (result is PlayerCommandResult.Captured) result.bitmap.recycle()
                }
            }
        }
    }

    private fun captureScreenshot(reply: (PlayerCommandResult) -> Unit) {
        val source = playback
        val rejected = PlayerCommandResult.Rejected(R.string.screenshot_failed)
        if (!foreground || screen != Screen.Playback || dialog != null || source == null ||
            root.width <= 0 || root.height <= 0) {
            reply(rejected)
            return
        }
        val scale = minOf(1f, 1600f / maxOf(root.width, root.height))
        val bitmap = Bitmap.createBitmap((root.width * scale).roundToInt().coerceAtLeast(1),
            (root.height * scale).roundToInt().coerceAtLeast(1), Bitmap.Config.ARGB_8888)
        try {
            PixelCopy.request(window, bitmap, { status ->
                if (status == PixelCopy.SUCCESS && foreground && screen == Screen.Playback &&
                    dialog == null && source === playback) reply(PlayerCommandResult.Captured(bitmap))
                else {
                    bitmap.recycle()
                    reply(rejected)
                }
            }, handler)
        } catch (_: IllegalArgumentException) {
            bitmap.recycle()
            reply(rejected)
        }
    }

    private fun requestMenu() {
        if (dialog != null) return
        if (settings.deviceId == null) {
            detachPlayback()
            showSetup()
            return
        }
        val input = panels.pinEntry()
        val prompt = AlertDialog.Builder(this).setTitle(R.string.pin_prompt)
            .setView(insetField(input)).setNegativeButton(R.string.cancel, null)
            .setPositiveButton(R.string.unlock, null).create()
        openDialog(prompt)
        prompt.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener { button ->
            button.isEnabled = false
            val value = input.text.toString()
            pinWorker.execute {
                val result = settings.checkPin(value)
                handler.post {
                    if (dialog !== prompt) return@post
                    button.isEnabled = true
                    if (result.accepted) {
                        settingsUnlocked = true
                        hideKeyboard(input)
                        prompt.dismiss()
                        showSettings()
                    } else {
                        input.text.clear()
                        input.error = if (result.waitSeconds > 0) getString(R.string.pin_wait, result.waitSeconds)
                            else getString(R.string.pin_wrong)
                    }
                }
            }
        }
    }

    private fun changePin() {
        if (!settingsUnlocked) return
        val fields = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(panels.dp(24), 0, panels.dp(24), 0)
        }
        val pin = panels.field(fields, R.string.new_pin, R.string.pin_hint, PlayerPanels.PIN_INPUT, 10)
        val repeat = panels.field(fields, R.string.confirm_pin, R.string.pin_hint, PlayerPanels.PIN_INPUT, 10)
        val prompt = AlertDialog.Builder(this).setTitle(R.string.save_pin).setView(fields)
            .setNegativeButton(R.string.cancel, null).setPositiveButton(R.string.save_pin, null).create()
        openDialog(prompt)
        prompt.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener { button ->
            val value = validatedPin(pin, repeat) ?: return@setOnClickListener
            button.isEnabled = false
            executeCommand(PlayerCommand.SetPin(value)) { result ->
                if (dialog === prompt) {
                    if (result == PlayerCommandResult.Accepted) prompt.dismiss()
                    else {
                        button.isEnabled = true
                        showCommandError(result)
                    }
                }
            }
        }
    }

    private fun confirmExit() {
        if (!settingsUnlocked) return
        val prompt = AlertDialog.Builder(this).setTitle(R.string.exit_playback)
            .setMessage(R.string.exit_playback_confirm).setNegativeButton(R.string.cancel, null)
            .setPositiveButton(R.string.exit_playback) { _, _ ->
                if (kiosk.leave()) {
                    settingsUnlocked = false
                    finishAndRemoveTask()
                } else Toast.makeText(this, R.string.kiosk_exit_error, Toast.LENGTH_LONG).show()
            }.create()
        openDialog(prompt)
    }

    private fun play(address: StartAddress, draft: PendingStart? = null, reconnecting: Boolean = false) {
        detachPlayback()
        handler.removeCallbacks(retry)
        pending = draft
        retryAddress = null
        if (!reconnecting) retrySeconds = 2
        playbackStatus = R.string.state_loading
        playbackMessage = null
        show(Screen.Checking, panels.page(R.string.app_name,
            getString(if (draft == null) R.string.state_loading else R.string.state_checking)) {
            if (draft != null || settings.deviceId == null) {
                panels.button(this, R.string.cancel) { cancelLoading(address) }
            }
        })
        val view = try {
            PlaybackView(this, address, playbackCallbacks)
        } catch (_: RuntimeException) {
            pending = null
            showError(R.string.loss_of_browser, null)
            return
        }
        playback = view
        root.addView(view, 0, FrameLayout.LayoutParams(-1, -1))
        playbackTimeout = Runnable { playbackCallbacks.failed(view, R.string.state_timeout) }.also {
            handler.postDelayed(it, 20_000)
        }
        view.start()
    }

    private val playbackCallbacks = object : PlaybackView.Callbacks {
        override fun loaded(view: PlaybackView) {
            if (view !== playback) return
            view.updateDemoResolution(DeviceProfile.displayMode(this@PlayerActivity))
            clearPlaybackTimeout()
            retrySeconds = 2
            val draft = pending
            pending = null
            draft?.let {
                val setup = it.setup
                if (setup != null) settings.completeSetup(setup.id, setup.label, view.address, setup.pin)
                else settings.setStartAddress(view.address)
                Toast.makeText(this@PlayerActivity, R.string.setup_saved, Toast.LENGTH_SHORT).show()
            }
            if (screen == Screen.Settings) {
                playbackStatus = R.string.state_playing
                playbackMessage = null
            } else showPlaying()
            draft?.result?.invoke(PlayerCommandResult.Accepted)
        }

        override fun failed(view: PlaybackView, reason: Int, vararg arguments: Any) {
            if (view !== playback) return
            val previousScreen = screen
            val draft = pending
            val address = view.address
            pending = null
            detachPlayback()
            if (draft != null) {
                draft.result?.invoke(PlayerCommandResult.Rejected(reason, arguments.toList()))
                if (draft.result == null) Toast.makeText(this@PlayerActivity, getString(reason, *arguments), Toast.LENGTH_LONG).show()
                if (draft.setup != null) showSetup(draft.setup.id, address.url, draft.setup.label)
                else if (settingsUnlocked) {
                    playbackMessage = getString(R.string.state_invalid_start)
                    showSettings()
                } else settings.startAddress?.let { play(it) }
                return
            }
            if (previousScreen == Screen.Settings) {
                playbackStatus = reason
                playbackMessage = getString(reason, *arguments)
                return
            }
            showError(reason, address.takeUnless { it == demoAddress }, *arguments)
        }

        override fun enterVideo(view: View) {
            if (screen != Screen.Playback) return
            videoLayer.addView(view, FrameLayout.LayoutParams(-1, -1))
            root.addView(videoLayer, 1, FrameLayout.LayoutParams(-1, -1))
        }

        override fun exitVideo() {
            videoLayer.removeAllViews()
            root.removeView(videoLayer)
        }
    }

    private fun cancelLoading(address: StartAddress) {
        if (settings.deviceId != null && !settingsUnlocked) {
            countBackPress()
            return
        }
        val draft = pending
        pending = null
        detachPlayback()
        draft?.result?.invoke(PlayerCommandResult.Rejected(R.string.command_cancelled))
        if (settings.deviceId == null) showSetup(draft?.setup?.id.orEmpty(),
            if (draft != null) address.url else "", draft?.setup?.label.orEmpty())
        else showSettings()
    }

    private fun showError(reason: Int, address: StartAddress?, vararg arguments: Any) {
        playbackStatus = reason
        playbackMessage = getString(reason, *arguments)
        retryAddress = address
        show(Screen.Error, panels.page(R.string.app_name, playbackMessage) {
            if (address != null) panels.button(this, R.string.retry, primary = true) { play(address) }
            if (settings.deviceId == null) panels.button(this, R.string.open_settings) { requestMenu() }
        })
        if (reason != R.string.state_tls && reason != R.string.state_origin) scheduleRetry()
    }

    private fun scheduleRetry() {
        handler.removeCallbacks(retry)
        if (!foreground || retryAddress == null || playbackStatus == R.string.state_tls ||
            playbackStatus == R.string.state_origin) return
        handler.postDelayed(retry, retrySeconds * 1000)
        retrySeconds = (retrySeconds * 2).coerceAtMost(60)
    }

    private fun showPlaying() {
        settingsUnlocked = false
        playbackStatus = R.string.state_playing
        playbackMessage = null
        show(Screen.Playback)
        if (foreground && settings.deviceId != null) kiosk.enter()
        playback?.requestFocus()
    }

    private fun returnToPlayback() {
        if (playback != null) showPlaying() else settings.startAddress?.let { play(it) }
    }

    private fun show(next: Screen, panel: View? = null) {
        screen = next
        panelLayer.removeAllViews()
        panelLayer.visibility = if (panel == null) View.GONE else View.VISIBLE
        if (panel != null) panelLayer.addView(panel, FrameLayout.LayoutParams(-1, -1))
        updateWindow()
        root.requestApplyInsets()
    }

    @Suppress("DEPRECATION")
    private fun updateWindow() {
        val immersive = screen == Screen.Playback && dialog == null
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            window.insetsController?.let { controller ->
                if (immersive) {
                    controller.systemBarsBehavior = WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE
                    controller.hide(WindowInsets.Type.systemBars())
                } else controller.show(WindowInsets.Type.systemBars())
            }
        } else {
            window.decorView.systemUiVisibility = if (immersive) View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY or
                View.SYSTEM_UI_FLAG_FULLSCREEN or View.SYSTEM_UI_FLAG_HIDE_NAVIGATION else 0
        }
        val keepScreenOn = kiosk.locked || screen == Screen.Playback || screen == Screen.Checking || screen == Screen.Error
        if (keepScreenOn) {
            window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        } else window.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        dialog?.window?.let { dialogWindow ->
            if (keepScreenOn) dialogWindow.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
            else dialogWindow.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        }
    }

    override fun onWindowFocusChanged(hasFocus: Boolean) {
        super.onWindowFocusChanged(hasFocus)
        if (hasFocus) updateWindow()
    }

    override fun onConfigurationChanged(newConfig: Configuration) {
        super.onConfigurationChanged(newConfig)
        root.post { playback?.updateDemoResolution(DeviceProfile.displayMode(this)) }
    }

    override fun dispatchTouchEvent(event: MotionEvent): Boolean {
        if (event.action == MotionEvent.ACTION_UP) {
            if (settings.deviceId != null && screen != Screen.Setup && screen != Screen.Settings &&
                dialog == null && event.x >= root.width - panels.dp(56) && event.y <= panels.dp(56)) {
                val now = SystemClock.uptimeMillis()
                cornerTaps = if (now - lastCornerTap < 650) cornerTaps + 1 else 1
                lastCornerTap = now
                if (cornerTaps == 7) {
                    cornerTaps = 0
                    val cancel = MotionEvent.obtain(event).apply { action = MotionEvent.ACTION_CANCEL }
                    super.dispatchTouchEvent(cancel)
                    cancel.recycle()
                    playback?.closeVideo()
                    requestMenu()
                    return true
                }
            } else {
                cornerTaps = 0
            }
        }
        return super.dispatchTouchEvent(event)
    }

    @Deprecated("Handles Android 12 and earlier")
    @SuppressLint("GestureBackNavigation") // API 33 and later use the platform dispatcher registered in onCreate.
    override fun onBackPressed() = handleBack()

    private fun handleBack() {
        when (screen) {
            Screen.Playback -> if (playback?.closeVideo() != true) countBackPress()
            Screen.Settings -> returnToPlayback()
            Screen.Checking -> playback?.address?.let(::cancelLoading)
            Screen.Error -> countBackPress()
            Screen.Setup -> finish()
        }
    }

    private fun countBackPress() {
        if (settings.deviceId == null) {
            requestMenu()
            return
        }
        val now = SystemClock.uptimeMillis()
        backPresses = if (now - lastBackPress < 850) backPresses + 1 else 1
        lastBackPress = now
        if (backPresses == 3) {
            backPresses = 0
            requestMenu()
        }
    }

    private fun openDialog(prompt: AlertDialog) {
        dialog = prompt
        prompt.setOnDismissListener {
            dialog = null
            updateWindow()
            if (screen == Screen.Error) scheduleRetry()
        }
        prompt.show()
        updateWindow()
    }

    private fun insetField(field: EditText) = FrameLayout(this).apply {
        setPadding(panels.dp(24), panels.dp(8), panels.dp(24), 0)
        addView(field, FrameLayout.LayoutParams(-1, -2))
    }

    private fun addressFrom(field: EditText): StartAddress? {
        val address = StartAddress.parse(field.text.toString())
        if (address == null || address.allows(PlaybackView.DEMO_URL)) {
            field.error = getString(R.string.start_url_invalid)
            return null
        }
        return address
    }

    private fun validatedPin(pin: EditText, repeat: EditText): String? {
        val value = pin.text.toString()
        if (!PinCredential.accepts(value)) {
            pin.error = getString(R.string.pin_invalid)
            return null
        }
        if (value != repeat.text.toString()) {
            repeat.error = getString(R.string.pin_mismatch)
            return null
        }
        return value
    }

    private fun createPin(pin: String, requireSameScreen: Boolean = true, onCreated: (PinCredential) -> Unit) {
        if (preparingPin) return
        preparingPin = true
        val originalScreen = screen
        pinWorker.execute {
            val credential = PinCredential.create(pin)
            handler.post {
                preparingPin = false
                if (!isDestroyed && !isFinishing && (!requireSameScreen || screen == originalScreen)) onCreated(credential)
            }
        }
    }

    private fun hideKeyboard(view: View) {
        (getSystemService(Context.INPUT_METHOD_SERVICE) as InputMethodManager)
            .hideSoftInputFromWindow(view.windowToken, 0)
    }

    private fun clearPlaybackTimeout() {
        playbackTimeout?.let(handler::removeCallbacks)
        playbackTimeout = null
    }

    private fun detachPlayback() {
        clearPlaybackTimeout()
        val view = playback ?: return
        playback = null
        view.closeVideo()
        root.removeView(view)
        view.destroy()
    }

    override fun onResume() {
        super.onResume()
        foreground = true
        if (settings.deviceId != null) kiosk.enter()
        updateWindow()
        playback?.onResume()
        if (screen == Screen.Error) scheduleRetry()
    }

    override fun onPause() {
        foreground = false
        handler.removeCallbacks(retry)
        playback?.onPause()
        super.onPause()
    }

    override fun onStop() {
        if (screen == Screen.Settings && !isFinishing) {
            settingsUnlocked = false
            dialog?.dismiss()
            returnToPlayback()
        }
        super.onStop()
    }

    override fun onDestroy() {
        dialog?.dismiss()
        detachPlayback()
        handler.removeCallbacksAndMessages(null)
        pinWorker.shutdownNow()
        certificateWorker.shutdownNow()
        super.onDestroy()
    }

    companion object {
        private val demoAddress = checkNotNull(StartAddress.parse(PlaybackView.DEMO_URL))
        private const val URL_INPUT = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_URI
    }
}
