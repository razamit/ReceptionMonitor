package com.rzailabs.receptionmonitor.export

import android.content.pm.PackageManager
import androidx.test.core.app.ApplicationProvider
import com.rzailabs.receptionmonitor.ReceptionMonitorApp
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.fail
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

/** Build check: the release variant carries no raw export code, provider or button. */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [36])
class ReleaseHasNoRawExportTest {

    private val app = ApplicationProvider.getApplicationContext<ReceptionMonitorApp>()

    @Test
    fun noExporter() {
        assertNull(app.container.exporter)
    }

    @Test
    fun noExportClassesInTheReleaseVariant() {
        for (name in listOf("DebugRideExporter", "ExportZipWriter", "UploadPreviewBuilder")) {
            try {
                Class.forName("com.rzailabs.receptionmonitor.export.$name")
                fail("$name is in the release build")
            } catch (expected: ClassNotFoundException) {
                // Wanted.
            }
        }
    }

    @Test
    fun noFileProviderInTheReleaseManifest() {
        val info = app.packageManager.getPackageInfo(app.packageName, PackageManager.GET_PROVIDERS)
        val providers = info.providers.orEmpty().map { it.name }
        assertFalse(providers.toString(), providers.any { it.contains("FileProvider") })
    }
}
