package io.github.thefiregaming88.devflow

import android.content.Context
import android.content.SharedPreferences
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import java.security.GeneralSecurityException
import java.security.KeyStore
import java.util.Base64
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec
import org.json.JSONObject

class Pairing(val relay: String, val deviceKey: ByteArray, val host: String)

/**
 * What stays on the phone: the settings and the pairing. The device key is encrypted with a
 * key that never leaves the Android Keystore. Conversations are never written to storage.
 */
class Store(context: Context) : Memory {
    private val saved: SharedPreferences = context.getSharedPreferences("devflow", Context.MODE_PRIVATE)
    private fun edit(change: SharedPreferences.Editor.() -> Unit) = saved.edit().apply(change).apply()

    override var sent: Long
        get() = saved.getLong("sent", 0)
        set(value) = edit { putLong("sent", value) }
    override var seen: Long
        get() = saved.getLong("seen", 0)
        set(value) = edit { putLong("seen", value) }
    override var since: String?
        get() = saved.getString("since", null)
        set(value) = edit { putString("since", value) }

    var pairing: Pairing? = null
        private set

    init {
        val wrapped = saved.getString("device_key", null)
        if (wrapped != null) {
            val key = unwrap(Base64.getDecoder().decode(wrapped))
            // Without its Keystore key the pairing is lost: the phone has to be paired again.
            if (key == null) forget() else pairing = Pairing(saved.getString("relay", "")!!, key, saved.getString("host", "")!!)
        }
    }

    fun pair(new: Pairing, from: Memory) {
        val wrapped = wrap(new.deviceKey)
        edit {
            putString("device_key", Base64.getEncoder().encodeToString(wrapped))
            putString("relay", new.relay)
            putString("host", new.host)
            putLong("sent", from.sent)
            putLong("seen", from.seen)
            putString("since", from.since)
        }
        pairing = new
    }

    fun forget() {
        pairing = null
        edit { listOf("device_key", "relay", "host", "sent", "seen", "since").forEach(::remove) }
        keystore().deleteEntry(ALIAS)
    }

    /** The choices of the settings page: theme, language and the kinds of notifications. */
    var settings: JSONObject
        get() = JSONObject()
            .put("theme", saved.getString("theme", "system"))
            .put("language", saved.getString("language", "system"))
            .put("notify", JSONObject().also { all -> KINDS.forEach { all.put(it, notifies(it)) } })
        set(value) = edit {
            value.optString("theme").takeIf { it in setOf("system", "light", "dark") }?.let { putString("theme", it) }
            value.optString("language").takeIf { it in setOf("system", "it", "en") }?.let { putString("language", it) }
            value.optJSONObject("notify")?.let { all -> KINDS.forEach { putBoolean("notify_$it", all.optBoolean(it, true)) } }
        }
    val language: String get() = saved.getString("language", "system")!!
    fun notifies(kind: String) = saved.getBoolean("notify_$kind", true)

    private fun keystore() = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }

    private fun wrappingKey(): SecretKey {
        (keystore().getKey(ALIAS, null) as? SecretKey)?.let { return it }
        return KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore").run {
            init(
                KeyGenParameterSpec.Builder(ALIAS, KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
                    .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                    .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                    .setKeySize(256)
                    .build(),
            )
            generateKey()
        }
    }

    private fun wrap(key: ByteArray) = Cipher.getInstance("AES/GCM/NoPadding").run {
        init(Cipher.ENCRYPT_MODE, wrappingKey())
        iv + doFinal(key)
    }

    private fun unwrap(wrapped: ByteArray): ByteArray? = try {
        Cipher.getInstance("AES/GCM/NoPadding").run {
            init(Cipher.DECRYPT_MODE, wrappingKey(), GCMParameterSpec(128, wrapped, 0, 12))
            doFinal(wrapped, 12, wrapped.size - 12)
        }
    } catch (_: GeneralSecurityException) {
        null
    }

    companion object {
        private const val ALIAS = "device-key"
        val KINDS = listOf("approval", "all_done", "failed", "question")
    }
}
