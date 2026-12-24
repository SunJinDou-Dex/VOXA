# VOXA changelog

## 2.0.0 – December 2026

- More voices: "+" below voice 2 adds voices 3, 4 … – each with its own voice, start and end marker.
  A marked passage may contain passages of other voices.
- New progress bars: one for the current chapter and, for "Narrate several chapters", one for the whole job.
- The log box is gone. The log is written to `voxa.log` in the data folder; notes about missing or
  duplicate markers appear in the message at the end.
- Opening "Further settings" no longer changes the width of the sidebar.
- New providers with an API key: Microsoft Azure, Google Cloud, Google Gemini and Fish Audio, for all
  14 reading languages (⚙ Options → Online providers). "Load my voices" keeps the list after a restart.
- Fixed: "Cancel" had no effect while a chapter was joined and saved, during the second attempt at failed
  sections and during a Piper download.
- Fixed: closing the window ended a running job without asking.
- Fixed: a new output folder was ignored as long as the options window was open.
- Fixed: a chapter pasted over an opened file was saved under the old file name.
- Fixed: a Piper voice was installed even if the download had broken off.
- Fixed: a text starting with `---` and an empty line lost everything up to the next `---`.
- Fixed: "Dr.", "Nr." or "13. Mai" ended a sentence (subtitles, long paragraphs).
- After a lost connection VOXA pauses after 8 failures instead of trying every section first.
- Connection errors with ElevenLabs are tried again; a damaged key is reported clearly.
- Command line: `chapter*.md` works on Windows; files with the same name no longer overwrite each other
  in `--output-dir`; `--format wav` also applies to `-o name` without an extension.
- Preview files in the temporary folder are deleted after 6 hours.
- Errors show a short cause in a window of their own. "Send report …" there and "Report a problem or
  idea …" under ⚙ Options send a report directly to the developer or open a filled-in GitHub post.
- "Narrate several chapters" offers to skip chapters that already have an up-to-date audio file, and
  shows the remaining time. The total bar takes the length of the chapters into account.
- Cost warning and cost calculator for the online providers (⚙ Options → Online providers). Before a job
  that costs money, VOXA shows the approximate price and asks.
- The PC does not go to sleep while VOXA is working.
- The cache no longer grows without limit: above 5 GB the parts that were not used for the longest time
  are deleted automatically. Finished audiobooks are not affected.
- The sign in lines such as "- 10 HP" or "+ 5 Strength" is read instead of being removed as a bullet.

## 1.0.1 – December 2026 (bug fixes and hardening after a code and security review)

### Fixed – text that was not read
- Names in angle brackets such as `<Fireball>` or `<Quest completed>` were deleted as "HTML" and
  never read. Now only real HTML tags are removed (`<br>`, `<span style=…>`, `<b>` …);
  everything else in angle brackets is read. `<br>` now separates words ("one<br>two").
- A number at the start of a paragraph ("3. Mai …", "1984. The year …", "2) …") was removed as a
  list number. Numbers are now kept and read; only the bullets `-`, `*`, `+` are removed.
- Text files saved as UTF-16 (Notepad "Unicode", Word) were read as garbage.
- A pronunciation file saved as ANSI lost its umlauts – the entries never matched.
- Lines wrapped in mid-sentence are now rejoined in every language (before: only if the next
  line started with a–z, ä, ö, ü, ß). List items stay separate paragraphs.

### Fixed – files and settings
- A file name without `.mp3`/`.wav` that contains a dot ("Chapter 1.5", "Kapitel 3. Teil",
  `-o book.v2`) was cut at the dot and could overwrite another file. The file type is now appended.
- "Narrate several chapters" never overwrites existing files any more (numbered instead,
  "Chapter 1 (2).mp3") – before, this only applied with "Save there directly".
- A damaged or hand-edited `settings.json` (wrong types, a list instead of an object …) could
  stop VOXA from starting. Unknown or wrongly typed entries are now ignored, values are limited
  to their valid range.
- If Windows cannot encrypt the ElevenLabs key, it is no longer written to `settings.json` in
  plain text (it has to be entered again instead).
- Headings named like Windows devices ("Con", "Nul", "COM1" …) gave an unusable file name.
- Command line: a missing input file now gives exit code 1; an unexpected error in one file no
  longer stops the remaining files; a missing `--pronunciation` file is reported; `--pause` is
  limited to 10 s.

### Fixed – standstill and waiting
- Specially built or damaged text (very long lines with thousands of unclosed `*`, `_`, `[`,
  `<!--` …) could keep VOXA busy for minutes without any reaction. Text preparation now needs
  well under a second per megabyte in these cases as well.
- Errors that trying again cannot fix (ElevenLabs: wrong key, no credits, unknown voice) are
  reported at once – before, every section was tried first, followed by a 30-second pause.
- After "Cancel" or an error, background requests end at their next pause instead of trying
  for up to several minutes; the command line returns sooner.
- "Clear cache" during a running job made the job fail – it is now refused with a note.
- An error while showing a result could stop progress and log display until the next start.

### Security
- Installer: a first installation into an existing folder no longer deletes anything there
  (before, folders named `_internal`, `Bilder`, `stimmen`, `oberflaeche` in the chosen folder
  were removed – they belonged to old VOXA versions). `_internal` is only replaced when VOXA
  is already installed in that folder. Uninstalling removes only VOXA's own voice files, not a
  whole `voices` folder that may have existed before.
