package com.rzailabs.receptionmonitor.consent

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class MemoryConsentStore(var value: Int? = null) : ConsentStore {
    override fun acceptedVersion() = value
    override fun setAcceptedVersion(version: Int?) {
        value = version
    }
}

class ConsentViewModelTest {
    private val text = ConsentText(version = 1, lang = "en", blocks = emptyList(), checkboxLabel = "I agree")

    @Test
    fun continueNeedsTheTickedBox() {
        val store = MemoryConsentStore()
        val manager = ConsentManager(store, currentVersion = 1)
        val vm = ConsentViewModel(text, manager)
        assertFalse("unticked by default", vm.state.value.checked)
        assertFalse(vm.state.value.canContinue)
        assertFalse(vm.onContinue())
        assertFalse(manager.isGranted())
        assertNull(store.value)
        vm.setChecked(true)
        assertTrue(vm.onContinue())
        assertTrue(manager.isGranted())
        assertEquals(1, store.value)
        assertFalse("box unticked again after accepting", vm.state.value.checked)
    }

    @Test
    fun aNewTextVersionAsksAgain() {
        assertTrue(ConsentManager(MemoryConsentStore(1), 1).isGranted())
        assertFalse(ConsentManager(MemoryConsentStore(1), 2).isGranted())
    }

    @Test
    fun withdrawClearsConsent() {
        val store = MemoryConsentStore(1)
        val m = ConsentManager(store, 1)
        m.withdraw()
        assertFalse(m.isGranted())
        assertFalse(m.granted.value)
        assertNull(store.value)
    }

    @Test
    fun noTextOrAMismatchedTextNeverGrants() {
        val m = ConsentManager(MemoryConsentStore(), 1)
        val missing = ConsentViewModel(null, m)
        missing.setChecked(true)
        assertFalse(missing.onContinue())
        val other = ConsentViewModel(text.copy(version = 2), m)
        other.setChecked(true)
        assertFalse(other.onContinue())
        assertFalse(m.isGranted())
    }
}
