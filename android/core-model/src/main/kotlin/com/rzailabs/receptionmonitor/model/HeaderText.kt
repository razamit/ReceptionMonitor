package com.rzailabs.receptionmonitor.model

import java.text.Normalizer

/**
 * Cleans device and operator names before they go into a [RideHeader]. The schema
 * (common.schema.json, device_text and operator_text) refuses the whole ride for a
 * control, bidi or zero-width character, an email address or a phone number, so the
 * app never sends raw platform strings.
 *
 * Steps: strip accents, replace every character outside the allowed set by a space,
 * collapse spaces, drop leading characters that may not start the name, cut to 64,
 * and split "+" from a following digit. A result that looks like a phone number
 * (the schema's rule, checked before and after the cut, or a run of 10 or more
 * digits, such as 972501234567), or is empty, gives null.
 */
object HeaderText {

    const val UNKNOWN = "unknown"
    private const val MAX = 64

    private val deviceAllowed = Regex("[A-Za-z0-9 ._,()+/-]")
    private val operatorAllowed = Regex("[A-Za-z0-9\\u05D0-\\u05EA\\u0621-\\u064A ._,()+/-]")
    private val deviceStart = Regex("[A-Za-z0-9]")
    private val operatorStart = Regex("[A-Za-z0-9\\u05D0-\\u05EA\\u0621-\\u064A]")
    private val phoneLike = Regex("\\+[0-9]|(^|[^0-9])0[0-9]{1,3}[ -]?[0-9]{3}[ -]?[0-9]{3,4}($|[^0-9])")
    private val marks = Regex("\\p{M}+")
    private val spaces = Regex(" {2,}")
    private val plusDigit = Regex("\\+(?=[0-9])")
    private val longDigitRun = Regex("[0-9](?:[ -]?[0-9]){9,}")

    /** device_maker and device_model. Never null: falls back to [UNKNOWN]. */
    fun device(raw: String?): String = clean(raw, deviceAllowed, deviceStart) ?: UNKNOWN

    /** operator_name, which is optional: null means leave the field out. */
    fun operator(raw: String?): String? = clean(raw, operatorAllowed, operatorStart)

    private fun clean(raw: String?, allowed: Regex, start: Regex): String? {
        if (raw.isNullOrBlank()) return null
        val decomposed = marks.replace(Normalizer.normalize(raw, Normalizer.Form.NFKD), "")
        val sb = StringBuilder(decomposed.length)
        var i = 0
        while (i < decomposed.length) {
            val cp = decomposed.codePointAt(i)
            val ch = String(Character.toChars(cp))
            sb.append(if (allowed.matches(ch)) ch else " ")
            i += Character.charCount(cp)
        }
        var text = plusDigit.replace(sb.toString(), "+ ")
        // Checked before the leading characters are cut, so "+972..." cannot lose its
        // plus and pass as a plain number.
        if (phoneLike.containsMatchIn(text) || longDigitRun.containsMatchIn(text)) return null
        text = spaces.replace(text, " ")
        text = text.dropWhile { !start.matches(it.toString()) }
        text = text.take(MAX).trimEnd()
        if (text.isEmpty() || phoneLike.containsMatchIn(text) || longDigitRun.containsMatchIn(text)) return null
        return text
    }
}
