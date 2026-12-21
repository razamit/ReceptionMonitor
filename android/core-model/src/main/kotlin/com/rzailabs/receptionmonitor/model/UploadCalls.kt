package com.rzailabs.receptionmonitor.model

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

/** Body of POST /ingest/v1/chunk. [ride] is set on seq 0 only. */
@Serializable
data class ChunkRequest(
    @SerialName("ride_id") val rideId: String,
    @SerialName("ride_secret") val rideSecret: String,
    @SerialName("seq") val seq: Int,
    @SerialName("ride") val ride: RideHeader? = null,
    @SerialName("samples") val samples: List<Sample>,
)

/** Body of POST /ingest/v1/finish. */
@Serializable
data class FinishRequest(
    @SerialName("ride_id") val rideId: String,
    @SerialName("ride_secret") val rideSecret: String,
    @SerialName("chunk_count") val chunkCount: Int,
    @SerialName("sample_count") val sampleCount: Int,
)

/** Body of POST /ingest/v1/delete. */
@Serializable
data class DeleteRequest(
    @SerialName("ride_id") val rideId: String,
    @SerialName("ride_secret") val rideSecret: String,
)

/**
 * Any ingest response body (schema/v1/response.schema.json). The schema allows the
 * optional fields only with matching statuses; the server is the producer, the apps
 * only read this.
 */
@Serializable
data class IngestResponse(
    @SerialName("status") val status: ResponseStatus,
    @SerialName("release_not_before") val releaseNotBefore: String? = null,
    @SerialName("check") val check: FailedCheck? = null,
    @SerialName("conflict") val conflict: ConflictKind? = null,
    @SerialName("retry_after_s") val retryAfterS: Int? = null,
)
