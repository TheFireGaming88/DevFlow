package io.github.thefiregaming88.devflow

import java.io.InputStream
import java.net.InetAddress
import java.net.ServerSocket
import java.net.Socket
import java.util.Base64
import java.util.concurrent.TimeUnit
import kotlin.concurrent.thread
import org.json.JSONObject

/** The part of ntfy that DevFlow uses, in memory, on this machine only. */
class FakeRelay(val patience: Long = 30) {
    private class Stored(val id: String, val topic: String, val body: String)

    private val lock = Object()
    private val stored = mutableListOf<Stored>()
    private val sockets = mutableListOf<Socket>()
    private var server = ServerSocket(0, 50, InetAddress.getByName("127.0.0.1"))

    val port = server.localPort
    val url = "http://127.0.0.1:$port"

    /** Answer everything with this status, for example 429. */
    @Volatile var refuseWith = 0

    init {
        serve()
    }

    fun stop() = synchronized(lock) {
        server.close()
        sockets.forEach { it.close() }
        sockets.clear()
        lock.notifyAll()
    }

    fun startAgain() {
        // The port can stay taken for a moment.
        await { runCatching { server = ServerSocket(port, 50, InetAddress.getByName("127.0.0.1")) }.isSuccess }
        serve()
    }

    val openStreams get() = synchronized(lock) { sockets.count { !it.isClosed } }

    fun publish(topic: String, body: String) = synchronized(lock) {
        stored += Stored("m%06d".format(stored.size + 1), topic, body)
        lock.notifyAll()
    }

    /** The messages of a topic so far. */
    fun bodies(topic: String) = synchronized(lock) { stored.filter { it.topic == topic }.map { it.body } }

    fun await(seconds: Long = patience, condition: () -> Boolean) {
        val end = System.nanoTime() + TimeUnit.SECONDS.toNanos(seconds)
        while (!condition()) {
            if (System.nanoTime() > end) throw AssertionError("nothing after $seconds seconds")
            Thread.sleep(50)
        }
    }

    private fun serve() {
        val listening = server
        thread(isDaemon = true) {
            while (true) {
                val socket = runCatching { listening.accept() }.getOrNull() ?: break
                thread(isDaemon = true) { runCatching { answer(socket) } }
            }
        }
    }

    private fun answer(socket: Socket) = socket.use {
        val input = socket.getInputStream()
        val (method, path) = line(input).split(" ")
        var length = 0
        while (true) {
            val header = line(input)
            if (header.isEmpty()) break
            if (header.startsWith("content-length:", ignoreCase = true)) length = header.substringAfter(":").trim().toInt()
        }
        val body = ByteArray(length).also { var at = 0; while (at < length) at += input.read(it, at, length - at) }
        val out = socket.getOutputStream()
        fun head(status: Int) = out.write("HTTP/1.1 $status X\r\nConnection: close\r\n\r\n".toByteArray())
        when {
            refuseWith != 0 -> head(refuseWith)
            method == "POST" -> {
                publish(path.drop(1), String(body))
                head(200)
                out.write("{}\n".toByteArray())
            }
            path.startsWith("/file/") -> {
                val file = synchronized(lock) { stored.find { "/file/${it.id}.txt" == path } }
                head(if (file == null) 404 else 200)
                file?.let { out.write(it.body.toByteArray()) }
            }
            else -> {
                head(200)
                synchronized(lock) { sockets += socket }
                stream(path.substringAfter("/").substringBefore("/"), path.substringAfter("since=")) {
                    out.write("$it\n".toByteArray())
                    out.flush()
                }
            }
        }
    }

    private fun stream(topic: String, since: String, write: (JSONObject) -> Unit) {
        write(JSONObject().put("event", "open"))
        var next = synchronized(lock) { stored.indexOfFirst { it.id == since } } + 1
        while (true) {
            val message = synchronized(lock) {
                while (next >= stored.size && !server.isClosed) lock.wait(1000)
                if (server.isClosed) return
                stored[next++]
            }
            if (message.topic != topic) continue
            val line = JSONObject().put("id", message.id).put("event", "message").put("topic", topic)
            if (message.body.length <= 4096) {
                line.put("message", message.body)
            } else {
                line.put("message", "You received a file")
                line.put("attachment", JSONObject().put("url", "$url/file/${message.id}.txt"))
            }
            write(line)
        }
    }

    private fun line(input: InputStream) = buildString {
        while (true) {
            val c = input.read()
            if (c < 0) throw java.io.EOFException()
            if (c == '\n'.code) return@buildString
            if (c != '\r'.code) append(c.toChar())
        }
    }
}

/** DevFlow on the PC, as the tests need it. */
class FakePc(private val relay: FakeRelay) {
    lateinit var topics: DeviceTopics
    private var n = System.currentTimeMillis()
    private var read = 0

    /** Waits for a phone that knows [code] and accepts it. */
    fun pair(code: PairingCode): JSONObject {
        val topic = code.topic()
        relay.await { relay.bodies(topic.name).isNotEmpty() }
        val hello = JSONObject(topic.open(relay.bodies(topic.name).last())!!)
        topics = DeviceTopics(Base64.getUrlDecoder().decode(hello.getString("device_key")))
        send(
            "paired",
            JSONObject().put("device_id", "dev_1").put("host", "PC-DI-PROVA")
                .put("permissions", JSONObject().put("submit", true).put("approve", true)),
        )
        return hello
    }

    fun send(type: String, fields: JSONObject = JSONObject(), counter: Long = ++n) {
        val message = JSONObject(fields.toString()).put("id", "%016x".format(counter)).put("n", counter)
            .put("t", System.currentTimeMillis()).put("type", type)
        relay.publish(topics.down.name, topics.down.seal(message.toString()))
    }

    /** The next message of this type from the phone. */
    fun next(type: String, seconds: Long = relay.patience): JSONObject {
        var found: JSONObject? = null
        relay.await(seconds) {
            relay.bodies(topics.up.name).drop(read).forEach {
                read++
                val message = JSONObject(topics.up.open(it)!!)
                if (found == null && message.getString("type") == type) found = message
            }
            found != null
        }
        return found!!
    }

    fun reply(request: JSONObject, data: JSONObject = JSONObject()) =
        send("reply", JSONObject().put("re", request.getString("id")).put("ok", true).put("data", data))
}
