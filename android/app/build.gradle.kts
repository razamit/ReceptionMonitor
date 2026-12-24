plugins {
    alias(libs.plugins.android.application)
    alias(libs.plugins.kotlin.compose)
}

android {
    namespace = "com.rzailabs.receptionmonitor"
    // AndroidX core 1.20 needs compileSdk 37; the platform installed here is 37.0.
    compileSdk {
        version = release(37) { minorApiLevel = 0 }
    }

    defaultConfig {
        // Working ID, final check in W00 (decision 16).
        applicationId = "com.rzailabs.receptionmonitor"
        minSdk = 29
        targetSdk = 36
        versionCode = 1
        versionName = "0.1.0"
    }

    buildTypes {
        release {
            isMinifyEnabled = false
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), "proguard-rules.pro")
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    buildFeatures {
        compose = true
        buildConfig = true
    }

    testOptions {
        unitTests.isIncludeAndroidResources = true
    }

    // The ride store of the field build, for the upgrade tests of both modules.
    sourceSets.getByName("test").resources.directories.add("../core-recorder/src/test/resources")
}

// The W31 consent and privacy texts ship as assets straight from docs/store, so the app
// always shows the reviewed text: assets consent/<lang>.md and privacy/<lang>.md. Only
// those two folders are copied; the rest of docs/store (drafts, scripts) stays out.
abstract class StoreTextAssets : DefaultTask() {
    @get:InputDirectory
    @get:PathSensitive(PathSensitivity.RELATIVE)
    abstract val storeDir: DirectoryProperty

    @get:OutputDirectory
    abstract val outputDir: DirectoryProperty

    @TaskAction
    fun copy() {
        val out = outputDir.get().asFile
        out.deleteRecursively()
        for (folder in listOf("consent", "privacy")) {
            val files = storeDir.get().asFile.resolve(folder).listFiles { f -> f.isFile && f.name.endsWith(".md") }.orEmpty()
            check(files.isNotEmpty()) { "no $folder texts in ${storeDir.get().asFile}" }
            files.forEach { it.copyTo(out.resolve("$folder/${it.name}"), overwrite = true) }
        }
    }
}

androidComponents {
    // Release unit tests run too: they check that release carries no raw export (W17a).
    beforeVariants(selector().withBuildType("release")) { variant ->
        variant.hostTests[com.android.build.api.variant.HostTestBuilder.UNIT_TEST_TYPE]?.enable = true
    }
    onVariants { variant ->
        val copyTexts = tasks.register<StoreTextAssets>("${variant.name}StoreTextAssets") {
            storeDir.set(rootProject.file("../docs/store"))
        }
        variant.sources.assets?.addGeneratedSourceDirectory(copyTexts, StoreTextAssets::outputDir)
    }
}

dependencies {
    implementation(project(":core-model"))
    implementation(project(":core-recorder"))
    implementation(project(":core-nettest"))
    implementation(project(":core-privacy"))
    implementation(project(":core-upload"))
    implementation(libs.androidx.core.ktx)
    implementation(libs.androidx.activity.compose)
    implementation(libs.androidx.lifecycle.runtime.compose)
    implementation(libs.androidx.lifecycle.viewmodel.compose)
    implementation(platform(libs.androidx.compose.bom))
    implementation(libs.androidx.compose.ui)
    implementation(libs.androidx.compose.material3)
    implementation(libs.androidx.compose.ui.tooling.preview)
    implementation(libs.kotlinx.coroutines.android)

    testImplementation(libs.junit)
    testImplementation(libs.kotlinx.coroutines.test)
    testImplementation(libs.robolectric)
    testImplementation(libs.androidx.test.core)
    // Compose screens under Robolectric, and WorkManager without its real scheduler.
    testImplementation(platform(libs.androidx.compose.bom))
    testImplementation(libs.androidx.compose.ui.test.junit4)
    testImplementation(libs.androidx.work.testing)
    testImplementation(libs.json.schema.validator)
    // RecorderService is a LifecycleService; the consent gate test builds it.
    testImplementation(libs.androidx.lifecycle.service)
}

tasks.withType<Test>().configureEach {
    // The shared data contract lives in the repo's schema/ folder (plan section 2).
    systemProperty("schemaDir", rootProject.file("../schema").absolutePath)
}
