package com.rzailabs.receptionmonitor.model

import kotlinx.serialization.json.Json

/**
 * The one JSON configuration for the wire model: null fields are omitted (the schema
 * rejects null), defaults such as schema_version are written, and unknown fields are
 * an error, as in the schema.
 */
val ModelJson: Json = Json {
    explicitNulls = false
    encodeDefaults = true
    ignoreUnknownKeys = false
}
