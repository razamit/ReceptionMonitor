package com.rzailabs.receptionmonitor.nettest.http

import com.rzailabs.receptionmonitor.nettest.BuildConfig
import com.rzailabs.receptionmonitor.nettest.budget.BudgetParams
import java.util.concurrent.ThreadLocalRandom
import okhttp3.HttpUrl
import okhttp3.HttpUrl.Companion.toHttpUrl

/**
 * The test endpoint's routes (worker/README.md, plan section 7). Every URL carries a
 * random query value so no cache on the path answers in the endpoint's place; the
 * Worker and the asset layer ignore query strings.
 */
class Endpoint(baseUrl: String) {
    private val base: HttpUrl = baseUrl.toHttpUrl()

    init {
        require(base.encodedPath == "/") { "base URL must have no path: $baseUrl" }
    }

    fun ping(): HttpUrl = url("ping")

    fun upload(): HttpUrl = url("up")

    /** The static download file that matches the profile's download size. */
    fun download(params: BudgetParams): HttpUrl = url(
        when (params.downBytes) {
            1_048_576 -> "down-1m.bin"
            4_194_304 -> "down-4m.bin"
            else -> error("no download file of ${params.downBytes} bytes")
        },
    )

    private fun url(path: String): HttpUrl = base.newBuilder()
        .addPathSegment(path)
        .addQueryParameter("r", java.lang.Long.toHexString(ThreadLocalRandom.current().nextLong()))
        .build()

    companion object {
        /** From the build config: the planned hostname unless overridden (see build.gradle.kts). */
        fun fromBuildConfig(): Endpoint = Endpoint(BuildConfig.TEST_ENDPOINT_BASE_URL)
    }
}
