package com.rzailabs.receptionmonitor.upload

import com.rzailabs.receptionmonitor.privacy.PhonePrivacy
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.int
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.long

/**
 * Object `upload` of schema/params.json: chunk limits, the retry steps and the keep
 * rules of the queue (plan section 2, "Upload format").
 */
data class UploadParams(
    val maxChunks: Int,
    val maxSamplesPerChunk: Int,
    val maxSamplesPerRide: Int,
    val maxChunkGzipBytes: Int,
    val maxChunkJsonBytes: Int,
    val retryBackoffS: List<Long>,
    val keepIfOnly429503NetworkDays: Int,
    val giveUpAfterOther5xxDays: Int,
) {
    init {
        require(retryBackoffS.isNotEmpty()) { "retry_backoff_s is empty" }
    }

    companion object {
        private const val RESOURCE = "/com/rzailabs/receptionmonitor/privacy/params.json"

        fun fromParamsJson(text: String): UploadParams {
            val u = Json.parseToJsonElement(text).jsonObject.getValue("upload").jsonObject
            fun i(k: String) = u.getValue(k).jsonPrimitive.int
            return UploadParams(
                maxChunks = i("max_chunks"),
                maxSamplesPerChunk = i("max_samples_per_chunk"),
                maxSamplesPerRide = i("max_samples_per_ride"),
                maxChunkGzipBytes = i("max_chunk_gzip_bytes"),
                maxChunkJsonBytes = i("max_chunk_json_bytes"),
                retryBackoffS = u.getValue("retry_backoff_s").jsonArray.map { it.jsonPrimitive.long },
                keepIfOnly429503NetworkDays = i("keep_if_only_429_503_network_days"),
                giveUpAfterOther5xxDays = i("give_up_after_other_5xx_days"),
            )
        }

        /** The params.json that ships inside core-privacy. */
        fun bundled(): UploadParams {
            val text = PhonePrivacy::class.java.getResourceAsStream(RESOURCE)?.use { it.readBytes().decodeToString() }
                ?: error("params.json missing from core-privacy resources")
            return fromParamsJson(text)
        }
    }
}
