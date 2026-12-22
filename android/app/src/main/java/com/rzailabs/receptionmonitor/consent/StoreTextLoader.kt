package com.rzailabs.receptionmonitor.consent

import android.content.Context
import com.rzailabs.receptionmonitor.R

/**
 * Reads the W31 texts that the build copies from docs/store into the app's assets:
 * consent/<lang>.md and privacy/<lang>.md, in the language of the app's resources.
 */
class StoreTextLoader(private val context: Context) {

    fun consent(): ConsentText? = load("consent", "consent_version")

    fun privacyPolicy(): ConsentText? = load("privacy", "policy_version")

    /**
     * The consent version recording depends on. Both languages carry the same version;
     * when they differ, or a file is unreadable, consent can never be granted.
     */
    fun consentVersion(): Int {
        val versions = LANGS.map { lang -> read("consent/$lang.md")?.let { parseOrNull(it, "consent_version")?.version } }
        val first = versions.first()
        return if (first != null && versions.all { it == first }) first else NO_VERSION
    }

    private fun load(dir: String, key: String): ConsentText? =
        read("$dir/${context.getString(R.string.text_lang)}.md")?.let { parseOrNull(it, key) }

    private fun read(path: String): String? = try {
        context.assets.open(path).use { it.readBytes().decodeToString() }
    } catch (e: java.io.IOException) {
        null
    }

    private fun parseOrNull(source: String, key: String) = try {
        ConsentText.parse(source, key)
    } catch (e: IllegalArgumentException) {
        null
    }

    companion object {
        val LANGS = listOf("he", "en")

        /** No text accepted can match this, so consent stays off. */
        const val NO_VERSION = Int.MIN_VALUE
    }
}
