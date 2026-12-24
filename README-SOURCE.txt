VOXA – Give Text a Voice (14 languages) – running from source code
==================================================================

Turns text (pasted, or from .txt/.md files) into a spoken narration and
saves it as MP3 or WAV – optionally with subtitles (.srt).

This guide describes running VOXA from the source code (development).
For the finished Windows version with installer see README.txt and
RELEASE-GUIDE.md.


1. INSTALLATION (once, Windows)
-------------------------------
1. Install Python 3.10 or newer: https://www.python.org/downloads/
   Tick "Add python.exe to PATH" in the setup.
2. Put this folder in a permanent place (e.g. E:\Programs\VOXA).
3. Double-click  install.bat
   At the end you are asked whether the offline voices (Piper, Kokoro)
   should be installed too – "Y" for yes. Then: "A" = all 39 free voices
   for 10 languages (approx. 2.4 GB) or "B" = German/English only
   (approx. 250 MB).

Start: double-click  start.bat


2. USING VOXA
-------------
• Paste text or use "Open file …" (txt, md – Obsidian notes work directly).
• Kokoro (offline, German + English): "Thorsten" (German) and 28 English
  voices (US/UK) – clearly more natural than Piper, no internet, no
  throttling as with Edge, freely usable (Apache 2.0). The letter after the
  name (A–F) is the quality grade of the Kokoro author.
  The model is in  voices\kokoro\thorsten  (converted to ONNX, approx.
  330 MB) – please do not delete this folder, it cannot simply be
  downloaded again.
• Language (reading language): 14 languages – the voice lists adapt.
  Edge has voices for all 14 languages. Piper (offline, freely usable)
  exists for German, English, French, Spanish, Italian, Portuguese, Dutch,
  Polish, Russian and Chinese – there is no free Piper voice for Turkish,
  Japanese, Korean and Arabic.
• Voice 1: the normal narrator voice. Dialogue in quotation marks
  („…“, »…«, "…") can get its own dialogue voice.
• Voice 2: reads marked passages with another voice – e.g. system
  messages. "Start" and "End" contain the markers (default: [System] and
  [/System]). Example in the text:
      He opened his eyes. [System] Welcome, Host! [/System]
  Works in mid-paragraph and across several paragraphs, upper/lower case
  does not matter. The markers are not read aloud.
  The tick next to "Voice 2" switches it on or off – off = voice 1 reads
  everything (the markers are still not read).
  The ⓘ next to the fields explains it again.
• Dark mode: switch at the top right.
• Interface language: ⚙ Options → Language. 14 languages; on the first
  start VOXA uses the language chosen in the installer or the Windows
  language. The translations are files in the folder "lang" and can be
  edited with any text editor (en.json serves as the template).
  The sample text in the text box switches with the language as long as it
  is unchanged – your own text is never replaced.
• "▾ More settings" (tempo, pauses, format, subtitles …) can be expanded and
  collapsed with a click. Collapsed, a short summary is shown next to it.
• "⚙ Options" (top right): set the output folder – optionally VOXA saves
  directly there, without asking and without overwriting anything (files
  with the same name get "(2)", "(3)" …). Also: online providers (API key,
  model or region, load your voices), download Piper voices, open the voices folder and
  the voice licences.
• "▶ Preview" reads the first approx. 400 characters (or the selected text).
• "Create & save …" asks for the location and creates the audio file.
• "Narrate several chapters …": choose several files → choose the target
  folder → one MP3 (+ .srt) per chapter. Sorting: chapter 2 before chapter 10.
• "Cancel" stops a running pass.


3. THE SPEECH ENGINES
---------------------
Edge (default)    Very natural Microsoft neural voices, free, needs
                  internet. Unofficial use of the Edge read-aloud service
                  (legal grey area) – private, non-commercial use only.
                  VOXA shows a note every time Edge is selected.
Piper (offline)   Runs completely on your PC, free, a little more
                  "robotic". Only voices that are also freely usable
                  commercially are included – overview, reasons and text
                  blocks for the attribution: VOICE-LICENSES.md.
                  install.bat ("A") or ⚙ Options → "Download Piper voice …"
                  downloads missing free voices (check the licence of any
                  other voice first!).
