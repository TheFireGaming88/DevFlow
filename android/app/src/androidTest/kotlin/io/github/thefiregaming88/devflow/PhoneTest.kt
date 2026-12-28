package io.github.thefiregaming88.devflow

import android.Manifest
import android.app.ActivityManager
import android.app.Notification
import android.app.NotificationManager
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.service.notification.StatusBarNotification
import android.util.Log
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import androidx.test.uiautomator.By
import androidx.test.uiautomator.BySelector
import androidx.test.uiautomator.Direction
import androidx.test.uiautomator.StaleObjectException
import androidx.test.uiautomator.UiDevice
import androidx.test.uiautomator.Until
import java.io.File
import java.util.regex.Pattern
import org.json.JSONArray
import org.json.JSONObject
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith

/** How long to wait: an emulator without hardware help needs more (-e seconds 400). */
private val SECONDS = InstrumentationRegistry.getArguments().getString("seconds", "60").toLong()
private val SLOW = SECONDS * 1000

/** The app on a phone, with a relay and a PC of the test's own that run on the same phone. */
@RunWith(AndroidJUnit4::class)
class PhoneTest {
    private val instrumentation = InstrumentationRegistry.getInstrumentation()
    private val app: Context = instrumentation.targetContext
    private val device = UiDevice.getInstance(instrumentation)
    private val notices = app.getSystemService(NotificationManager::class.java)
    private val relay = FakeRelay(SECONDS)
    private val pc = FakePc(relay)
    private val code = PairingCode("7K3M9QX2ABCDEFGH0123", relay.url)

    private fun onMain(work: () -> Unit) = instrumentation.runOnMainSync(work)
    private fun await(what: () -> Boolean) = relay.await(condition = what)

    @Before fun begin() {
        if (Build.VERSION.SDK_INT >= 33) {
            instrumentation.uiAutomation.grantRuntimePermission(app.packageName, Manifest.permission.POST_NOTIFICATIONS)
        }
        onMain { Hub.changeSettings(JSONObject().put("language", "en")) }
        device.wakeUp()
        device.executeShellCommand("wm dismiss-keyguard")
        device.pressHome()
    }

    @After fun end() {
        // The PC removes the phone, so that every test starts with one that knows nothing.
        if (Hub.store.pairing != null) {
            pc.send("revoked")
            await { Hub.store.pairing == null }
        }
        relay.stop()
        notices.cancelAll()
        device.pressHome()
    }

    /** The page may be drawn again between finding a thing and touching it: then it is looked for again. */
    private fun tap(what: BySelector) {
        repeat(3) {
            val found = device.wait(Until.findObject(what), SLOW)
            assertNotNull("not on the screen: $what", found)
            try {
                return found.click()
            } catch (_: StaleObjectException) {
                // drawn again
            }
        }
        throw AssertionError("drawn again and again: $what")
    }

    private fun pair() {
        onMain { Hub.pair(code) }
        pc.pair(code)
        await { Hub.store.pairing != null && serviceRuns() && Hub.connection == Link.State.ONLINE }
    }

    @Suppress("DEPRECATION") // it still answers for the app's own services
    private fun serviceRuns() = app.getSystemService(ActivityManager::class.java).getRunningServices(100)
        .any { it.service.className == LinkService::class.java.name && it.foreground }

    private fun approval(id: String, cut: Boolean = false) = JSONObject().put("kind", "approval").put("title", "Swords")
        .put("text", "Bash: git push").put("task_id", "t1").put("conversation_id", "c1").put("approval_id", id).put("cut", cut)

    private fun shown(tag: String): StatusBarNotification? = notices.activeNotifications.find { it.tag == tag }

