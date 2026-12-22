package com.rzailabs.receptionmonitor.upload.chunk

import com.rzailabs.receptionmonitor.model.ChunkRequest
import com.rzailabs.receptionmonitor.model.DeleteRequest
import com.rzailabs.receptionmonitor.model.FinishRequest
import com.rzailabs.receptionmonitor.model.ModelJson
import com.rzailabs.receptionmonitor.model.RideHeader
import com.rzailabs.receptionmonitor.model.Sample
import com.rzailabs.receptionmonitor.model.SampleAssembler
import com.rzailabs.receptionmonitor.privacy.KeptRide
import com.rzailabs.receptionmonitor.upload.UploadParams
import kotlinx.serialization.KSerializer

/**
 * Who a prepared ride is, for My rides. Nothing here is sent; the bodies are.
 */
data class RideLabel(
    val legIndex: Int,
    val fromStation: String,
    val toStation: String,
    val startedHour: String,
    val durationS: Int,
)

/**
 * The gzip request bodies of one ride, ready for the queue. Only [ChunkBuilder] makes
 * one from a [KeptRide], which only the privacy filter makes, so the queue can be given
 * nothing but filter output (plan section 4, W12 S1).
 */
class PreparedRide private constructor(
    val rideId: String,
    val rideSecret: String,
    val chunks: List<ByteArray>,
    val finish: ByteArray,
    val delete: ByteArray,
    val sampleCount: Int,
    val label: RideLabel,
) {
    val chunkCount: Int get() = chunks.size

    internal companion object {
        /** Also used by the queue's tests, which replay the reference model's bodies. */
        internal fun of(
            rideId: String, rideSecret: String, chunks: List<ByteArray>, finish: ByteArray,
            delete: ByteArray, sampleCount: Int, label: RideLabel,
        ) = PreparedRide(rideId, rideSecret, chunks, finish, delete, sampleCount, label)
    }
}

/**
 * Cuts a kept ride into chunk bodies (plan section 2, "Upload format"; section 5 limits).
 *
 * Split: the fewest chunks of at most [UploadParams.maxSamplesPerChunk] samples, as even
 * as possible with the larger ones first, so chunk 0 holds at least an eighth of the
 * ride and the server's rule `sample_count <= max(500, 8 x samples in chunk 0)` holds.
 * When a chunk passes the gzip or JSON cap, the ride is cut into one more chunk, up to
 * [UploadParams.maxChunks]. Every body is gzip at the default level.
 */
class ChunkBuilder(private val params: UploadParams) {

    sealed interface Result {
        class Built(val ride: PreparedRide) : Result
        /** Nothing of this ride can be sent; [reason] is shown in My rides. */
        data class Refused(val reason: String) : Result
    }

    fun build(ride: KeptRide, ctx: HeaderContext, keys: RideKeys = RideKeys.random()): Result {
        val samples = ride.samples.map { k ->
            // A kept sample always has a radio reading, so assemble never gives null.
            WireRounding.apply(SampleAssembler.assemble(k.tOffsetS, k.position, k.readings)!!)
        }
        val n = samples.size
        if (n == 0) return Result.Refused(NO_SAMPLES)
        if (n > params.maxSamplesPerRide) return Result.Refused(TOO_MANY_SAMPLES)
        val header = HeaderBuilder.build(ride, n, ctx) ?: return Result.Refused(NO_OPERATOR)
        val label = RideLabel(ride.legIndex, ride.fromStation, ride.toStation, ride.startedHour, ride.durationS)
        return cut(samples, header, keys, label)
    }

    /** Splits wire samples into chunk bodies. Internal so tests can reach the caps. */
    internal fun cut(samples: List<Sample>, header: RideHeader, keys: RideKeys, label: RideLabel): Result {
        val n = samples.size
        require(n == header.sampleCount)
        var k = ceilDiv(n, params.maxSamplesPerChunk)
        while (k <= params.maxChunks && k <= n) {
            val sizes = split(n, k)
            val bodies = chunkBodies(samples, sizes, header, keys)
            if (bodies == null) {
                k++
                continue
            }
            check(n <= maxOf(params.maxSamplesPerChunk, params.maxChunks * sizes[0]))
            return Result.Built(
                PreparedRide.of(
                    rideId = keys.rideId,
                    rideSecret = keys.rideSecret,
                    chunks = bodies,
                    finish = gzipJson(FinishRequest.serializer(), FinishRequest(keys.rideId, keys.rideSecret, bodies.size, n)),
                    delete = deleteBody(keys),
                    sampleCount = n,
                    label = label,
                ),
            )
        }
        return Result.Refused(TOO_LARGE)
    }

    /** Gzip bodies, or null when one passes a cap. */
    private fun chunkBodies(samples: List<Sample>, sizes: List<Int>, header: RideHeader, keys: RideKeys): List<ByteArray>? {
        val out = ArrayList<ByteArray>(sizes.size)
        var from = 0
        sizes.forEachIndexed { seq, size ->
            val req = ChunkRequest(
                rideId = keys.rideId,
                rideSecret = keys.rideSecret,
                seq = seq,
                ride = if (seq == 0) header else null,
                samples = samples.subList(from, from + size),
            )
            from += size
            val json = ModelJson.encodeToString(ChunkRequest.serializer(), req).encodeToByteArray()
            if (json.size > params.maxChunkJsonBytes) return null
            val gz = Gzip.compress(json)
            if (gz.size > params.maxChunkGzipBytes) return null
            out += gz
        }
        return out
    }

    companion object {
        const val NO_SAMPLES = "no_samples"
        const val TOO_MANY_SAMPLES = "too_many_samples"
        const val NO_OPERATOR = "no_operator"
        const val TOO_LARGE = "too_large"

        /** [n] samples in [k] chunks, as even as possible, the larger ones first. */
        fun split(n: Int, k: Int): List<Int> {
            require(n >= 1 && k in 1..n)
            val base = n / k
            val extra = n % k
            return List(k) { i -> base + if (i < extra) 1 else 0 }
        }

        fun deleteBody(keys: RideKeys): ByteArray = gzipJson(DeleteRequest.serializer(), DeleteRequest(keys.rideId, keys.rideSecret))

        private fun ceilDiv(a: Int, b: Int) = (a + b - 1) / b

        private fun <T> gzipJson(ser: KSerializer<T>, v: T): ByteArray =
            Gzip.compress(ModelJson.encodeToString(ser, v).encodeToByteArray())
    }
}
