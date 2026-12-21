package com.rzailabs.receptionmonitor.recorder.store

import android.content.Context
import androidx.room.Database
import androidx.room.Room
import androidx.room.RoomDatabase

/**
 * The on-phone ride store. Its file is excluded from Auto Backup and device transfer
 * by the app manifest (plan section 2), because it holds raw GPS.
 */
@Database(entities = [RecordingEntity::class, TickEntity::class], version = 1, exportSchema = true)
abstract class RecorderDatabase : RoomDatabase() {
    abstract fun dao(): RecorderDao

    companion object {
        const val FILE_NAME = "recorder.db"

        fun open(context: Context): RecorderDatabase =
            Room.databaseBuilder(context.applicationContext, RecorderDatabase::class.java, FILE_NAME).build()
    }
}
