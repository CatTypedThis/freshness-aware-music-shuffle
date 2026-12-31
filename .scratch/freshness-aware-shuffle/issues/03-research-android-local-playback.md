# Research Android Local Playback Constraints

Delivery lane: GLM execution
Readiness: complete; historical work, no action requested
User participation: No action requested; execution is complete

Type: research
Status: resolved

## Question

What current Android platform constraints and official APIs govern user-granted
local-library access, metadata and artwork reading, background audio playback,
media controls, durable on-device history, and a later path to iOS?

## Comments

## Answer

Use `MediaStore.Audio` as the Android library backbone, with SAF directory
grants only for explicit gaps; never request all-files access. Keep app-owned
logical track IDs separate from platform content URIs, generate and persist the
stable weighted queue in the app, and play it sequentially through Media3
`ExoPlayer` inside one `MediaSessionService`. Persist queue sessions and actual
listening events—not merely queued tracks—in Room. Preserve an eventual iOS
path by keeping shuffle/history interfaces platform-neutral while local-file
access, playback, media controls, and persistence remain native adapters.

Android 17/API 37 was still Beta 4.1 on the research date but had reached
Platform Stability; its background-audio hardening makes a user-initiated
`mediaPlayback` foreground service lifecycle a near-term test requirement.

Full report: [03-android-local-playback.md](../research/03-android-local-playback.md)
