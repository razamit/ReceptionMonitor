package com.rzailabs.receptionmonitor.upload.chunk

import java.security.SecureRandom
import java.util.Base64
import java.util.UUID

/**
 * A ride's ID (UUID v4, lowercase) and its deletion secret (32 random bytes, base64url
 * without padding). Made on the phone, one pair per kept leg (plan section 2).
 */
class RideKeys(val rideId: String, val rideSecret: String) {
    init {
        require(ID.matches(rideId)) { "ride_id is not a lowercase UUID v4" }
        require(SECRET.matches(rideSecret)) { "ride_secret is not 32 bytes in base64url" }
    }

    companion object {
        private val ID = Regex("^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$")
        private val SECRET = Regex("^[A-Za-z0-9_-]{42}[AEIMQUYcgkosw048]$")
        private val random = SecureRandom()

        fun random(): RideKeys {
            val bytes = ByteArray(32).also(random::nextBytes)
            return RideKeys(
                rideId = UUID.randomUUID().toString().lowercase(),
                rideSecret = Base64.getUrlEncoder().withoutPadding().encodeToString(bytes),
            )
        }
    }
}
