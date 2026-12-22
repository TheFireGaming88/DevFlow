package io.github.thefiregaming88.devflow

import java.io.ByteArrayOutputStream
import java.io.IOException
import java.io.InputStream
import java.net.HttpURLConnection
import java.net.URL
import org.json.JSONException
import org.json.JSONObject

/** The relay answered with an HTTP error; 429 means that its limit was reached. */
class RelayRefused(val status: Int) : IOException("HTTP $status")

/** The part of the ntfy API that DevFlow uses. */
class Relay(private val base: String) {
    @Volatile private var stream: HttpURLConnection? = null

    fun publish(topic: String, envelope: String) {
        val connection = connect("$base/$topic", READ_TIMEOUT)
        try {
            connection.requestMethod = "POST"
            connection.doOutput = true
            connection.setRequestProperty("Firebase", "no")
            connection.setRequestProperty("Content-Type", "text/plain")
            val body = envelope.toByteArray()
            connection.setFixedLengthStreamingMode(body.size)
            connection.outputStream.use { it.write(body) }
            check(connection)
        } finally {
            connection.disconnect()
        }
    }

    /**
     * Reads the topic until the connection ends and gives every JSON line to [onLine]. A
     * connection without a line for 100 seconds is dead and ends with an exception.
     */
    fun subscribe(topic: String, since: String, onLine: (JSONObject) -> Unit) {
        val connection = connect("$base/$topic/json?since=$since", SILENCE)
        stream = connection
        try {
            check(connection)
            connection.inputStream.buffered().use { input ->
                while (true) {
                    val line = readLine(input) ?: return
                    try {
                        onLine(JSONObject(line))
                    } catch (_: JSONException) {
                        continue // not a line of the protocol
                    }
                }
            }
        } finally {
            stream = null
            connection.disconnect()
        }
    }

    /** Ends a running [subscribe]. */
    fun hangUp() {
        stream?.disconnect()
    }

    /** The body of an attachment, or null when it is not on this relay, too large or gone. */
    fun attachment(address: String): String? {
        val url = runCatching { URL(address) }.getOrNull() ?: return null
        val own = URL(base)
        if (url.protocol != own.protocol || !url.host.equals(own.host, ignoreCase = true) || port(url) != port(own)) return null
        val connection = connect(address, READ_TIMEOUT)
        try {
            if (connection.responseCode != 200 || connection.contentLengthLong > MAX_ATTACHMENT) return null
            val body = ByteArrayOutputStream()
            connection.inputStream.use { input ->
                val buffer = ByteArray(16 * 1024)
                while (true) {
                    val read = input.read(buffer)
                    if (read < 0) return body.toString("UTF-8")
                    body.write(buffer, 0, read)
                    if (body.size() > MAX_ATTACHMENT) return null
                }
            }
        } finally {
            connection.disconnect()
        }
    }

    private fun port(url: URL) = if (url.port < 0) url.defaultPort else url.port

    private fun connect(address: String, silence: Int) = (URL(address).openConnection() as HttpURLConnection).apply {
        connectTimeout = CONNECT_TIMEOUT
        readTimeout = silence
        instanceFollowRedirects = false
        useCaches = false
        setRequestProperty("Accept-Encoding", "identity")
        setRequestProperty("User-Agent", "DevFlow-Android")
    }

    private fun check(connection: HttpURLConnection) {
        if (connection.responseCode != 200) throw RelayRefused(connection.responseCode)
    }

    private fun readLine(input: InputStream): String? {
        val line = ByteArrayOutputStream()
        while (true) {
            val byte = input.read()
            if (byte < 0) return null
            if (byte == '\n'.code) return line.toString("UTF-8")
            if (line.size() >= MAX_LINE) throw IOException("line too long")
            line.write(byte)
        }
    }

    private companion object {
        const val CONNECT_TIMEOUT = 15_000
        const val READ_TIMEOUT = 15_000
        const val SILENCE = 100_000
        const val MAX_LINE = 64 * 1024
        const val MAX_ATTACHMENT = 3 * 1024 * 1024
    }
}
