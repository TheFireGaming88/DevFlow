package io.github.thefiregaming88.devflow

import android.annotation.SuppressLint
import android.app.Application
import android.app.KeyguardManager
import android.content.Context
import android.content.res.Configuration
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.os.PowerManager
import android.provider.Settings
import java.util.Locale
import org.json.JSONArray
import org.json.JSONObject

class App : Application() {
    override fun onCreate() {
        super.onCreate()
        Hub.start(this)
    }
}

/**
 * The one place that knows the pairing, the connection and what the PC last said. The
 * service, the notifications and the screens talk to it. Used on the main thread only.
 */
@SuppressLint("StaticFieldLeak") // the application's context
object Hub {
    private val main = Handler(Looper.getMainLooper())
    private lateinit var app: Context
    private lateinit var wakeLock: PowerManager.WakeLock
    lateinit var store: Store
        private set

    /** The screens, while they are open. */
    var page: ((JSONObject) -> Unit)? = null

    private var link: Link? = null
    private var newcomer: Link? = null
    var connection = Link.State.CONNECTING
        private set

    /** Does the PC answer? "asking", "yes", "no", or why the relay did not take the question. */
    private var reach = "asking"
    private var snapshot: JSONObject? = null

    fun start(context: Context) {
        app = context
        store = Store(context)
        wakeLock = context.getSystemService(PowerManager::class.java)
            .newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "devflow:message").apply { setReferenceCounted(false) }
        Notices.channels(texts())
    }

    /** The app's texts in the language chosen in the app. */
    fun texts(): Context = if (store.language == "system") {
        app
    } else {
        app.createConfigurationContext(Configuration(app.resources.configuration).apply { setLocale(Locale.forLanguageTag(store.language)) })
    }

    // --- the connection -----------------------------------------------------------------

    /** Connects if this phone is paired; does nothing when it is connected already. */
    fun connect() {
        val pairing = store.pairing ?: return
        if (link != null) return
        link = link(pairing.relay, pairing.deviceKey, store, ::onState, ::onMessage)
    }

    fun disconnect() {
        link?.close()
        link = null
        connection = Link.State.CONNECTING
    }

    fun reconnect() = link?.reconnect()
    fun check() = link?.check()

    private fun link(
        relay: String, key: ByteArray, memory: Memory,
        onState: (Link, Link.State) -> Unit, onMessage: (Link, JSONObject) -> Unit,
    ): Link {
        lateinit var made: Link
        made = Link(
            relay, key, memory,
            onState = { state -> main.post { onState(made, state) } },
            onMessage = { message -> main.post { onMessage(made, message) } },
            stayAwake = { wakeLock.acquire(30_000) },
        )
        return made.start()
    }

    private fun onState(from: Link, state: Link.State) {
        if (from !== link) return
        connection = state
        LinkService.showState(app)
        if (state == Link.State.ONLINE && visible && reach != "yes") hello()
        pushState()
    }

    private fun onMessage(from: Link, message: JSONObject) {
        if (from !== link) return
        if (reach != "yes") {
            reach = "yes"
            pushState()
        }
        when (message.optString("type")) {
            "notify" -> {
                Notices.show(app, message)
                page?.invoke(message.put("event", "notify"))
            }
            "resolved" -> resolved(message.optString("approval_id"))
            "update" -> learn(message)
            "message", "work" -> page?.invoke(message.put("event", message.getString("type")))
            "revoked" -> {
                forget()
                Notices.revoked(app)
            }
        }
    }

    // --- what the PC says -----------------------------------------------------------------

    private fun learn(news: JSONObject) {
        val known = snapshot ?: JSONObject()
        for (field in SNAPSHOT) if (news.has(field)) known.put(field, news.get(field))
        snapshot = known
        news.optJSONArray("approvals")?.let { open ->
            Notices.keepApprovals(app, (0 until open.length()).map { open.getJSONObject(it).optString("id") }.toSet())
        }
        pushSnapshot()
    }

    private fun resolved(approvalId: String) {
        Notices.remove(app, approvalId)
        val open = snapshot?.optJSONArray("approvals") ?: return
        val left = (0 until open.length()).map(open::getJSONObject).filter { it.optString("id") != approvalId }
        snapshot?.put("approvals", JSONArray(left))
        pushSnapshot()
    }

    /** Is this approval known to have a text that was cut? Then it can be allowed only on the PC. */
    fun isCut(approvalId: String): Boolean {
        val open = snapshot?.optJSONArray("approvals") ?: return false
        return (0 until open.length()).map(open::getJSONObject).any { it.optString("id") == approvalId && it.optBoolean("cut") }
    }

    fun request(type: String, fields: JSONObject = JSONObject(), onAnswer: (JSONObject) -> Unit = {}) {
        val to = link ?: return onAnswer(JSONObject().put("ok", false).put("code", "offline"))
        to.request(type, fields) { answer ->
            main.post {
                if (to !== link) return@post
                heard(answer)
                val settled = answer.optBoolean("ok") || answer.optString("code") in setOf("conflict", "not_found")
                if (type == "decide" && settled) resolved(fields.optString("approval_id"))
                onAnswer(answer)
            }
        }
    }

    private fun heard(answer: JSONObject) {
        val now = when (val code = answer.optString("code")) {
            "unreachable" -> "no"
            "offline", "limit" -> code
            else -> "yes"
        }
        if (now == reach) return
        reach = now
        pushState()
    }

    /** Allow or Refuse was pressed on a notification. */
    fun decideFromNotification(message: JSONObject, approve: Boolean) {
        // The system asks for the unlock on Android 12 and later; this covers the older ones.
        if (approve && app.getSystemService(KeyguardManager::class.java).isDeviceLocked) {
            return Notices.show(app, message, problem = R.string.unlock_first)
        }
        connect()
        Notices.show(app, message, sending = true)
        val fields = JSONObject().put("approval_id", message.optString("approval_id")).put("approve", approve).put("for_task", false)
        request("decide", fields) { answer ->
            when (answer.optString("code")) {
                "" -> Unit // done, and the notification is gone
                "conflict", "not_found" -> Unit
                "not_allowed" -> Notices.show(app, message, problem = R.string.not_allowed)
                "limit" -> Notices.show(app, message, problem = R.string.relay_limit)
                else -> Notices.show(app, message, problem = R.string.not_sent)
            }
        }
    }

    // --- the screens ----------------------------------------------------------------------

    private var visible = false
    private var lastHello = 0L
    private val helloAgain = Runnable { hello() }
    private val leave = Runnable {
        visible = false
        request("bye")
    }

    /** The app is on screen: the PC sends news, for 5 minutes after each `hello`. */
    fun shown() {
        connect()
        main.removeCallbacks(leave)
        val fresh = visible && System.currentTimeMillis() - lastHello < HELLO_EVERY
        visible = true
        if (store.pairing == null) return
        if (fresh) main.postDelayed(helloAgain, lastHello + HELLO_EVERY - System.currentTimeMillis()) else hello()
    }

    /** The app left the screen. A short look elsewhere does not cost messages of the day. */
    fun hidden() {
        main.removeCallbacks(helloAgain)
        if (visible) main.postDelayed(leave, 15_000)
    }

    fun hello() {
        main.removeCallbacks(helloAgain)
        if (store.pairing == null) return
        lastHello = System.currentTimeMillis()
        main.postDelayed(helloAgain, HELLO_EVERY)
        if (reach != "yes") reach = "asking"
        pushState()
        request("hello") { answer ->
            answer.optJSONObject("data")?.let(::learn)
        }
    }

    fun state(): JSONObject = JSONObject()
        .put("event", "state")
        .put("paired", store.pairing != null)
        .put("host", snapshot?.optString("host") ?: store.pairing?.host ?: "")
        .put("relay", store.pairing?.relay ?: "")
        .put("connection", connection.name.lowercase())
        .put("reach", reach)
        .put("settings", store.settings)
        .put("version", BuildConfig.VERSION_NAME)

    fun pushState() {
        page?.invoke(JSONObject().put("event", "changed"))
    }

    fun pushSnapshot() {
        snapshot?.let { page?.invoke(JSONObject().put("event", "snapshot").put("snapshot", it)) }
    }

    fun changeSettings(change: JSONObject) {
        store.settings = change
        Notices.channels(texts())
        LinkService.showState(app)
        pushState()
    }

    // --- pairing --------------------------------------------------------------------------

    private val pairingTooLong = Runnable { pairingFailed("unreachable") }

    fun pair(code: PairingCode) {
        newcomer?.close()
        val key = randomBytes(32)
        val memory = object : Memory {
            override var sent = 0L
            override var seen = 0L
            override var since: String? = null
        }
        var introduced = false
        newcomer = link(code.relay, key, memory, onState = { from, state ->
            when {
                from !== newcomer || introduced -> Unit
                state == Link.State.ONLINE -> {
                    introduced = true
                    val name = Settings.Global.getString(app.contentResolver, Settings.Global.DEVICE_NAME) ?: Build.MODEL
                    val fields = JSONObject().put("device_key", key.b64()).put("name", name).put("model", Build.MODEL)
                    from.introduce(code, fields) { why -> main.post { pairingFailed(why) } }
                }
                state == Link.State.LIMITED -> pairingFailed("limit")
                state == Link.State.OFFLINE -> pairingFailed("offline")
            }
        }, onMessage = { from, message ->
            if (from === newcomer && message.optString("type") == "paired") {
                main.removeCallbacks(pairingTooLong)
                newcomer = null
                from.close()
                if (store.pairing != null) link?.request("unpair") // the PC this phone knew before
                disconnect()
                forgetNews()
                store.pair(Pairing(code.relay, key, message.optString("host")), memory)
                LinkService.start(app)
                page?.invoke(JSONObject().put("event", "paired").put("ok", true))
                if (visible) shown()
                pushState()
            }
        })
        main.removeCallbacks(pairingTooLong)
        main.postDelayed(pairingTooLong, 30_000)
    }

    private fun pairingFailed(why: String) {
        if (newcomer == null) return
        main.removeCallbacks(pairingTooLong)
        newcomer?.close()
        newcomer = null
        page?.invoke(JSONObject().put("event", "paired").put("ok", false).put("code", why))
    }

    /** Leaves the PC. It is told, but this phone forgets its key even when the PC does not answer. */
    fun unpair() = request("unpair") { answer ->
        forget()
        page?.invoke(JSONObject().put("event", "unpaired").put("ok", answer.optBoolean("ok")))
    }

    private fun forget() {
        disconnect()
        store.forget()
        forgetNews()
        LinkService.stop(app)
        pushState()
    }

    private fun forgetNews() {
        snapshot = null
        reach = "asking"
        lastHello = 0
        Notices.removeAll(app)
    }

    private const val HELLO_EVERY = 4 * 60 * 1000L
    private val SNAPSHOT = listOf(
        "host", "version", "permissions", "running", "approvals", "questions", "conversations", "projects", "models", "limit",
        "efforts", "chosen", "programs",
    )
}
