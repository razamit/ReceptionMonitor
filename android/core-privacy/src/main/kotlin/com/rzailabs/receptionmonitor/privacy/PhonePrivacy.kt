package com.rzailabs.receptionmonitor.privacy

import com.rzailabs.receptionmonitor.model.RawTick

/**
 * The filter, the corridor judge and the versions, built from the geometry bundle and
 * params.json that ship inside this module (copied from schema/ at build time).
 */
class PhonePrivacy private constructor(
    val bundle: GeometryBundle,
    val params: FilterParams,
) {
    val geomVersion: String get() = bundle.geomVersion
    val filterVersion: Int get() = params.filterVersion
    val filter = PrivacyFilter(bundle, params)
    val corridorJudge = CorridorJudge(bundle, params)

    /** See [PrivacyFilter.keepForUpload]. */
    fun keepForUpload(ticks: List<RawTick>, startElapsedMs: Long, startWallMs: Long): KeptRides =
        filter.keepForUpload(ticks, startElapsedMs, startWallMs)

    companion object {
        private const val DIR = "/com/rzailabs/receptionmonitor/privacy/"

        /** Loads the bundled files. Null when either is missing or unreadable. */
        fun load(): PhonePrivacy? = try {
            val bundle = resource("phone_bundle.json")?.let { GeometryBundle.parse(it) }
            val params = resource("params.json")?.let { FilterParams.fromParamsJson(it) }
            if (bundle == null || params == null) null else PhonePrivacy(bundle, params)
        } catch (e: Exception) {
            null
        }

        private fun resource(name: String): String? =
            PhonePrivacy::class.java.getResourceAsStream(DIR + name)?.use { it.readBytes().decodeToString() }
    }
}
