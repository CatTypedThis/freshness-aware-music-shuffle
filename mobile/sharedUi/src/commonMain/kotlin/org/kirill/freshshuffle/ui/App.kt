package org.kirill.freshshuffle.ui

import androidx.compose.runtime.Composable

/** The shared root. The host supplies the state and the actions; nothing native reaches here. */
@Composable
fun App(state: PlayerState, actions: PlayerActions) = PlayerScreen(state, actions)
