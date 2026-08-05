# Android Local-Library and Playback Constraints

Research date: 2026-07-30
Scope: official Android and Apple documentation/source only

## Decision summary

Build the Android MVP around:

1. `MediaStore.Audio` as the primary whole-device library index.
2. `READ_MEDIA_AUDIO` on Android 13+ and the applicable legacy
   `READ_EXTERNAL_STORAGE` path on older supported releases.
3. Optional Storage Access Framework (SAF) directory grants only for
   user-selected folders that MediaStore does not expose adequately.
4. App-generated, stable queue order passed to Media3 `ExoPlayer` with player
   shuffle disabled.
5. One `MediaSessionService` containing the player and session, with the UI
   connected through a `MediaController`.
6. Room for the app's catalog cache, queue sessions, per-track preference
   settings, and an append-only listening-event history.
7. A platform-neutral shuffle/history domain whose Android media locators,
   playback adapter, and persistence adapter can later be replaced by iOS
   implementations.

Do **not** request `MANAGE_EXTERNAL_STORAGE`, treat raw file paths as durable
track identities, mark queued-but-unheard songs as played, or let ExoPlayer's
built-in random shuffle own the product's shuffle semantics.

## 1. Local library access

### Recommended access model

`MediaStore.Audio` is the right default for a standalone player. Android's
media provider maintains indexed audio collections, and on Android 13
(API 33)+ an app targeting API 33+ uses the runtime
`READ_MEDIA_AUDIO` permission to read audio created by other apps. Older
supported releases use the applicable `READ_EXTERNAL_STORAGE` behavior.
The implementation must branch on both device API and target SDK rather than
assuming one permission works everywhere.
([Android 13 granular media permissions](https://developer.android.com/about/versions/13/behavior-changes-13#granular-media-permissions);
[shared-media access](https://developer.android.com/training/data-storage/shared/media#storage-permission))

Query `MediaStore.Audio.Media` through `ContentResolver` and retain content
URIs, not just paths. Useful indexed fields include `_ID`, title, artist,
album, album ID, duration, MIME type, size, volume name, `IS_MUSIC`, and—on
newer releases—`RELATIVE_PATH`. `VOLUME_EXTERNAL` provides a read-only merged
view of currently attached shared-storage volumes; individual external volume
names can also be enumerated.
([MediaStore audio columns](https://developer.android.com/reference/android/provider/MediaStore.Audio.AudioColumns);
[MediaStore media columns](https://developer.android.com/reference/android/provider/MediaStore.MediaColumns);
[MediaStore storage volumes](https://developer.android.com/training/data-storage/shared/media#storage-volumes))

Folder-based shuffle pools do not require raw filesystem traversal when the
tracks are already indexed: build the folder chooser from the cached
`VOLUME_NAME`/`RELATIVE_PATH` values and define a pool as a query over the
catalog. This is an inference from the indexed columns, not an Android-provided
playlist abstraction. Android's old `MediaStore.Audio.Playlists` API was
deprecated in API 31, so saved pools and playlists belong in the app database.
([MediaStore media columns](https://developer.android.com/reference/android/provider/MediaStore.MediaColumns);
[MediaStore.Audio overview](https://developer.android.com/reference/android/provider/MediaStore.Audio))

### SAF as a fallback, not the primary scan

SAF's `ACTION_OPEN_DOCUMENT_TREE` lets the user grant access to one directory
and its descendants without a broad storage permission. The app can persist a
grant across reboots using `takePersistableUriPermission()`, but access can
still be lost if the document moves or is deleted.
([SAF directory access and persistent grants](https://developer.android.com/training/data-storage/shared/documents-files#grant-access-directory);
[`ContentResolver.takePersistableUriPermission`](https://developer.android.com/reference/android/content/ContentResolver#takePersistableUriPermission(android.net.Uri,int)))

SAF has material constraints:

- On Android 11 (API 30)+, `ACTION_OPEN_DOCUMENT_TREE` cannot grant the
  internal-storage root, a reliable SD-card root, or the `Download` root, and
  cannot reach `Android/data` or `Android/obb`.
- Android warns that iterating large directory trees can reduce performance.
- Providers can expose local, cloud, or virtual documents, so a chosen tree is
  not automatically an offline-only source.

([SAF restrictions and performance caution](https://developer.android.com/training/data-storage/shared/documents-files#access-restrictions);
[SAF provider model](https://developer.android.com/training/data-storage/shared/documents-files))

Therefore the MVP should show a normal **Scan music library** path first and
an explicit **Add another folder** fallback second. The fallback is valuable
for unindexed content and downloads: Android documents that files in
`MediaStore.Downloads` created by another app require SAF access. The catalog
must de-duplicate items found by both routes.
([accessing other apps' downloads](https://developer.android.com/training/data-storage/shared/media#storage-permission))

Do not request `MANAGE_EXTERNAL_STORAGE`. Android recommends MediaStore or SAF
for the majority of shared-media use cases, and Google Play reviews and
restricts all-files access for apps targeting Android 11+.
([Android all-files access guidance](https://developer.android.com/training/data-storage/manage-all-files#google-play-notice))

### Durable identity and rescanning

A playable locator and a logical track identity must be separate:

- `TrackId`: app-owned UUID used by shuffle history.
- `Locator`: source kind (`MediaStore` or SAF), content URI, volume/path hints,
  and last-observed metadata.
- `Fingerprint`: a reconciliation aid such as normalized title/artist plus
  duration, size, and modification information; it is not proof of identity.

This separation is necessary because persisted SAF access fails after a move
or deletion, removable volumes may be absent, and Android explicitly tells
apps caching MediaStore data to check for updates. `MediaStore.getVersion()`
is an opaque per-volume signal for substantial changes and should trigger a
rescan; no meaning should be inferred from the version string itself.
([SAF grant lifetime](https://developer.android.com/training/data-storage/shared/documents-files#persist-permissions);
[`MediaStore.getVersion`](https://developer.android.com/reference/android/provider/MediaStore#getVersion(android.content.Context,java.lang.String));
[cached MediaStore data](https://developer.android.com/training/data-storage/shared/media#cached-data))

Never make the deprecated-style absolute `DATA` path the domain key. Android
permits it for some existing-media access but explicitly says to expect I/O
failure and recommends `DISPLAY_NAME`/`RELATIVE_PATH` rather than `DATA` for
creation or update logic.
([MediaStore `DATA` considerations](https://developer.android.com/training/data-storage/shared/media#data-column))

## 2. Metadata and artwork

Use MediaStore's indexed metadata for the first catalog render. Android states
that many `MediaColumns` values are indexed from
`MediaMetadataRetriever`, including title, album, artist, album artist,
duration, bitrate, and year. This avoids opening 2,000+ files just to draw the
library.
([MediaStore media columns](https://developer.android.com/reference/android/provider/MediaStore.MediaColumns);
[`MediaMetadataRetriever`](https://developer.android.com/reference/android/media/MediaMetadataRetriever))

Resolve artwork lazily:

1. Try a provider thumbnail with `ContentResolver.loadThumbnail()` where
   available. Android deprecated direct album-art paths in API 29 because apps
   may not have filesystem permission and directs callers to `loadThumbnail`.
2. Fall back to `MediaMetadataRetriever.setDataSource(context, uri)` and
   `getEmbeddedPicture()` for embedded cover bytes.
3. Cache decoded, size-bounded artwork in the app cache; do not store
   full-resolution bitmap blobs in Room.

`getEmbeddedPicture()` may return any one picture when a file contains
multiple images, so the MVP must tolerate missing or noncanonical art.
([deprecated album-art path guidance](https://developer.android.com/reference/android/provider/MediaStore.Audio.AlbumColumns#ALBUM_ART);
[`MediaMetadataRetriever.getEmbeddedPicture`](https://developer.android.com/reference/android/media/MediaMetadataRetriever#getEmbeddedPicture()))

The shuffle-focused MVP needs read permission only. Tag editing and cover-art
writing should remain a later permission and file-mutation design because
scoped-storage update flows differ depending on file ownership and Android
version.
([updating shared media](https://developer.android.com/training/data-storage/shared/media#update-item))

## 3. Playback, stable queues, and system controls

Use current Jetpack Media3:

- `ExoPlayer` for local audio playback.
- A single `MediaSession` to expose playback state and accept headset,
  Bluetooth, Assistant, Wear OS, Android Auto, and system-control commands.
- `MediaSessionService` as the owner of both player and session so playback can
  continue after the activity is not visible.
- A `MediaController` in the UI rather than an activity-owned player.

([Media3 player/session architecture](https://developer.android.com/media/media3/session/player);
[background playback with `MediaSessionService`](https://developer.android.com/media/media3/session/background-playback);
[MediaSession controls](https://developer.android.com/media/media3/session/control-playback))

The service manifest needs `FOREGROUND_SERVICE`, and modern targets need
`FOREGROUND_SERVICE_MEDIA_PLAYBACK` plus
`android:foregroundServiceType="mediaPlayback"`. Android 14 (API 34) made
foreground-service types and their type-specific permissions mandatory for
apps targeting API 34+.
([Android 14 foreground-service requirements](https://developer.android.com/about/versions/14/changes/fgs-types-required);
[Media3 service declaration](https://developer.android.com/media/media3/session/background-playback#declare-service))

MediaSession notifications are exempt from Android 13's
`POST_NOTIFICATIONS` gate, although a foreground service must still have its
required notification and users can stop foreground-service apps from the
system Task Manager. The product must handle a system/user stop and persist
queue position rather than assuming the process survives.
([notification permission exemptions](https://developer.android.com/develop/ui/compose/notifications/notification-permission#exemptions);
[Android 13 Task Manager](https://developer.android.com/about/versions/13/behavior-changes-all#task-manager))

Media3 automatically publishes a media notification and maps session state to
system controls. Since API 33, System UI populates media controls from session
metadata and player state, so title, artist, artwork, available previous/next
commands, and queue state must be correct in `MediaItem.MediaMetadata` and the
session instead of relying on a custom notification.
([Media3 notification behavior](https://developer.android.com/media/media3/session/background-playback#notification);
[Android media controls](https://developer.android.com/media/implement/surfaces/mobile))

Let ExoPlayer manage audio focus through its audio attributes. Android's
official guidance recommends `setAudioAttributes(..., true)` for ExoPlayer so
the player owns focus changes instead of duplicate app logic.
([Android audio-focus guidance](https://developer.android.com/media/optimize/audio-focus))

### Stable queue ownership

Generate the weighted order in the app's shuffle domain, persist it as a
`ShuffleSession` plus ordered `QueueEntry` rows, then pass those `MediaItem`s
to ExoPlayer in that exact order with player shuffle disabled. Media3 supports
setting and modifying an ordered playlist; its own shuffle is a precomputed
random order and can accept a custom `ShuffleOrder`, but using that layer as
the product algorithm would split queue truth between the database and player.
([Media3 playlists and shuffle order](https://developer.android.com/media/media3/exoplayer/playlists))

Persist `queueSessionId`, ordered track IDs, current index, current position,
and explicit queue edits. Media3's playback-resumption callback requires the
app to restore the playlist, metadata, and start position; it does not persist
that state for the app.
([Media3 playback resumption](https://developer.android.com/media/media3/session/background-playback#playback-resumption))

ExoPlayer directly supports common progressive local containers including
MP3, M4A/MP4, Ogg, WebM/Matroska, WAV, FLAC, ADTS, and AMR, but actual sample
decoding can depend on the device's platform decoders. Test the user's real
formats on physical devices; official guidance notes that emulators and
devices can differ.
([ExoPlayer supported formats](https://developer.android.com/media/media3/exoplayer/supported-formats);
[Media3 supported devices](https://developer.android.com/media/media3/exoplayer/supported-devices))

## 4. What counts as listened

Queue membership must never update freshness. Record playback observations
only while `Player.isPlaying` is true; Android defines that as ready,
`playWhenReady`, and not playback-suppressed. Capture media-item transitions,
seeks/skips, pauses, errors, and completion separately.
([Media3 player events](https://developer.android.com/media/media3/exoplayer/listening-to-player-events))

Media3 does not emit callbacks for ordinary position progression, so elapsed
listening requires periodic position sampling or `PlaybackStatsListener`.
`PlaybackStats` can provide total play time and a media-time history for a
single playback. Persist the app's compact result, not Media3's in-memory
history, when a transition, pause, service teardown, or periodic checkpoint
occurs.
([`Player` progression note](https://developer.android.com/reference/androidx/media3/common/Player);
[Media3 playback analytics](https://developer.android.com/media/media3/exoplayer/analytics))

Recommended event boundary:

- `queued`: exists only as a queue entry.
- `started`: actual playback became audible/presented.
- `listening_observation`: accumulated played milliseconds and furthest
  position, excluding paused/buffering time and handling seeks.
- `skipped`: explicit next/previous or transition before the eventual
  listened threshold.
- `listened`: the later product-defined threshold was met.
- `completed`: playback reached the natural end.

Only `listened` should update `lastListenedAt` and the freshness weight.
`started`, `skipped`, and `completed` remain useful evidence for validation
and future preference inference. The exact threshold is a product experiment,
not a platform fact.

## 5. Durable offline history

Use Room, not DataStore, for the relational and growing history. Android
recommends Room over direct SQLite for nontrivial structured local data and
recommends Room rather than DataStore for large/complex data, partial updates,
or referential integrity. DataStore remains appropriate for small settings
such as the default listening threshold or UI preferences.
([Room guidance](https://developer.android.com/training/data-storage/room);
[Room versus DataStore](https://developer.android.com/topic/libraries/architecture/datastore))

Minimum useful Room model:

- `track`
- `track_locator`
- `pool` and `pool_membership`
- `shuffle_session`
- `queue_entry`
- `playback_observation` or `listening_event`
- `track_freshness_summary` (derived/cacheable)
- `preference_boost`

Keep immutable event facts separate from derived shuffle summaries. A queue
can then be recreated and the weighting model can be recomputed when the
algorithm changes without rewriting historical truth.

Room databases live in private app storage and need no storage permission.
App-specific data is removed on uninstall. If the product promise is that
listening history stays strictly on-device, explicitly exclude the history
database from cloud Auto Backup: Auto Backup includes almost all app files by
default, and Android provides separate cloud-backup and device-transfer rules.
Allowing device-to-device transfer while excluding cloud backup is a viable
separate product choice.
([Android storage overview](https://developer.android.com/training/data-storage);
[Auto Backup inclusion and exclusion rules](https://developer.android.com/identity/data/autobackup#IncludingFiles))

## 6. Android 17 and version uncertainty

As of the research date, Android 17/API 37 is still a beta release (Beta 4.1
dated 2026-06-01), although its API surface reached Platform Stability at
Beta 3. Its background-audio behavior must therefore be treated as a
near-term compatibility requirement whose final release notes still need to
be rechecked before shipping.
([Android 17 release notes](https://developer.android.com/about/versions/17/release-notes))

The current Android 17 rule says background audio interaction requires either
a visible activity or a non-short foreground service for all apps running on
Android 17. Apps targeting API 37 have the additional requirement that a
background foreground service have while-in-use capability, normally obtained
by starting it from a visible, user-initiated playback action. Invalid audio
operations may fail silently. Google's mitigation is Media3
`MediaSessionService` and a lifecycle tied to explicit user intent.
([Android 17 background-audio hardening](https://developer.android.com/about/versions/17/changes/bg-audio))

Consequences:

- Start playback/service from the user's visible Play or Shuffle action.
- Do not auto-start audio at boot or from an unrelated background worker.
- Stop the service/session after a permanent stop, and resume only from a
  fresh user action or supported system media-resumption affordance.
- Add Android 17 physical-device/emulator lifecycle tests before release.

Jetpack Media3 versions independently of the OS. Official UI documentation
showed Media3 `1.10.1` on the research date, but the implementation plan should
resolve and pin the current stable, mutually compatible Media3 artifacts at
build time rather than freezing that version in the product specification.
([Media3 dependency example](https://developer.android.com/media/media3/ui/playerview#dependency))

No minimum SDK decision is established by this research. Current Media3
documentation lists API 23 as the minimum for core audio playback, but the MVP
may rationally choose a newer floor to reduce storage-compatibility branches.
That is a product/support decision.
([Media3 supported devices](https://developer.android.com/media/media3/exoplayer/supported-devices))

## 7. Consequences for an eventual iOS app

iOS does not offer an Android MediaStore-equivalent contract for arbitrary
download folders. For user-managed files, `UIDocumentPickerViewController`
can grant a security-scoped directory URL on iOS 13+, including recursive
access. The app can persist a bookmark and resolve it on a later launch, but
must call `startAccessingSecurityScopedResource()`, coordinate file access,
balance it with `stopAccessingSecurityScopedResource()`, and tolerate revoked
or stale access.
([Apple directory access](https://developer.apple.com/documentation/uikit/providing-access-to-directories);
[security-scoped resource lifetime](https://developer.apple.com/documentation/foundation/url/startaccessingsecurityscopedresource()))

Because Apple's picker can expose local storage, iCloud, and third-party File
Provider locations, **offline availability is not guaranteed merely by
selection**. This is an inference from Apple's documented provider model.
The iOS product must either require/download local availability, copy opted-in
files into its sandbox, or visibly report unavailable items.
([Apple directory provider model](https://developer.apple.com/documentation/uikit/providing-access-to-directories))

AVFoundation can read normalized and format-specific metadata, including
artwork, from `AVAsset`; `AVPlayer` plays local file-based media and
`AVQueuePlayer` owns a sequence. Background playback requires an
`AVAudioSession` playback category plus the Audio/AirPlay/Picture-in-Picture
background mode. System lock-screen and Control Center integration uses
Apple's Now Playing/remote-command APIs, not Android MediaSession concepts.
([Apple media metadata](https://developer.apple.com/documentation/avfoundation/retrieving-media-metadata);
[`AVPlayer`](https://developer.apple.com/documentation/avfoundation/avplayer);
[Apple background playback configuration](https://developer.apple.com/documentation/avfoundation/configuring-your-app-for-media-playback);
[Apple remote commands](https://developer.apple.com/documentation/mediaplayer/remote-command-center-events))

SwiftData or Core Data can persist offline history on iOS. This is a
platform-specific persistence adapter; the logical schema and event meanings
should match Android's, but Room entities and Android URIs must not leak into
the shuffle domain.
([SwiftData persistence](https://developer.apple.com/documentation/swiftdata/preserving-your-apps-model-data-across-launches);
[Core Data](https://developer.apple.com/documentation/coredata))

Preserve the iOS path now by defining these interfaces around the shuffle
engine:

```text
LibrarySource -> logical Tracks + platform Locators
HistoryStore  -> immutable listening events + summaries
QueueStore    -> stable shuffle session and explicit edits
PlayerPort    -> play/pause/seek/transition/position observations
ArtworkPort   -> bounded artwork result
```

The same deterministic shuffle algorithm and serialized test fixtures can run
on Windows, Android, and iOS. File discovery, locators, playback, media
controls, audio focus/session behavior, and persistence remain native
adapters. Cross-device history migration, if added later, should export
logical IDs, portable fingerprints, events, and user settings, then re-link to
each platform's local locator after the user grants access.

## 8. Prototype and MVP tests implied by the platform

Before the Android MVP is considered reliable, test:

1. Permission grant, denial, later revocation, and Android 12-to-13 permission
   upgrade behavior.
2. Internal storage, removable SD storage, and an unavailable/remounted
   volume.
3. MediaStore rescan after add, delete, rename, and move.
4. SAF grant restoration, revoked/stale grant, disallowed roots, and a
   2,000+ file tree.
5. Duplicate reconciliation when MediaStore and SAF expose the same track.
6. MP3, M4A/AAC, FLAC, Ogg/Opus, and WAV samples from the real library on
   physical devices.
7. Lock screen, app switch, screen off, Bluetooth/headset next and previous,
   audio-focus interruption, Task Manager stop, process death, reboot, and
   playback resumption.
8. Queue stability across pause, seek, reorder, app restart, and media-item
   deletion.
9. Proof that queued-only items create no listening event and that paused or
   buffering time does not count toward the listened threshold.
10. Android 17 background-audio hardening with the official ADB test controls
    before release.

## Final answer to the ticket

The offline Android MVP is straightforward if it respects platform
boundaries: MediaStore supplies the ordinary library, SAF fills explicit
access gaps, Media3 owns playback lifecycle and system integration, and Room
owns durable app semantics. The freshness algorithm must operate entirely on
logical tracks and actual listening events; Android content URIs and
player-generated shuffle order are implementation details. This design also
preserves the eventual iOS path, where the same shuffle/history model can sit
above security-scoped files, AVFoundation playback, Apple system controls, and
native persistence.
