VOXA 1.0.1 – Give Text a Voice
===============================

VOXA turns text (pasted, or from .txt/.md files) into a spoken narration and
saves it as MP3 or WAV – optionally with subtitles (.srt).
User interface and reading in 14 languages.

Publisher:  SunJinDou
Website:    https://sunjindou.de (legal notice there)
Contact:    info@sunjindou.de


1. SYSTEM REQUIREMENTS
----------------------
• Windows 10 (version 1809 or newer) or Windows 11, 64-bit (x64).
  Windows on ARM and 32-bit Windows are not supported.
• Disk space: program approx. 0.4 GB, plus the offline voices you choose
  (German + English approx. 0.9 GB, all approx. 3.4 GB) and space for the
  cache and your audiobooks.
• 8 GB RAM recommended (offline voices Kokoro/Piper).
• No Python installation needed – everything is included.
• Internet is needed for installing the offline voices (the setup downloads
  them from sunjindou.de), for the Edge voices, ElevenLabs, updating the Edge
  voice list and downloading further Piper voices.
  Piper and Kokoro voices work completely offline.


2. INSTALLATION
---------------
1. Start Voxa-1.0.1-Setup.exe.
2. Choose the setup language (your Windows language is preselected).
   VOXA later starts in this language; you can change it at any time under
   ⚙ Options.
3. Accept the licence (short summary in your language, followed by the
   legally binding English GPL text) and choose the installation folder
   (default: for the current user in %LOCALAPPDATA%\Programs\Voxa – no
   administrator rights needed).
4. Choose the offline voices:
     Recommended        – German (Piper + Kokoro) and English (Kokoro)
     All                – all 39 Piper voices and both Kokoro packs
     Online voices only – nothing is downloaded (Edge/ElevenLabs only)
     Custom             – select single languages
   The setup downloads the selected packs from
   https://sunjindou.de/voxa/voices/v1/ during installation, checks every
   file with SHA-256 and extracts it. If a download fails, simply start the
   setup again.
5. Read the note on the Edge voices (see below).
6. Optionally create a desktop shortcut.
7. Done – VOXA is in the Start menu.

Without internet: there is also a full setup
(Voxa-1.0.1-Setup-Offline.exe, approx. 3.3 GB) that contains all voices.

Changing the voices later: start the setup again and choose other packs.
Packs that are already installed are not downloaded again; deselected
packs are removed.

Note: the setup is not digitally signed (yet). Windows SmartScreen may
therefore warn on the first start ("More info" → "Run anyway").

Update: simply install the new setup over the old version. Settings,
pronunciation dictionary, cache and downloaded voice packs are kept.

Uninstall: Windows Settings → Apps → Voxa → Uninstall.
You will be asked whether your personal data (see 4.) should be deleted
too. Generated audiobooks are never deleted.


3. USING VOXA
-------------
• Paste text or use "Open file …" (txt, md – Obsidian notes work directly).
• Choose the speech engine and the language:
    Edge        – free Microsoft neural voices, needs internet,
                  UNOFFICIAL – private, non-commercial use only
                  (see "Note on the Edge voices" below)
    Piper       – free, offline (39 free voices, 10 languages)
    Kokoro      – free, offline, very natural (German, English)
    ElevenLabs  – your own API key needed (paid, depending on the plan)
• Voice 1 reads the narration and – optionally separately – dialogue.
  Voice 2 reads text between markers of your choice, e.g.
  [System] … [/System].
• "Preview" reads the first sentences, "Create & save …" the whole text.

Note on the Edge voices
  The Edge voices use the read-aloud service of the Microsoft Edge browser.
  Microsoft has not officially permitted other programs to use it – this is
  a legal grey area, and Microsoft can change or block the service at any
  time. Please use the Edge voices only privately and non-commercially
  (for example not for monetized videos, audiobooks you sell or
  advertising). For commercial purposes: Piper or Kokoro (observe the
  licences in VOICE-LICENSES.md) or a paid service such as ElevenLabs.
  You use the Edge voices at your own responsibility.
  VOXA shows this note during installation, every time you select the Edge
  voices and – if Edge was never selected – before reading aloud for the
  first time.

• "Narrate several chapters …" processes many files one after the other.
• ⚙ Options: interface language, output folder, ElevenLabs key,
  download Piper voices, voice licences, data folder.
• "Dark mode" switch at the top right.


4. WHERE VOXA STORES DATA
-------------------------
Program files (read only):  installation folder, e.g.
                            %LOCALAPPDATA%\Programs\Voxa
Personal data:              %LOCALAPPDATA%\Voxa
    settings.json        settings; an ElevenLabs key is encrypted with
                         Windows (DPAPI) and readable only for your
                         Windows account
    pronunciation.txt    your pronunciation dictionary
    cache\               parts that were already spoken (can grow large;
                         "Clear cache" in VOXA)
    voices\              Piper voices you downloaded yourself
    error.log            error details for troubleshooting
⚙ Options → "Data folder" opens this folder.
Files of earlier VOXA versions with German names (einstellungen.json,
aussprache.txt, …) are renamed automatically on the first start.


5. PRIVACY IN SHORT
-------------------
VOXA itself sends no data to the publisher and contains no usage
statistics. With the online voices, your text is sent to the respective
provider for speech output:
  Edge voices → Microsoft;  ElevenLabs → ElevenLabs (key and text).
Piper and Kokoro work locally. During installation the web installer
downloads the selected voice packs from sunjindou.de. Details: PRIVACY.txt.


6. TROUBLESHOOTING
------------------
• Self-test (program folder, command prompt):
      voxa-cli.exe --selftest          resources, UI, ffmpeg, voices
      voxa-cli.exe --selftest full     also English, Chinese, Edge
  The result is also saved in %LOCALAPPDATA%\Voxa\selftest.txt
• "Edge voice list not available" / Edge errors: check the internet
  connection or use Piper/Kokoro (offline).
• Error details are in %LOCALAPPDATA%\Voxa\error.log.


7. COMMAND LINE
---------------
    voxa-cli.exe "Chapter 1.md"
    voxa-cli.exe Chapter*.md --output-dir Audiobook --language en
    voxa-cli.exe --text "Hello." --language en -o hello.mp3
    voxa-cli.exe --voices edge
    voxa-cli.exe --help
Without options, the settings last chosen in the user interface apply.
With --engine edge, VOXA prints the note on the Edge voices.


8. LICENCE AND SOURCE CODE
--------------------------
VOXA is free software under the GNU General Public License, version 3 or
(at your option) any later version (GPL-3.0-or-later). You may use, share
and change VOXA – passed-on copies again under the GPL and with source
code. VOXA comes without any warranty.
Source code: https://sunjindou.de/programme.html (voxa-1.0.1-source.zip)

LICENSE.txt               full licence text (GPL-3.0)
THIRD-PARTY-NOTICES.txt   included components, fonts, voices, services
VOICE-LICENSES.md         licence and attribution of every voice – observe
                          it when publishing audiobooks!
PRIVACY.txt               privacy notes
licenses\                 licence texts of the included libraries
