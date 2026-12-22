package io.github.thefiregaming88.devflow

import java.util.concurrent.LinkedBlockingQueue
import java.util.concurrent.TimeUnit
import org.json.JSONObject
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class LinkTest {
    private class InMemory : Memory {
        override var sent = 0L
        override var seen = 0L
        override var since: String? = null
    }

    private val relay = FakeRelay()
    private val pc = FakePc(relay)
    private val key = randomBytes(32)
    private val memory = InMemory()
    private val states = LinkedBlockingQueue<Link.State>()
    private val messages = LinkedBlockingQueue<JSONObject>()
    private var link = connect()

    private fun connect(answerSeconds: Long = 20) =
        Link(relay.url, key, memory, states::add, messages::add, answerSeconds = answerSeconds, backoff = listOf(0, 1)).start()

    @After fun end() {
        link.close()
        relay.stop()
    }

    private fun <T> LinkedBlockingQueue<T>.soon(): T = poll(10, TimeUnit.SECONDS) ?: throw AssertionError("nothing came")
    private fun waitFor(state: Link.State) { while (states.soon() != state) Unit }

    @Test fun pairing() {
        waitFor(Link.State.ONLINE)
        val code = PairingCode("7K3M9QX2ABCDEFGH0123", relay.url)
        link.introduce(code, JSONObject().put("device_key", key.b64()).put("name", "S24"), { throw AssertionError(it) })
        assertEquals("S24", pc.pair(code).getString("name"))
        val paired = messages.soon()
        assertEquals("paired", paired.getString("type"))
        assertEquals("PC-DI-PROVA", paired.getString("host"))
    }

    @Test fun aRequestGetsItsAnswer() {
        pc.topics = DeviceTopics(key)
        val answers = LinkedBlockingQueue<JSONObject>()
        link.request("open", JSONObject().put("conversation_id", "c1"), answers::add)
        val request = pc.next("open")
        assertEquals("c1", request.getString("conversation_id"))
        assertTrue(request.getString("id").matches(Regex("[0-9a-f]{16}")))
        // More than 4,096 bytes, so that it comes as an attachment.
        pc.reply(request, JSONObject().put("text", randomBytes(20_000).b64()))
        assertTrue(answers.soon().getBoolean("ok"))
        link.request("bye")
        assertTrue(pc.next("bye").getLong("n") > request.getLong("n"))
        assertTrue(messages.isEmpty())
    }

    @Test fun anOldOrRepeatedMessageIsIgnored() {
        pc.topics = DeviceTopics(key)
        val now = System.currentTimeMillis()
        pc.send("notify", counter = now)
        pc.send("resolved", counter = now)
        pc.send("resolved", counter = now - 5)
        relay.publish(pc.topics.down.name, "1.this-is-not-for-us")
        pc.send("update", counter = now + 1)
        assertEquals("notify", messages.soon().getString("type"))
        assertEquals("update", messages.soon().getString("type"))
        relay.await { memory.seen == now + 1 }
    }

    @Test fun messagesSentWhileThePhoneWasAwayComeAfterwardsAndOnlyOnce() {
        pc.topics = DeviceTopics(key)
        waitFor(Link.State.ONLINE)
        pc.send("notify", JSONObject().put("kind", "approval"))
        messages.soon()
        relay.stop()
        waitFor(Link.State.OFFLINE)
        pc.send("resolved")
        relay.startAgain()
        waitFor(Link.State.ONLINE)
        assertEquals("resolved", messages.soon().getString("type"))
        link.close()
        link = connect() // the app starts again: it goes on after the last message
        pc.send("update")
        assertEquals("update", messages.soon().getString("type"))
    }

    @Test fun withoutAnAnswerTheRequestIsReportedAndALateAnswerStillCounts() {
        link.close()
        link = connect(answerSeconds = 1)
        pc.topics = DeviceTopics(key)
        val answers = LinkedBlockingQueue<JSONObject>()
        link.request("send", JSONObject(), answers::add)
        assertEquals("unreachable", answers.soon().getString("code"))
        pc.reply(pc.next("send"))
        assertTrue(answers.soon().getBoolean("ok"))
    }

    @Test fun theLimitOfTheRelayIsReported() {
        waitFor(Link.State.ONLINE)
        relay.refuseWith = 429
        val answers = LinkedBlockingQueue<JSONObject>()
        link.request("hello", JSONObject(), answers::add)
        assertEquals("limit", answers.soon().getString("code"))
        relay.stop()
        relay.startAgain()
        waitFor(Link.State.LIMITED)
    }

    @Test fun withoutTheRelayARequestIsNotSent() {
        relay.stop()
        val answers = LinkedBlockingQueue<JSONObject>()
        link.request("hello", JSONObject(), answers::add)
        assertEquals("offline", answers.soon().getString("code"))
    }

    @Test fun attachmentsOfOtherServersAreNotFetched() {
        val other = FakeRelay()
        other.publish("t", "x".repeat(5000))
        assertNull(Relay(relay.url).attachment("${other.url}/file/m000001.txt"))
        assertEquals(5000, Relay(other.url).attachment("${other.url}/file/m000001.txt")?.length)
        assertNull(Relay(other.url).attachment("${other.url}/file/gone.txt"))
        assertNull(Relay(other.url).attachment("file:///etc/passwd"))
        other.stop()
    }

    @Test fun aClosedLinkSaysNothing() {
        pc.topics = DeviceTopics(key)
        waitFor(Link.State.ONLINE)
        link.close()
        pc.send("notify")
        assertNull(messages.poll(1, TimeUnit.SECONDS))
        assertFalse(states.contains(Link.State.OFFLINE))
    }
}
