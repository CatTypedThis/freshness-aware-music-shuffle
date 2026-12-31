package org.kirill.freshshuffle

import android.app.Application
import org.kirill.freshshuffle.storage.AppDatabase

/** Creates the process-wide runtime. Nothing plays, scans or records until asked. */
class FreshShuffleApp : Application() {
    lateinit var runtime: TracerRuntime
        private set

    override fun onCreate() {
        super.onCreate()
        runtime = TracerRuntime(this, testbed = BuildConfig.FLAVOR == "testbed")
    }

    companion object {
        fun of(context: android.content.Context): TracerRuntime = (context.applicationContext as FreshShuffleApp).runtime
    }
}
