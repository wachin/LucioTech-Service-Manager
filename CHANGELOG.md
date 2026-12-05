# Changelog

All notable changes to LucioTech Service Manager are documented in this file. The format is
based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and this project adheres to
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.1.3] - 2026-12-05

### Added

- Clickable Home cards. Each card opens the Orders tab with the matching filter already
  applied: received today, a specific state, outstanding balance, or delivered this month.
  Two new order periods (`received_today` and `delivered_this_month`) were added to the query
  service so the cards can request those lists.
- A row context menu in Orders: open the order, print its receipt, or move it to the trash.
- **Export CSV** in Orders, writing the rows and columns exactly as they are currently shown.

### Changed

- The Orders table can now sort by any column; dates sort chronologically and amounts sort
  numerically instead of by their formatted text. Column visibility and widths are saved in
  `QSettings` and restored on the next launch. The order id is stored in the row cell so
  sorting never opens or deletes the wrong order.
- The main window remembers its size, position, maximized state, and active tab for the next
  launch, including when switching between real and demo data. On first launch it still opens
  maximized.
- Order states are now shown as coloured badges with their text in both Orders and Trash. The
  semantic tint is translucent over the row palette and the text uses the palette colour, so
  the badge stays readable in light, dark, and system themes and never relies on colour alone.
- Checklists in `ROADMAP.md` §6 and §17 were updated, and the READMEs describe the new
  navigation, table, window memory, and status badges.

## [0.1.2] - 2026-12-04

### Added

- Optional demo mode with five fictional customers, work orders, budgets, payments, state
  history, clinical texts, and two credited photographs. Open it with **File ▸ Try demo data…**
  or `--demo` and leave it with **File ▸ Return to my data**.
- Demo data is fully isolated in a `demo/` subdirectory of the application data folder: its
  own database, attachments, backups, and logs. Real data is never changed.

## [0.1.1] - 2026-12-04

### Added

- Windows ARM64 builds (MSI installer and portable ZIP).
- Linux ARM64 builds in `.deb`, `.rpm`, `.tar.gz`, and AppImage formats.
- macOS DMG packages for Apple Silicon and Intel.
- Optional Authenticode signing hooks in `packaging/sign-windows.ps1` for a PFX certificate
  or Azure Artifact Signing; builds remain unsigned when no secrets are configured.

### Changed

- Replaced the NSIS Windows installer with a per-user WiX v5 MSI, which removed the single
  VirusTotal false positive seen on the 0.1.0 installer.
- Added a single `SHA256SUMS.txt` covering every release artifact.
- Normalised line endings to LF and added `.gitattributes` to keep diffs stable.

## [0.1.0] - 2026-12-03

### Added

- First published release: Windows x64 installer and portable ZIP, Debian `.deb`, AppImage,
  and a checksums file.

[0.1.3]: https://github.com/wachin/LucioTech-Service-Manager/releases/tag/v0.1.3
[0.1.2]: https://github.com/wachin/LucioTech-Service-Manager/releases/tag/v0.1.2
[0.1.1]: https://github.com/wachin/LucioTech-Service-Manager/releases/tag/v0.1.1
[0.1.0]: https://github.com/wachin/LucioTech-Service-Manager/releases/tag/v0.1.0
