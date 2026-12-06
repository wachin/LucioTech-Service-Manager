# Release pipeline and installer report: what we learned from VectorCraft

**Project:** LucioTech Service Manager · **Version analysed:** 0.2.0 (commit `b7b3d36`, tag `v0.2.0`)
**Report date:** 2026-12-06
**Audience:** human developers and AI agents continuing or replicating this pipeline
**Status:** everything below is implemented and published, except section 7 ("What we do not have yet")

> Purpose: anyone reading this document should be able to skip re-investigating VectorCraft's
> files from scratch. It records the decisions we copied, the ones we adapted, the real CI errors
> we hit, and an actionable recipe for applying the same pattern to another Qt application.

---

## 1. Executive summary

1. **One workflow** (`.github/workflows/build.yml`) checks, builds, tests, and publishes. It runs on
   pushes to `main`, on `pull_request`, on `workflow_dispatch`, and, most importantly, on pushes of
   tags matching `v*`. Publication happens only on a tag or an explicit manual dispatch.
2. **15 files published** in
   [v0.2.0](https://github.com/wachin/LucioTech-Service-Manager/releases/tag/v0.2.0): MSI and
   portable ZIP for Windows x64 and ARM64; `.deb`, `.rpm`, `.tar.gz`, and AppImage for Linux
   x86_64 and aarch64; DMGs for macOS arm64 and x86_64; and a single `SHA256SUMS.txt`.
3. **Nuitka `--standalone`** produces a folder with the interpreter, Qt, migrations, translations,
   and icons. The *same* folder feeds all four Linux formats and, on Windows, both the ZIP and the
   MSI. We deliberately avoid `--onefile`: self-extracting executables trigger more antivirus false
   positives.
4. **The MSI supports both scopes**, following the pattern in VectorCraft's
   `packaging/windows/install-policy.wxi`: one package with `Scope="perUserOrMachine"`, a first
   wizard page offering "Only for me" or "Everyone on this computer", `ALLUSERS` /
   `MSIINSTALLPERUSER` set **before** `FindRelatedProducts`, registration under `HKMU`, and a guard
   that refuses to change scope without uninstalling.
5. **The GPLv3 is genuinely displayed**: WixUI_InstallDir keeps its license page and
   `WixUILicenseRtf` receives an RTF generated from `LICENSE`. The same text is installed as
   `LICENSE.txt`. VectorCraft skips that page because its code is MIT/Apache; we do not.
6. **Custom wizard artwork**, following `package.ps1` in VectorCraft: a 493×58 banner with a small
   logo in the top-right corner, plus a 493×312 background with a branded panel on the left. Both
   are 24-bit BMPs generated from the application icon.
7. **Three real CI failures were fixed**: `WIX0094` (bitmap in the custom dialog),
   `hdiutil: Resource busy` on macOS, and `WIX0091` (declaring properties WiX already creates).
   The fixes are in commits `9e284f9` and `b7b3d36`; the final workflow
   [47597568183](https://github.com/wachin/LucioTech-Service-Manager/actions/runs/47597568183)
   passed green with **755 tests**.
8. **Signing:** the hook exists (`sign-windows.ps1`, PFX or Azure Trusted Signing), but the 0.2.0
   release was built without signing secrets, so the binaries are unsigned. That does not mean they
   are malware; it means they lack a reputation anchor. No VirusTotal reports are stored in the
   repository: the "no virus" claim must be checked by uploading the artifacts and keeping the
   reports.

---

## 2. Sources consulted (so the research is not repeated)

### VectorCraft (`C:\D\Lucio-Tech\vectorcraft-0.25.1`, release [v0.25.1](https://github.com/storytold/vectorcraft/releases/tag/v0.25.1))

| File | What it contributed |
|---|---|
| `docs/releasing.md` | The full platform matrix, the `release` branch → draft flow, secrets, signing, notarization, Flatpak, FreeBSD, RISC-V, and zsync. This is the most readable "instructions" source. |
| `.github/workflows/release.yml` | Orchestration: `push` to `release`, `workflow_dispatch` with a `version` input, nightly `dry-run`, and `uses: storytold/craft-common-actions/.github/workflows/release.yml@main`. |
| `packaging/windows/vectorcraft.wxs` | `Scope="perUserOrMachine"`, `MajorUpgrade`, `WixUI_InstallDir`, `WixVariable` for artwork, UI extension. |
| `packaging/windows/install-policy.wxi` | The scope pattern: custom dialog, `ALLUSERS`, `MSIINSTALLPERUSER`, HKCU/HKLM searches, `FindRelatedProducts` after the dialog, and `Launch` guards against mixing scopes. |
| `packaging/windows/check-install-policy.ps1`, `test-install-policy.ps1`, `install-policy.json` | MSI metadata tests (24 cases). We did not reach this level; our guarantees are textual `.wxs` tests plus real smoke tests. |
| `packaging/windows/package.ps1` | Artwork generation from the icon with `System.Drawing`; license copying; `wix build` with `BannerBmp` / `DialogBmp`; `check-install-policy` before signing. |
| `packaging/windows/sign.ps1` | Two signing paths: PFX certificate or Azure Trusted Signing, SHA-256 plus timestamp, no secrets = warn and continue. |
| `.github/workflows/freebsd.yml`, `windows-arm64.yml`, `nightly-*.yml` | Examples of a FreeBSD VM, ARM64, and nightly installation/signing tests. |

**Key fact for an agent:** the very long asset list of VectorCraft (FreeBSD, RISC-V, Flatpak,
OCI, `.asc`, `.zsync`, web, CLI) is **not** implemented in the scripts of that repository.
`release.yml` delegates to the reusable workflow
`storytold/craft-common-actions/.github/workflows/release.yml@main`. Looking for those formats
inside `packaging/` of vectorcraft-0.25.1 is a waste of time.

### Our repository

| File | Role |
|---|---|
| `VERSION`, `pyproject.toml`, `src/luciotech/config.py` | One version, 0.2.0; a test verifies they agree. |
| `.github/workflows/build.yml` | Build matrix, smoke tests, publication. |
| `packaging/build-windows.ps1` | Nuitka + portable ZIP + WiX; generates artwork and calls signing. |
| `packaging/luciotech-service-manager.wxs` | Authoring of the dual-scope MSI. |
| `packaging/make_installer_art.py` | Wizard BMPs and GPLv3 RTF. |
| `packaging/sign-windows.ps1` | Optional Authenticode signing. |
| `packaging/build-linux.sh` | Nuitka → `.deb`, `.rpm`, `.tar.gz`, AppImage. |
| `packaging/build-macos.sh` | Nuitka → `.app` → DMG; `hdiutil` retry. |
| `packaging/compile-translations.ps1`, `tools/update-translations.sh` | `.ts` → `.qm`. |
| `packaging/requirements-build.txt` | Nuitka, PyQt6, SQLAlchemy, etc., with pinned ranges. |
| `tests/test_packaging.py` | 40+ tests for metadata, scripts, workflow, MSI, artwork, and license. |
| `packaging/README.md`, `README.md`, `README_ES.md`, `CHANGELOG.md`, `ROADMAP.md` §24 | Operational documentation and decision log. |

---

## 3. Workflow architecture

```text
push tag v* (or workflow_dispatch with a tag)
        │
        ├─ tests ───────────── Python 3.10 / 3.11 / 3.12 / 3.13 / 3.14
        │
        ├─ windows ─────────── Nuitka x64 + WiX → MSI + ZIP ─→ windows-smoke
        ├─ windows-arm64 ───── Nuitka arm64 + WiX → MSI + ZIP ─→ windows-arm64-smoke
        ├─ linux ───────────── Nuitka x86_64 → deb/rpm/tar/AppImage ─→ linux-smoke
        ├─ linux-arm ───────── Nuitka aarch64 → deb/rpm/tar/AppImage ─→ linux-arm-smoke
        ├─ macos ───────────── matrix arm64 + x86_64 → DMG
        │
        └─ release ─────────── downloads all artifacts, writes SHA256SUMS.txt, runs gh release
           needs: [windows-smoke, windows-arm64-smoke, linux-smoke, linux-arm-smoke, macos]
           if: not a PR and (tag v* or tag supplied to the dispatch)
```

Publication waits for the smoke tests: if an MSI fails to install or an AppImage fails to start,
**there is no release**. Each build job uses `if-no-files-found: error` when uploading artifacts,
with a 7-day retention. The `release` job uses `actions/download-artifact@v4` with
`merge-multiple: true`, flattens everything into one folder, and runs:

```bash
cd artifacts
sha256sum -- * | tee SHA256SUMS.txt
```

The glob expands before the file is created, so `SHA256SUMS.txt` does not include itself. Then
`softprops/action-gh-release@v2` publishes `artifacts/*` with notes written in the workflow.
**One checksum file per release**, never one per platform: otherwise the per-platform files would
overwrite each other when flattened.

### Differences from the VectorCraft flow

- VectorCraft publishes a **draft** on a push to the `release` branch; a maintainer reviews and
  publishes it, which creates the tag. We publish directly when a `v*` tag is pushed.
- VectorCraft has `concurrency` and a nightly `dry-run` of the whole pipeline on `main`. We have no
  release dry-run, but every build job's smoke test serves a similar purpose.
- During v0.2.0 the tag was moved twice **before the release existed**, because the first two runs
  failed. No branch history was rewritten and no force-push to a branch was made. Once a release
  exists, the tag should not be moved.

---

## 4. Actual v0.2.0 artifact matrix

| File | Built by | Verified in CI |
|---|---|---|
| `LucioTechServiceManager-0.2.0-windows-x64.msi` | `windows` · Nuitka + WiX v5 | `windows-smoke`: `msiexec /i ... /qn`, then `--smoke-test` |
| `LucioTechServiceManager-0.2.0-Windows-x64-portable.zip` | same Nuitka `dist` | `windows-smoke`: extract and start |
| `LucioTechServiceManager-0.2.0-windows-arm64.msi` | `windows-arm64` on `windows-11-arm` | `windows-arm64-smoke` |
| `LucioTechServiceManager-0.2.0-Windows-arm64-portable.zip` | same | published; the smoke test covers the MSI |
| `luciotech-service-manager_0.2.0_amd64.deb` | `linux` · `dpkg-deb` | `linux-smoke`: `apt-get install` and start |
| `luciotech-service-manager_0.2.0_arm64.deb` | `linux-arm` | `linux-arm-smoke` |
| `luciotech-service-manager-0.2.0-x86_64.rpm` | `linux` · `nfpm` 2.49.0 | `linux-smoke`: `rpm -qip` + `rpm2cpio` + start |
| `luciotech-service-manager-0.2.0-aarch64.rpm` | `linux-arm` | `linux-arm-smoke` |
| `luciotech-service-manager-0.2.0-linux-x86_64.tar.gz` | `linux` · FHS tree | starts the real binary under `usr/lib`, not the `/usr/bin` launcher |
| `luciotech-service-manager-0.2.0-linux-aarch64.tar.gz` | `linux-arm` | same |
| `luciotech-service-manager-0.2.0-x86_64.AppImage` | `linux` · appimagetool 1.9.1 | `--appimage-extract-and-run --smoke-test` |
| `luciotech-service-manager-0.2.0-aarch64.AppImage` | `linux-arm` | same |
| `luciotech-service-manager-0.2.0-macos-arm64.dmg` | `macos` on `macos-15` | soft startup test + structural validation of the `.app` |
| `luciotech-service-manager-0.2.0-macos-x86_64.dmg` | `macos` on `macos-15-intel` | same |
| `SHA256SUMS.txt` | `release` job | checksums of the 14 binaries |

Local verification: download `SHA256SUMS.txt`, keep all files in one folder, and run
`sha256sum -c SHA256SUMS.txt`.

---

## 5. Technical decisions copied from VectorCraft (and how)

### 5.1 A single source of version

VectorCraft reads the version from `[workspace.package] version` in `Cargo.toml`; scripts and
workflow derive it from there. We use `VERSION` as the source, keep `pyproject.toml` and
`config.py` in sync, and have a test
(`test_the_version_file_matches_config_and_pyproject`) that fails on drift. Every Windows job
reads it explicitly:

```bash
echo "APP_VERSION=$(cat VERSION)" >> "$GITHUB_ENV"
```

Without that step, the ARM64 job produced `LucioTechServiceManager--windows-arm64.msi` and failed
when uploading it. This mistake is easy to repeat in any project.

### 5.2 Compilation and included data

Every platform compiles with Nuitka `--standalone`, `--enable-plugin=pyqt6`, and the same resources:

- `src/luciotech/ui/resources` (icons),
- `src/luciotech/ui/translations` (`.qm`),
- `src/luciotech/demo/photos`,
- `src/luciotech/database/migrations` with **`--include-raw-dir`**.

That last detail is critical: `--include-data-dir` ignores `.py` files, and Alembic reads the
migration scripts from disk at runtime. Without `--include-raw-dir` the installed application
starts but cannot create or upgrade the database.

Before packaging, `--smoke-test` (or `--smoke-test-headless` on macOS) runs with temporary data
directories. The executable is built without a console, so PowerShell uses
`Start-Process -Wait -PassThru` to read the exit code.

### 5.3 Pinned tooling, not "whatever the runner has"

| Tool | Pinned version | Where |
|---|---|---|
| WiX | 5.0.2 + `WixToolset.UI.wixext/5.0.2` | `build.yml`, `windows` and `windows-arm64` jobs |
| Build Python | 3.12 | `env.PYTHON_VERSION` |
| Qt for `lrelease` | 6.7.3 | `jurplel/install-qt-action@v4`, x64 only |
| appimagetool | 1.9.1, SHA256 per architecture | `build-linux.sh` |
| type2-runtime | 20251108, SHA256 per architecture | `build-linux.sh` |
| nfpm | 2.49.0, SHA256 per architecture | `build-linux.sh` |

`fetch_verified()` downloads with `curl --proto '=https'` and checks the checksum before moving the
file. On Windows, `install-qt-action` installs its own Python (newer than 3.14), so the
`setup-python` step runs **after** it; otherwise Nuitka compiles with an unsupported Python.

### 5.4 The dual-scope MSI

This is a direct adaptation of `install-policy.wxi`. Essential elements:

```xml
<Package ... Scope="perUserOrMachine" ... />
<Property Id="INSTALLFOLDER" Secure="yes" />
<Property Id="LT_SCOPE" Value="user" Secure="yes" />
<!-- ALLUSERS and MSIINSTALLPERUSER are NOT declared: Scope already creates them as Secure -->

<Property Id="LT_USER_COPY" Secure="yes">
  <RegistrySearch Root="HKCU" Key="Software\IngLucio\LucioTechServiceManager"
                  Name="StartMenuShortcut" Type="raw" />
</Property>
<Property Id="LT_MACHINE_COPY" Secure="yes">
  <RegistrySearch Root="HKLM" ... />
</Property>

<SetProperty Id="LT_SCOPE" Action="LTPreferMachineScope" Value="machine"
             After="AppSearch" Sequence="ui"
             Condition="LT_MACHINE_COPY AND NOT LT_USER_COPY" />

<InstallUISequence>
  <Show Dialog="LTScopeDlg" After="LTPreferMachineScope"
        Condition="NOT Installed AND NOT REMOVE AND UILevel = 5" />
  <FindRelatedProducts After="LTScopeDlg" />
</InstallUISequence>
```

The `LTScopeDlg` Next button sets the scope:

```xml
<Publish Property="ALLUSERS" Value="1" Order="1" Condition="LT_SCOPE = &quot;machine&quot;" />
<Publish Property="MSIINSTALLPERUSER" Value="{}" Order="2" Condition="LT_SCOPE = &quot;machine&quot;" />
<Publish Property="ALLUSERS" Value="{}" Order="3" Condition="LT_SCOPE = &quot;user&quot;" />
<Publish Property="MSIINSTALLPERUSER" Value="1" Order="4" Condition="LT_SCOPE = &quot;user&quot;" />
<Publish Property="INSTALLFOLDER"
         Value="[LocalAppDataFolder]Programs\LucioTechServiceManager\"
         Order="5" Condition="LT_SCOPE = &quot;user&quot; AND NOT Installed AND NOT INSTALLFOLDER" />
```

Result:

- **Only for me**: `%LOCALAPPDATA%\Programs\LucioTechServiceManager`, no UAC. This preserves the
  historical behaviour of the application.
- **Everyone**: `Program Files\LucioTech\LucioTechServiceManager`, with elevation.
- Registration uses `HKMU` (HKCU or HKLM according to scope), as do the Start Menu and desktop
  shortcuts. Workshop data lives outside `INSTALLFOLDER`, in `%APPDATA%` and
  `%LOCALAPPDATA%\luciotech-service-manager`, so it survives upgrades and uninstalls.
- Two `Launch` conditions prevent changing the scope of an existing copy: uninstall first.
- Silent installation: without `ALLUSERS`, per user; with `ALLUSERS=1`, per machine. CI uses the
  former, so it does not need elevation.

**Warning from VectorCraft that we keep as doctrine:** do not publish `ALLUSERS=2` for "only for
me". In their real `msiexec` tests that made `FindRelatedProducts` treat the run as per-machine,
miss the existing per-user copy, and install a second registered product. We use `{}` to clear the
property. Order also matters: the dialog runs before `FindRelatedProducts` and before folder costing.

### 5.5 Visible GPL license

```xml
<ui:WixUI Id="WixUI_InstallDir" InstallDirectory="INSTALLFOLDER" />
<WixVariable Id="WixUILicenseRtf" Value="$(var.LicenseRtf)" />
```

We do **not** use the patch
`Publish Dialog="WelcomeDlg" Control="Next" ... Value="InstallDirDlg"` that VectorCraft applies
to skip the license page. Here the page is shown and the RTF is generated from `LICENSE`, the
single source of legal text (`make_installer_art.py` checks that it contains
`GNU GENERAL PUBLIC LICENSE` and escapes RTF characters). The same file is installed as
`LICENSE.txt` and included in ZIPs and Linux packages.

### 5.6 Wizard artwork

`packaging/make_installer_art.py` does with Qt what `package.ps1` does with `System.Drawing`:

- `installer-banner.bmp`, **493×58**, white background, a 44×44 logo at `x = 493-52`, `y = 7`.
  The left side stays empty because WiX paints the page title over it.
- `installer-dialog.bmp`, **493×312**, navy panel (`#0D2838` → `#14384B`) 164 px wide on the
  left, a 4 px amber stripe (`#C59F54`), and a rounded white card holding the 104 px icon. The
  Welcome/Finish text sits on the right.
- Both are converted to `QImage.Format_RGB888` and validated via their BMP header (`BM` and 24
  bits at offset 28). WiX does not accept Qt's default RGB32.
- VectorCraft's `.wxl` (`vectorcraft.en-us.wxl`) shows the full version in the wizard; we use
  `WIXUI_EXITDIALOGOPTIONALTEXT` with `DisplayVersion`.

Regenerate without compiling:

```bash
./.venv311/Scripts/python.exe packaging/make_installer_art.py --out build/tmp/installer-art
```

`build-windows.ps1` runs the script before `wix build` and passes `LicenseRtf`, `BannerBmp`, and
`DialogBmp` as `-d` variables. The tests
`test_installer_art_is_24bit_bmp_with_the_logo_on_the_right` and
`test_license_rtf_comes_from_the_project_license` check size, bit depth, the empty left area, the
logo on the right, and the origin of the legal text.

### 5.7 Signing and the VirusTotal question

`sign-windows.ps1` tries, in order:

1. `WINDOWS_CERTIFICATE` (base64 PFX) + `WINDOWS_CERTIFICATE_PASSWORD` →
   `signtool sign /fd SHA256 /tr <RFC3161 timestamp>`.
2. Azure Trusted Signing with `AZURE_TENANT_ID`, `AZURE_CLIENT_ID`, `AZURE_CLIENT_SECRET`,
   `AZURE_SIGNING_ENDPOINT`, `AZURE_SIGNING_ACCOUNT`, `AZURE_CERT_PROFILE`; downloads the NuGet
   client with a pinned SHA256.
3. No secrets: warn and succeed, so test builds still produce installers. `-Required` turns a
   missing signature into an error.

The `.exe` is signed before it goes into the ZIP, and the MSI after `wix build`. No secret is ever
printed. This mirrors `packaging/windows/sign.ps1` in VectorCraft.

Version 0.2.0 has **no signing secrets configured**, so it shipped unsigned. Signing is a
reputation anchor, not an antivirus: it helps with SmartScreen and reduces false positives but
cannot guarantee zero detections. The earlier switch from NSIS to MSI in 0.1.1 already responded to
one false positive (1/68, Trapmine) on the self-extracting EXE. If you need VirusTotal evidence,
upload the 15 artifacts and keep the reports outside the repository; none are versioned today.

### 5.8 Pipeline tests

`tests/test_packaging.py` covers, among other things: consistent versions, icons, non-empty scripts,
the license in every package, expected workflow jobs, no per-platform checksums, Python pinned after
`install-qt-action`, ARM runners, smoke tests, MSI scope, `HKMU` registration, license/artwork, and
the DMG retry. The MSI tests parse the `.wxs` as XML and check structure and publishes; they do not
replace a real `msiexec`, but they catch textual regressions without needing Windows.

---

## 6. Real CI errors and their fixes

| # | Symptom | Cause | Fix | Commit |
|---|---|---|---|---|
| 1 | `wix build` failed with `WIX0094` | The custom `LTScopeDlg` used `Text="WixUIBannerBmp"`. That symbol exists only inside the standard WixUI dialog set. | Declare `<Binary Id="LTScopeBanner" SourceFile="$(var.BannerBmp)" />` in the `Fragment` and use `Text="LTScopeBanner"`. The `WixVariable` still styles the standard dialogs with the same BMP. | `9e284f9` |
| 2 | macOS `hdiutil create` → `Resource busy` | On shared runners the previous volume is still mounted right after the startup test. | Loop `for attempt in 1 2 3`, `hdiutil detach "/Volumes/$app_name" -force`, `sleep 2`, fail only after the third attempt. | `9e284f9` |
| 3 | `wix build` failed with `WIX0091` | `Package Scope="perUserOrMachine"` already declares `ALLUSERS` and `MSIINSTALLPERUSER` as `Secure`; declaring them again duplicated symbols. | Remove both `<Property>` elements and let only the dialog's `<Publish>` elements set the values. Tests now assert they are not duplicated. | `b7b3d36` |
| 4 | Artifact `LucioTechServiceManager--windows-arm64.msi` | `APP_VERSION` was empty because the job did not read `VERSION`. | Add the "Read the version" step to every Windows job. | earlier stage |
| 5 | Nuitka used an unsupported Python | `install-qt-action` put its Python first in `PATH`. | Run `setup-python` with 3.12 **after** the Qt action. | earlier stage |
| 6 | Installed app could not create the database | `--include-data-dir` does not copy Alembic `.py` files. | Use `--include-raw-dir` for `database/migrations`. | earlier stage |
| 7 | DMG could not be published from CI | Qt startup under `offscreen` segfaulted on headless macOS runners. | Soft startup test: signal → warn and continue; exit code 1 → fail. Validate the `.app` separately (`Info.plist`, `.icns`, `.qm`, migrations, icon, `otool -L` with no "not found"). | earlier stage |
| 8 | `.tar.gz` smoke test failed | The `/usr/bin` launcher points at `/usr/lib`, which does not exist inside the extracted tarball. | Locate and run the real binary under `usr/lib/...`. | earlier stage |
| 9 | `pytest --basetemp` aborted locally | The environment's bulk-delete guard blocked pytest from cleaning its previous temp directory. | Point `PYTEST_DEBUG_TEMPROOT` at an empty folder. This is a local issue, not a CI one. | — |

The first two release runs were cancelled and the tag was recreated before the release existed.
The final workflow was
[47597568183](https://github.com/wachin/LucioTech-Service-Manager/actions/runs/47597568183).

---

## 7. What VectorCraft has and we do not have yet

This section deliberately avoids overpromising. None of the following exists in v0.2.0.

| Format / capability | VectorCraft | Here | Difficulty for a PyQt6 project |
|---|---|---|---|
| x86 (32-bit) MSI | Yes | No; only x64 and ARM64 | Medium: needs 32-bit Python and toolchain, plus widening `ValidateSet` in `build-windows.ps1`. |
| macOS universal DMG | Yes, joined with `lipo` | No; two separate DMGs | Medium: build both slices and merge the `.app`/executables; Nuitka allows both targets. |
| macOS signing and notarization | Yes, Developer ID + `notarytool` + `stapler` | No, no Developer ID | High: requires an Apple developer account and secrets. |
| GPG `.asc` / `.sig` signatures | Yes, via `LINUX_SIGNING_KEY` | No; only `SHA256SUMS.txt` | **Low, highly recommended:** `gpg --detach-sign --armor` per file in the `release` job; publish the fingerprint and public key. |
| `.AppImage.zsync` and update info | Yes, `-u gh-releases-zsync\|...` + `zsyncmake` | No | Medium: add `-u` to `appimagetool` and generate `.zsync`; exclude pre-releases. |
| Flatpak x86_64 / aarch64 | Yes, repackages the Linux tarball | No | Medium: Flatpak manifest + `flatpak-builder`; check runtime and Qt permissions. |
| OCI manifest + `.oci.sig` | Yes | No | High: publishing to an OCI registry and signing the manifest. |
| FreeBSD x86_64 / aarch64 | Yes, FreeBSD 14.3 VM on `ubuntu-latest` | No | Medium-high: Nuitka and PyQt6 wheels must exist for FreeBSD; test before promising it. |
| Linux riscv64 | Yes, cross-compilation + QEMU | No | High with PyQt6: no convenient Qt6 wheels; VectorCraft is Rust and cross-compiles more easily. |
| Separate CLI and web bundle | Yes, because VectorCraft has a CLI and a web backend | No; this app is a desktop GUI only | Not applicable unless those components are created. |
| MSI metadata tests (24 cases) | `check-install-policy.ps1` | No; textual tests + smoke tests instead | Medium: port the idea with a temporary database and `msiexec /qn`. |
| Reviewable release draft | Yes | No, direct publication by tag | Low: set `draft: true` and publish manually. |

---

## 8. Recipe for replicating this in another project (for example, PyQt6)

Do these in order; each step should end with a green suite before the next one.

1. **One version source.** A `VERSION` file (or equivalent) read by the code, metadata, and every
   packaging script. Add a consistency test.
2. **Test matrix.** Supported Python versions × OS, with `QT_QPA_PLATFORM=offscreen` where needed.
3. **Standalone build.** Nuitka `--standalone` with the Qt plugin, explicit data, and
   `--include-raw-dir` for files the program reads from disk. Provide a `--smoke-test` flag that
   validates icons, translations, migrations, and a temporary database.
4. **One intermediate artifact per architecture.** Do not compile four times: one `dist` folder
   feeds the ZIP, MSI, `.deb`, `.rpm`, `.tar.gz`, and AppImage.
5. **Smoke tests of publishable packages**, not just the loose executable: install the MSI, run the
   AppImage, install the `.deb`, unpack the `.rpm` and the `.tar.gz`.
6. **Dual-scope MSI.** Copy the structure in section 5.4. The dialog runs before
   `FindRelatedProducts`; use `HKMU` for registration; add `Launch` guards; do not declare
   `ALLUSERS` or `MSIINSTALLPERUSER` when `Scope="perUserOrMachine"`.
7. **License and artwork.** Generate the RTF from the project's legal file and the BMPs from the
   icon on every build. Keep the license page when the license requires it.
8. **Optional signing.** One script with PFX or cloud signing, RFC 3161 timestamp, verification,
   and a "no secrets = warn" mode. Add `-Required` to enforce it for releases. Never print secrets.
9. **Release job.** Download with `merge-multiple`, write a single `SHA256SUMS.txt`, document
   `sha256sum -c`, and include useful links in the notes. For a draft, use `draft: true` and publish
   manually.
10. **Document and test the pipeline itself.** A file like this one, `packaging/README.md`, roadmap
    checkboxes, and tests that read the workflow and `.wxs`. That is what stops the next agent from
    repeating `WIX0094` / `WIX0091`.

### Quick checks before tagging

```bash
# local suite
PYTEST_DEBUG_TEMPROOT="$PWD/build/tmproot" ./.venv311/Scripts/python.exe -m pytest -q

# syntax and metadata
bash -n packaging/build-linux.sh packaging/build-macos.sh
python -c "import xml.etree.ElementTree as ET; ET.parse('packaging/luciotech-service-manager.wxs')"
python -c "import yaml; yaml.safe_load(open('.github/workflows/build.yml', encoding='utf-8'))"

# installer artwork
python packaging/make_installer_art.py --out build/tmp/installer-art

# version and clean tree
cat VERSION && git status --short

# publish
git tag -a vX.Y.Z -m "LucioTech Service Manager X.Y.Z" && git push origin vX.Y.Z
```

### Traps worth memorising

- `Scope="perUserOrMachine"` ⇒ **do not** declare `ALLUSERS` / `MSIINSTALLPERUSER`.
- A custom dialog **cannot** use `WixUIBannerBmp`: declare its own `Binary` in a `Fragment`.
- Choose the scope **before** `FindRelatedProducts`, or the update will install two copies.
- `ALLUSERS=2` for "only for me" breaks detection of the previous copy (VectorCraft finding).
- Wizard BMPs: 24 bits, 493×58 and 493×312; the left side of the banner must stay clear.
- WiX leaves a `.wixpdb` next to the MSI: remove it before uploading artifacts.
- `hdiutil` on shared runners: detach the volume and retry.
- `--include-data-dir` ignores `.py`; use `--include-raw-dir` for migrations.
- If `install-qt-action` runs after `setup-python`, Nuitka may compile with an unsupported Python.
- Move a tag only while **no release exists**; otherwise bump the version.

---

## 9. Verifiable state and links

- Final commit: `b7b3d36` (clean `main`), tag `v0.2.0`.
- Local suite: **755 tests green**.
- Workflow: https://github.com/wachin/LucioTech-Service-Manager/actions/runs/47597568183
- Release: https://github.com/wachin/LucioTech-Service-Manager/releases/tag/v0.2.0
- VectorCraft v0.25.1: https://github.com/storytold/vectorcraft/releases/tag/v0.25.1
- VectorCraft release guide (in its repository): `docs/releasing.md`.
- Local operational detail: `packaging/README.md` and `CHANGELOG.md` §0.2.0.

This report records the state as of 2026-12-06. If formats from section 7 are added, update this
file in the same block: that is how the knowledge stops depending on a conversation or on a
session's memory.
