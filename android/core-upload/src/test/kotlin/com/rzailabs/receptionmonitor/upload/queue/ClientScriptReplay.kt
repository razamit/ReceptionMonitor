package com.rzailabs.receptionmonitor.upload.queue

import com.rzailabs.receptionmonitor.model.IngestResponse
import com.rzailabs.receptionmonitor.model.ModelJson
import com.rzailabs.receptionmonitor.model.ResponseStatus
import com.rzailabs.receptionmonitor.upload.UploadParams
import com.rzailabs.receptionmonitor.upload.chunk.Gzip
import com.rzailabs.receptionmonitor.upload.chunk.PreparedRide
import com.rzailabs.receptionmonitor.upload.chunk.RideLabel
import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.boolean
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.int
import kotlinx.serialization.json.intOrNull
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.long
import kotlinx.serialization.json.put

/** The app died at a request (faults kill_before_send and kill_after_send). */
class Killed : RuntimeException("killed")

/**
 * Runs one client case of tools/ingest_ref (INTERFACE.md section 4, W12) against the real
 * queue: a fake transport replays `expected.exchanges` in order, each `run` step starts a
 * new queue object on the same store (the app started again), and the clock is the real
 * [MonotonicQueueClock] on fake monotonic and wall clocks.
 */
class ClientScriptReplay(private val case: JsonObject, private val params: UploadParams) {
    private val script = case.getValue("script").jsonObject
    private val expected = case.getValue("expected").jsonObject
    private val rides = script.getValue("rides").jsonArray.map { it.jsonObject }
    private val exchanges = expected.getValue("exchanges").jsonArray.map { it.jsonObject }

    private val store = InMemoryQueueStore()
    private var elapsedMs = 0L
    private var wallMs = script.getValue("start").jsonPrimitive.long * 1000
    private val clock = MonotonicQueueClock(MonotonicQueueClock.InMemoryAnchors(), { elapsedMs }, { wallMs }, { 1 })

    private val orderOf = mutableMapOf<Int, Long>()
    private val indexOf = mutableMapOf<Long, Int>()
    private val userDeleted = mutableSetOf<Int>()
    private var next = 0
    private var run = 0
    private var step = 0
    private val problems = mutableListOf<String>()

    private val transport = Transport { order, call, seq, body ->
        val i = indexOf.getValue(order)
        val ex = exchanges.getOrNull(next) ?: fail("request ${call.path} seq $seq of ride $i after the last exchange")
        next++
        val want = Triple(ex.int("ride"), ex.str("call"), ex.intOrNull("seq"))
        if (want != Triple(i, call.path, seq)) fail("exchange ${next - 1}: sent ($i, ${call.path}, $seq), model sent $want")
        if (ex.int("run") != run || ex.int("step") != step) fail("exchange ${next - 1}: in run $run step $step, model in run ${ex.int("run")} step ${ex.int("step")}")
        if (call != IngestCall.DELETE && i in userDeleted) fail("${call.path} of ride $i after a user delete")
        val sent = Json.parseToJsonElement(Gzip.decompress(body).decodeToString())
        if (sent != bodyOf(i, call, seq)) fail("body of ${call.path} seq $seq of ride $i is not the queued one")
        when (val f = ex["fault"]?.takeIf { it !is JsonNull }?.jsonPrimitive?.content) {
            "kill_before_send", "kill_after_send" -> throw Killed()
            "network", "lost" -> TransportResult.NoAnswer
            else -> {
                check(f == null || f.startsWith("status_")) { "unknown fault $f" }
                val body = if (f == null) parse(ex["response"]) else injected(ex)
                TransportResult.Answer(ex.int("http"), body)
            }
        }
    }

    private fun queue() = UploadQueue(store, transport, clock, params)

    /** Runs the script. Returns the problems found, empty when the queue equals the model. */
    fun replay(): List<String> = runBlocking {
        try {
            script.getValue("steps").jsonArray.forEachIndexed { k, st ->
                step = k
                val s = st.jsonObject
                when (s.str("op")) {
                    "enqueue" -> enqueue(s.int("ride"))
                    "run" -> {
                        try { queue().run() } catch (_: Killed) { }
                        run++
                    }
                    "advance" -> { elapsedMs += s.long("s") * 1000; wallMs += s.long("s") * 1000 }
                    "clock_jump" -> wallMs += s.long("s") * 1000
                    "user_delete" -> { userDeleted += s.int("ride"); queue().userDelete(orderOf.getValue(s.int("ride"))) }
                    "app_update" -> queue().appUpdate()
                    "form_delete", "server_housekeeping" -> Unit // the server's side only
                    else -> fail("unknown step $s")
                }
            }
            if (next != exchanges.size) fail("queue sent $next requests, model ${exchanges.size}")
            val got = store.rides().sortedBy { indexOf.getValue(it.order) }.map(::state)
            val want = expected.getValue("rides").jsonArray.map { it.jsonObject }
            if (got != want) fail("rides differ:\n  queue $got\n  model $want")
            checkProperties(got)
        } catch (e: ReplayFailure) {
            problems += e.message!!
        }
        problems
    }

