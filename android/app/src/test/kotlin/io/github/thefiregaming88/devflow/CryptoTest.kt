package io.github.thefiregaming88.devflow

import java.io.File
import java.util.Base64
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotEquals
import org.junit.Assert.assertNull
import org.junit.Test

private fun String.unhex() = chunked(2).map { it.toInt(16).toByte() }.toByteArray()

class CryptoTest {
    private val vectors = JSONObject(File("../../tests/fixtures/mobile_vectors.json").readText())
    private val deviceKey = vectors.getString("device_key").unhex()


    @Test fun hkdfGivesTheKeysOfTheVectors() {
        val code = vectors.getString("code").toByteArray()
        assertEquals(vectors.getString("pair_key"), hkdf(code, "pair-key", 32).hex())
        assertEquals(vectors.getString("up_key"), hkdf(deviceKey, "key-up", 32).hex())
        assertEquals(vectors.getString("down_key"), hkdf(deviceKey, "key-down", 32).hex())
        assertEquals(80, hkdf(deviceKey, "longer than one block", 80).size)
    }

    @Test fun topicsAreThoseOfTheVectors() {
        assertEquals(vectors.getString("pair_topic"), PairingCode(vectors.getString("code"), DEFAULT_RELAY).topic().name)
        assertEquals(vectors.getString("up_topic"), DeviceTopics(deviceKey).up.name)
        assertEquals(vectors.getString("down_topic"), DeviceTopics(deviceKey).down.name)
        assertEquals(vectors.getString("device_key_b64"), deviceKey.b64())
    }

    @Test fun envelopesOfTheVectorsOpen() {
        val envelopes = vectors.getJSONObject("envelopes")
        assertEquals(setOf("pair", "up", "down"), envelopes.keys().asSequence().toSet())
        for (name in envelopes.keys()) {
            val case = envelopes.getJSONObject(name)
            val topic = Topic(case.getString("topic"), case.getString("key").unhex())
            assertEquals(name, case.getString("json"), topic.open(case.getString("envelope")))
        }
    }

    @Test fun changedOrForeignEnvelopesDoNotOpen() {
        val refused = vectors.getJSONArray("refused")
        assertEquals(5, refused.length())
        for (i in 0 until refused.length()) {
            val case = refused.getJSONObject(i)
            val topic = Topic(case.getString("topic"), case.getString("key").unhex())
            assertNull(case.getString("why"), topic.open(case.getString("envelope")))
        }
    }

    @Test fun whatIsSealedOpensAgainAndNeverLooksTheSame() {
        val topic = DeviceTopics(deviceKey).up
        val text = JSONObject().put("text", "però \u2694 ".repeat(5000)).toString()
        assertEquals(text, topic.open(topic.seal(text)))
        assertNotEquals(topic.seal(text), topic.seal(text))
    }

    @Test fun aHugeMessageIsRefused() {
        val topic = DeviceTopics(deviceKey).down
        assertNull(topic.open(topic.seal(" ".repeat(4 * 1024 * 1024 + 1))))
    }

    @Test fun codesAreReadAsTypedAndFromTheQr() {
        val expected = PairingCode(vectors.getString("code"), vectors.getString("relay"))
        assertEquals(expected, PairingCode.parse(vectors.getString("code_typed")))
        assertEquals(expected, PairingCode.parse(vectors.getString("qr")))
        assertEquals(expected, PairingCode.parse("7K3M 9QX2 ABCD EFGH O12 3")) // the letter O for zero
        assertEquals("https://my.server/ntfy", PairingCode.parse(vectors.getString("code"), " https://my.server/ntfy/ ")?.relay)
    }

    @Test fun otherTextsAreNotCodes() {
        val code = vectors.getString("code")
        for (text in listOf(
            "", "ciao", code.dropLast(1), code + "0", code.replace("7", "U"),
            "https://pair?v=1&c=$code&r=https%3A%2F%2Fntfy.sh",
            "devflow://other?v=1&c=$code&r=https%3A%2F%2Fntfy.sh",
            "devflow://pair?v=2&c=$code&r=https%3A%2F%2Fntfy.sh",
            "devflow://pair?v=1&c=$code",
            "devflow://pair?v=1&c=$code&r=http%3A%2F%2Fntfy.sh",
            "devflow://pair?v=1&c=$code&r=https%3A%2F%2Fuser%40ntfy.sh",
            "devflow://pair?v=1&c=$code&r=javascript%3Aalert(1)",
        )) {
            assertNull(text, PairingCode.parse(text))
        }
    }
}
