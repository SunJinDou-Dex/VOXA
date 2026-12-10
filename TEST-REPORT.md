# VOXA – test report (1.0.0 release preparation, 1.0.1 deep check)

Date: 4–5 December 2026 · build PC: Windows 11 Pro (10.0.26300), x64, Python 3.14.5 · PyInstaller 6.22.3 ·
Inno Setup 7.1.1

## Supported systems (defined)

- Windows 10 from version 1809 (build 17763) and Windows 11, **x64 only** (`MinVersion=10.0.17763`,
  `ArchitecturesAllowed=x64compatible`). ARM64 and 32-bit: not supported, not tested.
- Tested **only on Windows 11 Pro x64** (build PC). Windows 10 is not tested.
- Internet needed for: installing the offline voices (web installer), Edge voices, fetching the Edge
  voice list, ElevenLabs, downloading Piper voices.

## Version 1.0.1 – deep check and hardening (10 Dec 2026)

Method: static analysis (ruff bug/security rules, bandit), two independent code reviews (logic,
security), every reported finding reproduced with a test before it was changed, fuzzing of the text
preparation (pathological inputs up to 1 MB, 400 random texts, all marker combinations), comparison
old/new on 3,000 texts. Changes: see `CHANGELOG.md`.
Web installer `Installer\Voxa-1.0.1-Setup.exe`, 170,865,858 bytes,
SHA-256 `6ECECB45CA2B1A26990CCD8FAC73714F8858DC124E7E4E1CF34A87CF242B9133` (not published yet).

| Check | Result |
|---|---|
| `tests\test_voxa.py` (16 tests) on the build PC, Python 3.14.5, and on Linux | OK – all passed |
| The tests against the published 1.0.0 (first version of the test file) | 14 of 16 failed – as expected, they reproduce the defects |
| Text preparation, 1 MB worst-case inputs (unclosed `*`, `_`, `[`, `<!--`, long dot runs …) | OK – 0.04–3.8 s (1.0.0: more than 100 s for 200 KB) |
| Old/new comparison on a realistic chapter | Only difference: list numbers are now read |
| Windows key protection (DPAPI): save, load, simulated failure | OK – never plain text in `settings.json` |
| Real engines (source): chapter with `<names>`, "3. Mai", voice-2 markers – Piper, Kokoro, Edge | OK – names read and in the subtitles |
| Piper with a section that has no sound ("①") | OK – silence, job continues (1.0.0: job failed) |
| Edge with a section the voice cannot speak ("①", "道" with a German voice) | Fails after about 2 min with a message that now names the section – not changed (cannot be told apart from throttling) |
| GUI under a virtual display: start with damaged settings, failing callback, "Clear cache" during a job, pause field "inf", cancel | OK |
| Build with `release.bat`, self-test "full" of the built program | OK – Piper de/en/zh, Kokoro de/en, Edge de/en |
| Installer into an existing folder with foreign `Bilder`, `_internal`, `stimmen`, `oberflaeche`, `voices`, `aussprache.txt` | OK – nothing deleted (script `Probe\deepcheck\install_test.ps1`) |
| Installed program: self-test, narration of a UTF-16 file to "Kapitel 3. Teil", exit code 1 for a missing file, window start | OK – window after 0.5 s, no `error.log` |
| Update install with the French pack from sunjindou.de | OK – 24 s, voice speaks, old runtime replaced, foreign folders kept |
| Uninstall | OK – program, voice pack, Start menu entry and registry key removed; foreign files kept |

Not changed, known: Piper downloads are protected by HTTPS only (no fixed checksums); `install.bat`
installs the newest package versions (the build uses pinned ones); the stored ElevenLabs key can be
read by other programs of the same Windows user (limit of DPAPI); installation "for all users" is
still untested; an existing `.srt` is overwritten together with its audio file.

## Clean Windows: Windows Sandbox (5 Dec 2026, published web installer)

Fresh Windows 11 Enterprise 10.0.26100 in Windows Sandbox, no Python, script `Probe\sandbox-test\test.ps1`.

| Check | Result |
|---|---|
| Web installer, type "Recommended", download of 3 packs from sunjindou.de | OK – exit code 0, 105 s |
| Start menu entry, voice packs `de-kokoro`, `de-piper`, `en-kokoro` | OK |
| Self-test "full" | OK – Piper de, Kokoro de/en, Edge de/en, UI and fonts |
| Window start | OK – 1.0 s, German (installer language), closes with exit code 0, no `error.log` |
| Silent uninstall | OK – program folder removed |

## Build 6 – slow window fixed (5 Dec 2026)

Cause: Tk tiles the middle of image-based widgets; the sprites had a middle of only a few pixels and were
semi-transparent, so every redraw needed tens of thousands of slow draws. Fix: opaque sprites with a large
middle (page and card variants).

| Measurement on the build PC (1280×840 window) | before | after |
|---|---|---|
| first draw of the window (source mode) | 7.9 s | 0.23 s |
| redraw after a size change | approx. 3,000 ms | approx. 55 ms |
| built `Voxa.exe`: start until the window is there | not measured | 0.8 s |

Also checked: look unchanged (dark, light, options window – Linux/Xvfb images); `release.bat /offline` ran
completely without manual steps; voice packs byte-identical to the uploaded ones (`SHA256SUMS.txt` equal);
`Voxa.exe` starts and closes with exit code 0. Not repeated for this build: self-test and installer tests.

