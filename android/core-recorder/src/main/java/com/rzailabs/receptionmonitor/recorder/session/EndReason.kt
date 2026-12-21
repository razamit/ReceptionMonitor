package com.rzailabs.receptionmonitor.recorder.session

/** Why a recording ended (plan section 3). Stored with the recording. */
enum class EndReason(val storedName: String) {
    /** The rider pressed Stop. */
    USER("user"),
    /** 15 min without an on-track fix after the recording had one. */
    NO_FIX_AFTER_FIX("no_fix_after_fix"),
    /** 30 min from Start without any on-track fix (start in an underground station). */
    NO_FIX_FROM_START("no_fix_from_start"),
    /** The 5 hour limit. */
    MAX_DURATION("max_duration"),
    /** Battery under 10 percent and not charging. */
    LOW_BATTERY("low_battery"),
    /** The service was destroyed while recording, such as by the system. */
    SERVICE_DESTROYED("service_destroyed"),
    /** The process died; found open at the next start and closed. */
    INTERRUPTED("interrupted"),
    /** The location permission was revoked or the tick loop failed. */
    ERROR("error"),
    ;

    companion object {
        fun fromStored(name: String?): EndReason? = entries.firstOrNull { it.storedName == name }
    }
}
