package com.rzailabs.receptionmonitor.nettest.http

import com.rzailabs.receptionmonitor.model.TestErr
import com.rzailabs.receptionmonitor.model.ThroughputReading
import java.util.concurrent.atomic.AtomicLong
import kotlin.math.max

/**
 * One direction of a throughput test.
 *
 * [ms] is the transfer time of the body: for a download, from the response headers to
 * the last byte or the cut; for an upload, from the first body byte to the response
 * headers. It leaves out the handshake and the first round trip, so a short test on a
 * fast network is not dominated by latency. [kbps] is bytes * 8 / ms.
 *
 * A network failure before any body byte is a result of zero bytes and 0 kbps, so a
 * test lost to bad coverage pulls the numbers down instead of vanishing. Endpoint
 * trouble and unexpected statuses carry no kbps, since they say nothing about the
 * network.
 *
 * [bytes] is what the reading reports. [wireBodyBytes] is what the Budget Manager
 * counts: the body bytes received or handed to the socket, also when they are not
 * reported (an upload the Worker never confirmed, a body of the wrong size).
 */
data class Transfer(
    val bytes: Long,
    val ms: Long?,
    val kbps: Double?,
    val failure: Failure? = null,
    val cut: Boolean = false,
    val wireBodyBytes: Long = bytes,
) {
    companion object {
        fun measured(bytes: Long, startNs: Long, endNs: Long, cut: Boolean): Transfer {
            // A floor of 1 ms keeps kbps finite for a tiny body on a fast link.
            val ms = max(1L, (endNs - startNs) / 1_000_000)
            val kbps = Math.round(bytes * 8.0 / ms * 10) / 10.0
            return Transfer(bytes, ms, kbps, cut = cut)
        }

        fun failed(failure: Failure, bytes: Long = 0): Transfer =
            Transfer(bytes, null, if (failure.isNetworkFailure && bytes == 0L) 0.0 else null, failure)

        /**
         * An upload the Worker did not confirm with 204 (ticket 0011, same rule as iOS
         * W20): how much left the phone is unknown, so 0 bytes and no kbps; [ms] is the
         * time to the cut or the failure. A cut with body bytes handed over has no
         * failure and `cut` set, so the sample says `cut`.
         */
        fun unconfirmed(failure: Failure?, handedBytes: Long, ms: Long?, cut: Boolean): Transfer =
            Transfer(0, ms, null, failure, cut, wireBodyBytes = handedBytes)
    }
}

/** Shared progress between a transfer's IO thread and the code that reads it after a cut. */
class TransferProgress {
    val bytes = AtomicLong(0)
    val startNs = AtomicLong(-1)

    fun markStart() {
        startNs.compareAndSet(-1, System.nanoTime())
    }
}

/**
 * Both directions of one throughput test written as the tick's reading. The sample
 * has one `test_err`: a failure wins over a cut, and the download's over the
 * upload's. The per-direction bytes and kbps still show which side was hit.
 */
fun throughputReading(down: Transfer, up: Transfer): ThroughputReading {
    val err = when {
        down.failure != null -> down.failure.asTestErr()
        up.failure != null -> up.failure.asTestErr()
        down.cut || up.cut -> TestErr.CUT
        else -> null
    }
    return ThroughputReading(
        downKbps = down.kbps,
        downBytes = down.bytes.toInt(),
        downMs = down.ms?.toInt(),
        upKbps = up.kbps,
        upBytes = up.bytes.toInt(),
        upMs = up.ms?.toInt(),
        testErr = err,
    )
}
