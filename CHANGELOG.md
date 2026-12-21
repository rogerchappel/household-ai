# Changelog

Notable project changes are recorded here. Household AI follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and intends to use
semantic versioning once versioned releases begin.

## Unreleased

### Added

- Privacy-safe hardware inventory for Apple Silicon and Linux hosts.
- Reproducible llama.cpp and MLX benchmark runners.
- Coding and independent-judgment evaluation fixtures and runners.
- An anonymised reference benchmark report.
- A private Open WebUI and SearXNG deployment template with optional
  VPN-routed search and Tailscale access.
- An agent-assisted installer skill with explicit safety boundaries.
- StackForge-derived contribution, security, governance, and planning files.
- An end-to-end model promotion workflow with persistent llama.cpp, Tailscale,
  Open WebUI, and OpenCode configuration templates.
- Shared and private assistant, knowledge, tool, and RBAC guidance.
- Context sizing, built-in compaction, and incomplete tool-turn diagnostics.
- A Claude Code quick start: `CLAUDE.md`, a project skill link, and the current
  Qwen4-35B-A3B reference configuration.
- An incremental Open WebUI context compactor filter with an offline
  self-check, documentation, and installer-skill steps.
- An optional printables add-on: a paperhug service, an Open WebUI tool that
  attaches card, coupon and certificate previews to the chat and can print
  them, an image filter that lets attached or generated chat images become a
  card's cover, inside or back picture, and a
  Cards & Printables model installer.
- An optional notes tool that shows notes saved from a chat formatted and
  copyable in the chat, as well as in Notes.

### Fixed

- Printing from the printables add-on keeps working after the host's CUPS
  restarts: the Linux printing override mounts `/run/cups` instead of the
  socket file.

No versioned release has been published yet.
