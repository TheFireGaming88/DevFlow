package io.github.thefiregaming88.devflow

import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.Executors
import java.util.concurrent.RejectedExecutionException
import java.util.concurrent.Semaphore
import java.util.concurrent.TimeUnit
import org.json.JSONException
import org.json.JSONObject

/** What a link remembers from one start of the app to the next. */
interface Memory {
    /** The highest counter sent to the PC and the highest accepted from it. */
    var sent: Long
    var seen: Long

    /** The relay's id of the last message, to ask only for what came after it. */
    var since: String?
}

/**
 * The connection with the PC: one stream from the relay that is opened again whenever it
 * ends, and requests that each get one answer. Plain JVM code; the callbacks come from
 * the link's own threads.
 */
class Link(
    base: String,
    deviceKey: ByteArray,
    private val memory: Memory,
    private val onState: (State) -> Unit,
    private val onMessage: (JSONObject) -> Unit,
    /** Called when there is something to do that a sleeping phone must not interrupt. */
    private val stayAwake: () -> Unit = {},
    private val answerSeconds: Long = 20,
    private val backoff: List<Long> = listOf(1, 2, 5, 15, 30, 60),
) {
    enum class State { CONNECTING, ONLINE, OFFLINE, LIMITED }

    private val relay = Relay(base)
    private val topics = DeviceTopics(deviceKey)
    private val timer = Executors.newSingleThreadScheduledExecutor()
    private val outbox = Executors.newSingleThreadExecutor()
    private val waiting = ConcurrentHashMap<String, (JSONObject) -> Unit>()
    private val hurry = Semaphore(0)

    @Volatile private var closed = false

    @Volatile private var heard = System.currentTimeMillis()

    fun start() = apply { Thread(::listen, "devflow-link").start() }

    fun close() {
        closed = true
        hurry.release()
        timer.shutdownNow()
        outbox.shutdown()
        Thread(relay::hangUp).start()
    }

    /** Leaves the current connection, or the wait for the next one, and connects now. */
    fun reconnect() {
        hurry.release()
        later(0, relay::hangUp)
    }

    /** Connects again if the relay has been silent for too long, which a sleeping phone does not notice. */
    fun check() {
        if (System.currentTimeMillis() - heard !in 0..SILENCE) reconnect()
    }

    private fun listen() {
        var failures = 0
        while (!closed) {
            hurry.drainPermits()
            onState(State.CONNECTING)
            val started = System.nanoTime()
            var state = State.OFFLINE
            var open = false
            try {
                relay.subscribe(topics.down.name, memory.since ?: "10m") { line ->
                    heard = System.currentTimeMillis()
                    if (!open) onState(State.ONLINE)
                    open = true
                    if (line.optString("event") == "message") receive(line)
                }
            } catch (e: RelayRefused) {
                if (e.status == 429) state = State.LIMITED
            } catch (_: Exception) {
                // Networks end in many ways, and Android's client adds its own; all mean: again.
            }
            if (closed) return
            if (hurry.availablePermits() == 0) onState(state)
            if (System.nanoTime() - started > TimeUnit.SECONDS.toNanos(60)) failures = 0
            val wait = if (state == State.LIMITED) backoff.last() else backoff[minOf(failures, backoff.lastIndex)]
            failures++
            if (hurry.tryAcquire(wait, TimeUnit.SECONDS)) failures = 0
        }
    }

    private fun receive(line: JSONObject) {
        if (closed) return
        stayAwake()
        val address = line.optJSONObject("attachment")?.optString("url")
        val envelope = if (address == null) line.optString("message") else relay.attachment(address)
        val message = envelope?.let(topics.down::open)?.let {
            try {
                JSONObject(it)
            } catch (_: JSONException) {
                null
            }
        }
        val n = message?.optLong("n") ?: 0
        if (message != null && n > memory.seen) {
            val answered = if (message.optString("type") == "reply") waiting.remove(message.optString("re")) else null
            if (answered != null) answered(message) else onMessage(message)
            memory.seen = n
        }
        line.optString("id").takeIf(String::isNotEmpty)?.let { memory.since = it }
    }

    /**
     * Sends a request. [onAnswer] gets the PC's reply, or one of the same shape with the
     * code `unreachable` (no answer in 20 seconds), `offline` or `limit` (the relay did not
     * take it). A reply that comes later than that is still given to [onAnswer].
     */
    fun request(type: String, fields: JSONObject = JSONObject(), onAnswer: (JSONObject) -> Unit = {}) {
        stayAwake()
        val id = randomBytes(8).hex()
        waiting[id] = onAnswer
        post {
            val n = maxOf(memory.sent + 1, System.currentTimeMillis())
            memory.sent = n
            publish(topics.up, id, n, type, fields)?.let { code ->
                waiting.remove(id)
                onAnswer(failure(code))
            }
        }
        later(answerSeconds) { waiting[id]?.invoke(failure("unreachable")) }
        later(LATE_ANSWERS) { waiting.remove(id) }
    }

    /** Introduces this phone; the PC's `paired` comes as a message. */
    fun introduce(code: PairingCode, fields: JSONObject, onFailure: (String) -> Unit) = post {
        publish(code.topic(), randomBytes(8).hex(), System.currentTimeMillis(), "pair", fields)?.let(onFailure)
    }

    /** Null when the relay took the message, or why it did not. */
    private fun publish(topic: Topic, id: String, n: Long, type: String, fields: JSONObject): String? {
        val message = JSONObject(fields.toString())
            .put("id", id).put("n", n).put("t", System.currentTimeMillis()).put("type", type)
        return try {
            relay.publish(topic.name, topic.seal(message.toString()))
            null
        } catch (e: RelayRefused) {
            if (e.status == 429) "limit" else "offline"
        } catch (_: Exception) {
            "offline"
        }
    }

    private fun failure(code: String) = JSONObject().put("ok", false).put("code", code)

    private fun post(work: () -> Unit) = try {
        outbox.execute(work)
    } catch (_: RejectedExecutionException) {
        // closed in the meantime
    }

    private fun later(seconds: Long, work: () -> Unit) {
        try {
            timer.schedule(work, seconds, TimeUnit.SECONDS)
        } catch (_: RejectedExecutionException) {
            // closed in the meantime
        }
    }

    private companion object {
        const val SILENCE = 100_000L
        const val LATE_ANSWERS = 600L
    }
}
