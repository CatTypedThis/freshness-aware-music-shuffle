pluginManagement {
    repositories {
        // Maven Central first: the Kotlin plugin and its markers are published
        // there, and the plugin portal was much slower on the first host.
        mavenCentral()
        gradlePluginPortal()
    }
}

dependencyResolutionManagement {
    repositoriesMode = RepositoriesMode.FAIL_ON_PROJECT_REPOS
    repositories {
        mavenCentral()
    }
}

rootProject.name = "core-probe"
