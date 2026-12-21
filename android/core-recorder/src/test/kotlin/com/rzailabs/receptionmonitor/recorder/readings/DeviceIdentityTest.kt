package com.rzailabs.receptionmonitor.recorder.readings

import org.junit.Assert.assertEquals
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import org.robolectric.shadows.ShadowBuild

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [36])
class DeviceIdentityTest {

    @Test
    fun cleansPlatformStrings() {
        ShadowBuild.setManufacturer("Xiaomi\u200B")
        ShadowBuild.setModel("Redmi\u202E Note 12 Pro+5G")
        ShadowBuild.setVersionRelease("16.1")
        val id = DeviceIdentity.current()
        assertEquals("Xiaomi", id.maker)
        assertEquals("Redmi Note 12 Pro+ 5G", id.model)
        assertEquals("16", id.osMajor)
    }

    @Test
    fun oddReleaseFallsBackToTheApiLevel() {
        assertEquals("16", DeviceIdentity.of("a", "b", "Baklava").osMajor)
        assertEquals("unknown", DeviceIdentity.of("", null, "15").model)
        assertEquals("10", DeviceIdentity.osMajorFromSdk(29))
        assertEquals("15", DeviceIdentity.osMajorFromSdk(35))
        assertEquals("17", DeviceIdentity.osMajorFromSdk(37))
    }
}
