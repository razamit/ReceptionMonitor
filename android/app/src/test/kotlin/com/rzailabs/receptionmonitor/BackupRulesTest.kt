package com.rzailabs.receptionmonitor

import android.content.pm.ApplicationInfo
import androidx.test.core.app.ApplicationProvider
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import org.xmlpull.v1.XmlPullParser

/**
 * The ride store (raw GPS, later ride secrets) never leaves the phone through Auto
 * Backup or device transfer (plan section 2, W09 S3).
 */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [36])
class BackupRulesTest {

    private val app = ApplicationProvider.getApplicationContext<ReceptionMonitorApp>()

    @Test
    fun cloudBackupIsOff() {
        assertEquals(0, app.applicationInfo.flags and ApplicationInfo.FLAG_ALLOW_BACKUP)
    }

    /** Section name to the excluded domains in it. */
    private fun excludes(resId: Int): Map<String, Set<String>> {
        val parser = app.resources.getXml(resId)
        val out = mutableMapOf<String, MutableSet<String>>()
        var section = "root"
        while (parser.next() != XmlPullParser.END_DOCUMENT) {
            if (parser.eventType != XmlPullParser.START_TAG) continue
            when (parser.name) {
                "cloud-backup", "device-transfer", "full-backup-content" -> section = parser.name
                "exclude" -> {
                    assertEquals(".", parser.getAttributeValue(null, "path"))
                    out.getOrPut(section) { mutableSetOf() } += parser.getAttributeValue(null, "domain")
                }
                "include" -> error("no include rules allowed")
            }
        }
        return out
    }

    @Test
    fun dataExtractionRulesExcludeEverythingFromBackupAndTransfer() {
        val rules = excludes(R.xml.data_extraction_rules)
        val all = setOf("root", "file", "database", "sharedpref", "external")
        assertEquals(all, rules["cloud-backup"])
        assertEquals(all, rules["device-transfer"])
    }

    @Test
    fun legacyBackupRulesExcludeEverything() {
        val rules = excludes(R.xml.backup_rules)
        assertTrue("database" in rules["full-backup-content"]!!)
        assertEquals(5, rules["full-backup-content"]!!.size)
    }

    @Test
    fun manifestPointsAtTheRules() {
        // ApplicationInfo hides these fields, so read the source manifest (tests run in
        // the module folder).
        val manifest = java.io.File("src/main/AndroidManifest.xml").readText()
        assertTrue(manifest.contains("android:allowBackup=\"false\""))
        assertTrue(manifest.contains("android:dataExtractionRules=\"@xml/data_extraction_rules\""))
        assertTrue(manifest.contains("android:fullBackupContent=\"@xml/backup_rules\""))
    }
}
