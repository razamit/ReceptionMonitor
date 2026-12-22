plugins {
    alias(libs.plugins.kotlin.jvm)
    alias(libs.plugins.kotlin.serialization)
}

java {
    sourceCompatibility = JavaVersion.VERSION_17
    targetCompatibility = JavaVersion.VERSION_17
}

kotlin {
    compilerOptions {
        jvmTarget.set(org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17)
    }
}

dependencies {
    api(project(":core-model"))
    api(libs.kotlinx.serialization.json)
    testImplementation(libs.junit)
}

// The phone geometry bundle and the shared parameters ship inside the jar as resources,
// copied from the repo's schema/ folder (plan section 4: one bundle for phones, model and
// fixtures). The geometry version is the one named in schema/geometry/LATEST.
val schemaDir = rootProject.file("../schema")
val geomVersion = File(schemaDir, "geometry/LATEST").readText().trim()
val privacyResources = layout.buildDirectory.dir("generated/privacyResources")

val copyPrivacyResources = tasks.register<Sync>("copyPrivacyResources") {
    from(File(schemaDir, "geometry/$geomVersion/phone_bundle.json")) {
        into("com/rzailabs/receptionmonitor/privacy")
    }
    from(File(schemaDir, "params.json")) {
        into("com/rzailabs/receptionmonitor/privacy")
    }
    into(privacyResources)
}

sourceSets {
    main {
        resources.srcDir(copyPrivacyResources)
    }
}

tasks.withType<Test>().configureEach {
    systemProperty("schemaDir", schemaDir.absolutePath)
    // Generated property cases (tools/privacy_ref/gen/emit_cases.py), when given.
    System.getenv("PRIVACY_CASES_DIR")?.let { systemProperty("privacyCasesDir", it) }
    maxHeapSize = "1g"
    inputs.dir(File(schemaDir, "fixtures/privacy"))
}
