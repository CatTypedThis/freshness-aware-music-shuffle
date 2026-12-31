package org.kirill.freshshuffle.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp

/** The one connected slice on one screen: access, scan, shuffle, play, evidence, export. */
@Composable
fun PlayerScreen(state: PlayerState, actions: PlayerActions, modifier: Modifier = Modifier) {
    Scaffold(modifier = modifier) { padding ->
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(padding)
                .padding(16.dp)
                .verticalScroll(rememberScrollState()),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            Text("Fresh Shuffle", style = MaterialTheme.typography.headlineSmall)
            state.testLabel?.let { label ->
                Text(
                    label,
                    style = MaterialTheme.typography.titleLarge,
                    color = MaterialTheme.colorScheme.error,
                    modifier = Modifier.semantics { contentDescription = "Test label" },
                )
            }

            Access(state, actions)
            Queue(state, actions)
            NowPlaying(state, actions)
            Evidence(state.evidence)
            Export(state, actions)
            state.message?.let { Text(it, style = MaterialTheme.typography.bodySmall) }
        }
    }
}

@Composable
private fun Access(state: PlayerState, actions: PlayerActions) {
    when (state.permission) {
        PermissionState.NOT_REQUESTED -> Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Button(onClick = actions::requestPermission) { Text("Allow music access") }
            Text("Read-only access to the audio on this device.", modifier = Modifier.padding(top = 12.dp))
        }
        PermissionState.DENIED -> Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
            Text("Music access is off. History and queues are kept; files cannot be reached.")
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Button(onClick = actions::retryPermission) { Text("Retry") }
                OutlinedButton(onClick = actions::openSettings) { Text("Settings") }
            }
        }
        PermissionState.GRANTED -> Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
            val scan = state.scan
            Text(
                "Library: ${scan.state}. ${scan.trackCount} tracks, ${scan.availableCount} available." +
                    if (scan.unavailable.isEmpty()) "" else " Unavailable: ${scan.unavailable.size}.",
            )
            OutlinedButton(onClick = actions::scan) { Text("Rescan") }
        }
    }
}

@Composable
private fun Queue(state: PlayerState, actions: PlayerActions) {
    val queue = state.queue
    Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
        Text(
            if (queue.unitId == null) "No queue yet."
            else "Queue ${queue.unitId}: ${queue.size} tracks, position ${queue.position + 1}, revision ${queue.revision}.",
        )
        Button(onClick = actions::shuffle, enabled = state.canShuffle) { Text("Shuffle (Rediscovery B)") }
    }
}

@Composable
private fun NowPlaying(state: PlayerState, actions: PlayerActions) {
    val now = state.nowPlaying ?: return
    Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
        Text(now.title, style = MaterialTheme.typography.titleMedium)
        Text(now.artist)
        Text("${now.positionSeconds.toInt()} / ${now.durationSeconds.toInt()} s  (entry ${now.entryIndex + 1})")
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Button(onClick = actions::togglePlayPause) { Text(if (now.isPlaying) "Pause" else "Play") }
            OutlinedButton(onClick = actions::next) { Text("Next") }
            TextButton(onClick = { actions.seekForward(30.0) }) { Text("Seek +30 s") }
        }
    }
}

@Composable
private fun Evidence(evidence: EvidenceDisplay) {
    Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
        Text("Recording: ${if (evidence.recordingHealthy) "healthy" else "degraded"}")
        Text(
            "Listened ${oneDecimal(evidence.listeningSeconds)} s. " +
                "${evidence.meaningfulExposures} meaningful, ${evidence.qualifications} qualified. " +
                "Claims ${evidence.openClaims} open, ${evidence.closedClaims} closed.",
        )
    }
}

/** One decimal place without a platform formatter. */
private fun oneDecimal(value: Double): String = ((value * 10).toLong() / 10.0).toString()

@Composable
private fun Export(state: PlayerState, actions: PlayerActions) {
    Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
        Text("Test data: ${state.export.status}" + (state.export.detail?.let { " $it" } ?: ""))
        Button(onClick = actions::export) { Text("Export evidence") }
        Text("The package holds ids, events, queues and draws. No audio, no file paths.")
    }
}
