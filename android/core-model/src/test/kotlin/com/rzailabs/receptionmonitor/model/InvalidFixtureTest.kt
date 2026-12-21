package com.rzailabs.receptionmonitor.model

import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * The JVM validator rejects every invalid fixture, as ajv does in schema/test. This
 * shows that the schema check in the other model tests has teeth.
 */
class InvalidFixtureTest {

    @Test
    fun everyInvalidFixtureIsRejected() {
        var count = 0
        for (kind in listOf("ride", "sample", "chunk", "finish", "delete", "response")) {
            for (file in ContractSchemas.fixtures(kind, valid = false)) {
                val errors = ContractSchemas.errors(kind, file.readText())
                assertTrue("$kind/${file.name} was accepted", errors.isNotEmpty())
                count++
            }
        }
        assertTrue("too few invalid fixtures: $count", count >= 20)
    }
}
