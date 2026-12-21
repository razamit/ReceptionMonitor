package com.rzailabs.receptionmonitor.model

import java.io.File
import kotlin.random.Random
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class HeaderTextTest {

    private val base: RideHeader = ModelJson.decodeFromString(
        File(ContractSchemas.fixtureDir, "ride/valid/android-minimal.json").readText(),
    )

    private fun rideErrors(maker: String, model: String, operator: String?): List<String> =
        ContractSchemas.errors(
            "ride",
            ModelJson.encodeToString(base.copy(deviceMaker = maker, deviceModel = model, operatorName = operator)),
        )

    @Test
    fun keepsOrdinaryNames() {
        assertEquals("Redmi Note 12 Pro+ (22101316G)", HeaderText.device("Redmi Note 12 Pro+ (22101316G)"))
        assertEquals("samsung", HeaderText.device("samsung"))
        assertEquals("SM-S921B", HeaderText.device("SM-S921B"))
        assertEquals("סלקום", HeaderText.operator("סלקום"))
        assertEquals("Partner", HeaderText.operator("Partner"))
    }

    @Test
    fun cleansHostileNames() {
        assertEquals("Pixel 9", HeaderText.device("Pixel\u202E 9"))
        assertEquals("Pixel 9", HeaderText.device("\u200BPixel 9\u0000"))
        assertEquals("Moto e", HeaderText.device("Moto é"))
        assertEquals("Pro+ 5G", HeaderText.device("Pro+5G"))
        assertEquals("a example.com", HeaderText.device("a@example.com"))
        assertEquals(HeaderText.UNKNOWN, HeaderText.device("050-123-4567"))
        assertEquals(HeaderText.UNKNOWN, HeaderText.device("\u202E\u202C"))
        assertEquals(HeaderText.UNKNOWN, HeaderText.device(null))
        assertNull(HeaderText.operator("call 0501234567"))
        assertNull(HeaderText.operator("+972501234567"))
        assertNull(HeaderText.operator("972 50 123 4567"))
        assertEquals(HeaderText.UNKNOWN, HeaderText.device("+44 20 7946 0958"))
        assertNull(HeaderText.operator(""))
        assertEquals("Cellcom IL", HeaderText.operator("Cellcom\u200F IL"))
    }

    @Test
    fun cleanedNamesAlwaysPassTheSchema() {
        val alphabet = ("abcXYZ0123456789 .,_()+/-@:;!#\u05D0\u05D1\u05EA\u0627\u0628\u00E9\u00FC" +
            "\u202E\u202D\u200B\u200F\u2066\u0000\u0007\u007F\uFEFF\u00A0\u2028\uD83D\uDE00").codePoints().toArray()
        val rnd = Random(20261221)
        repeat(3000) {
            val raw = buildString {
                repeat(rnd.nextInt(0, 90)) { appendCodePoint(alphabet[rnd.nextInt(alphabet.size)]) }
                if (rnd.nextInt(5) == 0) append("05${rnd.nextInt(10_000_000, 99_999_999)}")
            }
            val errors = rideErrors(HeaderText.device(raw), HeaderText.device(raw.reversed()), HeaderText.operator(raw))
            assertEquals("input <$raw>", emptyList<String>(), errors)
        }
    }

    @Test
    fun networkIdentityIsCleaned() {
        val n = NetworkIdentity.cleaned("42502", "Cellcom\u202E", "4250", roaming = false, multiSim = true)
        assertEquals("42502", n.operatorMccmnc)
        assertEquals("Cellcom", n.operatorName)
        assertNull(n.simMccmnc)
        assertNull(NetworkIdentity.cleaned(null, "+972501234567", null, null, null).operatorName)
    }
}
