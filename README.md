<p align="center">
  <img src="docs/voxa-mark.png" alt="VOXA logo" width="150">
</p>

<h1 align="center">VOXA</h1>

<p align="center">
  <b>Give Text a Voice.</b><br>
  Turn any text into a narrated audio file – with subtitles, on your own PC.
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Windows-10%20%7C%2011%20(x64)-4f8cff" alt="Windows 10 and 11, 64-bit">
  <img src="https://img.shields.io/badge/languages-14-8b5cf6" alt="14 languages">
  <img src="https://img.shields.io/badge/offline%20voices-included-2fbf9f" alt="Offline voices included">
  <img src="https://img.shields.io/badge/license-GPL--3.0--or--later-d4a24c" alt="License: GPL-3.0-or-later">
</p>

<p align="center">
  <a href="https://sunjindou.de/programme.html"><b>⬇ Download for Windows</b></a>
  &nbsp;·&nbsp; <a href="#how-it-works">How it works</a>
  &nbsp;·&nbsp; <a href="#the-voices">The voices</a>
  &nbsp;·&nbsp; <a href="#run-from-source">Run from source</a>
</p>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/screenshot-dark.png">
    <img src="docs/screenshot-light.png" alt="The VOXA window: text on the left, voice settings on the right" width="860">
  </picture>
</p>

## What is VOXA?

VOXA reads your text aloud and saves the result as **MP3 or WAV**, with a matching **subtitle file (.srt)** if you want one.

It is made for long texts: chapters of a novel, web novels, scripts, articles. You paste the text or open a file, pick a voice and press one button. No account, no subscription, no Python needed.

## New in version 2.0

- **As many voices as you like** in one text, each with its own start and end marker.
- **Four more online providers** with your own key: Microsoft Azure, Google Cloud, Google Gemini and Fish Audio.
- **New progress bars** for the chapter and the whole job, with the remaining time.
- **Skip finished chapters** when you narrate many files. The PC stays awake while VOXA works.
- **Cost calculator** for the online providers. Before a job that costs money, VOXA shows the approximate price and asks.
- **The cache cleans itself up** and no longer grows beyond about 5 GB.
- **Short error messages** and a button to report a problem or an idea, directly from the program.
- Many bug fixes. The full list is in the [changelog](CHANGELOG.md).

## How it works

| 1. Add your text | 2. Pick a voice | 3. Create & save |
|---|---|---|
| Paste it, or open a `.txt` or `.md` file. Obsidian notes work directly. | Choose the speech engine, the language and the voice. "Preview" reads the first sentences. | VOXA narrates the whole text and saves the audio file and the subtitles. |

## What it can do

- 🎙 **Several voices in one text.** A narrator, a separate voice for dialogue in quotation marks, and as many more voices as you like for marked passages such as system messages or characters.
- 🔌 **Works without internet.** The Piper and Kokoro voices run completely on your PC.
- 🌍 **14 languages** for the interface and for reading: English, German, French, Spanish, Italian, Portuguese, Dutch, Polish, Russian, Turkish, Chinese, Japanese, Korean, Arabic.
- 📚 **Many chapters at once.** "Narrate several chapters" works through many files, skips chapters that are already done and shows the remaining time.
- 📝 **Understands Markdown.** Headings, links, bold text and comments are cleaned up, not read out as symbols.
- 🗣 **Your own pronunciation.** A simple list (`Gu Tian = Goo Tyen`) fixes names the voice gets wrong.
- 💬 **Subtitles included.** The `.srt` file matches the audio – ready for a video.
- ♻ **Fast second run.** Passages that were already spoken are reused, so a small change does not mean starting over. The cache cleans itself up and stays at about 5 GB.
- 🌗 **Dark and light design.**
- ⌨ **Command line** (`voxa-cli.exe`) for scripts and automation.

### Two voices in one text

Put markers around the text that the second voice should read. The markers are not read aloud, and you can choose your own.

```text
Gu Tian opened his eyes. "Where are we?" he asked quietly.

[System] Level 5 reached. New skill: <Starfire Palm> [/System]

He looked at his hands. Something had changed.
```

- **Voice 1** reads the narration.
- The **dialogue voice** (optional) reads everything in quotation marks.
- **Voice 2** reads the part between `[System]` and `[/System]`.
- **"+"** adds more voices, each with its own start and end marker.

## The voices

