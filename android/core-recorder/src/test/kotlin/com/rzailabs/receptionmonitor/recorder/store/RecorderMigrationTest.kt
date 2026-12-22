package com.rzailabs.receptionmonitor.recorder.store

import android.content.Context
import android.database.sqlite.SQLiteDatabase
import androidx.test.core.app.ApplicationProvider
import com.rzailabs.receptionmonitor.recorder.session.EndReason
import java.io.File
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

/** A phone with a version 1 ride store keeps its recordings (review W12 should-fix 4). */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [36])
class RecorderMigrationTest {
    private val context = ApplicationProvider.getApplicationContext<Context>()

    /** The database file as version 1 of the app made it, from the committed schema. */
    private fun createVersion1(fill: (SQLiteDatabase) -> Unit) {
        val file = File("schemas/${RecorderDatabase::class.java.name}/1.json")
        val schema = Json.parseToJsonElement(file.readText()).jsonObject.getValue("database").jsonObject
        val path = context.getDatabasePath(RecorderDatabase.FILE_NAME).apply { parentFile!!.mkdirs() }
        SQLiteDatabase.openOrCreateDatabase(path, null).use { db ->
            for (e in schema.getValue("entities").jsonArray.map { it.jsonObject }) {
                val table = e.text("tableName")
                val indices = e["indices"]?.jsonArray.orEmpty().map { it.jsonObject }
                (listOf(e) + indices).forEach { db.execSQL(it.text("createSql").replace("\${TABLE_NAME}", table)) }
            }
            schema.getValue("setupQueries").jsonArray.forEach { db.execSQL(it.jsonPrimitive.content) }
            fill(db)
            db.version = 1
        }
    }

    private fun JsonObject.text(key: String) = getValue(key).jsonPrimitive.content

    @Test
    fun aVersion1RecordingOpensAndNewOnesKeepTheirOrigin() = runBlocking {
        createVersion1 { db ->
            db.execSQL(
                """INSERT INTO recordings (id, started_wall_ms, started_elapsed_ms, ended_wall_ms, ended_elapsed_ms, state,
                   end_reason, tick_count, fix_count, ticks_purged)
                   VALUES ('old', 1800000000000, 1000, 1800000060000, 61000, 'recorded', '${EndReason.USER.storedName}', 1, 1, 0)""",
            )
            db.execSQL(
                """INSERT INTO ticks (recording_id, idx, elapsed_ms, wall_ms, lat, lon, fix_elapsed_ms, fix_wall_ms, fix_mock, readings_json)
                   VALUES ('old', 0, 1000, 1800000000000, 32.5, 34.9, 900, 1799999999900, 0, '{}')""",
            )
        }
        val db = RecorderDatabase.open(context)
        try {
            val store = RoomRideStore(db.dao())
            val old = store.recording("old")!!
            assertEquals(60L, old.durationS)
            assertEquals(EndReason.USER, old.endReason)
            assertNull("an older recording has none", old.origin)
            assertEquals(32.5, store.ticks("old").single().fix!!.lat, 0.0)

            val origin = RecordingOrigin(consentVersion = 2, appVersion = "0.2.0", osVersion = "16")
            store.createRecording("new", 1_800_000_100_000L, 200_000L, origin)
            assertEquals(origin, store.recording("new")!!.origin)
            assertEquals(listOf("new", "old"), store.recordings().first().map { it.id })
        } finally {
            db.close()
        }
    }
}