Kokoro (offline)  See above – German "Thorsten" and 28 English voices.
ElevenLabs        Best quality, needs an API key (elevenlabs.io → Profile →
                  API Keys). Only a paid plan allows commercial use of the
                  audio (e.g. monetized YouTube); the free plan is for
                  non-commercial use with attribution to ElevenLabs only.
                  Key and "Load my voices" under ⚙ Options.
                  Costs depend on the number of characters – the character
                  count is shown at the top right.
Microsoft Azure   Official access to the Microsoft voices. Key and region of a
                  "Speech" resource (portal.azure.com).
Google Cloud      Key with the "Cloud Text-to-Speech API" activated
                  (console.cloud.google.com, billing account required).
Google Gemini     Key from aistudio.google.com. Text in < > and [ ] would be
                  performed as a stage direction, so VOXA sends it without
                  the brackets. The same applies to Fish Audio.
Fish Audio        Key from fish.audio. Many voices were uploaded by other
                  users: check whether you may use them before publishing.
                  Command line: --azure-key, --azure-region, --google-key,
                  --gemini-key, --gemini-model, --fish-key, --fish-model or
                  the variables AZURE_SPEECH_KEY, GOOGLE_TTS_API_KEY,
                  GEMINI_API_KEY, FISH_API_KEY.


4. PRONUNCIATION DICTIONARY (pronunciation.txt)
-----------------------------------------------
For names that are pronounced wrongly – e.g. Chinese names:

    [de] Xiao = Schiau
    [en] Qi = Chee
    Lin Feng = Linn Fong

[de], [en], [fr], [ja] … = applies only to that language, without = to all.
Whole words, upper/lower case matters. The subtitles keep the original
spelling.


5. GOOD TO KNOW
---------------
• Markdown/Obsidian is cleaned up: front matter, [[links|labels]], **bold**,
  #tags, %%comments%%, images and code blocks are not read aloud.
• Pauses: paragraphs (adjustable), longer after headings, even longer at
  scene breaks (***, ---, ~~~).
• "Reuse parts that were already spoken": if you change only one paragraph,
  only that paragraph is spoken again on the next pass (saves time and
  credit with paid providers). The cache is in the folder "cache". Above 5 GB the parts
  unused for the longest time are deleted automatically; "Clear cache" deletes all.
• "Normalise loudness" brings everything to −16 LUFS – suitable for
  YouTube and audiobook platforms.
• The .srt subtitles can be uploaded to YouTube directly or imported into
  video editors (e.g. DaVinci Resolve, Shotcut).
• Settings are saved in settings.json (including the API key – so do not
  pass that file on).
• Error details, if any, are in error.log.
• Files with the German names of earlier versions (einstellungen.json,
  aussprache.txt, fehler.log, folder stimmen) are renamed automatically on
  the first start.
• Appearance: the design follows sunjindou.de (violet black, gold, mint) and
  can be switched to a light paper variant with the "Dark mode" switch.
  Logo, app icon, design graphics and fonts are in the folder "ui". The fonts
  Archivo, Spectral and IBM Plex Mono are under the SIL Open Font License
  (licence texts in ui\fonts); they are loaded for VOXA only, not installed in
  Windows. If the folder is missing, VOXA starts in the plain Windows 11 design.


6. COMMAND LINE (optional)
--------------------------
In the program folder:
  .venv\Scripts\python VOXA.py "Chapter 1.md"
  .venv\Scripts\python VOXA.py Chapter*.md --output-dir Audiobook --language en
  .venv\Scripts\python VOXA.py "Chapter 1.md" --voice2 en-US-AvaNeural --start-marker "[System]" --end-marker "[/System]"
  .venv\Scripts\python VOXA.py --text "Hello there." --language en -o hello.mp3
  .venv\Scripts\python VOXA.py --voices edge
  .venv\Scripts\python VOXA.py --selftest full
  .venv\Scripts\python VOXA.py --help
Without options, the settings last chosen in the user interface apply.
Check the installation without voices:  --engine test  (creates tones
instead of speech).


7. TESTS (for developers)
-------------------------
  .venv\Scripts\python tests\test_voxa.py
checks text preparation, settings, file names and error handling with the
test engine – no internet and no voices needed. Run it after every change
to VOXA.py.
