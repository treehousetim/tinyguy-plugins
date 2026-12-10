# Changelog: design-system

## 1.0.0 (2026-12-10)

- The Design panel on each copy's card and beside the agent terminal: a copy's design
  system, exported from Claude's Design System type or written as Design Tokens Community
  Group files, with Overview (the Cover component and `README.md`), Colors with contrast
  per theme, Typography, Spacing, Corner radius, Shadows, Blur, Container, Other tokens,
  Components (previews in frames, with Light and Dark), Assets and Files, and Search.
- Each section and component opens full screen; a component at fit, 100% or 200%.
- The handler's actions: `copies`, `find`, `load` and `file` (the files route's reader,
  limited to the person's own copy).
- Requires Tiny Guy 0.18.38 (`[files]` and the full-screen panel view).
