plugins {
    alias(libs.plugins.android.library)
}

// Base URL of the test endpoint (plan section 7). The default is the planned hostname,
// which is not deployed yet (W08 S2). Override it for local work, for example
//   ./gradlew :app:assembleDebug -Preceptionmonitor.testEndpoint=http://192.168.1.20:8787
// or put the same key in ~/.gradle/gradle.properties.
val testEndpoint: String = providers.gradleProperty("receptionmonitor.testEndpoint")
    .getOrElse("https://rm-test.rzailabs.com")
require(Regex("^https?://[A-Za-z0-9.:\\-\\[\\]]+$").matches(testEndpoint)) {
    "receptionmonitor.testEndpoint must be a scheme and host with no path: $testEndpoint"
}

android {
    namespace = "com.rzailabs.receptionmonitor.nettest"
    // AndroidX core 1.20 needs compileSdk 37; the platform installed here is 37.0.
    compileSdk {
        version = release(37) { minorApiLevel = 0 }
    }

    defaultConfig {
        minSdk = 29
        buildConfigField("String", "TEST_ENDPOINT_BASE_URL", "\"$testEndpoint\"")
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

dependencies {
    implementation(project(":core-model"))
    implementation(project(":core-recorder"))
    implementation(libs.kotlinx.coroutines.android)
    implementation(libs.okhttp)

    testImplementation(libs.junit)
    testImplementation(libs.kotlinx.coroutines.test)
    testImplementation(libs.robolectric)
    testImplementation(libs.androidx.test.core)
}

tasks.withType<Test>().configureEach {
    // The shared data contract lives in the repo's schema/ folder (plan section 2).
    systemProperty("schemaDir", rootProject.file("../schema").absolutePath)
    // WorkerIntegrationTest runs only when RM_WORKER_URL points at a running
    // `wrangler dev` (scripts/worker-it.sh sets it). Declared as an input so a
    // changed URL reruns the tests instead of reusing a cached result.
    val workerUrl = providers.environmentVariable("RM_WORKER_URL").orElse("")
    inputs.property("workerUrl", workerUrl)
    environment("RM_WORKER_URL", workerUrl.get())
}
