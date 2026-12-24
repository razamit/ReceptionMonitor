package com.rzailabs.receptionmonitor.upload

import android.content.Context
import android.content.ContextWrapper
import android.content.SharedPreferences

/** The real preferences files. [afterCommit] runs in the thread that wrote, with whether it reached the disk. */
class WatchedPrefsContext(context: Context, private val afterCommit: (saved: Boolean) -> Unit) : ContextWrapper(context) {
    override fun getApplicationContext(): Context = this

    override fun getSharedPreferences(name: String, mode: Int): SharedPreferences {
        val real = super.getSharedPreferences(name, mode)
        return object : SharedPreferences by real {
            override fun edit(): SharedPreferences.Editor = WatchedEditor(real.edit())
        }
    }

    /** What the app writes with. The calls that return the editor have to return this one. */
    private inner class WatchedEditor(private val real: SharedPreferences.Editor) : SharedPreferences.Editor by real {
        override fun putLong(key: String, value: Long) = apply { real.putLong(key, value) }
        override fun putInt(key: String, value: Int) = apply { real.putInt(key, value) }
        override fun putBoolean(key: String, value: Boolean) = apply { real.putBoolean(key, value) }
        override fun remove(key: String) = apply { real.remove(key) }
        override fun commit(): Boolean = real.commit().also(afterCommit)
    }
}
