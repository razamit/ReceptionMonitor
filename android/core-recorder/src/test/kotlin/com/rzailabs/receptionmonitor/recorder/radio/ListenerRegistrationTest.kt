package com.rzailabs.receptionmonitor.recorder.radio

import org.junit.Assert.assertEquals
import org.junit.Test

class ListenerRegistrationTest {

    @Test
    fun aRefusedKindKeepsTheOthersAndIsNamed() {
        val registered = ArrayList<ListenerKind>()
        val closed = ArrayList<ListenerKind>()
        val registration = ListenerRegistration.each(ListenerKind.entries.toSet()) { kind ->
            if (kind == ListenerKind.SERVICE) throw SecurityException("vendor says no")
            if (kind == ListenerKind.DISPLAY) throw IllegalStateException("no binder")
            registered += kind
            AutoCloseable { closed += kind }
        }
        assertEquals(listOf(ListenerKind.SIGNAL, ListenerKind.DATA), registered)
        assertEquals(
            mapOf(ListenerKind.SERVICE to "SecurityException", ListenerKind.DISPLAY to "IllegalStateException"),
            registration.refused,
        )
        registration.close()
        assertEquals(listOf(ListenerKind.SIGNAL, ListenerKind.DATA), closed)
    }

    @Test
    fun aKindTheVersionLacksIsNeitherRegisteredNorRefused() {
        val registration = ListenerRegistration.each(setOf(ListenerKind.DISPLAY)) { null }
        assertEquals(emptyMap<ListenerKind, String>(), registration.refused)
        registration.close()
    }

    @Test
    fun aFailingCloseDoesNotStopTheOthers() {
        val closed = ArrayList<ListenerKind>()
        val registration = ListenerRegistration.each(setOf(ListenerKind.SIGNAL, ListenerKind.DATA)) { kind ->
            AutoCloseable {
                closed += kind
                if (kind == ListenerKind.SIGNAL) throw IllegalStateException("gone")
            }
        }
        registration.close()
        assertEquals(listOf(ListenerKind.SIGNAL, ListenerKind.DATA), closed)
    }
}
