package com.rzailabs.receptionmonitor.upload.chunk

import com.rzailabs.receptionmonitor.model.NetworkIdentity
import com.rzailabs.receptionmonitor.model.OperatorSource
import com.rzailabs.receptionmonitor.model.Platform
import com.rzailabs.receptionmonitor.model.RideHeader
import com.rzailabs.receptionmonitor.privacy.KeptRide

/**
 * The ride header of chunk 0, from the kept ride and the [HeaderContext] only.
 *
 * Network rule (W17a open item): the MCC-MNC the phone reported on the most kept samples
 * is `operator_mccmnc`; a tie goes to the one seen first. Name, SIM operator, roaming and
 * multi SIM come from the identity seen most often with that MCC-MNC, again first seen on
 * a tie. Only kept samples count, so ticks outside the leg cannot change the header. A
 * ride on which the phone never reported a network has no valid header and is not sent.
 */
object HeaderBuilder {

    /** Null when no kept sample has an operator MCC-MNC. */
    fun build(ride: KeptRide, sampleCount: Int, ctx: HeaderContext): RideHeader? {
        val ids = ride.samples.mapNotNull { it.readings.network }.filter { it.operatorMccmnc != null }
        val mccmnc = mostFrequent(ids.map { it.operatorMccmnc!! }) ?: return null
        val id: NetworkIdentity = mostFrequent(ids.filter { it.operatorMccmnc == mccmnc })!!
        val down = ride.samples.sumOf { (it.readings.throughput?.downBytes ?: 0).toLong() }
        val up = ride.samples.sumOf { (it.readings.throughput?.upBytes ?: 0).toLong() }
        return RideHeader(
            geomVersion = ride.geomVersion,
            platform = Platform.ANDROID,
            appVersion = ctx.appVersion,
            osVersion = ctx.osVersion,
            filterVersion = ride.filterVersion,
            budgetProfile = ctx.budgetProfile,
            consentVersion = ctx.consentVersion,
            deviceMaker = ctx.deviceMaker,
            deviceModel = ctx.deviceModel,
            operatorMccmnc = mccmnc,
            operatorName = id.operatorName,
            operatorSource = OperatorSource.API,
            simMccmnc = id.simMccmnc,
            roaming = id.roaming,
            multiSim = id.multiSim,
            startedHour = ride.startedHour,
            durationS = ride.durationS,
            sampleCount = sampleCount,
            testBytesDown = down,
            testBytesUp = up,
            lateralP50M = ride.lateralP50M,
            lateralP90M = ride.lateralP90M,
        )
    }

    /** The value seen most often; on a tie the one seen first. Null for an empty list. */
    internal fun <T> mostFrequent(values: List<T>): T? {
        val counts = LinkedHashMap<T, Int>()
        values.forEach { counts[it] = (counts[it] ?: 0) + 1 }
        var best: T? = null
        var bestCount = 0
        for ((v, c) in counts) if (c > bestCount) { best = v; bestCount = c }
        return best
    }
}
