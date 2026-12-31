import org.jetbrains.kotlin.gradle.dsl.JvmTarget

/*
 * Interim check, not the required one. mobile/core applies the Android library
 * plugin, so the real :core:jvmTest cannot be configured until the Android SDK
 * is installed (which waits on the user's license decision). This compiles the
 * same commonMain, commonTest and jvmTest sources as a plain Kotlin/JVM project
 * and answers only two questions: does the port compile, and does it replay the
 * committed fixtures. Run it through mobile/tools/core_probe.ps1.
 */

plugins {
    kotlin("jvm") version "2.4.21"
}

kotlin {
    compilerOptions {
        jvmTarget.set(JvmTarget.JVM_17)
    }
    sourceSets {
        named("main") { kotlin.srcDir("../../core/src/commonMain/kotlin") }
        named("test") {
            // The core's FixtureFiles is a multiplatform expect/actual pair, which a plain
            // JVM project cannot compile. This project carries the JVM half itself under
            // src/test/kotlin.
            kotlin.srcDir("../../core/src/commonTest/kotlin")
            kotlin.srcDir("../../core/src/jvmTest/kotlin")
            kotlin.exclude("**/FixtureFiles.kt")
        }
    }
}

// The JVM plugin's Java task defaults to the JDK that runs Gradle (21 here);
// it has to agree with the Kotlin target or the build refuses to configure.
java {
    sourceCompatibility = JavaVersion.VERSION_17
    targetCompatibility = JavaVersion.VERSION_17
}

dependencies {
    implementation("org.jetbrains.kotlinx:kotlinx-serialization-json:1.13.0")
    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-core:1.11.0")
    testImplementation(kotlin("test"))
    testImplementation("junit:junit:4.13.2")
}

tasks.withType<Test>().configureEach {
    useJUnit()
    // The committed fixtures are found by walking up from the project directory.
    workingDir = rootProject.projectDir
    testLogging {
        exceptionFormat = org.gradle.api.tasks.testing.logging.TestExceptionFormat.FULL
        events(org.gradle.api.tasks.testing.logging.TestLogEvent.FAILED, org.gradle.api.tasks.testing.logging.TestLogEvent.PASSED)
        showStandardStreams = false
    }
}