- "Download Piper voice": the name is checked (`de_DE-thorsten-medium`) before it is used for
  a file name and a download address; no half-downloaded file stays behind.
- ElevenLabs: a voice ID can no longer change the address that is called.
- `install.bat`: the pronunciation package for Kokoro is checked by its SHA-256, as in the build.

### Internal
- `tests\test_voxa.py`: regression tests for all of the above (`python tests\test_voxa.py`).

## 1.0.0 – 5 December 2026 (first Windows release)

### New
- Windows build without a Python installation: PyInstaller one-folder build (`pyinstaller.spec`)
  with `Voxa.exe` (window) and `voxa-cli.exe` (command line, self-test).
- Installer with Inno Setup 7 (`installer.iss`): installation without administrator rights,
  Start menu, optional desktop shortcut, uninstall with a question about the personal data,
  fixed AppId for later updates.
- Web installer: the setup contains only the program; the offline voices come as language packs
  (German Piper/Kokoro, English Piper/Kokoro, French, Spanish, Italian, Portuguese, Dutch,
  Polish, Russian, Chinese), downloaded from sunjindou.de during installation, checked with
  SHA-256 and extracted. Choice "Recommended", "All", "Online voices only" or single languages;
  packs already installed are not downloaded again on updates, deselected ones are removed.
  `tools\voice_packs.py` creates the packs (byte-identical for unchanged voices);
  `release.bat /offline` also builds the full installer.
- Installer in the 14 VOXA languages: the language dialog is always shown (Windows language
  preselected), all own texts are translated, the licence page starts with a short summary in
  the chosen language (the English GPL text stays binding). VOXA starts in the language chosen
  in the installer (`tools\installer_texts.py`).
- Note on the Edge voices (unofficial, legal grey area – private, non-commercial use only, at
  your own responsibility): own page in the installer, confirmation every time Edge is selected
  in the program (Cancel = the previous engine stays), once before reading aloud for the first
  time if Edge is only active as the default; label "(unofficial)" in the engine list, note on
  the command line and in README/THIRD-PARTY-NOTICES (14 languages).
- Build scripts `build.bat`, `clean.bat`, `release.bat`; pinned package versions in
  `requirements-build.txt` / `requirements-build-nodeps.txt`.
- Self-test: `voxa-cli.exe --selftest [full]` checks resources, UI, ffmpeg and speech engines;
  result in `selftest.txt`.
- `--version`; version shown in the options window; "Data folder" button (14 languages).
- First start: UI and reading language follow the installer language, otherwise the Windows
  display language (if offered).
- Version information (publisher, version, description) in the EXE files.
- VOXA is licensed under GPL-3.0-or-later (`LICENSE.txt`, licence header in `VOXA.py`,
  shown in `--version` and in the options window).
- Licence collection during the build (`licenses\`), `THIRD-PARTY-NOTICES.txt`, draft `PRIVACY.txt`.
- Contact info@sunjindou.de in README, privacy notes and installer (Windows "Apps").
- `.gitignore`/`.gitattributes` for publishing the source code on GitHub.

### Fixed
- The window was drawn extremely slowly (about 8 s until it appeared and about 3 s for every redraw on
  the test PC): Tk tiles the middle of image-based widgets instead of stretching it, so large cards
  needed tens of thousands of tiny, semi-transparent draws. The design graphics are now opaque
  (pre-composited for page and card backgrounds, folder `ui\<theme>\card`) and have a large middle –
  same look, first draw about 0.2 s, redraw about 55 ms.

### Changed
- Everything in English: documents, code comments, messages, command-line options and
  file/folder names (`voices`, `ui`, `images`, `settings.json`, `pronunciation.txt`,
  `edge_voices.json`, `error.log`, `install.bat`, `start.bat`, `VOICE-LICENSES.md`, `PRIVACY.txt` …).
  Data of earlier versions with German names (`einstellungen.json`, `aussprache.txt`,
  `fehler.log`, folder `stimmen`, Kokoro folder `englisch`, role names in the settings) is
  renamed/converted automatically on the first start – never overwritten or deleted.
- Command line in English: `--language`, `--voice`, `--voice2`, `--output-dir`, `--speed`,
  `--no-srt`, `--selftest [short|full]`, `--voices`, `--download-piper` …
- Central path handling: program resources (lang, ui, voices, images) are looked up next to
  the EXE or next to `VOXA.py`; changing data (settings, cache, logs, dictionary, downloaded
  voices) lives in the build under `%LOCALAPPDATA%\Voxa`. When running from source everything
  stays in the program folder. `VOXA_DATA_DIR` overrides the data folder.
- Voices are searched in two folders (user and bundled); new Piper voices go to the writable
  data folder.
- The ElevenLabs API key is stored encrypted with DPAPI on Windows (old plain-text entries are
  converted on the next save).
- Settings are saved atomically; a damaged file is kept as `settings.json.broken` and logged
  instead of being discarded silently.
- Error log with version and size limit; errors while fetching the Edge voice list are logged;
  bundled voice list for the first start without internet.
- Chinese (Piper/g2pW): the `bert-base-chinese` tokenizer is bundled (`voices\hf-cache`) and
  used offline.
- Window and taskbar icon from `icon.ico`; taskbar ID as a constant.
- Built application: console output goes to `output.log`, no `__pycache__` folders in the
  program folder, `multiprocessing.freeze_support()`.

### Unchanged
- All functions of the user interface and the command line, voices and design.
