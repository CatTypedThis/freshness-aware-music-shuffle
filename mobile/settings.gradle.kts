pluginManagement {
    // Only the repositories the execution contract allows.
    repositories {
        google()
        mavenCentral()
        gradlePluginPortal()
    }
}

dependencyResolutionManagement {
    repositoriesMode = RepositoriesMode.FAIL_ON_PROJECT_REPOS
    repositories {
        google()
        mavenCentral()
    }
}

rootProject.name = "freshshuffle"

// Shared rules, shared screens, and the Android adapters. No iOS application
// is built here; the iOS targets of the two shared modules are declared only.
include(":core")
include(":sharedUi")
include(":androidApp")
