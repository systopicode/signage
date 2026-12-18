package systems.fluxo.player

import android.app.Activity
import android.annotation.SuppressLint
import android.app.AlertDialog
import android.content.Context
import android.content.Intent
import android.content.res.Configuration
import android.graphics.Bitmap
import android.graphics.Color
import android.graphics.PointF
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.text.Editable
import android.text.InputType
import android.text.TextWatcher
import android.view.GestureDetector
import android.view.Gravity
import android.view.KeyEvent
import android.view.MotionEvent
import android.view.PixelCopy
import android.view.View
import android.view.Window
import android.view.WindowInsets
import android.view.WindowInsetsController
import android.view.WindowManager
import android.view.inputmethod.EditorInfo
import android.view.inputmethod.InputMethodManager
import android.widget.Button
import android.widget.CheckBox
import android.widget.EditText
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast
import android.window.OnBackInvokedDispatcher
import androidx.webkit.ProxyConfig
import androidx.webkit.ProxyController
import androidx.webkit.WebViewFeature
import org.json.JSONArray
import java.io.ByteArrayOutputStream
import java.net.URI
import java.util.concurrent.Executors
import java.util.concurrent.RejectedExecutionException
import kotlin.math.hypot
import kotlin.math.roundToInt

class PlayerActivity : Activity() {
    private lateinit var root: FrameLayout
    private lateinit var videoLayer: FrameLayout
    private lateinit var panelLayer: FrameLayout
    private lateinit var demoExit: Button
    private lateinit var panels: PlayerPanels
    private lateinit var settings: PlayerSettings
    private lateinit var kiosk: KioskMode
    private val handler = Handler(Looper.getMainLooper())
    private val officeDisplay by lazy { OfficeDisplayControls(this, handler, settings) { kiosk.ownsDevice } }
    private var officeRevision = -1L
    private var siteCertificate: SiteCertificate? = null
    private var certWatcher: Thread? = null
    private var officeProfile: PlayerOfficeProfile? = null
    private var playerWeb: PlayerWeb? = null
    @Volatile private var cmsPlayback: CmsPlaybackReport? = null
    @Volatile private var playbackArea: Pair<Int, Int>? = null
    private val endSiteDemo = Runnable { if (screen == Screen.Demo) endDemo() }
    private var siteDemoReady: ((String?) -> Unit)? = null

    private fun configuredPlayback(): StartAddress? = settings.startAddress ?: officeProfile?.playbackAddress(settings)

    private fun usesManagedPlayback(url: String): Boolean = url.isBlank() && officeProfile?.server != null

    private fun updateCmsPlayback() {
        val view = playback
        val url = view?.url
        if (view == null || url == null || screen != Screen.Playback || view.address != configuredPlayback() ||
            view.address.cmsPlayerKey() == null || !view.address.allows(url)) {
            cmsPlayback = null
            return
        }
        view.evaluateJavascript("[window.signagePlayer?.state?.url ?? null, window.signageCurrent?.version ?? null]") { value ->
            if (playback === view && screen == Screen.Playback && view.url == url) {
                val report = value?.takeIf { it.startsWith('[') }?.let(::JSONArray)
                val page = report?.opt(0) as? String
                val version = report?.optInt(1, 0)?.takeIf { it > 0 }
                cmsPlayback = page?.let { CmsPlaybackReport(it, version) }
            }
        }
    }

    private val metrics by lazy { DeviceMetrics(applicationContext) }
    private val playerWebLogo by lazy { assets.open("fluxo-logo.svg").bufferedReader().use { it.readText() } }
    private val playerWebAssets by lazy {
        mapOf(
            "/inter.woff2" to assets.open("inter.woff2").use { it.readBytes() },
            "/player-ui.css" to assets.open("player-ui.css").use { it.readBytes() },
            "/player-ui.js" to assets.open("player-ui.js").use { it.readBytes() },
        )
    }
    private val openPlayerWeb = object : Runnable {
        override fun run() {
            val profile = officeProfile ?: return
            updateCmsPlayback()
            val running = playerWeb
            if (running?.isAlive == true) {
                // A server thread can survive a link loss even when its socket no longer accepts requests.
                maintenanceWorker.execute {
                    val reachable = running.acceptsLocalConnections()
                    handler.post {
                        if (isDestroyed || playerWeb !== running) return@post
                        if (reachable) handler.postDelayed(this, 15_000)
                        else {
                            running.stop()
                            playerWeb = null
                            handler.post(this)
                        }
                    }
                }
                return
            }
            playerWeb?.stop()
            playerWeb = null
            val web = PlayerWeb(
                profile, settings, officeDisplay::state, DeviceProfile.appVersion(this@PlayerActivity),
                playerWebLogo, playerWebAssets, maintenanceServer = managementServer(),
                status = {
                    val summary = playbackSummary
                    if (summary == PlaybackSummary.Playing && profile.server != null && settings.startAddress == null && cmsPlayback == null) {
                        getString(R.string.state_waiting_for_cms) to PlaybackSummary.Loading.style
                    } else getString(summary.label) to summary.style
                },
                metrics = metrics,
                certificate = siteCertificate ?: return,
                viewport = { playbackArea },
                cmsPlayback = { cmsPlayback },
                pairing = { pairingDialog != null },
                showCode = { device, code -> handler.post { showPairing(device, code) } },
                capture = { reply -> handler.post { executeCommand(PlayerCommand.Screenshot, reply) } },
            ) { action, fields, reply ->
                handler.post { officeAction(action, fields, reply) }
            }
            try {
                web.start(5000, true)
                playerWeb = web
                handler.postDelayed(this, 15_000)
            } catch (_: java.io.IOException) {
                web.stop()
                handler.postDelayed(this, 5000)
            }
        }
    }
    private val gatewayDiscovery by lazy { GatewayDiscovery(this, handler) }
    private val playerContact by lazy {
        PlayerContact(this, handler, { DeviceProfile.displayMode(this) }, {
            if (screen == Screen.Playback || screen == Screen.Demo) {
                if (activeWeb == null) "local" else "website"
            } else null
        }, ::applyWebPolicy)
    }
    private var webPolicy: PlayerWebPolicy? = null
    private var activeWeb: PlayerWebPolicy? = null
    private var webRetry = 0L
    private var proxyActive = false
    private var proxyRequest = 0
    private var offerSetupAddress: ((StartAddress?) -> Unit)? = null
    private val pinWorker = Executors.newSingleThreadExecutor()
    private val maintenanceWorker = Executors.newSingleThreadExecutor()
    private var playback: PlaybackView? = null
    private var screen = Screen.Setup
    private var dialog: android.app.Dialog? = null
    private var lastServiceTapAt = 0L
    private var serviceTaps = 0
    private val firstServiceTap = PointF()
    private val serviceTapDetector by lazy {
        GestureDetector(this, object : GestureDetector.SimpleOnGestureListener() {
            override fun onDown(e: MotionEvent): Boolean = true

            override fun onSingleTapUp(e: MotionEvent): Boolean {
                val distance = hypot(e.x - firstServiceTap.x, e.y - firstServiceTap.y)
                if (serviceTaps == 0 || e.eventTime - lastServiceTapAt >= SERVICE_TAP_INTERVAL_MS ||
                    distance > panels.dp(48)) {
                    firstServiceTap.set(e.x, e.y)
                    serviceTaps = 0
                }
                lastServiceTapAt = e.eventTime
                return ++serviceTaps == 7
            }

            override fun onScroll(e1: MotionEvent?, e2: MotionEvent, distanceX: Float, distanceY: Float): Boolean {
                serviceTaps = 0
                return false
            }

            override fun onLongPress(e: MotionEvent) {
                serviceTaps = 0
            }
        }).apply { setOnDoubleTapListener(null) }
    }
    private var serviceBackPressedAt: Long? = null
    private var foreground = false
    private var retrySeconds = 2L
    private var retryAddress: StartAddress? = null
    private var playbackStatus = R.string.state_ready
    private var playbackMessage: String? = null
    @Volatile private var playbackSummary = PlaybackSummary.Ready
    private var preparingPin = false
    private var captureGeneration = 0L
    private var capturePending = false
    private var nextCaptureAt = 0L
    private var demoFallback = true
    private var maintenanceUntil = 0L
    private var lastPlaybackImage: ByteArray? = null
    private var settingsUnlocked = false
        set(value) {
            field = value
            if (!value) lastPlaybackImage = null
        }
    private val lockSettings = Runnable {
        if (settingsUnlocked && SystemClock.elapsedRealtime() >= maintenanceUntil) {
            dialog?.dismiss()
            returnToPlayback()
        }
    }
    private var pending: PendingStart? = null
    private var playbackTimeout: Runnable? = null
    private val retry = Runnable {
        val address = retryAddress
        if (foreground && screen == Screen.Error && dialog == null && address != null) {
            play(address, reconnecting = true)
        }
    }

    private enum class Screen { Setup, Playback, Demo, Settings, Checking, Error }
    private val playbackControlsLocked: Boolean
        get() = dialog == null && when (screen) {
            Screen.Playback -> true
            Screen.Checking, Screen.Error -> settings.deviceId != null && !settingsUnlocked &&
                playback?.address != demoAddress
            else -> false
        }

    private data class SetupCredentials(val id: String, val label: String, val pin: PinCredential, val admin: PinCredential?)
    private data class LocalConfiguration(val id: String, val label: String, val address: StartAddress)
    private data class PendingStart(
        val setup: SetupCredentials? = null,
        val local: LocalConfiguration? = null,
        val result: ((PlayerCommandResult) -> Unit)? = null,
    )

