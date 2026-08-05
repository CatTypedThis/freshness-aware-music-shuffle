# Real Music Library Audit

Corrected 2026-07-31 after the user identified the complete library. The
canonical prototype and validation root is:

the primary real-world validation library

The library audited first is retained only as a smaller secondary regression
fixture. It must not replace or be combined with the canonical validation pool.

## Scope and method

- Enumerated both roots read-only without following links or changing media.
- Parsed containers, technical information, common tags, and embedded artwork
  with Mutagen 1.47.0; decoded embedded images with Pillow 12.2.0.
- Screened same-size duplicate candidates with first/last-block hashes, then
  used full SHA-256 for survivors. Normalized metadata and filenames provide
  weaker duplicate signals.
- Stored canonical aggregate evidence in
  [`04-real-library-audit-data.json`](04-real-library-audit-data.json), the
  secondary-fixture evidence in
  [`04-secondary-library-audit-data.json`](04-secondary-library-audit-data.json),
  and the scanner in [`audit_library.py`](audit_library.py).

This is a structural/header and metadata audit, not a full decode of every
audio frame. It cannot rule out corruption late in an otherwise valid stream.
It also does not use acoustic fingerprints, so alternate encodings are
candidates rather than proven copies.

## Canonical inventory

| Candidate audio | Parseable tracks | Size | Duration |
|---:|---:|---:|---:|
| 2,430 | 2,429 | 15.86 GB | 160.60 h |

| Format | Candidates | Parseable |
|---|---:|---:|
| MP3 | 2,286 | 2,285 |
| M4A/AAC | 81 | 81 |
| Opus | 31 | 31 |
| FLAC | 26 | 26 |
| WAV | 6 | 6 |

The only parse failure is `Nobutaka Daigo - Red Leaves-1.mp3`, a 9,954-byte
HTML page saved with an `.mp3` suffix. Its first bytes are an HTML doctype, not
an MPEG frame. Extension-only scanning is therefore unsafe even in the main
library.

There are no zero-byte files, external image files, or other sidecars. All
2,430 candidates have the normal Archive attribute and a 2025 modification
time, reflecting the phone-backup operation rather than listening recency.

## Folder and path structure

The root is almost flat: 2,419 valid tracks sit directly at the root and 10
M4A recordings are in `Voice Recorder`. The recordings include named study
sessions such as `Ace 1.m4a` and `ZiWei 3.m4a`; folder membership does not prove
that an audio file is a conventional song.

The longest absolute path is 247 characters. Four paths are at least 200
characters and one is at least 240, leaving little headroom under legacy
Windows `MAX_PATH` behavior. The app must avoid constructing longer copied or
temporary paths and must use long-path-safe APIs.

There are 428 non-ASCII paths and 1,439 containing punctuation such as
brackets, parentheses, ampersands, apostrophes, or symbols. Paths include
Cyrillic, Japanese, Korean, Chinese, diacritics, combining marks, smart
punctuation, and emoji. They must be preserved end to end without renaming or
lossy normalization.

## Metadata quality

Tags are too incomplete to serve as track identity or the only display source:

| Field | Missing | Share of 2,429 valid tracks |
|---|---:|---:|
| Title | 560 | 23.1% |
| Artist | 747 | 30.8% |
| Album | 1,575 | 64.8% |
| Album artist | 2,382 | 98.1% |
| Track number | 2,333 | 96.0% |
| Disc number | 2,423 | 99.8% |
| Date | 1,865 | 76.8% |
| Genre | 1,961 | 80.7% |

All 560 title-less tracks also lack an artist; another 187 have a title but no
artist. Nineteen artist tags and two album-artist tags use `Unknown` or
`Various Artists`-style placeholders. Two tracks contain likely mojibake in at
least one path or tag value. No multi-valued common tags were observed, so
collaborators may be concatenated into one string.

## Artwork

Embedded artwork is present on 1,475 tracks (60.7%); 954 tracks (39.3%) have
none, and there is no external folder artwork. Among 695 tagged album groups,
279 have artwork on every track, 412 have none, and 4 have partial coverage.

