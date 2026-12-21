package com.rzailabs.receptionmonitor.recorder.radio

/** Timing and age limits of the radio sampler. */
data class RadioSamplerConfig(
    /** How long a tick waits for a fresh cell info answer before it uses the newest one. */
    val cellWaitMs: Long = 1_500,
    /** No new request sooner than this after the last one, so ticks never stack requests. */
    val minRequestIntervalMs: Long = 4_000,
    /** An unanswered request older than this counts as lost and a new one may go out. */
    val lostAfterMs: Long = 10_000,
    /**
     * Signal listener values measured longer ago than this are not sent. With the screen
     * off Android slows or stops signal reports, so an old value must not pass as fresh.
     * Two ticks of 5 s. To be checked against real screen-off ages in W10 S2.
     */
    val maxSignalAgeMs: Long = 10_000,
    /**
     * A cell set measured (or, without a usable timestamp, received) longer ago than this
     * is not sent: a failed request keeps the last set, and in a tunnel that set
     * describes a cell from before it. To be checked in W10 S2.
     */
    val maxCellSetAgeMs: Long = 30_000,
    /** A listener the platform refused is tried again after this long. */
    val listenerRetryMs: Long = 60_000,
)
