# Changelog

All notable changes to LucioTech Service Manager are documented in this file. The format is
based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and this project adheres to
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.3.0] - 2026-12-08

### Added

- **Four lists on Home.** The Home panel now shows the latest active orders, upcoming
  deliveries, overdue orders, and recent activity. Each order row opens the Orders tab with
  that order selected, so the dashboard is a working entry point rather than a set of static
  counters.
- **A complete Orders table.** The list has thirteen columns, including phone, serial number,
  priority, estimated date, total, and balance. It also gains dedicated filters for order
  number, customer, phone, brand, serial number, technician, state, priority, equipment type,
  date range, outstanding balance, and overdue work. **Print list** produces a report from the
  current filtered rows.
- **Multi-row actions.** Orders can be selected with the keyboard or the mouse and several
  rows can be deleted at once. Search waits 250 ms after the last keystroke before refreshing,
  which keeps filtering responsive on larger databases.
- **Accessibility settings.** Settings ▸ Accessibility lets you choose the interface font
  size, from 8 to 18 pt or the system default. The preference is saved with the other workshop
  settings, applied at startup, and takes effect immediately when saved.
- **Keyboard navigation.** `Ctrl+N` starts a reception, `Ctrl+F` focuses the search box of the
  current page, `Ctrl+S` saves in edit dialogs, `Ctrl+P` prints the current order list or
  document, `F5` refreshes where applicable, and `Esc` closes dialogs. Form dialogs have an
  explicit tab order that follows the visual order of their fields.
- **Contrast verification.** Light and dark palettes are checked against WCAG AA for the
  foreground/background pairs used most in the interface.

### Changed

- Settings now has seven tabs — Workshop, Documents, Order numbers, Photographs, Legal,
  Texts, and Accessibility — and the checklists in `ROADMAP.md` §6, §10, and §22 were updated.
- The selection highlight is darker in both light and dark themes so selected text keeps a
  contrast ratio of at least 4.5:1.
- The English and Spanish READMEs document the new Home lists, the completed Orders table,
  the shortcuts, and the configurable font size.

## [0.2.0] - 2026-12-05

### Added

- **Configurable order numbers.** Settings ▸ Order numbers lets you change the prefix (for
  example `OT` or `LT`) and the template that builds each number, with `{prefix}`, `{year}`,
  and `{number}` placeholders such as `{prefix}-{year}-{number:06d}`. The dialog previews the
  next number as you type and refuses templates that would repeat a number or grow past 30
  characters. Existing orders keep their numbers and the sequence continues where it left off.
- **Faster reception with customer history.** The reception form has a search box that filters
  the customer list and autocompletes by name, identification number or phone. Selecting a
  customer shows a compact summary of their previous orders — last visit, number of orders,
  outstanding balance and the five most recent orders — without leaving the form.
- **Customer profile.** The Customers page gains a **Profile…** button (double-clicking a row
  also opens it). It shows the contact details, the equipment on record, every order with its
  state and balance, every payment and advance, the total billed, paid, and outstanding, the
  first order, and the last visit. **Print history** produces a PDF with the same information
  using the current document settings.
- **Update check.** The application asks GitHub for the latest release shortly after it starts,
  at most once a day, and offers to open the release page when a newer version exists.
  **Help ▸ Check for updates…** runs the same check on demand, and the automatic check can be
  turned off in Settings ▸ Workshop.
- **Workshop logo.** Settings ▸ Workshop accepts a PNG, JPEG, or SVG logo that is copied into
  the application data folder and printed in the header of budgets, receipts, and customer
  histories.
- **Configurable backup folder.** Settings ▸ Workshop can point backups at any writable
  folder, including a network drive or a synced directory, instead of the default location.
  **File ▸ Open backups folder** follows the configured path.
- **Photo ordering and compression.** Photographs can be dragged into a new order, which is
  saved with the order, and Settings ▸ Photographs can shrink imported photos to a maximum
  side and JPEG quality so the database does not grow without limit.
- **A Windows installer for everyone or just you.** A single MSI now asks for the scope on its
  first page: *Only for me* installs under `%LOCALAPPDATA%` without administrator rights (the
  previous behaviour) and *Everyone on this computer* installs under Program Files after the
  usual elevation. Updates keep the existing scope, registration follows it, and the silent
  default stays per user with `ALLUSERS=1` for machine installs.
- **A branded setup wizard showing the GPLv3.** The installer shows the full GNU GPL v3 before
  the install folder and draws its own artwork from the application icon: a small logo in the
  top-right banner and a branded panel on the left of the Welcome and Finish pages.

### Changed

- Clinical text is now sanitised before it is printed. Unknown tags, attributes, scripts,
  embedded frames, and images are removed while the allowed formatting (paragraphs, lists,
  emphasis, tables) is preserved, so a pasted document cannot break the printed layout.
- Settings now has six tabs — Workshop, Documents, Order numbers, Photographs, Legal, and
  Texts — and its checklists in `ROADMAP.md` §5.3, §7.4, §8, §11, and §16 were updated.
- The READMEs document the customer profile, the numbering template, the backup folder, photo
  handling, the logo, and the update check.

### Fixed

- The MSI scope dialog now carries its own banner bitmap; the WiX UI banner is only available
  to the standard dialogs and made the build fail with `WIX0094`. `ALLUSERS` and
  `MSIINSTALLPERUSER` are no longer declared by hand either: `Scope="perUserOrMachine"` already
  provides them, and the duplicate caused `WIX0091`.
- macOS DMG creation retries once the volume is released when `hdiutil` reports a busy volume
  on a shared runner.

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
