# VOXA – release guide (Windows)

As of: 10 December 2026 · version 1.0.1

## Requirements on the build PC

| What | Version | Note |
|---|---|---|
| Windows | 10/11, 64-bit | |
| Python | **3.14.x, 64-bit**, with tkinter | python.org or Python Install Manager (`py -3.14` must work) |
| Internet | for the first build | downloads the packages from `requirements-build*.txt` (approx. 1 GB) |
| Inno Setup | **7.x** | https://jrsoftware.org/isdl.php or `winget install --id JRSoftware.InnoSetup.7 -e` |
| Disk space | approx. 15 GB free | build environment, `dist`/`Release` (3.6 GB), voice packs (3.4 GB), installers |

The project folder must contain: `VOXA.py`, `icon.ico`, `lang\`, `ui\`, `images\`,
`voices\` (including `voices\hf-cache\` for Chinese), `pronunciation.txt`, `edge_voices.json`,
the documents (`README.txt`, `LICENSE.txt`, `THIRD-PARTY-NOTICES.txt`, `CHANGELOG.md`,
`PRIVACY.txt`, `VOICE-LICENSES.md`), `tools\` and the build files.
**Not** part of the release: `settings.json` (may contain the API key), `cache\`,
`error.log`, `.venv\`, `.venv-build\`, `Probe\` – the spec file copies only the folders named above.

## Procedure

1. **Version and publisher** in `VOXA.py` (the only place):
   `APP_VERSION = "1.0.1"`, `APP_PUBLISHER = "…"`. The version information of the EXE files and of
   the installer is taken from there.
2. Update `CHANGELOG.md`.
3. Double-click **`release.bat`** (or `release.bat /nopause` in the command prompt).
   The script
   - creates the isolated build environment `.venv-build\` the first time and installs the
     pinned package versions,
   - builds with PyInstaller into `dist\Voxa\` and checks the result,
   - moves it to `Release\` (= release structure) and runs `voxa-cli.exe --version`,
   - packs the offline voices into language packs with `tools\voice_packs.py`
     (`Installer\VoicePacks\v1\*.zip` + `SHA256SUMS.txt` + `voice_packs.json`) and creates
     `build\voice_packs.iss` (selection page, download entries with SHA-256),
   - creates the installer texts for the 14 languages and the licence pages with
     `tools\installer_texts.py` (`build\installer_texts.iss`, `build\license\*.txt`),
   - creates the **web installer** `Installer\Voxa-<version>-Setup.exe` with Inno Setup
     (approx. 0.2 GB, downloads the selected voices from the website during installation),
   - with `release.bat /offline` also the **full installer**
     `Installer\Voxa-<version>-Setup-Offline.exe` (approx. 3.3 GB, all voices included).
4. **Self-test** of the finished application:
   `Release\voxa-cli.exe --selftest full` → every line "OK" (Edge needs internet).
5. **Test the installer** – preferably on a clean Windows without Python (e.g. Windows Sandbox
   or a virtual machine): choose a setup language, install, start VOXA (it starts in the setup
   language), preview (Edge, Piper, Kokoro), uninstall (check the question about personal data).
6. **Upload the voice packs** – the *contents* of `Installer\VoicePacks\v1\` to the website into
   `/voxa/voices/v1/` (giving `https://sunjindou.de/voxa/voices/v1/voxa-voices-de-piper-v1.zip` etc.).
   Then click one file in the browser (the download must start) and test the web installer once
   with internet. If a file is missing or its SHA-256 does not match, the setup stops with an error
   message before changing anything.
   - Check disk space/traffic at the web host: all packs together approx. 3.4 GB; every user
     downloads approx. 0.9 GB ("Recommended") to 3.4 GB ("All").
   - The packs stay valid as long as the voices do not change – for a pure program update upload
     nothing (the script reports "unchanged", the SHA-256 values stay the same).
     The ZIPs are packed with fixed time stamps: even if they are created again (e.g. after
     `clean.bat`), they are byte-identical for the same voices – comparing `SHA256SUMS.txt` with
     the website is enough.
   - If voices change: set `PACK_VERSION = "v2"` in `tools\voice_packs.py` and `VoxaDownloadBase`
     in `installer.iss` to `…/v2/` – old installers keep downloading from `v1`.
   - Other address: `ISCC /DVoxaDownloadBase=https://…/ installer.iss` or change the default value
     in `installer.iss` (with `/` at the end).
