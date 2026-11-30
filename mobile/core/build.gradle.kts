import com.android.build.api.dsl.release
import org.jetbrains.kotlin.gradle.dsl.JvmTarget

/*
 * Shared rules: identities, draws, generation, listening, routing, evidence
 * schema and ports. No platform types, no system clocks, no files.
 */

plugins {
    alias(libs.plugins.kotlin.multiplatform)
    alias(libs.plugins.android.kotlin.multiplatform.library)
}

kotlin {
    // Android 17 is published only with its minor version: platforms;android-37.0.
    android {
        namespace = "org.kirill.freshshuffle.core"
        compileSdk {
            version = release(37) { minorApiLevel = 0 }
        }
        minSdk = 33
        compilerOptions {
            jvmTarget.set(JvmTarget.JVM_17)
        }
    }

    // The headless host consumer of the same sources and tests.
    jvm {
        compilerOptions {
            jvmTarget.set(JvmTarget.JVM_17)
        }
    }

    // Declared for the iOS follow-on. Android and JVM tasks never depend on
    // native link tasks, and Windows cannot prove Apple compilation.
    iosArm64()
    iosSimulatorArm64()

    sourceSets {
        commonMain.dependencies {
            api(libs.kotlinx.serialization.json)
            implementation(libs.kotlinx.coroutines.core)
        }
        commonTest.dependencies {
            implementation(libs.kotlin.test)
        }
        jvmTest.dependencies {
            implementation(libs.kotlinx.coroutines.test)
            implementation(libs.junit)
        }
    }
}

tasks.withType<Test>().configureEach {
    useJUnit4()
    // The committed fixtures are found by walking up from the module directory.
    workingDir = project.projectDir
    testLogging {
        exceptionFormat = org.gradle.api.tasks.testing.logging.TestExceptionFormat.FULL
        events(org.gradle.api.tasks.testing.logging.TestLogEvent.FAILED)
    }
}