    /** The plan's other properties, on the same run (INTERFACE.md, W12). */
    private suspend fun checkProperties(states: List<JsonObject>) {
        val server = expected.getValue("server").jsonObject.getValue("rides").jsonObject
        store.rides().forEach { r ->
            val i = indexOf.getValue(r.order)
            if (r.status == RideStatus.DELETED && !r.deletePending && r.rideId in server) {
                fail("ride $i is deleted on the phone but kept on the server")
            }
            val mine = exchanges.filter { it.int("ride") == i }
            val onlySoft = mine.isNotEmpty() && mine.all {
                val f = it["fault"]?.takeIf { x -> x !is JsonNull }?.jsonPrimitive?.content
                f in setOf("network", "lost", "kill_before_send", "kill_after_send", "status_429", "status_503")
            }
            val formDeleted = script.getValue("steps").jsonArray.any { s -> s.jsonObject.str("op") == "form_delete" && s.jsonObject.int("ride") == i }
            if (onlySoft && i !in userDeleted && !formDeleted && r.reason != UploadQueue.REASON_EXPIRED &&
                r.status !in setOf(RideStatus.QUEUED, RideStatus.UPLOADING)
            ) fail("ride $i met only 429, 503 and network errors but is ${r.status}")
        }
        check(states.size == rides.size)
    }

    private suspend fun enqueue(i: Int) {
        val r = rides[i]
        val chunks = r.getValue("chunks").jsonArray.map { gz(it) }
        val finish = r.getValue("finish").jsonObject
        val prepared = PreparedRide.of(
            rideId = finish.str("ride_id"), rideSecret = finish.str("ride_secret"), chunks = chunks,
            finish = gz(finish), delete = gz(r.getValue("delete")), sampleCount = finish.int("sample_count"),
            label = RideLabel(i, "a", "b", "2027-01-05T09:00:00+02:00", 0),
        )
        val order = if (r["too_short"]?.jsonPrimitive?.boolean == true) {
            queue().enqueueFinal(
                QueuedRide(order = 0, rideId = prepared.rideId, rideSecret = prepared.rideSecret, recordingId = null,
                    legIndex = i, chunkCount = chunks.size, sampleCount = prepared.sampleCount,
                    status = RideStatus.TOO_SHORT, queuedAt = clock.nowS(), nextAt = clock.nowS()),
            )
        } else {
            queue().enqueue(prepared, recordingId = null)
        }
        orderOf[i] = order
        indexOf[order] = i
    }

    /**
     * The body of an injected status (scripts.py, INJECTED): the exchange records only the
     * code, so the Retry-After of a 429 or 503 comes from the script's fault (default 60).
     */
    private fun injected(ex: JsonObject): IngestResponse? {
        val code = ex.int("http")
        if (code != 429 && code != 503) return null
        val f = script.getValue("faults").jsonArray.map { it.jsonObject }.first { f ->
            val a = f.getValue("attempts").jsonArray.map { it.jsonPrimitive.int }
            f.int("ride") == ex.int("ride") && f.str("call") == ex.str("call") && f.intOrNull("seq") == ex.intOrNull("seq") &&
                ex.int("attempt") in a[0]..a[1]
        }
        val retry = (f["retry_after_s"] as? JsonPrimitive)?.intOrNull ?: 60
        return IngestResponse(status = if (code == 429) ResponseStatus.RATE_LIMITED else ResponseStatus.UNAVAILABLE, retryAfterS = retry)
    }

    private fun bodyOf(i: Int, call: IngestCall, seq: Int?): JsonElement = when (call) {
        IngestCall.CHUNK -> rides[i].getValue("chunks").jsonArray[seq!!]
        IngestCall.FINISH -> rides[i].getValue("finish")
        IngestCall.DELETE -> rides[i].getValue("delete")
    }

    private fun gz(e: JsonElement) = Gzip.compress(e.toString().encodeToByteArray())

    private fun parse(e: JsonElement?): IngestResponse? = try {
        e?.takeIf { it !is JsonNull }?.let { ModelJson.decodeFromJsonElement(IngestResponse.serializer(), it) }
    } catch (_: Exception) {
        null
    }

    private fun state(r: QueuedRide): JsonObject = buildJsonObject {
        put("answer", r.answer)
        put("delete_pending", r.deletePending)
        put("reason", r.reason)
        put("status", r.status.wire)
        put("waiting_update", r.waitingUpdate)
    }

    private class ReplayFailure(msg: String) : RuntimeException(msg)

    private fun fail(msg: String): Nothing = throw ReplayFailure(msg)

    private companion object {
        fun JsonObject.str(k: String) = getValue(k).jsonPrimitive.content
        fun JsonObject.int(k: String) = getValue(k).jsonPrimitive.int
        fun JsonObject.long(k: String) = getValue(k).jsonPrimitive.long
        fun JsonObject.intOrNull(k: String) = (get(k) as? JsonPrimitive)?.takeIf { it !is JsonNull }?.intOrNull
    }
}
