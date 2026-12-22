pluginManagement {
    repositories {
        google()
        mavenCentral()
        gradlePluginPortal()
    }
}

dependencyResolutionManagement {
    repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS)
    repositories {
        google()
        mavenCentral()
    }
}

rootProject.name = "ReceptionMonitor"

include(":app", ":core-model", ":core-recorder")
include(":core-nettest")
include(":core-privacy")
include(":core-upload")
