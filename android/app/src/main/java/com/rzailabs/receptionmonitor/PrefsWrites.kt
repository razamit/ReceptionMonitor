package com.rzailabs.receptionmonitor

import android.content.SharedPreferences
import java.io.IOException

/**
 * Writes to the disk now, or throws. On a full disk `commit()` only returns false, while
 * the copy in memory has changed: this process goes on with the new values and the next one
 * reads the old ones. The next commit that works writes the whole file, so also what failed
 * before it.
 */
fun SharedPreferences.Editor.commitOrThrow() {
    if (!commit()) throw IOException("preferences not written")
}
