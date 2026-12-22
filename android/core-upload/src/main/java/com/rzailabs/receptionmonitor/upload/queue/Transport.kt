package com.rzailabs.receptionmonitor.upload.queue

import com.rzailabs.receptionmonitor.model.IngestResponse

enum class IngestCall(val path: String) {
    CHUNK("chunk"),
    FINISH("finish"),
    DELETE("delete"),
}

sealed interface TransportResult {
    /**
     * An HTTP answer. [body] is null when it was absent or not a response of the schema.
     * [retryAfterS] is the larger of the Retry-After header and the body's retry_after_s.
     */
    data class Answer(val http: Int, val body: IngestResponse?, val retryAfterS: Long = body?.retryAfterS?.toLong() ?: 0) : TransportResult

    /** No answer reached the phone: no network, a timeout, a cut connection. */
    data object NoAnswer : TransportResult
}

/** Sends one gzip body. Never throws for a network failure; that is [TransportResult.NoAnswer]. */
fun interface Transport {
    /** [ride] is the queue order of the ride, for test doubles; [seq] is null for finish and delete. */
    suspend fun send(ride: Long, call: IngestCall, seq: Int?, body: ByteArray): TransportResult
}
