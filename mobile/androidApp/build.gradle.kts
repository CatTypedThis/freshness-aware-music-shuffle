import java.security.MessageDigest
import org.jetbrains.kotlin.gradle.dsl.JvmTarget

/*
 * The Android adapters: catalog, playback, storage and transfer. Two data
 * flavors keep the personal app and the scripted testbed apart: different
 * application ids, labels and database files. Never an applicationIdSuffix,
 * which could make a scripted run land in the personal app.
 */

plugins {
    alias(libs.plugins.android.application)
    alias(libs.plugins.kotlin.android)
    alias(libs.plugins.kotlin.compose)
    alias(libs.plugins.kotlin.serialization)
}

/**
 * The identity of the shared core's sources: every Kotlin file under
 * commonMain, hashed in sorted path order. Text is hashed with LF line
 * endings, so the identity of a source file does not change with a device's
 * checkout settings. It is recorded in every queue bundle, so a retained queue
 * always names the implementation that made it.
 */
fun coreSourceSha256(): String {
    val root = rootProject.file("core/src/commonMain/kotlin")
    val digest = MessageDigest.getInstance("SHA-256")
    root.walkTopDown()
        .filter { it.isFile && it.extension == "kt" }
        .map { it.relativeTo(root).invariantSeparatorsPath to it.readBytes() }
        .sortedBy { it.first }
        .forEach { (path, bytes) ->
            val text = bytes.toString(Charsets.UTF_8).replace("\r\n", "\n")
            digest.update(path.toByteArray())
            digest.update(0)
            digest.update(text.toByteArray(Charsets.UTF_8))
            digest.update(0)
        }
    return digest.digest().joinToString("") { "%02x".format(it) }
}

val coreSourceHash by lazy { coreSourceSha256() }

android {
    namespace = "org.kirill.freshshuffle"
    // Android 17 is published only with its minor version: platforms;android-37.0.
    compileSdk = 37
    compileSdkMinor = 0

    defaultConfig {
        minSdk = 33
        targetSdk = 37
        versionCode = 1
        versionName = "0.1.0"
        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
        buildConfigField("String", "CORE_SOURCE_SHA256", "\"$coreSourceHash\"")
    }

    buildFeatures {
        buildConfig = true
        compose = true
    }

    flavorDimensions += "data"
    productFlavors {
        create("personal") {
            dimension = "data"
            applicationId = "org.kirill.freshshuffle"
            resValue("string", "app_name", "Fresh Shuffle")
        }
        create("testbed") {
            dimension = "data"
            applicationId = "org.kirill.freshshuffle.testapp"
            resValue("string", "app_name", "Fresh Shuffle TEST")
            versionNameSuffix = "-testbed"
        }
    }

    buildTypes {
        debug {
            isMinifyEnabled = false
        }
        release {
            // Personal release signing arrives with its own externally supplied
            // configuration (ticket 21). Nothing here invents or replaces a key.
            isMinifyEnabled = false
            signingConfig = null
        }
    }

    // The Java and Kotlin targets have to agree, or the build refuses to configure.
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    lint {
        abortOnError = true
        warningsAsErrors = false
    }

    packaging {
        resources.excludes += setOf("META-INF/LICENSE*", "META-INF/NOTICE*", "META-INF/DEPENDENCIES")
    }
}

kotlin {
    compilerOptions {
        jvmTarget.set(JvmTarget.JVM_17)
    }
}

dependencies {
    implementation(project(":core"))
    implementation(project(":sharedUi"))
    implementation(libs.androidx.activity.compose)
    implementation(libs.kotlinx.coroutines.android)
    implementation(libs.kotlinx.serialization.json)
    implementation(libs.media3.exoplayer)
    implementation(libs.media3.session)
    implementation(libs.media3.extractor)

    testImplementation(libs.junit)

    androidTestImplementation(libs.androidx.test.runner)
    androidTestImplementation(libs.androidx.test.core)
    androidTestImplementation(libs.androidx.test.junit)
    androidTestImplementation(libs.kotlinx.coroutines.test)
}