SHA-256 (build 6):
- `Installer\Voxa-1.0.0-Setup.exe` (rebuilt with the source-code link in README; **published** at
  https://sunjindou.de/programme.html, download checked against this value):
  `40436ABC58CBE38F5B9CD15B4AC95ED35AC7E91D7B3A8DFE8EA1659E3DD0E87D`
- `Installer\Voxa-1.0.0-Setup-Offline.exe` (not published; still contains the README without the link): `21C2CF2968528562ECF587B030192025CB586E938BF0BDE4041BE9F5A3A1D5BB`

## Build 5 – everything in English, installer in 14 languages (5 Dec 2026)

| Check | Result |
|---|---|
| `py_compile`, ruff F/E9 of `VOXA.py`; scan for remaining German comments/messages | OK (German left only as data: stop words for language detection, German test sentence, regular expressions with umlauts) |
| Language files: same keys as `TEXTS_EN` (14 languages), file names in the texts updated | OK |
| Source mode on the PC: renaming of the old data (`einstellungen.json` → `settings.json`, `fehler.log` → `error.log`, `edge_stimmen.json`), conversion of the role names (`erzaehler/spezial` → `narrator/special`) and of the Kokoro folder (`englisch` → `english`) in the settings | OK (first attempt found a bug in the role mapping – fixed and checked again) |
| Self-test source mode (`VOXA.py --selftest`) | OK – all points |
| `release.bat /offline` (build, release folder, voice packs) | OK up to the voice packs; **bug found:** `"%ROOT%"` with a trailing backslash broke the call of `installer_texts.py` – fixed (`"%ROOT%."`), remaining steps run by hand |
| Built application: data folder `%LOCALAPPDATA%\Voxa` renamed automatically (`settings.json`, `edge_voices.json`, `output.log`) | OK |
| Self-test "full" of the built application | OK – Piper (de, en, zh), Kokoro (de, en), Edge (de, en), UI with design `voxa_dark` |
| EXE version info | OK – "Voxa – Give Text a Voice", SunJinDou, English (US) |
| Voice packs with the new names (`voxa-voices-<id>-v1.zip`, marker `voices\.packs\`) | OK – 12 packs, 3.42 GB |
| Web installer and full installer (ISCC 7.1.1) | OK, no warnings |
| Setup wizard walked through automatically (images of the setup windows only, cancelled before installing) – German and English | OK – install mode, language dialog (Windows language preselected), licence page with summary in the chosen language + English GPL, voice selection, Edge note page, tasks, ready page |
| Web installer (test address 127.0.0.1) silently with `/LANG=fr`, German Piper + Chinese | OK – 2 downloads, extracted to `voices\`, registry `HKCU\Software\SunJinDou\VOXA\Language = fr` |
| First start after this installation (empty data folder) | OK – VOXA uses French (command-line note and engine names in French) |
| Web installer test build, type "Recommended" (build 4 voice packs) | OK – 3 downloads, self-test OK |
| Silent uninstall | OK – program folder, voices and registry key removed |
| Voice packs uploaded to `https://sunjindou.de/voxa/voices/v1/` (WinSCP, saved session; script `E:\Privat Vault\Webseite\_voxa_upload.txt`) | OK – 12 packs + `SHA256SUMS.txt`, all 12 reachable via HTTPS with the correct size |
| **Real web installer from the internet** (`Voxa-1.0.0-Setup.exe`, French pack 63 MB) | OK – downloaded from sunjindou.de in approx. 8 s, SHA-256 accepted, extracted; French Piper voice reads (MP3 created); uninstall clean |

SHA-256 (build 5):
- `Installer\Voxa-1.0.0-Setup.exe` (web installer, 162.9 MB, https://sunjindou.de/voxa/voices/v1/):
  `FC7AC9D7DB26AF0A1C21C5568456BDF0E995AC59BDCA7DDE9B7609E83ABA6EBF`
- `Installer\Voxa-1.0.0-Setup-Offline.exe` (3.29 GB, not installed again):
  `76045E111D5BFA24A26D4E9939CA9E8F4A045A993A569964761DFB88FED906E2`
- voice packs: `Installer\VoicePacks\v1\SHA256SUMS.txt`

## Earlier builds (4 Dec 2026)

| Check | Result |
|---|---|
| UI from source (Linux/Xvfb: light, dark, options, 14 languages, language switch with mouse wheel) | OK |
| Build `build.bat` (isolated environment `.venv-build`, pinned versions) | OK |
| Start `Voxa.exe` (window responds, closing with exit code 0); image of the running window | OK |
| First start: language = Windows language | OK |
| Start without Python in PATH (PYTHONHOME/PYTHONPATH removed) | OK |
| Silent installation (user, no admin rights): files, Start menu, uninstall entry "Voxa 1.0.0 / SunJinDou" | OK |
| Web installer (local test server): download + SHA-256 + extraction; update without downloading again; deselected languages removed; manipulated pack → setup stops **before** any change (exit code 7); "Online voices only"; uninstall | OK |
| Edge note: logic (Linux/Xvfb, dialog simulated), real Windows dialog window, command-line note | OK |
| Inno Setup `[CustomMessages]` order (default, then language prefix) checked with a test script | OK – later entries win |

## Not tested / open

- **Windows 10**: not tested (clean Windows 11 tested in Windows Sandbox, see above).
- Installation "for all users" (administrator mode, Program Files) not tested.
- Interactive uninstall with the question "delete personal data?" not clicked through (silent
  uninstall skips it on purpose).
- In the program: the Edge dialog was tested with the same call, but not clicked in the running VOXA
  window.
- Setup languages other than German, English and French: compiled and texts generated, wizard not
  opened in every language (Arabic right-to-left not checked visually).
- ElevenLabs not tested (no key in the test); DPAPI encryption checked only via the code.
- **Code signing** missing → SmartScreen warning to be expected.
- Legal points: see `LEGAL-REVIEW.md` (open: GitHub link, source of the GPL components, Edge use).
