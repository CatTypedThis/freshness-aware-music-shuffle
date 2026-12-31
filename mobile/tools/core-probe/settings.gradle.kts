pluginManagement {
    repositories {
        // The plugin portal first. On the first host it served the Kotlin
        // artifacts about fifteen times faster than Maven Central. Both are
        // approved sources, and Gradle falls through to the next one.
        gradlePluginPortal()
        mavenCentral()
    }
}

dependencyResolutionManagement {
    repositoriesMode = RepositoriesMode.FAIL_ON_PROJECT_REPOS
    repositories {
        gradlePluginPortal()
        mavenCentral()
    }
}

rootProject.name = "core-probe"
