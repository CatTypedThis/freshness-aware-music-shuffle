# Audit the Real Music Library

Delivery lane: GLM execution
Readiness: complete; historical work, no action requested
User participation: No action requested; execution is complete

Type: task
Status: resolved

## Question

What file formats, metadata quality, artwork coverage, folder structure,
library size, duplicate patterns, and edge cases exist in the user's real
library that the prototype must safely handle?

## Comments

## Answer

Corrected after the user identified the complete library. The canonical
the primary real-world validation library
root has 2,430 candidates and 2,429 valid tracks: 2,286 MP3 candidates, 81
M4A/AAC, 31 Opus, 26 FLAC, and 6 WAV (15.86 GB and 160.60 hours). It adds a
`Voice Recorder` folder, 247-character paths, 59 clear alternate-encoding
pairs, 218.7 MB of embedded artwork, substantially incomplete metadata, and one
HTML page mislabeled as MP3.

The Windows prototype must use this library as its primary validation pool,
handle all five valid formats, use recursive long-path- and Unicode-safe
scanning, validate containers, tolerate missing tags and artwork, lazy-load
covers, and keep duplicate similarity separate from track identity. The
secondary-library result remains only a regression fixture for WMA, a second
bad MP3 candidate, 11 exact duplicate pairs, and 5.2% artwork coverage. See the
[full read-only audit](../audits/04-real-library-audit.md),
and
[reproducible scanner](../audits/audit_library.py).