The audit extracted 1,476 image objects: 1,343 JPEG and 133 PNG. All decoded
successfully. One track contains multiple images. Embedded art totals 218.7 MB;
the largest image is 2.49 MB and observed dimensions reach 1,920 x 1,080.
Loading every cover eagerly would therefore waste substantial memory even
though no single image is pathological.

## Technical and duration edge cases

The primary pool contains MP3, MP4/M4A, Ogg Opus, FLAC, and WAV streams.
Reported bitrates span about 51 to 1,084 kbps; common values are 192 kbps (988
tracks), 320 kbps (681), and 128 kbps (226). Reported sample rates include both
44.1 and 48 kHz. At least eight tracks are mono; the large majority are stereo.

Median duration is 218 seconds, but the pool includes:

- five sub-30-second WAV recordings, from 2.38 to 25.27 seconds;
- eight tracks longer than 20 minutes;
- a 55.5-minute Capoeira recording;
- a 31.3-minute mix and a 26-minute `Voice Recorder` entry;
- paired MP3/M4A long sessions with effectively matching durations.

Duration, codec, bitrate, or a recorder folder must not silently decide whether
an item belongs in a shuffle pool.

## Duplicate patterns

No exact SHA-256 duplicate group exists within the canonical root. That does
not mean the library lacks duplicate content:

- four normalized artist/title groups and four normalized-basename groups
  collide;
- 59 clear filename pairs differ mainly by an encoding suffix such as
  `(128kbit_AAC)` or `(152kbit_Opus)`, normally pairing M4A/Opus with MP3;
- 14 filenames have numbered-copy suffixes, 533 have `[mqms]` download
  markers, 71 have AAC markers, 31 have Opus markers, and 3 are hash-like.

Examples include MP3 and M4A versions of the same named performance, an MP3
and FLAC tagged as `City of Stars`, and numbered recordings that share tags but
are not byte-identical. Neither tag equality nor a cleaned filename is safe
evidence for automatic merging or history transfer.

## Role of the smaller fixture

The smaller library contains 1,019 candidates and 1,017 valid tracks over 62.94 hours.
It should remain a focused regression fixture because it adds cases that the
canonical backup does not cover as strongly:

- 2 WMA/ASF files;
- a second HTML page mislabeled as MP3;
- 11 exact duplicate pairs under duplicate or unrelated names;
- only 53 tracks with embedded artwork (5.2% coverage);
- even sparser legacy tags.

The fixture is valuable for scanner robustness but is not representative of
the complete validation population. Results and listening metrics must be
reported against the 2,429 valid tracks in the canonical primary library.

## Requirements surfaced for the prototype

1. Use the supplied primary library as the validation pool. Keep the smaller
   library selectable only as a secondary regression fixture.
2. Scan explicit roots recursively and make no flat-folder assumption; retain
   the relative path and source-root boundary for every entry.
3. Support MP3, M4A/AAC, Opus, FLAC, and WAV in the Windows prototype. Exercise
   WMA/ASF through the secondary fixture. Unsupported media must be reported,
   never silently omitted.
4. Treat extensions as candidates, validate the container, skip failures
   without aborting, and expose a precise scan-error list.
5. Fall back independently from title to filename stem and from artist to an
   explicit Unknown Artist label. Every other common tag must be optional.
6. Give each file entry a stable non-tag identity. Do not merge or transfer
   history merely because tags, cleaned names, durations, or formats suggest
   the same content.
7. Use long-path-safe and Unicode-safe APIs. Never repair, normalize, rename,
   or write tags during scanning.
8. Use placeholder artwork for missing covers and lazy, bounded thumbnail
   decoding for the 218.7 MB of embedded images.
9. Admit short recordings, long mixes, voice recordings, mono/stereo,
   44.1/48 kHz, and mixed bitrates unless the user explicitly filters a pool.
10. Store listening history in application data. Backup timestamps, queue
    presence, folder names, and duplicate similarity are not listen events.
