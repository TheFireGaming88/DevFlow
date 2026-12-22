package io.github.thefiregaming88.devflow

import java.io.ByteArrayInputStream
import java.io.ByteArrayOutputStream
import java.net.URI
import java.net.URLDecoder
import java.security.GeneralSecurityException
import java.security.SecureRandom
import java.util.Base64
import java.util.zip.DeflaterOutputStream
import java.util.zip.InflaterInputStream
import javax.crypto.Cipher
import javax.crypto.Mac
import javax.crypto.spec.GCMParameterSpec
import javax.crypto.spec.SecretKeySpec

// Keys, envelope and pairing code of docs/mobile-protocol.md. Plain JVM code, checked
// against tests/fixtures/mobile_vectors.json.

const val DEFAULT_RELAY = "https://ntfy.sh"
private const val ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
private const val CODE_LENGTH = 20
private const val NONCE = 12
private const val TAG = 16
private const val MAX_JSON = 4 * 1024 * 1024

fun randomBytes(size: Int) = ByteArray(size).also { SecureRandom().nextBytes(it) }
fun ByteArray.hex() = joinToString("") { "%02x".format(it) }
fun ByteArray.b64(): String = Base64.getUrlEncoder().withoutPadding().encodeToString(this)

fun hkdf(ikm: ByteArray, info: String, size: Int): ByteArray {
    fun hmac(key: ByteArray, vararg parts: ByteArray) = Mac.getInstance("HmacSHA256").run {
        init(SecretKeySpec(key, "HmacSHA256"))
        parts.forEach(::update)
        doFinal()
    }
    val prk = hmac("devflow-mobile-v1".toByteArray(), ikm)
    var block = ByteArray(0)
    var out = ByteArray(0)
    var i = 1
    while (out.size < size) {
        block = hmac(prk, block, info.toByteArray(), byteArrayOf(i++.toByte()))
        out += block
    }
    return out.copyOf(size)
}

/** One relay topic with its key: what is sealed here opens only here. */
class Topic(val name: String, key: ByteArray) {
    private val key = SecretKeySpec(key, "AES")
    private val aad = "devflow1|$name".toByteArray()

    private fun cipher(mode: Int, nonce: ByteArray) = Cipher.getInstance("AES/GCM/NoPadding").apply {
        init(mode, key, GCMParameterSpec(TAG * 8, nonce))
        updateAAD(aad)
    }

    fun seal(json: String): String {
        val packed = ByteArrayOutputStream()
        DeflaterOutputStream(packed).use { it.write(json.toByteArray()) }
        val nonce = randomBytes(NONCE)
        return "1." + (nonce + cipher(Cipher.ENCRYPT_MODE, nonce).doFinal(packed.toByteArray())).b64()
    }

    /** The JSON inside, or null for anything that was not sealed for this topic. */
    fun open(envelope: String): String? {
        if (!envelope.startsWith("1.")) return null
        return try {
            val raw = Base64.getUrlDecoder().decode(envelope.substring(2).trim())
            if (raw.size <= NONCE + TAG) return null
            val packed = cipher(Cipher.DECRYPT_MODE, raw.copyOf(NONCE)).doFinal(raw, NONCE, raw.size - NONCE)
            inflate(packed)?.toString(Charsets.UTF_8)
        } catch (_: GeneralSecurityException) {
            null
        } catch (_: IllegalArgumentException) {
            null
        } catch (_: java.io.IOException) {
            null
        }
    }

    private fun inflate(packed: ByteArray): ByteArray? {
        val out = ByteArrayOutputStream()
        InflaterInputStream(ByteArrayInputStream(packed)).use { source ->
            val buffer = ByteArray(16 * 1024)
            while (true) {
                val read = source.read(buffer)
                if (read < 0) return out.toByteArray()
                out.write(buffer, 0, read)
                if (out.size() > MAX_JSON) return null
            }
        }
    }
}

/** The two topics of a paired phone. */
class DeviceTopics(deviceKey: ByteArray) {
    val up = Topic("dfu" + hkdf(deviceKey, "topic-up", 16).hex(), hkdf(deviceKey, "key-up", 32))
    val down = Topic("dfd" + hkdf(deviceKey, "topic-down", 16).hex(), hkdf(deviceKey, "key-down", 32))
}

/** What the QR code or the typed code says. */
data class PairingCode(val code: String, val relay: String) {
    fun topic() = code.toByteArray().let {
        Topic("dfp" + hkdf(it, "pair-topic", 16).hex(), hkdf(it, "pair-key", 32))
    }

    companion object {
        /** [text] is a `devflow://pair` link or a typed code; null when it is neither. */
        fun parse(text: String, typedRelay: String = DEFAULT_RELAY): PairingCode? {
            val trimmed = text.trim()
            if (!trimmed.startsWith("devflow:", ignoreCase = true)) {
                return PairingCode(code(trimmed) ?: return null, relay(typedRelay) ?: return null)
            }
            val uri = runCatching { URI(trimmed) }.getOrNull() ?: return null
            if (!uri.authority.orEmpty().equals("pair", ignoreCase = true)) return null
            val fields = uri.rawQuery.orEmpty().split("&").associate {
                it.substringBefore("=") to
                    runCatching { URLDecoder.decode(it.substringAfter("=", ""), "UTF-8") }.getOrDefault("")
            }
            if (fields["v"] != "1") return null
            return PairingCode(code(fields["c"].orEmpty()) ?: return null, relay(fields["r"].orEmpty()) ?: return null)
        }

        // The alphabet has no I, L and O, so a person who types them means 1, 1 and 0.
        private fun code(text: String) = text.uppercase().filterNot { it == ' ' || it == '-' }
            .replace('O', '0').replace('I', '1').replace('L', '1')
            .takeIf { it.length == CODE_LENGTH && it.all(ALPHABET::contains) }

        /** An https address without extras. The debug build also accepts the fake relay of the tests. */
        fun relay(text: String): String? {
            val address = text.trim().trimEnd('/')
            val uri = runCatching { URI(address) }.getOrNull() ?: return null
            val safe = uri.scheme == "https" || (BuildConfig.DEBUG && uri.scheme == "http" && uri.host == "127.0.0.1")
            val plain = uri.rawUserInfo == null && uri.rawQuery == null && uri.rawFragment == null
            return address.takeIf { safe && plain && !uri.host.isNullOrEmpty() }
        }
    }
}
