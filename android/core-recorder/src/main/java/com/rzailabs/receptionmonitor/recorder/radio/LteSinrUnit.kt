package com.rzailabs.receptionmonitor.recorder.radio

import kotlin.math.roundToInt

/**
 * The one unit rule for LTE SINR (RSSNR). The schema's `sinr` is in whole dB. Android
 * documents getRssnr in dB (about -20 to 30), but some modems report tenths of a dB.
 * The rule is NetMonster Core 1.4.0's own (CellInfoMapper): a value above 30 is taken as
 * tenths and divided by 10. Both sources follow it: the cell path through NetMonster,
 * the signal listener path through [toDb] in [PlatformTelephonyMapper.signal].
 *
 * Known limit: negative tenths (-23 to -1, meaning -2.3 to -0.1 dB) cannot be told
 * apart from whole dB and pass as whole dB, on both paths alike. NR SINR (ssSinr) is
 * defined in dB by the platform and is not touched.
 */
object LteSinrUnit {
    private const val MAX_WHOLE_DB = 30

    fun toDb(raw: Int): Int = if (raw > MAX_WHOLE_DB) (raw / 10.0).roundToInt() else raw
}
