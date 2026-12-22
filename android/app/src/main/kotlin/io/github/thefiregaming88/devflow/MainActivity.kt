package io.github.thefiregaming88.devflow

import android.Manifest
import android.annotation.SuppressLint
import android.app.Activity
import android.app.NotificationManager
import android.content.ActivityNotFoundException
import android.content.Intent
import android.content.pm.PackageManager
import android.content.res.Configuration
import android.graphics.Color
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.PowerManager
import android.provider.Settings
import android.view.View
import android.view.WindowInsets
import android.view.WindowInsetsController
import android.webkit.JavascriptInterface
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.FrameLayout
import java.io.ByteArrayInputStream
import org.json.JSONObject

/**
 * The screens: one WebView with the pages in `assets/www`, which is never given anything
 * from the network. The page asks through [Bridge] and gets every answer as an event.
 */
class MainActivity : Activity() {
    private lateinit var root: FrameLayout
    private lateinit var web: WebView
    private var ready = false
    private var canGoBack = false
    private var waiting: JSONObject? = null // where to go once the page is ready
    private var afterPermission: (() -> Unit)? = null

    @SuppressLint("SetJavaScriptEnabled") // only the app's own pages run
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        web = WebView(this).apply {
            settings.javaScriptEnabled = true
            settings.allowFileAccess = false
            settings.allowContentAccess = false
            settings.setGeolocationEnabled(false)
            settings.textZoom = (resources.configuration.fontScale * 100).toInt()
            overScrollMode = View.OVER_SCROLL_NEVER
            webViewClient = Pages()
            addJavascriptInterface(Bridge(), "Phone")
            setBackgroundColor(Color.TRANSPARENT)
        }
        WebView.setWebContentsDebuggingEnabled(BuildConfig.DEBUG)
        root = FrameLayout(this).apply { addView(web) }
        setContentView(root)
        edgeToEdge()
        if (Build.VERSION.SDK_INT >= 33) {
            onBackInvokedDispatcher.registerOnBackInvokedCallback(0) { goBack() }
        }
        Hub.page = ::toPage
        web.loadUrl("$ORIGIN/index.html")
        if (savedInstanceState == null) follow(intent)
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        follow(intent)
    }

    /** A notification opens its conversation; a pairing link asks for a confirmation. */
    private fun follow(intent: Intent) {
        val conversation = intent.getStringExtra("conversation")
        val event = when {
            intent.action == Intent.ACTION_VIEW -> JSONObject().put("event", "link").put("text", intent.dataString)
            conversation.isNullOrEmpty() || conversation == "null" -> return
            else -> JSONObject().put("event", "go").put("conversation_id", conversation)
        }
        if (ready) toPage(event) else waiting = event
    }

    override fun onStart() {
        super.onStart()
        LinkService.start(this)
        Hub.shown()
        if (ready) {
            sendState()
            toPage(JSONObject().put("event", "shown"))
        }
    }

    override fun onStop() {
        Hub.hidden()
        super.onStop()
    }

    override fun onDestroy() {
        Hub.page = null
        root.removeView(web)
        web.destroy()
        super.onDestroy()
    }

    override fun onConfigurationChanged(newConfig: Configuration) {
        super.onConfigurationChanged(newConfig)
        web.settings.textZoom = (newConfig.fontScale * 100).toInt()
        if (ready) sendState()
    }

    @Deprecated("Android 12 and earlier")
    @Suppress("DEPRECATION")
    @SuppressLint("GestureBackNavigation") // registered above for Android 13 and later
    override fun onBackPressed() = goBack()

    private fun goBack() {
        if (canGoBack) toPage(JSONObject().put("event", "back")) else moveTaskToBack(true)
    }

    // --- the page -------------------------------------------------------------------------

    private fun toPage(event: JSONObject) {
        if (event.optString("event") == "changed") return sendState()
        web.evaluateJavascript("receive($event)", null)
    }

    private fun sendState() {
        val state = Hub.state()
            .put("dark", resources.configuration.uiMode and Configuration.UI_MODE_NIGHT_MASK == Configuration.UI_MODE_NIGHT_YES)
            .put("language", resources.configuration.locales[0].language)
            .put("notifications", getSystemService(NotificationManager::class.java).areNotificationsEnabled())
            .put("battery", getSystemService(PowerManager::class.java).isIgnoringBatteryOptimizations(packageName))
            .put("samsung", Build.MANUFACTURER.equals("samsung", ignoreCase = true))
        toPage(state)
    }

    private inner class Bridge {
        @JavascriptInterface
        fun post(text: String) = runOnUiThread { if (!isDestroyed) answer(JSONObject(text)) }
    }

    private fun answer(call: JSONObject) {
        when (call.getString("call")) {
            "ready" -> {
                ready = true
                sendState()
                Hub.pushSnapshot()
                waiting?.let(::toPage)
                waiting = null
            }
            "ask" -> Hub.request(call.getString("type"), call.getJSONObject("fields")) { answer ->
                toPage(JSONObject(answer.toString()).put("event", "answer").put("ask", call.getInt("ask")))
            }
            "refresh" -> Hub.hello()
            "screen" -> showing(call)
            "settings" -> Hub.changeSettings(call.getJSONObject("settings"))
            "scan" -> startActivityForResult(Intent(this, ScanActivity::class.java), SCAN)
            "pair" -> pair(call.getString("text"), call.optString("relay"))
            "unpair" -> Hub.unpair()
            "fix" -> fix(call.getString("what"))
        }
    }

    private fun pair(text: String, relay: String) {
        val code = PairingCode.parse(text, relay.ifBlank { DEFAULT_RELAY })
            ?: return toPage(JSONObject().put("event", "paired").put("ok", false).put("code", "invalid"))
        // Android 17 asks before an app may reach a relay of one's own on the home network.
        if (Build.VERSION.SDK_INT >= 37 && code.relay != DEFAULT_RELAY) {
            withPermission(Manifest.permission.ACCESS_LOCAL_NETWORK) { Hub.pair(code) }
        } else {
            Hub.pair(code)
        }
    }

    private fun withPermission(permission: String, then: () -> Unit) {
        if (checkSelfPermission(permission) == PackageManager.PERMISSION_GRANTED) return then()
        afterPermission = then
        requestPermissions(arrayOf(permission), 0)
    }

    override fun onRequestPermissionsResult(requestCode: Int, permissions: Array<out String>, results: IntArray) {
        super.onRequestPermissionsResult(requestCode, permissions, results)
        afterPermission?.invoke()
        afterPermission = null
        sendState()
    }

    @Deprecated("The replacement needs a library")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        if (requestCode == SCAN) {
            toPage(JSONObject().put("event", "scanned").put("text", data?.getStringExtra("text") ?: JSONObject.NULL).put("denied", resultCode == ScanActivity.DENIED))
        }
    }

    /** What is on screen: decides the back button, the colours of the bars and which reports were seen. */
    private fun showing(call: JSONObject) {
        canGoBack = call.getBoolean("back")
        val conversation = call.optString("conversation")
        if (conversation.isNotEmpty()) Notices.seen(this, conversation)
        root.setBackgroundColor(Color.parseColor(call.getString("colour")))
        darkIcons(!call.getBoolean("dark"))
    }

    @SuppressLint("BatteryLife") // a kept connection is what this app is for, and it is not on Google Play
    private fun fix(what: String) {
        when (what) {
            "sounds" -> notificationSettings()
            "notifications" -> {
                val permission = Manifest.permission.POST_NOTIFICATIONS
                // Android shows its question at most twice, then only its settings page helps.
                val asked = getPreferences(MODE_PRIVATE).getBoolean("asked", false)
                if (Build.VERSION.SDK_INT >= 33 && (!asked || shouldShowRequestPermissionRationale(permission))) {
                    getPreferences(MODE_PRIVATE).edit().putBoolean("asked", true).apply()
                    withPermission(permission) {}
                } else {
                    notificationSettings()
                }
            }
            "battery" -> open(Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS, Uri.fromParts("package", packageName, null)))
        }
    }

    private fun notificationSettings() =
        open(Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS).putExtra(Settings.EXTRA_APP_PACKAGE, packageName))

    private fun open(intent: Intent) = try {
        startActivity(intent)
    } catch (_: ActivityNotFoundException) {
        // nothing on this phone opens it
    }

    /** Serves the pages from the app, keeps everything else out and opens links in the browser. */
    private inner class Pages : WebViewClient() {
        override fun shouldInterceptRequest(view: WebView, request: WebResourceRequest): WebResourceResponse {
            val name = request.url.toString().removePrefix("$ORIGIN/")
            val type = TYPES[name.substringAfterLast(".")]
            val file = if (type != null && '/' !in name) runCatching { assets.open("www/$name") }.getOrNull() else null
            return if (file != null) {
                WebResourceResponse(type, "utf-8", file)
            } else {
                WebResourceResponse("text/plain", "utf-8", 404, "Not found", emptyMap(), ByteArrayInputStream(ByteArray(0)))
            }
        }

        override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
            if (request.url.scheme == "https" || request.url.scheme == "http") {
                open(Intent(Intent.ACTION_VIEW, request.url).addCategory(Intent.CATEGORY_BROWSABLE))
            }
            return true
        }

        override fun onRenderProcessGone(view: WebView, detail: android.webkit.RenderProcessGoneDetail): Boolean {
            recreate() // Android took the memory of the page: open it again
            return true
        }
    }

    // --- the edges of the screen ------------------------------------------------------------

    /** The page fills the screen but stays clear of the bars, the camera and the keyboard. */
    @Suppress("DEPRECATION")
    private fun edgeToEdge() {
        if (Build.VERSION.SDK_INT >= 30) {
            window.setDecorFitsSystemWindows(false)
        } else {
            root.systemUiVisibility = View.SYSTEM_UI_FLAG_LAYOUT_STABLE or View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN or
                View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION
        }
        root.setOnApplyWindowInsetsListener { view, insets ->
            if (Build.VERSION.SDK_INT >= 30) {
                val taken = insets.getInsets(WindowInsets.Type.systemBars() or WindowInsets.Type.displayCutout() or WindowInsets.Type.ime())
                view.setPadding(taken.left, taken.top, taken.right, taken.bottom)
                WindowInsets.CONSUMED
            } else {
                view.setPadding(
                    insets.systemWindowInsetLeft, insets.systemWindowInsetTop, insets.systemWindowInsetRight, insets.systemWindowInsetBottom,
                )
                insets.consumeSystemWindowInsets()
            }
        }
    }

    @Suppress("DEPRECATION")
    private fun darkIcons(dark: Boolean) {
        if (Build.VERSION.SDK_INT >= 30) {
            val both = WindowInsetsController.APPEARANCE_LIGHT_STATUS_BARS or WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS
            window.insetsController?.setSystemBarsAppearance(if (dark) both else 0, both)
        } else {
            val both = View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR or View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR
            root.systemUiVisibility = if (dark) root.systemUiVisibility or both else root.systemUiVisibility and both.inv()
        }
    }

    private companion object {
        const val ORIGIN = "https://devflow.invalid"
        const val SCAN = 1
        val TYPES = mapOf("html" to "text/html", "css" to "text/css", "js" to "text/javascript", "svg" to "image/svg+xml")
    }
}