    @Suppress("DEPRECATION") // API 30–34 needs an explicit edge-to-edge window for the player.
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        Integrity.start(applicationContext)
        panels = PlayerPanels(this, ::showWebsite)
        settings = PlayerSettings(this)
        kiosk = KioskMode(this)
        if (kiosk.ownsDevice && settings.deviceId != null) setTurnScreenOn(true)
        root = FrameLayout(this).apply { setBackgroundColor(getColor(R.color.fluxo_petrol)) }
        videoLayer = FrameLayout(this).apply { setBackgroundColor(Color.BLACK) }
        panelLayer = FrameLayout(this).apply { setBackgroundColor(getColor(R.color.fluxo_petrol)) }
        root.addView(panelLayer)
        demoExit = panels.actionButton(R.string.exit_demo, primary = true, action = ::endDemo)
            .apply { visibility = View.GONE }
        root.addView(demoExit, FrameLayout.LayoutParams(-2, -2, Gravity.TOP or Gravity.CENTER_HORIZONTAL))
        root.addOnLayoutChangeListener { _, left, top, right, bottom, _, _, _, _ ->
            playbackArea = (right - left) to (bottom - top)
            val position = demoExit.layoutParams as FrameLayout.LayoutParams
            val margin = maxOf(panels.dp(24), (bottom - top) / 12)
            if (position.topMargin != margin) {
                position.topMargin = margin
                demoExit.layoutParams = position
            }
        }
        setContentView(root)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            if (Build.VERSION.SDK_INT < Build.VERSION_CODES.VANILLA_ICE_CREAM) window.setDecorFitsSystemWindows(false)
            root.setOnApplyWindowInsetsListener { _, insets ->
                if (kiosk.locked) keepKioskBarsHidden(window, insets)
                val safe = insets.getInsets(WindowInsets.Type.systemBars() or WindowInsets.Type.displayCutout())
                val keyboard = insets.getInsets(WindowInsets.Type.ime()).bottom
                if (panelLayer.getChildAt(0) is PlayerPanels.Splash) panelLayer.setPadding(0, 0, 0, 0)
                else panelLayer.setPadding(safe.left, safe.top, safe.right, maxOf(safe.bottom, keyboard))
                insets
            }
        }
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            onBackInvokedDispatcher.registerOnBackInvokedCallback(OnBackInvokedDispatcher.PRIORITY_DEFAULT) {
                handleBack()
            }
        }
        officeDisplay.restoreOutput()
        refreshOfficeProfile()
        configuredPlayback()?.let { play(it) } ?: if (officeProfile != null) startDemo() else showSetup()
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        val hadOfficeProfile = officeProfile != null
        refreshOfficeProfile()
        if (!hadOfficeProfile && officeProfile != null && screen == Screen.Setup) {
            configuredPlayback()?.let { play(it) } ?: startDemo()
        }
    }

    private fun refreshOfficeProfile() {
        val revision = PlayerOfficeProfile.revision(this)
        if (officeRevision == revision) return
        officeRevision = revision
        handler.removeCallbacks(openPlayerWeb)
        playerWeb?.stop()
        playerWeb = null
        certWatcher?.interrupt()
        officeProfile = runCatching { PlayerOfficeProfile.read(this) }.getOrNull()
        siteCertificate = officeProfile?.let { SiteCertificate(applicationContext, it) }
        certWatcher = siteCertificate?.watch { message ->
            handler.post { if (foreground) Toast.makeText(this, message, Toast.LENGTH_LONG).show() }
        }
        if (officeProfile != null) {
            handler.post(openPlayerWeb)
            if (kiosk.ownsDevice) {
                PlayerBranding.setDeviceName(this, settings.deviceId)
                updateOfficeWallpaper()
            }
        }
    }

    private fun updateOfficeWallpaper() {
        if (officeProfile == null || !kiosk.ownsDevice) return
        val portrait = resources.configuration.orientation == Configuration.ORIENTATION_PORTRAIT
        val bounds = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R)
            windowManager.maximumWindowMetrics.bounds else null
        val mode = DeviceProfile.displayMode(this)
        val size = PlayerBranding.wallpaperSize(
            bounds?.width() ?: mode?.physicalWidth ?: 1920,
            bounds?.height() ?: mode?.physicalHeight ?: 1080,
            portrait,
        )
        maintenanceWorker.execute { PlayerBranding.installWallpaper(applicationContext, size) }
    }

    private fun officeAction(action: String, fields: Map<String, String>, reply: (String?) -> Unit) {
        if (isFinishing || isDestroyed || pending != null || preparingPin || dialog != null) {
            reply("The PLAYER is busy. Try again.")
            return
        }
        when (action) {
            "/certificate" -> {
                val cert = siteCertificate ?: return reply("Office setup required.")
                maintenanceWorker.execute { reply(cert.upload(fields["certificate"].orEmpty())) }
            }
            "/site-label" -> {
                val label = fields["label"].orEmpty().trim()
                if (label.length !in 1..80 || label.any { it.isISOControl() }) {
                    reply("Invalid device name.")
                    return
                }
                settings.setLabel(label)
                reply(null)
            }
            "/playback-scroll" -> {
                setPageScrolling(fields["scroll"] == "1")
                reply(null)
            }
            "/display-rotation" -> officeDisplay.rotate(fields["rotation"], reply)
            "/display-output" -> officeDisplay.apply(fields["mode"], fields["rotation"], reply)
            "/demo" -> {
                startDemo()
                reply(null)
            }
            "/site-demo-start" -> {
                if (screen == Screen.Demo) {
                    handler.removeCallbacks(endSiteDemo)
                    handler.postDelayed(endSiteDemo, 90_000)
                    reply(null)
                    return
                }
                startDemo()
                siteDemoReady = reply
                handler.postDelayed({
                    if (siteDemoReady === reply) {
                        siteDemoReady = null
                        reply("The test pattern did not start in time.")
                    }
                }, 8_000)
            }
            "/site-demo-end" -> {
                if (screen == Screen.Demo) endDemo()
                reply(null)
            }
            "/play", "/reload" -> {
                if (action == "/play" || screen == Screen.Demo || screen == Screen.Error) {
                    demoFallback = false
                    reply(if (retryConfiguredPlayback()) null else getString(playbackStatus))
                } else executeCommand(PlayerCommand.Reload) { reply(officeError(it)) }
            }
            "/save" -> {
                val current = settings.deviceId
                val id = fields["id"].orEmpty()
                if (current != null && id != current) {
                    reply("Device ID cannot be changed.")
                    return
                }
                val label = fields["label"].orEmpty().trim()
                val url = fields["url"].orEmpty().trim()
                val managed = usesManagedPlayback(url)
                val address = url.takeIf { it.length <= 2048 }?.let(StartAddress::fromInput)
                    ?.takeUnless { it.allows(PlaybackView.DEMO_URL) }
                val pin = fields["pin"].orEmpty()
                val password = if (current == null) fields["admin"].orEmpty() else ""
                if (current == null && (!PinCredential.adminValid(password) || password != fields["repeatAdmin"])) {
                    reply(getString(R.string.admin_invalid))
                    return
                }
                val scrolling = fields["scroll"] == "1"
                val saveScrolling = fields["web_page"] == "1"
                val error = when {
                    !id.matches(Regex("[0-9]{4}")) || id.toInt() < 1001 -> R.string.device_id_invalid
                    label.length > 80 -> R.string.label_too_long
                    address == null && !managed -> R.string.start_url_invalid
                    (current == null || pin.isNotEmpty()) && !PinCredential.canSet(pin) ->
                        if (PinCredential.accepts(pin)) R.string.pin_weak else R.string.pin_invalid
                    else -> null
                }
                if (error != null) {
                    reply(getString(error))
                    return
                }
                fun save(credential: PinCredential?, admin: PinCredential?) {
                    val previous = settings.startAddress
                    if (managed || (current != null && address == previous)) {
                        if (credential == null) settings.setConfiguration(id, label, address)
                        else settings.completeSetup(id, label, address, credential, admin)
                        if (saveScrolling) setPageScrolling(scrolling)
                        if (kiosk.ownsDevice && id != current) PlayerBranding.setDeviceName(this, id)
                        refreshPlayerContact()
                        if (managed && (current == null || previous != null)) retryConfiguredPlayback()
                        reply(null)
                        return
                    }
                    val start = checkNotNull(address)
                    val result: (PlayerCommandResult) -> Unit = {
                        if (it == PlayerCommandResult.Accepted && saveScrolling) setPageScrolling(scrolling)
                        reply(officeError(it))
                    }
                    val draft = if (credential == null) PendingStart(local = LocalConfiguration(id, label, start), result = result)
                        else PendingStart(setup = SetupCredentials(id, label, credential, admin), result = result)
                    play(start, draft)
                }
                if (pin.isEmpty()) save(null, null)
                else createCredentials(pin, password, requireSameScreen = false, onCreated = ::save)
            }
        }
    }

    private fun setPageScrolling(enabled: Boolean) {
        settings.pageScrolling = enabled
        playback?.setPageScrolling(enabled)
    }

    private fun officeError(result: PlayerCommandResult): String? =
        (result as? PlayerCommandResult.Rejected)?.let { getString(it.message, *it.arguments.toTypedArray()) }

    private fun showSetup(idValue: String = "", urlValue: String = "", labelValue: String = "") {
        gatewayDiscovery.stop()
        if (officeProfile != null) {
            show(Screen.Setup, panels.page(R.string.setup, footerVersion = DeviceProfile.appVersion(this)) {
                panels.body(this, getString(R.string.office_setup_hint))
                if (SystemClock.elapsedRealtime() < maintenanceUntil) {
                panels.button(this, R.string.lock_admin) {
                    maintenanceUntil = 0L
                    handler.removeCallbacks(lockSettings)
                    handler.postDelayed(lockSettings, 180_000L)
                    showSettings()
                }
            } else panels.button(this, R.string.unlock_admin) { requestMenu(true) }
            panels.button(this, R.string.open_demo, action = ::startDemo)
            })
            return
        }
        show(Screen.Setup, panels.page(R.string.setup, footerVersion = DeviceProfile.appVersion(this)) {
            panels.body(this, getString(kioskStatus()))
            val demo = panels.button(this, R.string.open_demo, action = ::startDemo)
            val id = panels.field(this, R.string.device_id, R.string.device_id_hint, InputType.TYPE_CLASS_NUMBER,
                4, prefix = PlayerBranding.DEVICE_PREFIX)
            panels.body(this, getString(R.string.device_id_help))
            val label = panels.field(this, R.string.device_label, R.string.device_label_hint, InputType.TYPE_CLASS_TEXT, 80)
            val url = panels.field(this, R.string.start_url, R.string.start_url_hint, URL_INPUT)
            val suggested = panels.body(this, getString(R.string.start_url_suggested)).apply { visibility = View.GONE }
            panels.button(this, R.string.cms_start_url) { showCmsStartUrl(url) }
            panels.body(this, getString(R.string.setup_record))
            val pin = panels.field(this, R.string.pin, R.string.pin_hint, PlayerPanels.PIN_INPUT, 10)
            val repeat = panels.field(this, R.string.confirm_pin, R.string.pin_hint, PlayerPanels.PIN_INPUT, 10)
            val passwordType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_PASSWORD
            val admin = panels.field(this, R.string.admin_new, R.string.admin_hint, passwordType, 96)
            val confirm = panels.field(this, R.string.admin_repeat, R.string.admin_hint, passwordType, 96)
            id.setText(idValue)
            label.setText(labelValue)
            url.setText(urlValue)
            offerSetupAddress = if (urlValue.isEmpty()) setupUrlSuggestion(label, url, suggested) else null
            panels.button(this, R.string.save_start, primary = true) save@{
                val deviceId = validatedId(id) ?: return@save
                val address = addressFrom(url) ?: return@save
                val value = validatedPin(pin, repeat) ?: return@save
                val location = label.text.toString()
                val password = admin.text.toString()
                if (!PinCredential.adminValid(password) || password != confirm.text.toString()) {
                    confirm.error = getString(R.string.admin_invalid)
                    return@save
                }
                createCredentials(value, password) { credential, verifier ->
                    hideKeyboard(confirm)
                    play(address, PendingStart(SetupCredentials(deviceId, location, credential, verifier)))
                }
            }
            panels.body(this, getString(R.string.menu_hint))
            panels.button(this, R.string.cert_title) { showCertificateCheck(url.text.toString()) }
            panels.button(this, R.string.kiosk_title, action = ::showKioskCheck)
            panels.button(this, R.string.display_title, action = ::showLocalDisplay)
            if (!kiosk.locked && PlayerBranding.canOfferHomeShortcut(this@PlayerActivity)) {
                panels.button(this, R.string.add_home_shortcut) {
                    PlayerBranding.offerHomeShortcut(this@PlayerActivity)
                }
            }
            demo.requestFocus()
        })
        if (foreground) offerSetupAddress?.let(gatewayDiscovery::start)
    }

    private fun setupUrlSuggestion(label: EditText, url: EditText, note: TextView): (StartAddress?) -> Unit {
        var server: StartAddress? = null
        var handEdited = false
        var applyingSuggestion = false

        fun update() {
            if (handEdited) return
            val suggestion = server?.let { discoveredStartUrl(it, label.text.toString()) }.orEmpty()
            if (url.text.toString() != suggestion) {
                applyingSuggestion = true
                url.setText(suggestion)
                applyingSuggestion = false
            }
            note.visibility = if (suggestion.isEmpty()) View.GONE else View.VISIBLE
        }

        label.onTextChange(::update)
        url.onTextChange {
            if (!applyingSuggestion) {
                handEdited = true
                note.visibility = View.GONE
            }
        }
        return { detected ->
            server = detected
            update()
        }
    }

    private fun EditText.onTextChange(action: () -> Unit) {
        addTextChangedListener(object : TextWatcher {
            override fun beforeTextChanged(text: CharSequence?, start: Int, count: Int, after: Int) = Unit
            override fun onTextChanged(text: CharSequence?, start: Int, before: Int, count: Int) = Unit
            override fun afterTextChanged(text: Editable?) = action()
        })
    }

    private fun showSettings(edits: LocalConfiguration? = null, message: String? = playbackMessage) {
        if (!settingsUnlocked) {
            requestMenu()
            return
        }
        val interrupted = pending
        pending = null
        handler.removeCallbacks(retry)
        detachPlayback()
        interrupted?.result?.invoke(PlayerCommandResult.Rejected(R.string.command_cancelled))

        val profile = DeviceProfile.read(this)
        val deviceId = settings.deviceId.orEmpty()
        val startUrl = (edits?.address ?: settings.startAddress)?.url.orEmpty()
        val summary = if (message == null) PlaybackSummary.Config else PlaybackSummary.Unavailable
        show(Screen.Settings, panels.page(R.string.settings, footerVersion = profile.playerVersion) {
            if (settings.label.isNotBlank()) panels.body(this, settings.label)
            panels.body(this, getString(R.string.device_id_readonly, PlayerBranding.DEVICE_PREFIX + deviceId))
            panels.section(this, R.string.playback)
            panels.body(this, message ?: getString(summary.label)).setTextColor(getColor(summary.color))
            panels.button(this, R.string.lock_config, primary = true, action = ::returnToPlayback)

            if (SystemClock.elapsedRealtime() < maintenanceUntil) {
                panels.button(this, R.string.lock_admin) {
                    maintenanceUntil = 0L
                    handler.removeCallbacks(lockSettings)
                    handler.postDelayed(lockSettings, 180_000L)
                    showSettings()
                }
            } else panels.button(this, R.string.unlock_admin) { requestMenu(true) }
            panels.button(this, R.string.open_demo, action = ::startDemo)
            panels.button(this, R.string.cert_title) { showCertificateCheck(configuredPlayback()?.url.orEmpty()) }
            addView(CheckBox(this@PlayerActivity).apply {
                setText(R.string.allow_page_scroll)
                isChecked = settings.pageScrolling
                setOnCheckedChangeListener { _, checked -> setPageScrolling(checked) }
            })

            panels.button(this, R.string.display_title, action = ::showLocalDisplay)
            lastPlaybackImage?.let { jpeg ->
                panels.button(this, R.string.last_image) {
                    val preview = android.widget.ImageView(this@PlayerActivity).apply {
                        adjustViewBounds = true
                        setImageBitmap(android.graphics.BitmapFactory.decodeByteArray(jpeg, 0, jpeg.size))
                    }
                    openDialog(AlertDialog.Builder(this@PlayerActivity).setView(preview)
                        .setNegativeButton(R.string.close_dialog, null).create())
                }
            }
            if (SystemClock.elapsedRealtime() >= maintenanceUntil) {
                panels.body(this, getString(R.string.admin_required))
                return@page
            }
            val site = officeProfile
            if (site?.server != null && settings.startAddress == null && deviceId.isNotBlank()) {
                val feedback = panels.body(this, "")
                panels.button(this, R.string.connection_code, primary = true) {
                    feedback.text = "…"
                    maintenanceWorker.execute {
                        val code = site.connectionCode(deviceId)
                        handler.post {
                            if (settingsUnlocked && screen == Screen.Settings && feedback.isAttachedToWindow) {
                                feedback.text = if (code == null) "Check the SERVER certificate, connection and registration." else ""
                                if (code != null) showPairing(deviceId, code)
                            }
                        }
                    }
                }
            }
            val device = LinearLayout(this@PlayerActivity).apply {
                orientation = LinearLayout.VERTICAL
                val label = panels.field(this, R.string.device_label, R.string.device_label_hint, InputType.TYPE_CLASS_TEXT, 80)
                val url = panels.field(this, R.string.start_url, R.string.start_url_hint, URL_INPUT)
                panels.button(this, R.string.cms_start_url) { showCmsStartUrl(url) }
                label.setText(edits?.label ?: settings.label)
                url.setText(startUrl)
                panels.button(this, R.string.save_settings, primary = true) save@{
                    val managed = usesManagedPlayback(url.text.toString())
                    val address = if (managed) null else addressFrom(url) ?: return@save
                    val deviceLabel = label.text.toString().trim()
                    hideKeyboard(url)
                    if (managed || address == settings.startAddress) {
                        settings.setConfiguration(deviceId, deviceLabel, address)
                        refreshPlayerContact()
                        returnToPlayback()
                    } else {
                        val customAddress = checkNotNull(address)
                        play(customAddress, PendingStart(local = LocalConfiguration(deviceId, deviceLabel, customAddress)))
                    }
                }
            }
            panels.disclosure(this, R.string.device_settings, expanded = edits != null, content = device)
            val maintenance = LinearLayout(this@PlayerActivity).apply {
                orientation = LinearLayout.VERTICAL
                panels.button(this, R.string.kiosk_title, action = ::showKioskCheck)
                panels.button(this, R.string.save_pin, action = ::changePin)
                if (kiosk.ownsDevice) panels.button(this, R.string.restart_device, action = ::confirmDeviceRestart)
                panels.button(this, R.string.exit_playback, action = ::confirmExit)
                panels.section(this, R.string.device_details)
                panels.body(this, getString(kioskStatus())).setTextColor(getColor(
                    if (kiosk.locked) R.color.fluxo_status_good else R.color.fluxo_status_warning,
                ))
                val browser = listOfNotNull(profile.webViewPackage, profile.webViewVersion).joinToString(" · ")
                panels.body(this, getString(
                    R.string.device_profile, "${profile.manufacturer} ${profile.model}", profile.androidVersion,
                    profile.androidApi, browser.ifEmpty { getString(R.string.unknown) },
                    profile.displayWidth, profile.displayHeight, "%.1f".format(profile.displayRefreshHz),
                ))
                val reading = metrics.read()
                panels.body(this, getString(R.string.device_uptime, reading.uptime))
                panels.body(this, getString(R.string.ram_available, reading.memory))
                panels.body(this, getString(R.string.usb_devices, reading.usb))
                panels.body(this, getString(R.string.cpu_temperature, reading.temperatureText))
                panels.body(this, getString(R.string.storage_used, reading.storageText))
                panels.body(this, "Software integrity · " + Integrity.label)
                panels.body(this, getString(R.string.patch_level, profile.securityPatch.ifEmpty { getString(R.string.unknown) }))
                if (profile.television) panels.body(this, getString(R.string.tv_mode))
                if (kiosk.locked) panels.body(this, getString(
                    if (kiosk.staysAwakeOnPower) R.string.kiosk_power_active else R.string.kiosk_power_foreground,
                ))
            }
            panels.disclosure(this, R.string.maintenance, content = maintenance)
        })
    }

    private fun showCmsStartUrl(url: EditText) {
        if (dialog != null) return
        val current = StartAddress.fromInput(url.text.toString())
        val fields = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(panels.dp(24), 0, panels.dp(24), panels.dp(16))
            isFocusableInTouchMode = true
        }
        panels.body(fields, getString(R.string.cms_start_url_help))
        val server = panels.field(fields, R.string.cms_server, R.string.cms_server_hint, URL_INPUT)
        val key = panels.field(fields, R.string.cms_player_key, R.string.cms_player_key_hint, URL_INPUT)
        server.setText(current?.originUrl().orEmpty())
        key.setText(current?.cmsPlayerKey().orEmpty())
        val contents = ScrollView(this).apply { addView(fields) }
        val prompt = AlertDialog.Builder(this).setTitle(R.string.cms_start_url).setView(contents)
            .setNegativeButton(R.string.cancel, null).setPositiveButton(R.string.use_start_url, null).create()
        openDialog(prompt)
        fields.requestFocus()
        prompt.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener {
            val address = addressFrom(server) ?: return@setOnClickListener
            val target = address.cmsPlayerAddress(key.text.toString()) ?: run {
                key.requestFocus()
                key.error = getString(R.string.cms_player_key_invalid)
                return@setOnClickListener
            }
            hideKeyboard(key)
            url.setText(target.url)
            prompt.dismiss()
        }
    }

    private fun showWebsite() {
        if (dialog != null) return
        val address = checkNotNull(StartAddress.parse("https://fluxo.systems/fluxo-signage/"))
        val contents = FrameLayout(this).apply {
            minimumHeight = (resources.displayMetrics.heightPixels * 0.70f).roundToInt()
        }
        val status = panels.text(getString(R.string.state_loading), 16f).apply {
            gravity = Gravity.CENTER
            setBackgroundColor(getColor(R.color.fluxo_background))
            setPadding(panels.dp(16), panels.dp(16), panels.dp(16), panels.dp(16))
            accessibilityLiveRegion = View.ACCESSIBILITY_LIVE_REGION_POLITE
        }
        val callbacks = object : PlaybackView.Callbacks {
            override fun loaded(view: PlaybackView) {
                status.visibility = View.INVISIBLE
            }

            override fun failed(view: PlaybackView, reason: Int, vararg arguments: Any) {
                view.visibility = View.GONE
                status.setText(R.string.website_unavailable)
                status.visibility = View.VISIBLE
            }

            override fun enterVideo(view: View) = Unit
            override fun exitVideo() = Unit
        }
        val view = createPlaybackView(address, callbacks, lockViewport = false) ?: run {
            Toast.makeText(this, R.string.loss_of_browser, Toast.LENGTH_LONG).show()
            return
        }
        contents.addView(view, FrameLayout.LayoutParams(-1, -1))
        contents.addView(status, FrameLayout.LayoutParams(-1, -1))
        val prompt = AlertDialog.Builder(this)
            .setTitle(R.string.website_name)
            .setView(contents)
            .setNegativeButton(R.string.close_dialog, null)
            .create()
        openDialog(prompt) {
            contents.removeView(view)
            view.destroy()
        }
        view.start()
    }

    private fun kioskStatus(): Int = when {
        kiosk.locked -> R.string.kiosk_active
        kiosk.available -> R.string.kiosk_available
        else -> R.string.kiosk_unmanaged
    }

    private fun showKioskCheck() {
        val status = kioskStatus()
        val help = when (status) {
            R.string.kiosk_active -> getString(R.string.kiosk_help_active)
            R.string.kiosk_available -> getString(R.string.kiosk_help_available)
            else -> {
                val admin = "$packageName/${FluxoDeviceAdmin::class.java.name}"
                getString(R.string.kiosk_help_unmanaged, admin)
            }
        }
        val prompt = AlertDialog.Builder(this).setTitle(R.string.kiosk_title)
            .setMessage("${getString(status)}\n\n$help")
            .setPositiveButton(R.string.close_dialog, null)
            .create()
        openDialog(prompt)
    }

    private fun showLocalDisplay() {
        val state = officeDisplay.state()
        val active = state.activeMode?.officeLabel() ?: getString(R.string.unknown)
        val keys = listOf(OfficeDisplayControls.AUTO) + state.modes.map { it.officeKey() }
        val options = listOf(getString(R.string.display_auto)) + state.modes.map { it.officeLabel() }
        val fields = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(panels.dp(24), 0, panels.dp(24), panels.dp(12))
        }
        panels.body(fields, getString(R.string.display_active, active)).setTextColor(getColor(
            if (state.activeMode == null) R.color.fluxo_status_warning else R.color.fluxo_status_good,
        ))
        val output = panels.select(fields, R.string.display_output, options + getString(R.string.display_custom),
            keys.indexOf(state.selectedMode).coerceAtLeast(0))
        val manual = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; visibility = View.GONE }
        fields.addView(manual)
        val number = InputType.TYPE_CLASS_NUMBER
        val width = panels.field(manual, R.string.display_width, R.string.display_width, number, 5)
        val height = panels.field(manual, R.string.display_height, R.string.display_height, number, 5)
        val hz = panels.field(manual, R.string.display_hz, R.string.display_hz,
            number or InputType.TYPE_NUMBER_FLAG_DECIMAL, 8)
        state.activeMode?.let {
            width.setText(it.physicalWidth.toString())
            height.setText(it.physicalHeight.toString())
            hz.setText(it.officeRate().removeSuffix(" Hz"))
        }
        output.onItemSelectedListener = object : android.widget.AdapterView.OnItemSelectedListener {
            override fun onItemSelected(parent: android.widget.AdapterView<*>, item: View?, position: Int, id: Long) {
                manual.visibility = if (position == keys.size) View.VISIBLE else View.GONE
            }
            override fun onNothingSelected(parent: android.widget.AdapterView<*>) = Unit
        }
        val rotation = state.rotation?.let { current ->
            panels.select(fields, R.string.display_rotation, OfficeRotation.entries.map { it.label(state.activeMode) },
                current.ordinal)
        }
        val scroll = android.widget.ScrollView(this).apply { addView(fields) }
        val dialog = AlertDialog.Builder(this).setTitle(R.string.display_title).setView(scroll)
            .setNegativeButton(R.string.close_dialog, null)
            .setPositiveButton(R.string.display_apply, null).create()
        openDialog(dialog)
        dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener {
            if (settings.deviceId != null && !settingsUnlocked) {
                dialog.dismiss()
                return@setOnClickListener
            }
            val rate = hz.text.toString().replace(',', '.').toDoubleOrNull()
            val mode = keys.getOrNull(output.selectedItemPosition) ?: state.modes.firstOrNull {
                it.physicalWidth == width.text.toString().toIntOrNull() &&
                    it.physicalHeight == height.text.toString().toIntOrNull() &&
                    rate != null && kotlin.math.abs(it.refreshRate - rate) < 0.00051
            }?.officeKey()
            if (mode == null) {
                hz.error = getString(R.string.display_match)
                return@setOnClickListener
            }
            dialog.dismiss()
            val value = rotation?.let { OfficeRotation.entries[it.selectedItemPosition].rotation.toString() }
            officeDisplay.apply(mode, value) { error ->
                if (!isDestroyed) Toast.makeText(this, error ?: getString(R.string.display_applied), Toast.LENGTH_LONG).show()
            }
        }
    }

    private fun showCertificateCheck(input: String) {
        val address = StartAddress.fromInput(input)?.takeUnless { it.allows(PlaybackView.DEMO_URL) }
        val contents = android.widget.LinearLayout(this).apply {
            orientation = android.widget.LinearLayout.VERTICAL
            setPadding(panels.dp(24), panels.dp(4), panels.dp(24), panels.dp(16))
        }
        panels.body(contents, getString(R.string.cert_help))
        val status = panels.body(contents, if (address == null) getString(R.string.cert_enter_url) else "")
        status.setTextColor(getColor(R.color.fluxo_status_warning))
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
            maintenanceWorker.execute {
                val result = ServerCertificateCheck.check(address)
                handler.post {
                    if (dialog === prompt) {
                        status.setText(result)
                        status.setTextColor(getColor(when (result) {
                            R.string.cert_fluxo_ready -> R.color.fluxo_status_good
                            R.string.cert_tls_ready -> R.color.fluxo_status_warning
                            else -> R.color.fluxo_status_error
                        }))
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
                } else if (!PinCredential.canSet(command.pin)) {
                    reply(PlayerCommandResult.Rejected(R.string.pin_weak))
                } else if (preparingPin) {
                    reply(PlayerCommandResult.Rejected(R.string.state_checking))
                } else createPin(command.pin, requireSameScreen = false) {
                    settings.setPin(it)
                    reply(PlayerCommandResult.Accepted)
                }
            }
            PlayerCommand.Reload, PlayerCommand.RestartPlayback -> {
                val address = configuredPlayback()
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

    private fun captureScreenshot(reply: (PlayerCommandResult) -> Unit) {
        val source = playback
        val generation = captureGeneration
        val rejected = PlayerCommandResult.Rejected(R.string.screenshot_failed)
        fun canCapture() = foreground && !isDestroyed && !isFinishing && source != null && playback === source &&
            (screen == Screen.Playback || screen == Screen.Demo) && dialog == null && captureGeneration == generation
        if (!canCapture() || root.width <= 0 || root.height <= 0 || capturePending ||
            SystemClock.elapsedRealtime() < nextCaptureAt) {
            reply(rejected)
            return
        }
        capturePending = true
        nextCaptureAt = SystemClock.elapsedRealtime() + 1_000
        fun complete(result: PlayerCommandResult) {
            capturePending = false
            reply(if (canCapture()) result else rejected)
        }
        val scale = minOf(1f, 1600f / maxOf(root.width, root.height))
        val bitmap = Bitmap.createBitmap((root.width * scale).roundToInt().coerceAtLeast(1),
            (root.height * scale).roundToInt().coerceAtLeast(1), Bitmap.Config.ARGB_8888)
        try {
            PixelCopy.request(window, bitmap, { status ->
                if (status != PixelCopy.SUCCESS || !canCapture()) {
                    bitmap.recycle()
                    complete(rejected)
                } else {
                    try {
                        maintenanceWorker.execute {
                            val jpeg = try {
                                val bytes = ByteArrayOutputStream()
                                if (bitmap.compress(Bitmap.CompressFormat.JPEG, 82, bytes) &&
                                    bytes.size() in 1..MAX_SCREENSHOT_BYTES) bytes.toByteArray() else null
                            } catch (_: RuntimeException) {
                                null
                            } finally {
                                bitmap.recycle()
                            }
                            handler.post { complete(jpeg?.let { PlayerCommandResult.Captured(it) } ?: rejected) }
                        }
                    } catch (_: RejectedExecutionException) {
                        bitmap.recycle()
                        complete(rejected)
                    }
                }
            }, handler)
        } catch (_: IllegalArgumentException) {
            bitmap.recycle()
            complete(rejected)
        }
    }

    private fun requestMenu(elevate: Boolean = false) {
        if (elevate && !settingsUnlocked) return
        if (dialog != null) return
        if (settings.deviceId == null) {
            detachPlayback()
            showSetup()
            return
        }
        lateinit var input: EditText
        lateinit var unlock: Button
        val prompt = if (elevate) {
            val fields = LinearLayout(this).apply {
                orientation = LinearLayout.VERTICAL
                setPadding(panels.dp(24), 0, panels.dp(24), panels.dp(12))
            }
            panels.body(fields, getString(R.string.admin_duration))
            input = panels.field(fields, R.string.admin_login, R.string.admin_hint,
                InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_PASSWORD, 96)
            AlertDialog.Builder(this).setTitle(R.string.unlock_admin).setView(fields)
                .setNegativeButton(R.string.cancel, null).setPositiveButton(R.string.unlock, null).create()
        } else {
            val login = android.app.Dialog(this, android.R.style.Theme_Material_Light_NoActionBar)
            login.setContentView(panels.page(R.string.settings, footerVersion = DeviceProfile.appVersion(this), linkWebsite = false) {
                input = panels.field(this, R.string.pin_prompt, R.string.pin_hint, PlayerPanels.PIN_INPUT, 10)
                unlock = panels.button(this, R.string.unlock, true) {}
                panels.button(this, R.string.cancel) { login.cancel() }
            })
            login
        }
        input.imeOptions = EditorInfo.IME_ACTION_DONE
        prompt.setCanceledOnTouchOutside(false)
        prompt.window?.setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_STATE_ALWAYS_VISIBLE or
            WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE)
        input.requestFocus()
        openDialog(prompt)
        if (prompt is AlertDialog) unlock = prompt.getButton(AlertDialog.BUTTON_POSITIVE)
        else prompt.window?.setLayout(-1, -1)
        unlock.setOnClickListener { button ->
            if (!button.isEnabled) return@setOnClickListener
            button.isEnabled = false
            val value = input.text.toString()
            input.text.clear()
            pinWorker.execute {
                val result = if (elevate) settings.checkAdmin(value) else settings.checkPin(value)
                handler.post {
                    if (dialog !== prompt) return@post
                    button.isEnabled = true
                    if (result.accepted) {
                        settingsUnlocked = true
                        maintenanceUntil = if (elevate) SystemClock.elapsedRealtime() + 600_000L else 0L
                        handler.removeCallbacks(lockSettings)
                        handler.postDelayed(lockSettings, if (elevate) 600_000L else 180_000L)
                        hideKeyboard(input)
                        prompt.dismiss()
                        if (elevate) showSettings() else handler.post {
                            if (!settingsUnlocked || !foreground || dialog != null) return@post
                            captureScreenshot { result ->
                                if (settingsUnlocked && foreground && dialog == null) {
                                    lastPlaybackImage = (result as? PlayerCommandResult.Captured)?.jpeg
                                    showSettings()
                                }
                            }
                        }
                    } else {
                        input.text.clear()
                        input.error = if (result.waitSeconds > 0) getString(R.string.pin_wait, result.waitSeconds)
                            else getString(R.string.admin_error)
                    }
                }
            }
        }
        input.setOnEditorActionListener { _, action, event ->
            when {
                event != null && (event.keyCode == KeyEvent.KEYCODE_ENTER || event.keyCode == KeyEvent.KEYCODE_NUMPAD_ENTER) -> {
                    if (event.action == KeyEvent.ACTION_DOWN && event.repeatCount == 0) unlock.performClick()
                    true
                }
                event == null && action == EditorInfo.IME_ACTION_DONE -> {
                    unlock.performClick()
                    true
                }
                else -> false
            }
        }
    }

    private fun changePin() {
        if (!settingsUnlocked) return
        val fields = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(panels.dp(24), 0, panels.dp(24), 0)
        }
        panels.body(fields, getString(R.string.pin_record))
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

    private fun confirmDeviceRestart() {
        if (!settingsUnlocked || !kiosk.ownsDevice) return
        val prompt = AlertDialog.Builder(this).setTitle(R.string.restart_device)
            .setMessage(R.string.restart_device_confirm)
            .setNegativeButton(R.string.cancel, null)
            .setPositiveButton(R.string.restart_now) { _, _ ->
                if (settingsUnlocked && !kiosk.reboot()) {
                    Toast.makeText(this, R.string.restart_device_error, Toast.LENGTH_LONG).show()
                }
            }.create()
        openDialog(prompt)
    }

    private fun play(address: StartAddress, draft: PendingStart? = null, reconnecting: Boolean = false,
                     external: PlayerWebPolicy? = null) {
        if (officeProfile != null && external == null && !isLocalPlayback(address)) {
            if (draft != null) {
                draft.result?.invoke(PlayerCommandResult.Rejected(R.string.state_network_policy))
                Toast.makeText(this, R.string.state_network_policy, Toast.LENGTH_LONG).show()
                if (draft.result == null) return
            }
            playFallback()
            return
        }
        if (screen == Screen.Error && draft == null && retryAddress == address) {
            if (playback != null) return
            handler.removeCallbacks(retry)
        }
        val ticket = ++proxyRequest
        val managedLocal = external == null && officeProfile != null
        if (external == null && !managedLocal && !proxyActive) {
            beginPlayback(address, draft, reconnecting, null)
            return
        }
        if (!WebViewFeature.isFeatureSupported(WebViewFeature.PROXY_OVERRIDE)) {
            if (external != null) {
                webRetry = SystemClock.elapsedRealtime() + 60_000
                playFallback()
            } else beginPlayback(address, draft, reconnecting, null)
            return
        }
        detachPlayback()
        val proxy = ProxyController.getInstance()
        proxyActive = external != null || managedLocal
        val ready = Runnable {
            if (ticket == proxyRequest && !isDestroyed) beginPlayback(address, draft, reconnecting, external)
        }
        if (!proxyActive) {
            proxy.clearProxyOverride(mainExecutor, ready)
        } else {
            val rules = ProxyConfig.Builder().removeImplicitRules()
            if (external != null) {
                rules.addProxyRule("http://${external.serverHost}:${external.proxyPort}")
            } else {
                // Allow the single local playback origin. Other connections have no usable proxy.
                val origin = URI(address.url)
                val port = if (origin.port < 0) 443 else origin.port
                rules.addProxyRule("http://127.0.0.1:9")
                if (address != demoAddress) rules.addBypassRule("https://${origin.host}:$port")
            }
            proxy.setProxyOverride(rules.build(), mainExecutor, ready)
        }
    }

    private fun beginPlayback(address: StartAddress, draft: PendingStart?, reconnecting: Boolean,
                              external: PlayerWebPolicy?) {
        activeWeb = external
        detachPlayback()
        handler.removeCallbacks(retry)
        pending = draft
        // Keep the existing notice and its focus until the replacement page is ready.
        val behindNotice = screen == Screen.Error && draft == null && retryAddress == address
        if (!reconnecting) retrySeconds = 2
        if (!behindNotice) {
            retryAddress = null
            playbackStatus = R.string.state_loading
            playbackMessage = null
            val loading = when {
                address == demoAddress -> panels.splash(::endDemo)
                draft == null && settings.deviceId != null -> panels.splash()
                else -> panels.notice(getString(R.string.app_name),
                    getString(if (draft == null) R.string.state_loading else R.string.state_checking)) {
                    panels.button(this, R.string.cancel) { cancelLoading(address) }
                }
            }
            show(Screen.Checking, loading)
        }
        val view = createPlaybackView(address, playbackCallbacks, externalHosts = external?.hosts,
                                      restrictToOrigin = officeProfile != null && external == null) ?: run {
            pending = null
            draft?.result?.invoke(PlayerCommandResult.Rejected(R.string.loss_of_browser))
            if (external != null) {
                webRetry = SystemClock.elapsedRealtime() + 60_000
                playFallback()
            } else if (address == demoAddress) {
                Toast.makeText(this, R.string.loss_of_browser, Toast.LENGTH_LONG).show()
                endDemo()
            } else if (draft?.local != null) {
                showSettings(draft.local, getString(R.string.loss_of_browser))
            } else showError(R.string.loss_of_browser, null)
            return
        }
        playback = view
        if (behindNotice) view.visibility = View.INVISIBLE
        root.addView(view, 0, FrameLayout.LayoutParams(-1, -1))
        view.setPageScrolling(settings.pageScrolling)
        playbackTimeout = Runnable { playbackCallbacks.failed(view, R.string.state_timeout) }.also {
            handler.postDelayed(it, 20_000)
        }
        view.start()
    }

    private fun createPlaybackView(
        address: StartAddress,
        callbacks: PlaybackView.Callbacks,
        lockViewport: Boolean = true,
        externalHosts: Set<String>? = null,
        restrictToOrigin: Boolean = false,
    ): PlaybackView? = try {
        PlaybackView(this, address, callbacks, lockViewport, externalHosts, restrictToOrigin)
    } catch (_: RuntimeException) {
        null
    }

    private val playbackCallbacks = object : PlaybackView.Callbacks {
        override fun loaded(view: PlaybackView) {
            if (view !== playback) return
            view.updateDemoResolution(DeviceProfile.displayMode(this@PlayerActivity))
            clearPlaybackTimeout()
            retryAddress = null
            retrySeconds = 2
            view.visibility = View.VISIBLE
            val draft = pending
            pending = null
            draft?.let {
                val setup = it.setup
                val local = it.local
                when {
                    setup != null -> settings.completeSetup(setup.id, setup.label, view.address, setup.pin, setup.admin)
                    local != null -> settings.setConfiguration(local.id, local.label, view.address)
                    else -> settings.setStartAddress(view.address)
                }
                if (officeProfile != null && kiosk.ownsDevice) {
                    PlayerBranding.setDeviceName(this@PlayerActivity, settings.deviceId)
                }
                refreshPlayerContact()
                if (local == null) Toast.makeText(this@PlayerActivity, R.string.setup_saved, Toast.LENGTH_SHORT).show()
            }
            showPlaying()
            draft?.result?.invoke(PlayerCommandResult.Accepted)
        }

        override fun failed(view: PlaybackView, reason: Int, vararg arguments: Any) {
            if (view !== playback) return
            val draft = pending
            val address = view.address
            pending = null
            detachPlayback()
            if (activeWeb != null) {
                webRetry = SystemClock.elapsedRealtime() + 60_000
                playFallback()
                return
            }
            if (address == demoAddress) {
                Toast.makeText(this@PlayerActivity, getString(reason, *arguments), Toast.LENGTH_LONG).show()
                endDemo()
                return
            }
            if (draft != null) {
                draft.result?.invoke(PlayerCommandResult.Rejected(reason, arguments.toList()))
                if (draft.result == null && draft.local == null) {
                    Toast.makeText(this@PlayerActivity, getString(reason, *arguments), Toast.LENGTH_LONG).show()
                }
                val previous = configuredPlayback()
                if (draft.result != null && settings.deviceId == null && officeProfile != null) startDemo()
                else if (draft.result != null && previous != null) play(previous)
                else if (draft.setup != null) showSetup(draft.setup.id, address.url, draft.setup.label)
                else if (settingsUnlocked) showSettings(draft.local, getString(R.string.state_invalid_start))
                else if (previous != null) play(previous)
                else showError(reason, address, *arguments)
                return
            }
            if (reason == R.string.state_http && arguments.firstOrNull() == 404 &&
                settings.startAddress == null && address == configuredPlayback()) {
                showError(R.string.state_waiting_for_cms, address)
            } else {
                showError(reason, address, *arguments)
            }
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
        if (settings.deviceId != null && !settingsUnlocked) return
        val draft = pending
        pending = null
        detachPlayback()
        draft?.result?.invoke(PlayerCommandResult.Rejected(R.string.command_cancelled))
        if (settings.deviceId == null) showSetup(draft?.setup?.id.orEmpty(),
            if (draft != null) address.url else "", draft?.setup?.label.orEmpty())
        else showSettings(draft?.local)
    }

    private fun showError(reason: Int, address: StartAddress?, vararg arguments: Any) {
        val message = getString(reason, *arguments)
        if (address != null && screen == Screen.Error && retryAddress == address &&
            playbackStatus == reason && playbackMessage == message) {
            scheduleRetry()
            return
        }
        playbackStatus = reason
        playbackMessage = message
        retryAddress = address
        val title = if (reason == R.string.state_waiting_for_cms) "Waiting for content" else "Playback unavailable"
        show(Screen.Error, panels.notice(title, playbackMessage) {
            if (configuredPlayback() != null || webPolicy != null) {
                panels.button(this, R.string.retry_playback, primary = true) { retryConfiguredPlayback() }.requestFocus()
            } else if (address != null) {
                panels.button(this, R.string.retry_playback, primary = true) { play(address) }.requestFocus()
            }
            if (settings.deviceId == null) panels.button(this, R.string.open_settings) { requestMenu() }
        })
        scheduleRetry()
    }

    private fun scheduleRetry() {
        handler.removeCallbacks(retry)
        val address = retryAddress ?: return
        if (!foreground || playback != null || playbackStatus == R.string.state_origin) return
        // A saved destination may become available again after certificate renewal or clock sync.
        if (playbackStatus == R.string.state_tls && address != configuredPlayback()) return
        handler.postDelayed(retry, retrySeconds * 1000)
        retrySeconds = (retrySeconds * 2).coerceAtMost(60)
    }

    private fun showPlaying() {
        settingsUnlocked = false
        playbackStatus = R.string.state_playing
        playbackMessage = null
        val demo = playback?.address == demoAddress
        if (foreground && settings.deviceId != null) kiosk.enter()
        show(if (demo) Screen.Demo else Screen.Playback)
        if (demo) {
            demoExit.requestFocus()
            siteDemoReady?.let { reply ->
                siteDemoReady = null
                handler.postDelayed(endSiteDemo, 90_000)
                reply(null)
            }
        } else playback?.requestFocus()
    }

    private fun startDemo(playbackUnavailable: Boolean = false) {
        handler.removeCallbacks(endSiteDemo)
        settingsUnlocked = false
        demoExit.setText(if (playbackUnavailable) R.string.retry_playback else R.string.exit_demo)
        play(demoAddress)
    }

    private fun endDemo() {
        handler.removeCallbacks(endSiteDemo)
        siteDemoReady?.invoke("The test pattern was stopped.")
        siteDemoReady = null
        demoFallback = false
        retryConfiguredPlayback()
    }

    private fun retryConfiguredPlayback(): Boolean {
        if (officeProfile != null) playerContact.refresh()
        val started = resumeConfiguredPlayback()
        if (!started && playbackStatus == R.string.state_network_policy) {
            Toast.makeText(this, R.string.state_checking_website_access, Toast.LENGTH_SHORT).show()
        }
        return started
    }

    private fun resumeConfiguredPlayback(): Boolean {
        val policy = webPolicy
        if (policy != null && officeProfile != null) {
            webRetry = 0
            play(policy.address, external = policy)
            return true
        }
        return playLocal()
    }

    private fun playLocal(useDemo: Boolean = false): Boolean {
        val saved = configuredPlayback()
        if (saved != null && (officeProfile == null || isLocalPlayback(saved))) {
            play(saved)
            return true
        }
        if (useDemo) {
            startDemo(playbackUnavailable = saved != null || webPolicy != null)
            return true
        }
        detachPlayback()
        val reason = if (saved == null) R.string.command_no_playback else R.string.state_network_policy
        showError(reason, null)
        return false
    }

    private fun returnToPlayback() {
        settingsUnlocked = false
        if (playback != null) showPlaying() else resumeConfiguredPlayback()
    }

    private fun show(next: Screen, panel: View? = null) {
        captureGeneration++
        if (screen == Screen.Setup && next != Screen.Setup) {
            offerSetupAddress = null
            gatewayDiscovery.stop()
        }
        screen = next
        playbackSummary = when (next) {
            Screen.Setup -> PlaybackSummary.Ready
            Screen.Checking -> PlaybackSummary.Loading
            Screen.Demo -> PlaybackSummary.Demo
            Screen.Playback -> if (playback?.address?.let(::isLocalPlayback) == true) {
                PlaybackSummary.Playing
            } else PlaybackSummary.External
            Screen.Settings -> PlaybackSummary.Config
            Screen.Error -> PlaybackSummary.Unavailable
        }
        updateCmsPlayback()
        demoExit.visibility = if (next == Screen.Demo) View.VISIBLE else View.GONE
        panelLayer.removeAllViews()
        panelLayer.visibility = if (panel == null) View.GONE else View.VISIBLE
        if (panel != null) panelLayer.addView(panel, FrameLayout.LayoutParams(-1, -1))
        updateWindow()
        root.requestApplyInsets()
    }

    private fun updateWindow() {
        val locked = kiosk.locked
        val immersive = (screen == Screen.Playback || screen == Screen.Demo || panelLayer.getChildAt(0) is PlayerPanels.Splash) && dialog == null
        updateSystemBars(window, immersive || locked, locked)
        val keepScreenOn = locked || screen == Screen.Playback || screen == Screen.Demo ||
            screen == Screen.Checking || screen == Screen.Error
        if (keepScreenOn) {
            window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        } else window.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        dialog?.window?.let { dialogWindow ->
            if (locked) updateSystemBars(dialogWindow, hidden = true, locked = true)
            if (keepScreenOn) dialogWindow.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
            else dialogWindow.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        }
    }

    @Suppress("DEPRECATION")
    private fun updateSystemBars(target: Window, hidden: Boolean, locked: Boolean) {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            target.insetsController?.let { controller ->
                controller.systemBarsBehavior = when {
                    !locked -> WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE
                    Build.VERSION.SDK_INT >= Build.VERSION_CODES.S -> WindowInsetsController.BEHAVIOR_DEFAULT
                    else -> WindowInsetsController.BEHAVIOR_SHOW_BARS_BY_SWIPE
                }
                if (hidden) controller.hide(WindowInsets.Type.systemBars())
                else controller.show(WindowInsets.Type.systemBars())
            }
        } else {
            target.decorView.systemUiVisibility = if (hidden) View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY or
                View.SYSTEM_UI_FLAG_FULLSCREEN or View.SYSTEM_UI_FLAG_HIDE_NAVIGATION else 0
        }
    }

    @android.annotation.TargetApi(Build.VERSION_CODES.R)
    private fun keepKioskBarsHidden(target: Window, insets: WindowInsets) {
        if (insets.isVisible(WindowInsets.Type.statusBars())) target.insetsController?.hide(WindowInsets.Type.statusBars())
        if (!insets.isVisible(WindowInsets.Type.ime()) && insets.isVisible(WindowInsets.Type.navigationBars())) {
            target.insetsController?.hide(WindowInsets.Type.navigationBars())
        }
    }

    override fun onWindowFocusChanged(hasFocus: Boolean) {
        super.onWindowFocusChanged(hasFocus)
        if (hasFocus) {
            updateWindow()
        } else {
            serviceBackPressedAt = null
            serviceTaps = 0
        }
    }

    override fun onConfigurationChanged(newConfig: Configuration) {
        super.onConfigurationChanged(newConfig)
        root.post {
            officeDisplay.restoreOutput()
            playback?.updateDemoResolution(DeviceProfile.displayMode(this))
            updateOfficeWallpaper()
        }
    }

    @SuppressLint("GestureBackNavigation") // This handles physical remote keys. System Back uses the registered callback.
    override fun dispatchKeyEvent(event: KeyEvent): Boolean {
        if (consumesKioskVolumeKey(event.keyCode)) return true
        if (!playbackControlsLocked) return super.dispatchKeyEvent(event)

        return when (event.keyCode) {
            KeyEvent.KEYCODE_MENU -> {
                if (event.action == KeyEvent.ACTION_UP && !event.isCanceled) requestMenu()
                true
            }
            KeyEvent.KEYCODE_BACK -> {
                if (event.action == KeyEvent.ACTION_DOWN && event.repeatCount == 0) {
                    serviceBackPressedAt = SystemClock.uptimeMillis()
                } else if (event.action == KeyEvent.ACTION_UP) {
                    val pressedAt = serviceBackPressedAt
                    serviceBackPressedAt = null
                    if (pressedAt != null && !event.isCanceled &&
                        SystemClock.uptimeMillis() - pressedAt >= SERVICE_BACK_HOLD_MS) requestMenu()
                }
                true
            }
            KeyEvent.KEYCODE_FORWARD, KeyEvent.KEYCODE_ESCAPE, KeyEvent.KEYCODE_REFRESH,
            KeyEvent.KEYCODE_F5, KeyEvent.KEYCODE_NAVIGATE_PREVIOUS, KeyEvent.KEYCODE_NAVIGATE_NEXT,
            KeyEvent.KEYCODE_NAVIGATE_IN, KeyEvent.KEYCODE_NAVIGATE_OUT,
            KeyEvent.KEYCODE_MEDIA_PLAY_PAUSE, KeyEvent.KEYCODE_MEDIA_PLAY, KeyEvent.KEYCODE_MEDIA_PAUSE,
            KeyEvent.KEYCODE_MEDIA_STOP, KeyEvent.KEYCODE_MEDIA_NEXT, KeyEvent.KEYCODE_MEDIA_PREVIOUS,
            KeyEvent.KEYCODE_MEDIA_REWIND, KeyEvent.KEYCODE_MEDIA_FAST_FORWARD,
            KeyEvent.KEYCODE_MEDIA_SKIP_FORWARD, KeyEvent.KEYCODE_MEDIA_SKIP_BACKWARD,
            KeyEvent.KEYCODE_MEDIA_STEP_FORWARD, KeyEvent.KEYCODE_MEDIA_STEP_BACKWARD,
            KeyEvent.KEYCODE_HEADSETHOOK -> true
            KeyEvent.KEYCODE_DPAD_LEFT, KeyEvent.KEYCODE_DPAD_RIGHT ->
                event.isAltPressed || super.dispatchKeyEvent(event)
            KeyEvent.KEYCODE_R -> event.isCtrlPressed || super.dispatchKeyEvent(event)
            else -> super.dispatchKeyEvent(event)
        }
    }

    private fun consumesKioskVolumeKey(keyCode: Int): Boolean = when (keyCode) {
        KeyEvent.KEYCODE_VOLUME_UP, KeyEvent.KEYCODE_VOLUME_DOWN, KeyEvent.KEYCODE_VOLUME_MUTE ->
            kiosk.locked && !settingsUnlocked
        else -> false
    }

    override fun dispatchGenericMotionEvent(event: MotionEvent): Boolean =
        (playbackControlsLocked && (event.actionButton == MotionEvent.BUTTON_BACK ||
            event.actionButton == MotionEvent.BUTTON_FORWARD)) || super.dispatchGenericMotionEvent(event)

    override fun dispatchTouchEvent(event: MotionEvent): Boolean {
        if (playbackControlsLocked && settings.deviceId != null) {
            if (event.actionMasked == MotionEvent.ACTION_CANCEL || event.actionMasked == MotionEvent.ACTION_POINTER_DOWN) {
                serviceTaps = 0
            }
            val detected = serviceTapDetector.onTouchEvent(event)
            if (event.actionMasked == MotionEvent.ACTION_UP && detected) {
                serviceTaps = 0
                val cancel = MotionEvent.obtain(event).apply { action = MotionEvent.ACTION_CANCEL }
                super.dispatchTouchEvent(cancel)
                cancel.recycle()
                requestMenu()
                return true
            }
        } else serviceTaps = 0
        return super.dispatchTouchEvent(event)
    }

    @Deprecated("Handles Android 12 and earlier")
    @SuppressLint("GestureBackNavigation") // API 33 and later use the platform dispatcher registered in onCreate.
    override fun onBackPressed() = handleBack()

    private fun handleBack() {
        when (screen) {
            Screen.Playback -> Unit
            Screen.Demo -> endDemo()
            Screen.Settings -> returnToPlayback()
            Screen.Checking -> playback?.address?.let { if (it == demoAddress) endDemo() else cancelLoading(it) }
            Screen.Error -> if (settings.deviceId == null) requestMenu()
            Screen.Setup -> finish()
        }
    }

    private val invitation = java.util.UUID.randomUUID().toString().replace("-", "")
    @Volatile private var pairingDialog: android.app.Dialog? = null
    private var polling = false
    private val pairPoll = object : Runnable {
        override fun run() {
            if (!foreground) return
            handler.postDelayed(this, 15000L)
            val site = officeProfile ?: return
            val device = settings.deviceId ?: return
            if (polling || dialog != null || settingsUnlocked || site.server == null ||
                settings.startAddress != null || (cmsPlayback != null && site.assignedAddress != null && playerWeb?.isAlive == true)) return
            polling = true
            maintenanceWorker.execute {
                val response = site.connectionCode(device, invitation)
                val code = if (response == "start") site.connectionCode(device) else null
                handler.post {
                    polling = false
                    if (foreground && !settingsUnlocked && site === officeProfile && settings.deviceId == device &&
                        settings.startAddress == null && dialog == null) {
                        val address = site.assignedAddress
                        if (response == "assigned" && address != null && address != site.address) {
                            playerWeb?.stop()
                            playerWeb = null
                            site.address = address
                            handler.removeCallbacks(openPlayerWeb)
                            handler.post(openPlayerWeb)
                        }
                        if (code != null) showPairing(device, code)
                    }
                }
            }
        }
    }

    private fun showPairing(device: String, code: String) {
        if (!foreground || isFinishing || isDestroyed || dialog != null ||
            settings.deviceId != device || settings.startAddress != null) return
        val prompt = android.app.Dialog(this, android.R.style.Theme_Material_Light_NoActionBar_Fullscreen)
        prompt.setCancelable(false)
        prompt.window?.addFlags(android.view.WindowManager.LayoutParams.FLAG_SECURE or
            android.view.WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        val timer = panels.text("", 18f).apply {
            gravity = Gravity.CENTER
            setTextColor(android.graphics.Color.WHITE)
        }
        prompt.setContentView(panels.notice("Connect PLAYER · fluxo-$device", null) {
            addView(panels.text(code.chunked(4).joinToString(" "), 64f, true).apply {
                gravity = Gravity.CENTER
                setTextColor(getColor(R.color.fluxo_mango))
                fontFeatureSettings = "tnum"
                setSingleLine()
                setAutoSizeTextTypeUniformWithConfiguration(16, 96, 2, android.util.TypedValue.COMPLEX_UNIT_SP)
            }, LinearLayout.LayoutParams.MATCH_PARENT, panels.dp(120))
            addView(panels.text("Enter this code in the CMS or SERVER Config.", 16f).apply {
                gravity = Gravity.CENTER
                setTextColor(android.graphics.Color.WHITE)
            })
            addView(timer)
        })
        val end = SystemClock.elapsedRealtime() + 120000L
        val check = object : Runnable {
            override fun run() {
                if (prompt !== pairingDialog) return
                val site = officeProfile ?: return
                maintenanceWorker.execute {
                    val paired = site.connectionCode(device, check = true) == "paired"
                    handler.post {
                        if (prompt === pairingDialog) {
                            if (paired) prompt.dismiss() else handler.postDelayed(this, 1000L)
                        }
                    }
                }
            }
        }
        handler.postDelayed(check, 1000L)
        val tick = object : Runnable {
            override fun run() {
                val seconds = (end - SystemClock.elapsedRealtime() + 999) / 1000
                if (seconds <= 0 || !foreground) return prompt.dismiss()
                timer.text = "CMS / SERVER  ·  ${seconds / 60}:${(seconds % 60).toString().padStart(2, '0')}"
                handler.postDelayed(this, 1000L)
            }
        }
        pairingDialog = prompt
        openDialog(prompt) {
            pairingDialog = null
            handler.removeCallbacks(tick)
            handler.removeCallbacks(check)
            if (settingsUnlocked && foreground) returnToPlayback()
        }
        tick.run()
    }

    private fun openDialog(prompt: android.app.Dialog, onDismiss: () -> Unit = {}) {
        captureGeneration++
        dialog = prompt
        prompt.setOnKeyListener { _, key, _ -> consumesKioskVolumeKey(key) }
        prompt.setOnDismissListener {
            onDismiss()
            dialog = null
            updateWindow()
            if (screen == Screen.Error) scheduleRetry()
        }
        prompt.show()
        updateWindow()
    }

    private fun validatedId(field: EditText): String? {
        val id = field.text.toString()
        if (id.length == 4 && id.all { it in '0'..'9' } && id >= "1001") return id
        field.error = getString(R.string.device_id_invalid)
        return null
    }

    private fun addressFrom(field: EditText): StartAddress? {
        val address = StartAddress.fromInput(field.text.toString())
        if (address == null || address.allows(PlaybackView.DEMO_URL)) {
            field.error = getString(R.string.start_url_invalid)
            return null
        }
        return address
    }

    private fun validatedPin(pin: EditText, repeat: EditText): String? {
        val value = pin.text.toString()
        if (!PinCredential.accepts(value)) {
            pin.requestFocus()
            pin.error = getString(R.string.pin_invalid)
            return null
        }
        if (!PinCredential.canSet(value)) {
            pin.requestFocus()
            pin.error = getString(R.string.pin_weak)
            return null
        }
        if (value != repeat.text.toString()) {
            repeat.requestFocus()
            repeat.error = getString(R.string.pin_mismatch)
            return null
        }
        return value
    }

    private fun createPin(pin: String, requireSameScreen: Boolean = true, onCreated: (PinCredential) -> Unit) =
        createCredentials(pin, "", requireSameScreen) { credential, _ -> onCreated(credential) }

    private fun createCredentials(pin: String, password: String, requireSameScreen: Boolean = true,
                                  onCreated: (PinCredential, PinCredential?) -> Unit) {
        if (preparingPin) return
        preparingPin = true
        val originalScreen = screen
        pinWorker.execute {
            val credential = PinCredential.create(pin)
            val admin = password.takeIf { it.isNotEmpty() }?.let { PinCredential.create(it) }
            handler.post {
                preparingPin = false
                if (!isDestroyed && !isFinishing && (!requireSameScreen || screen == originalScreen)) onCreated(credential, admin)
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
        handler.post(pairPoll)
        refreshPlayerContact()
        if (settings.deviceId != null) kiosk.enter()
        offerSetupAddress?.let(gatewayDiscovery::start)
        updateWindow()
        playback?.onResume()
        if (screen == Screen.Error) scheduleRetry()
    }

    override fun onPause() {
        captureGeneration++
        foreground = false
        handler.removeCallbacks(pairPoll)
        pairingDialog?.dismiss()
        playerContact.update(null, null)
        gatewayDiscovery.stop()
        handler.removeCallbacks(retry)
        playback?.onPause()
        super.onPause()
    }

    override fun onStop() {
        if (settingsUnlocked && !isFinishing) {
            settingsUnlocked = false
            dialog?.dismiss()
            if (screen == Screen.Settings) returnToPlayback()
        }
        super.onStop()
    }

    override fun onDestroy() {
        dialog?.dismiss()
        detachPlayback()
        handler.removeCallbacksAndMessages(null)
        pinWorker.shutdownNow()
        certWatcher?.interrupt()
        maintenanceWorker.shutdownNow()
        gatewayDiscovery.close()
        playerContact.close()
        playerWeb?.stop()
        super.onDestroy()
    }

    private fun refreshPlayerContact() {
        if (foreground) {
            val managed = officeProfile != null
            val site = if (managed) managementServer() ?: settings.startAddress?.takeIf(::isLocalPlayback)
                else settings.startAddress
            playerContact.update(settings.deviceId, site, managed)
        }
    }

    private fun managementServer(): StartAddress? = officeProfile?.server
        ?: getString(R.string.configured_site_host).takeIf { it.isNotBlank() }
            ?.let { StartAddress.parse("https://$it/") }

    private fun isLocalPlayback(address: StartAddress): Boolean {
        if (address == demoAddress || managementServer()?.allows(address.url) == true) return true
        val host = URI(address.url).host.lowercase()
        return host.endsWith(".local") || host.matches(Regex("[a-z][a-z0-9-]{0,62}")) ||
            host.matches(Regex("(10|127)\\.[0-9.]+|192\\.168\\.[0-9.]+|172\\.(1[6-9]|2[0-9]|3[01])\\.[0-9.]+"))
    }

    private fun applyWebPolicy(policy: PlayerWebPolicy?) {
        if (policy != webPolicy) webRetry = 0
        webPolicy = policy
        if (!foreground || settingsUnlocked || pending != null || officeProfile == null) return
        if (screen !in setOf(Screen.Playback, Screen.Demo, Screen.Error, Screen.Checking)) return
        when {
            policy == null && activeWeb != null -> playFallback()
            policy != null && policy != activeWeb && SystemClock.elapsedRealtime() >= webRetry ->
                play(policy.address, external = policy)
        }
    }

    private fun playFallback() {
        playLocal(useDemo = demoFallback)
    }

    companion object {
        private val demoAddress = checkNotNull(StartAddress.parse(PlaybackView.DEMO_URL))
        private const val SERVICE_BACK_HOLD_MS = 850L
        private const val SERVICE_TAP_INTERVAL_MS = 650L
        private const val URL_INPUT = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_URI
    }
}

internal enum class PlaybackSummary(val label: Int, val color: Int, val style: String) {
    Ready(R.string.state_ready, R.color.fluxo_status_warning, "warning"),
    Loading(R.string.state_loading, R.color.fluxo_status_warning, "warning"),
    Demo(R.string.state_demo, R.color.fluxo_status_warning, "warning"),
    Playing(R.string.state_playing, R.color.fluxo_status_good, "good"),
    External(R.string.state_external, R.color.fluxo_status_good, "good"),
    Config(R.string.state_config, R.color.fluxo_status_warning, "warning"),
    Unavailable(R.string.state_playback_unavailable, R.color.fluxo_status_error, "error"),
}
