# Tentative Deep-Sea Theme Reference

Source supplied by the user on 2026-08-02:
the original product-design brief.

This is tentative inspiration to revisit when visual identity becomes a
material concern. It is not a selected MVP theme and does not block current
validation, specification, or architecture work.

The source contains four illustrative HTML concepts: artist discovery, a
rediscovery dashboard, a neglected-library view, and now playing. Their UI
elements and information architecture are examples, not product requirements.

## Direction worth exploring

- A deep-ocean base: `#051424`, with `#010f1f`, `#0d1c2d`, `#122131`, and
  `#1c2b3c` providing depth between surfaces.
- Bioluminescent cyan as the main accent: `#44e2cd`, with `#62fae3` for its
  brighter state and `#03c6b2` for a stronger container.
- Cool, readable foregrounds: `#d4e4fa` for primary text and `#c6c6cd` for
  secondary text. Reserve yellow (`#e2c62d`) and error hues for exceptional
  states rather than ambient decoration.
- Translucent panels using roughly 5% white, 20 px backdrop blur, and a thin
  10% white border. Use glass sparingly so dense queues remain easy to scan.
- Manrope for headings and Be Vietnam Pro for body and labels, subject to
  Android packaging, rendering, and accessibility checks.
- Atmospheric depth through navy gradients, restrained cyan bloom, ripples,
  and slow ambient motion. Album artwork remains the visual focus of the
  player rather than being recolored to match the theme.
- Rounded panels and pill controls, with stronger glow reserved for the main
  playback or Shuffle action and the currently active state.

## Product constraints

- Start from the player-first information hierarchy selected in
  [Prototype the Player and Queue Experience](../issues/08-prototype-player-experience.md),
  not from the reference's discovery dashboard or bottom-navigation labels.
- Keep the project's established domain terms: shuffle session, shuffle pool,
  queued, unreached, meaningfully exposed, listened, and explicit preference.
  Nautical copy such as “resurface” may add tone but must not replace precise
  labels where behavior could become ambiguous.
- Never rely on cyan, glow, translucency, or motion alone to communicate state.
  Maintain text/icon feedback, sufficient contrast, reduced-motion support,
  and legibility over album artwork.
- Avoid continuous pulses, card tilt, and decorative radar animation in
  routine playback. If retained at all, use them briefly and selectively.
- Treat this only as a possible future direction, not a settled design system,
  an MVP dependency, or a requirement for the Windows validation prototype.

## Question to revisit later

How much of this palette, typography, glass treatment, motion language, and
underwater metaphor can be applied to the actual mobile player, queue, pool,
history, and preference surfaces while remaining calm, legible, accessible,
and recognizably focused on the user's own music?
