import com.android.build.api.variant.BuildConfigField

plugins {
    alias(libs.plugins.android.library)
    alias(libs.plugins.ksp)
}

// Base address of the ingest function, without the /ingest/v1/<call> part, such as
// https://<project>.supabase.co/functions/v1. Empty means "no ingest service in this
// build": the app then shows upload as not available. For local work against
// `supabase functions serve`, pass for example
//   ./gradlew :app:assembleDebug -Preceptionmonitor.ingestBase=http://192.168.1.20:54321/functions/v1
// or put the same key in ~/.gradle/gradle.properties. A release build takes only https
// (see androidComponents below), so it can never carry such a local address.
val ingestBase: String = providers.gradleProperty("receptionmonitor.ingestBase").getOrElse("")
require(ingestBase.isEmpty() || Regex("^https?://[A-Za-z0-9.:\\-\\[\\]]+(/[A-Za-z0-9._\\-]+)*$").matches(ingestBase)) {
    "receptionmonitor.ingestBase must be a scheme, host and optional path: $ingestBase"
}

android {
    namespace = "com.rzailabs.receptionmonitor.upload"
    // AndroidX core 1.20 needs compileSdk 37; the platform installed here is 37.0.
    compileSdk {
        version = release(37) { minorApiLevel = 0 }
    }

    defaultConfig {
        minSdk = 29
        buildConfigField("String", "INGEST_BASE_URL", "\"$ingestBase\"")
    }

    buildFeatures {
        buildConfig = true
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    testOptions {
        unitTests.isIncludeAndroidResources = true
    }
}

// Checked when the release BuildConfig is made, not when the project is configured, so a
// debug build with an http address still works.
androidComponents {
    onVariants(selector().withBuildType("release")) { variant ->
        variant.buildConfigFields?.put(
            "INGEST_BASE_URL",
            provider {
                if (ingestBase.isNotEmpty() && !ingestBase.startsWith("https://")) {
                    throw GradleException("A release build needs an https receptionmonitor.ingestBase, not $ingestBase")
                }
                BuildConfigField("String", "\"$ingestBase\"", "Base address of the ingest function")
            },
        )
    }
}

ksp {
    arg("room.schemaLocation", "$projectDir/schemas")
    arg("room.generateKotlin", "true")
}

// The upload limits and retry steps are read from the params.json that core-privacy
// already ships as a resource (one copy of schema/params.json).
val schemaDir = rootProject.file("../schema")

dependencies {
    api(project(":core-model"))
    api(project(":core-privacy"))
    implementation(libs.androidx.core.ktx)
    implementation(libs.kotlinx.coroutines.android)
    implementation(libs.kotlinx.serialization.json)
    implementation(libs.androidx.room.runtime)
    implementation(libs.androidx.room.ktx)
    implementation(libs.androidx.work.runtime)
    implementation(libs.okhttp)
    ksp(libs.androidx.room.compiler)

    testImplementation(libs.junit)
    testImplementation(libs.kotlinx.coroutines.test)
    testImplementation(libs.robolectric)
    testImplementation(libs.androidx.test.core)
    testImplementation(libs.androidx.test.junit)
    testImplementation(libs.androidx.work.testing)
    testImplementation(libs.json.schema.validator)
    testImplementation(libs.okhttp.mockwebserver)
}

tasks.withType<Test>().configureEach {
    // The shared data contract and the model's fixtures live in the repo's schema/ folder.
    systemProperty("schemaDir", schemaDir.absolutePath)
    inputs.dir(File(schemaDir, "fixtures/ingest/client"))
    // Generated client queue cases (tools/ingest_ref CLI, `client` kind), when given.
    val cases = providers.environmentVariable("INGEST_CLIENT_CASES").orElse("")
    inputs.property("clientCases", cases)
    systemProperty("clientCases", cases.get())
    // End-to-end run against a local stack, when given (scripts/e2e_local.sh sets it).
    val e2e = providers.environmentVariable("RM_E2E_INGEST_BASE").orElse("")
    inputs.property("e2eBase", e2e)
    systemProperty("e2eBase", e2e.get())
    maxHeapSize = "1g"
}