| Engine | Internet | Cost | Languages | Good to know |
|---|---|---|---|---|
| **Kokoro** | not needed | free | German, English | Very natural. 1 German and 28 English voices. |
| **Piper** | not needed | free | 10 languages | 39 voices. Faster than Kokoro. |
| **Edge** | needed | free | all 14 | Microsoft's neural voices. **Unofficial – private use only** (see below). |
| **ElevenLabs** | needed | paid | depends on the model | Uses your own ElevenLabs API key. |
| **Microsoft Azure** | needed | monthly free quota, then paid | all 14 | The official access to the Microsoft voices. Needs a key and a region. |
| **Google Cloud** | needed | monthly free quota, then paid | all 14 | Chirp 3 HD, WaveNet and more. Google requires a billing account. |
| **Google Gemini** | needed | free tier, then paid | all 14 | 30 voices. With a free key Google may use your texts to improve its products. |
| **Fish Audio** | needed | paid, test models free | all 14 | Many voices uploaded by users: check whether you may use a voice before publishing. |

Piper covers German, English, French, Spanish, Italian, Portuguese, Dutch, Polish, Russian and Chinese. The licence of every offline voice is listed in [VOICE-LICENSES.md](VOICE-LICENSES.md) – please check it before you use a voice commercially.

> [!IMPORTANT]
> **About the Edge voices:** they use the read-aloud service of the Microsoft Edge browser. Microsoft has not officially permitted other programs to use it. This is a legal grey area, and Microsoft can change or block the service at any time. Use the Edge voices **only privately and non-commercially** – not for monetized videos, audiobooks you sell or advertising. For commercial work, use Piper, Kokoro or a paid service such as ElevenLabs. VOXA shows this note in the installer and every time you select the Edge voices.

## Download and install

**[Download the installer from sunjindou.de](https://sunjindou.de/programme.html)**

1. Start the setup and choose your language.
2. Choose the offline voices you want. The setup downloads only those packs and checks every file.
3. Done – VOXA is in the Start menu.

No administrator rights are needed. To add or remove voices later, simply start the setup again.

> [!NOTE]
> The setup is not digitally signed yet. Windows SmartScreen may warn on the first start: click "More info", then "Run anyway".

**System requirements**

- Windows 10 (version 1809 or newer) or Windows 11, 64-bit. Tested on Windows 11.
- About 0.4 GB for the program, plus the voices you choose (German + English about 0.9 GB, all voices about 3.4 GB).
- 8 GB RAM recommended for the offline voices.

## Command line

```bat
voxa-cli.exe "Chapter 1.md"
voxa-cli.exe Chapter*.md --output-dir Audiobook --language en
voxa-cli.exe --text "Hello there." --language en -o hello.mp3
voxa-cli.exe --voices edge
voxa-cli.exe --help
```

Without options, VOXA uses the settings you last chose in the window.

## Privacy

VOXA collects no usage statistics. It sends data to the publisher only if you click "Send" in the window "Report a problem or idea".

- **Piper and Kokoro** work locally. Your text never leaves your PC.
- **Edge** sends the text to Microsoft, **ElevenLabs, Microsoft Azure, Google Cloud, Google Gemini and Fish Audio** receive the text and your key when you select them – that is how these services speak it.
- API keys are stored encrypted for your Windows account.

Details: [PRIVACY.txt](PRIVACY.txt).

## Run from source

You need Windows and Python 3.10 or newer.

1. Download or clone this repository.
2. Double-click `install.bat`. It creates the environment and offers to download the Piper voices.
3. Double-click `start.bat`.

The Kokoro voices are separate packs: download `voxa-voices-de-kokoro-v1.zip` and `voxa-voices-en-kokoro-v1.zip` from `https://sunjindou.de/voxa/voices/v1/` and unzip them into the `voices` folder.

More in [README-SOURCE.txt](README-SOURCE.txt). To build the installer yourself, see [RELEASE-GUIDE.md](RELEASE-GUIDE.md).

After a change to `VOXA.py`, run the tests:

```bat
.venv\Scripts\python tests\test_voxa.py
```

## Licence

VOXA is free software under the **GNU General Public License, version 3 or later** ([LICENSE.txt](LICENSE.txt)). You may use, share and change it; copies you pass on stay under the GPL and come with the source code. VOXA comes without any warranty.

The bundled libraries and voices have their own licences: [THIRD-PARTY-NOTICES.txt](THIRD-PARTY-NOTICES.txt), [VOICE-LICENSES.md](VOICE-LICENSES.md).

## Contact

Made by **SunJinDou** · [sunjindou.de](https://sunjindou.de) · info@sunjindou.de

Found a bug or have an idea? Use "Report a problem or idea" under ⚙ Options in VOXA, open an issue or write an e-mail.