    @Test fun aPairingLinkConnectsAfterAQuestionAndTheScreensShowTheWork() {
        val link = Uri.parse("devflow://pair?v=1&c=${code.code}&r=${Uri.encode(relay.url)}")
        app.startActivity(Intent(Intent.ACTION_VIEW, link).setPackage(app.packageName).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
        assertNotNull("no question", device.wait(Until.findObject(By.text("Connect this phone?")), SLOW))
        assertTrue("connected without a yes", relay.bodies(code.topic().name).isEmpty())
        device.findObjects(By.text("Connect")).last().click()
        val hello = pc.pair(code)
        assertEquals(Build.MODEL, hello.getString("model"))
        assertNotNull("not connected", device.wait(Until.findObject(By.text("Connected to PC-DI-PROVA")), SLOW))

        val conversation = JSONObject().put("id", "c1").put("title", "Swords and shields").put("project", "island")
            .put("at", "2026-12-22T10:00:00+00:00").put("busy", false)
        pc.reply(
            pc.next("hello"),
            JSONObject().put("host", "PC-DI-PROVA").put("version", "1.1.0")
                .put("permissions", JSONObject().put("submit", true).put("approve", true))
                .put("conversations", JSONArray().put(conversation)).put("models", JSONArray().put("opus")),
        )
        tap(By.text("Continue"))
        tap(By.text(Pattern.compile("Swords and shields.*", Pattern.DOTALL)))
        val open = pc.next("open")
        assertEquals("c1", open.getString("conversation_id"))
        val message = JSONObject().put("id", "m1").put("role", "assistant").put("text", "The swords are **ready**.")
            .put("at", "2026-12-22T10:00:00+00:00").put("images", JSONArray())
        pc.reply(open, JSONObject().put("conversation", conversation).put("messages", JSONArray().put(message)).put("queued", 0))
        assertNotNull("no message", device.wait(Until.findObject(By.textContains("The swords are")), SLOW))

        device.findObject(By.clazz("android.widget.EditText")).text = "Now the shields"
        tap(By.text("Send").enabled(true))
        val sent = pc.next("send")
        assertEquals("Now the shields", sent.getString("text"))
        assertEquals("c1", sent.getString("conversation_id"))
        assertTrue(sent.isNull("model"))
        device.pressBack() // the keyboard, if it is open, and then the conversation
        device.pressHome()
        pc.next("bye")
    }

    @Test fun anApprovalIsRefusedFromItsNotification() {
        pair()
        pc.send("notify", approval("a1"))
        await { shown("a1") != null }
        device.openNotification()
        if (device.wait(Until.hasObject(By.pkg("com.android.systemui")), 20_000)) {
            assertNotNull("no notification", device.wait(Until.findObject(By.text("Your approval is needed")), SLOW))
            val refuse = Pattern.compile("refuse", Pattern.CASE_INSENSITIVE)
            val button = device.wait(Until.findObject(By.text(refuse)), 5_000) ?: run {
                device.findObject(By.text("Your approval is needed")).swipe(Direction.DOWN, 1f) // unfold it
                device.wait(Until.findObject(By.text(refuse)), SLOW)
            }
            assertNotNull(device.findObject(By.text(Pattern.compile("allow", Pattern.CASE_INSENSITIVE))))
            button.click()
        } else {
            Log.w("PhoneTest", "this system image has no notification shade: the button's intent is sent instead")
            shown("a1")!!.notification.actions.first { it.title == "Refuse" }.actionIntent.send()
        }
        val decision = pc.next("decide")
        assertEquals("a1", decision.getString("approval_id"))
        assertFalse(decision.getBoolean("approve"))
        assertFalse(decision.getBoolean("for_task"))
        assertNotNull("gone before the PC answered", shown("a1"))
        pc.reply(decision)
        await { shown("a1") == null }
        device.pressBack()
    }

    @Test fun notificationsSayWhatTheyMayAndGoWhenAnswered() {
        pair()
        pc.send("notify", approval("a1"))
        pc.send("notify", approval("a2", cut = true))
        pc.send("notify", JSONObject().put("kind", "all_done").put("title", "Swords").put("text", "Three swords").put("conversation_id", "c1"))
        await { shown("a1") != null && shown("a2") != null && shown("all_done:c1") != null }
        val whole = shown("a1")!!.notification
        assertEquals(listOf("Refuse", "Allow"), whole.actions.map { it.title.toString() })
        if (Build.VERSION.SDK_INT >= 31) assertEquals(listOf(false, true), whole.actions.map { it.isAuthenticationRequired })
        assertEquals(Notification.VISIBILITY_PRIVATE, whole.visibility)
        assertEquals("Your approval is needed", whole.publicVersion.extras.getString(Notification.EXTRA_TITLE))
        assertNull(whole.publicVersion.extras.getCharSequence(Notification.EXTRA_TEXT))
        assertNull(whole.publicVersion.actions)
        assertEquals(listOf("Refuse"), shown("a2")!!.notification.actions.map { it.title.toString() })
        assertEquals("DevFlow has finished", shown("all_done:c1")!!.notification.extras.getString(Notification.EXTRA_TITLE))

        pc.send("resolved", JSONObject().put("approval_id", "a1"))
        await { shown("a1") == null }
        assertNotNull(shown("a2"))

        onMain { Hub.changeSettings(JSONObject().put("language", "it").put("notify", JSONObject().put("failed", false))) }
        pc.send("notify", JSONObject().put("kind", "failed").put("title", "Swords").put("text", "x").put("conversation_id", "c1"))
        pc.send("notify", approval("a3"))
        await { shown("a3") != null }
        assertEquals("Serve la tua approvazione", shown("a3")!!.notification.extras.getString(Notification.EXTRA_TITLE))
        assertNull(shown("failed:c1"))
        onMain { Hub.changeSettings(JSONObject().put("language", "en").put("notify", JSONObject().put("failed", true))) }
    }

    @Test fun theConnectionComesBackWhenTheRelayDoes() {
        pair()
        relay.stop()
        await { Hub.connection == Link.State.OFFLINE }
        pc.send("notify", approval("a1"))
        relay.startAgain()
        await { Hub.connection == Link.State.ONLINE && shown("a1") != null }
    }

    @Test fun afterAStartOfThePhoneTheConnectionIsKeptAgain() {
        pair()
        val boot = Intent(Intent.ACTION_BOOT_COMPLETED).setPackage(app.packageName)
        val receivers = app.packageManager.queryBroadcastReceivers(boot, 0).map { it.activityInfo.name }
        assertEquals(listOf(RestartReceiver::class.java.name), receivers)
        onMain { app.stopService(Intent(app, LinkService::class.java)) }
        await { !serviceRuns() }
        // Only the system may send this broadcast; on the emulator's images root may too.
        device.executeShellCommand("su 0 am broadcast -a ${Intent.ACTION_BOOT_COMPLETED} -p ${app.packageName}")
        await { serviceRuns() }
        pc.send("notify", approval("a1"))
        await { shown("a1") != null }
    }

    @Test fun theDeviceKeyIsStoredOnlyEncrypted() {
        pair()
        val key = Hub.store.pairing!!.deviceKey
        Thread.sleep(500) // settings are written a moment later
        val files = File(app.dataDir, "shared_prefs").listFiles()!!.joinToString { it.readText() }
        assertTrue(files.contains("device_key"))
        for (form in listOf(key.hex(), key.b64(), java.util.Base64.getEncoder().encodeToString(key))) assertFalse(files.contains(form))
        assertTrue(Store(app).pairing!!.deviceKey.contentEquals(key))
        pc.send("revoked")
        await { Hub.store.pairing == null && !serviceRuns() }
        assertNull(Store(app).pairing)
    }
}
