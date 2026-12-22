package com.rzailabs.receptionmonitor.consent

import java.io.File
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Test

class ConsentTextTest {

    private fun storeFile(path: String) = File(System.getProperty("user.dir"), "../../docs/store/$path").readText()

    @Test
    fun parsesFrontMatterHeadingsBulletsAndCheckbox() {
        val t = ConsentText.parse(
            """
            ---
            consent_version: 3
            lang: en
            ---
            <!-- hidden -->
            # Title

            Para <!-- inline --> text.
            ## Part
            - one
            - [ ] I agree.

            [Continue]  [Privacy policy]
            """.trimIndent(),
        )
        assertEquals(3, t.version)
        assertEquals("en", t.lang)
        assertEquals(
            listOf(
                TextBlock.Title("Title"),
                TextBlock.Paragraph("Para  text."),
                TextBlock.Heading("Part"),
                TextBlock.Bullet("one"),
            ),
            t.blocks,
        )
        assertEquals("I agree.", t.checkboxLabel)
    }

    @Test(expected = IllegalArgumentException::class)
    fun noFrontMatterIsRejected() {
        ConsentText.parse("# Title\n")
    }

    @Test
    fun bothShippedTextsParseWithTheSameVersionAndACheckbox() {
        val he = ConsentText.parse(storeFile("consent/he.md"))
        val en = ConsentText.parse(storeFile("consent/en.md"))
        assertEquals(he.version, en.version)
        assertNotNull(he.checkboxLabel)
        assertNotNull(en.checkboxLabel)
        for (t in listOf(he, en)) {
            val all = t.blocks.joinToString("\n") { it.toString() }
            assertFalse("comments are stripped", all.contains("<!--"))
            assertFalse("button line is dropped", all.contains("[Continue]") || all.contains("[המשך]"))
        }
        assertTrue(ConsentText.parse(storeFile("privacy/en.md"), "policy_version").blocks.isNotEmpty())
    }
}
