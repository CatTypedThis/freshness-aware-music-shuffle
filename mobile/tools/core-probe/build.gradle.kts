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

repositories {
    mavenCentral()
}

kotlin {
    compilerOptions {
        jvmTarget.set(JvmTarget.JVM_17)
    }
    sourceSets {
        named("main") { kotlin.srcDir("../../core/src/commonMain/kotlin") }
        named("test") {
            kotlin.srcDir("../../core/src/commonTest/kotlin")
            kotlin.srcDir("../../core/src/jvmTest/kotlin")
        }
    }
}

dependencies {
    implementation("org.jetbrains.kotlinx:kotlinx-serialization-json:1.13.0")
    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-core:1.11.0")
    testImplementation(kotlin("test"))
    testImplementation("junit:junit:4.13.2")
}

tasks.withType<Test>().configureEach {
    useJUnit4()
    // The committed fixtures are found by walking up from the project directory.
    workingDir = rootProject.projectDir
    testLogging {
        exceptionFormat = org.gradle.api.tasks.testing.logging.TestExceptionFormat.FULL
        events(org.gradle.api.tasks.testing.logging.TestLogEvent.FAILED, org.gradle.api.tasks.testing.logging.TestLogEvent.PASSED)
        showStandardStreams = false
    }
}