7. Optional: **sign** the EXE files and the setup (code-signing certificate, `signtool sign …`) –
   reduces SmartScreen warnings.
8. Publish: setup file, SHA-256 checksum (`certutil -hashfile Installer\Voxa-1.0.1-Setup.exe SHA256`)
   and the source code (GPL, see `LEGAL-REVIEW.md`).

## Single steps

| Command | Effect | Exit codes |
|---|---|---|
| `build.bat` | build the application only → `dist\Voxa\` | 10 Python missing · 11 venv · 12 wrong Python version · 13 packages · 14 project file missing · 15 PyInstaller · 16/17 result |
| `release.bat` | build + `Release\` + voice packs + installer texts + web installer | also 20 release folder · 21 quick test · 22 voice packs · 23 installer texts · 30 Inno Setup missing · 31 installer error |
| `release.bat /nobuild` | only `Release\` + packs + installer from an existing `dist\Voxa\` | |
| `release.bat /offline` | also the full installer `…-Setup-Offline.exe` | |
| `clean.bat` | removes `build\ dist\ Release\ Installer\ __pycache__\` | |
| `clean.bat /all` | also the build environment `.venv-build\` | |

Quick test build without the 3.3 GB of voices: `set VOXA_NO_VOICES=1` before `build.bat`
(do not use for publications).

## Release structure

```
Release\
├── Voxa.exe                 the program
├── voxa-cli.exe             command line / self-test
├── _internal\               Python runtime and libraries (PyInstaller)
├── images\  lang\  ui\  voices\
├── icon.ico  pronunciation.txt  edge_voices.json
├── README.txt  LICENSE.txt  THIRD-PARTY-NOTICES.txt  CHANGELOG.md  PRIVACY.txt
├── VOICE-LICENSES.md
└── licenses\                licence texts of all Python packages (automatic)
```

Difference from "everything next to Voxa.exe": PyInstaller 6 puts the runtime into `_internal\`;
that is the standard structure of one-folder builds and keeps the program folder tidy.
VOXA finds its resources next to the EXE (`APP_DIR`), Python packages in `_internal` (`sys._MEIPASS`).

## Installer languages

The installer offers the 14 VOXA languages (Inno Setup 7 ships all needed `.isl` files). The
language dialog is always shown, with the Windows display language preselected. The setup writes
the chosen language to `HKCU\Software\SunJinDou\VOXA\Language`; VOXA reads it once on the first
start. Own installer texts (setup types, voice packs, Edge note, uninstall question, licence
summary) are in `tools\installer_texts.py`; language names and the Edge note come from `lang\*.json`.

## Updates

- **Never change** the `AppId` in `installer.iss` – a new setup recognises the old installation by it.
- Personal data is kept separately in `%LOCALAPPDATA%\Voxa` and stays on updates. Files with the
  German names of earlier versions are renamed by VOXA on the first start.
- On updates the setup deletes the old `_internal\` folder (and the German-named folders of
  earlier pre-releases) before copying.

## Updating package versions

Only with a reason (security issue, bug, new Python version). Afterwards:
`clean.bat /all` → `release.bat` → self-test "full" → installer test.

## Source code on GitHub (GPL-3.0)

VOXA is licensed under GPL-3.0-or-later. Whoever passes the installer on must make the source code
available.

- The repository contains: `VOXA.py`, `lang\`, `ui\`, `images\`, `icon.ico`, `pronunciation.txt`,
  `edge_voices.json`, `voices\hf-cache\`, `tools\`, all build files and documents.
  `.gitignore` excludes environments, build output, personal data (`settings.json`!) and the large
  voice models (GitHub rejects files over 100 MB).
- `VOICE-LICENSES.md` describes the voice models (origin and licence); `install.bat` or
  `VOXA.py --download-piper` downloads Piper voices.
- Release files on GitHub must be smaller than 2 GiB: the web installer fits; the voice packs
  (largest: English Piper approx. 0.94 GB) fit individually as well. The full installer
  (approx. 3.3 GB) does not – offer it on your own website only (see `LEGAL-REVIEW.md`, section 9).
- After uploading, add the link to `README.txt` (section 8) and build again.
