# VOXA 1.0.0 – review of licences, privacy and publication

**Review date: 4 December 2026 (updated 5 December 2026)** · technical findings, **not legal advice** ·
for the publisher only, not part of the release. Have it checked legally before a publication –
especially a commercial one.

## 1. Summary

| Topic | Finding | Action needed |
|---|---|---|
| Licence of VOXA | **decided (4 Dec 2026): GPL-3.0-or-later**, non-commercial, source code goes to GitHub | publish the source code as soon as the installer is distributed |
| GPL components | piper-tts, phonemizer-fork, eSpeak NG, ffmpeg build: GPL-3.0 | compatible with GPL-3.0 for VOXA (option A) |
| Edge voices | unofficial use of Microsoft's Edge read-aloud service | **risk**; not covered for commercial use – warning implemented |
| Voices | 39 Piper and 29 Kokoro voices with free licences; some CC BY | attribution is included in `THIRD-PARTY-NOTICES.txt` |
| Fonts | OFL 1.1, licence texts included | done |
| Privacy | no data to the publisher; with online voices texts go to Microsoft/ElevenLabs; web installer downloads from sunjindou.de | check and complete the privacy notes (draft) |
| Legal notice | the download site needs a legal notice (§ 5 DDG); sunjindou.de has one | done (contact in README/privacy notes) |
| Logo/app icon | provided by the publisher | confirm the rights yourself (e.g. with AI generation: terms of the tool) |

## 2. Licences of the included components

Source: package metadata of the installed versions (`importlib.metadata`) and PyPI (pypi.org, retrieved 4 Dec 2026).

| Component | Version | Licence | Consequence for distribution |
|---|---|---|---|
| piper-tts | 1.8.0 | GPL-3.0-or-later | copyleft – see below |
| phonemizer-fork | 3.3.2 | GPL-3.0-or-later | copyleft |
| eSpeak NG (in piper and espeakng-loader) | – | GPL-3.0-or-later | copyleft |
| espeakng-loader | 0.2.4 | **no licence information** in the package | clarify with the author (github.com/thewh1teagle/espeakng-loader) |
| ffmpeg (in imageio-ffmpeg) | 9.0.2 gyan.dev essentials | `--enable-gpl --enable-version3` → GPL-3.0 | source code offer for ffmpeg needed |
| edge-tts | 7.3.1 | LGPL-3.0 (PyPI 7.4.2: LGPL-3.0-only AND MIT) | keep it replaceable (it is a module in `_internal`) |
| misaki (fork) | commit 6d252a2e | Apache-2.0 | include licence/notices (done) |
| onnxruntime | 1.32.0 | MIT | include licence (done) |
| transformers, tokenizers, huggingface_hub, safetensors | 5.23 / 0.23 / 2.4 / 0.8 | Apache-2.0 | done |
| numpy | 2.5.5 | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 | done |
| certifi | 2026.10.23 | MPL-2.0 | done |
| sv-ttk | 2.6.1 | MIT | done |
| PyInstaller | 6.22.3 | GPL-2.0 with bootloader exception | the generated programs may use any licence |
| Inno Setup | 7.1.1 | own licence (LICENSE.TXT); "commercial users" are **asked** to buy a licence (from USD 155), according to the author it is not mandatory | see section 8 |

**Decision:** option A – VOXA is licensed under GPL-3.0-or-later (`LICENSE.txt` = official text from
gnu.org, licence header in `VOXA.py`). All other licences (Apache-2.0, MIT, BSD, MPL-2.0, LGPL-3.0, PSF)
are compatible with GPL-3.0.

Obligations for every distribution of the installer:
- Make the source code of VOXA available (GitHub repository; add the link to README.txt).
- Keep the source code of the used versions of the bundled GPL programs (Piper, phonemizer, eSpeak NG,
  ffmpeg) available. Safest way: also put the source archives (PyPI sdists and the ffmpeg 9.0.2 source)
  into the GitHub release as files; links to the original projects are common but require that they
  stay reachable (GPL-3.0 section 6 d).

**Background, GPL-3.0 consequence:** according to the FSF, programs that include GPL libraries and are
distributed must as a whole be under GPL-3.0-compatible terms, with complete source code
("Corresponding Source", GPL-3.0 section 6). Options:

- **A – VOXA under GPL-3.0-or-later:** publish the source code of VOXA (repository or archive next to the
  installer), GPL text as `LICENSE.txt`, source code notice for ffmpeg/eSpeak NG/Piper
  (links to the original sources and – safer – an own copy of the sources).
- **B – own licence:** Piper, phonemizer-fork/eSpeak NG (and therefore Kokoro in its current form) and
  the GPL ffmpeg build would have to be removed or replaced (e.g. an LGPL ffmpeg build with LAME).

Sources: https://pypi.org/project/piper-tts/ · https://github.com/OHF-voice/piper1-gpl ·
https://pypi.org/project/phonemizer-fork/ · https://github.com/rany2/edge-tts/blob/master/LICENSE ·
https://pypi.org/project/espeakng-loader/ · https://www.gyan.dev/ffmpeg/builds/ ·
https://jrsoftware.org/files/is/license.txt · https://pypi.org/project/pyinstaller/

## 3. Voices

- Piper and Kokoro voices: licence of every voice in `VOICE-LICENSES.md` (checked 18 Nov and 4 Dec 2026).
  Non-commercial or unclear voices are not included.
- CC BY voices require attribution – when distributing the models (installer/voice packs) and in
  published audiobooks. The attributions are in `THIRD-PARTY-NOTICES.txt` (section 5).
- Thorsten Kokoro: converted to ONNX by VOXA (a modification) – Apache-2.0 allows this; the change is
  documented.
- Kokoro-82M: training data partly synthetic (according to the model card) – residual risk with the author.

## 4. Online services

- **Microsoft Edge (edge-tts):** uses the read-aloud service that Microsoft operates for the Edge browser.
  There is no public API licence for it. Answers by Microsoft staff in the Microsoft Q&A forum say that
  Microsoft does not confirm commercial usage rights for audio generated via edge-tts and refer to
  Azure AI Speech for commercial use (e.g. https://learn.microsoft.com/en-us/answers/questions/6073502/,
  retrieved 4 Dec 2026 – not a binding legal statement). Microsoft can change or block the service at
  any time.
  **Implemented:** label "unofficial" and the warning "private, non-commercial use only, at your own
  responsibility" – in the installer (own page), in the program (confirmation every time Edge is
  selected and once before reading aloud for the first time), on the command line, in README and
  THIRD-PARTY-NOTICES, in all 14 languages.
  Effect: whoever uses it commercially despite the note recognisably does so at their own risk; the
  publisher has concealed nothing (with free distribution, liability only for intent and gross
  negligence, § 521 BGB; for defects only if fraudulently concealed, § 524 BGB – not legal advice). The
  note does not make the use of the service "permitted": if Microsoft demands that the Edge connection
  be removed, it would have to be removed. For a commercial version: Azure AI Speech.
- **ElevenLabs:** users bring their own key; their terms apply (https://elevenlabs.io/terms-of-use).
  The free plan is non-commercial according to VOICE-LICENSES.md.

## 5. Privacy (GDPR)

Implemented technically:
- No telemetry; the program itself transmits nothing to the publisher.
- Online connections only to Microsoft (Edge), ElevenLabs and Hugging Face (voice download), all TLS.
- **Web installer:** downloads the selected voice packs from sunjindou.de (HTTPS). The web server
  usually logs IP address, time, file and program ID. This is processing by the website operator (or
  the web host as processor) – server log files should be mentioned in the **privacy policy of
  sunjindou.de** (usually already there, please check). `PRIVACY.txt` section 4 d) describes it; to
  avoid it, use the full installer.
- ElevenLabs key encrypted with Windows DPAPI; a key from the environment variable is never saved.
- Personal data kept separately in `%LOCALAPPDATA%\Voxa`; deletion via "Clear cache", the folder
  itself or the question when uninstalling.
- Logs do not grow without limit (size limit).

Open (publisher):
- `PRIVACY.txt` is a **draft**: check controller, contact, transfer to third countries (Microsoft,
  ElevenLabs – USA). Art. 13 GDPR applies to the publisher only if he collects personal data himself
  (e.g. on the download website) – the privacy policy of the website covers that. Source: GDPR,
  https://eur-lex.europa.eu/eli/reg/2016/679/oj

## 6. Legal notice and mandatory information

- § 5 DDG requires name, address and e-mail of the provider for "digital services usually offered for
  remuneration on a business basis" (https://www.gesetze-im-internet.de/ddg/__5.html, retrieved
  4 Dec 2026). This concerns the **download website**; sunjindou.de already has a legal notice.
- The program itself needs no legal notice; recommended and done: publisher and contact in README.txt
  and in the installer (publisher from `APP_PUBLISHER`, contact info@sunjindou.de).
- Terms of use/EULA: usually not needed in addition for free distribution under an open-source licence.
- Warranty/liability: with free distribution, liability in Germany is limited (law of gifts); a complete
  exclusion is not possible – have the wording checked.

## 7. Placeholders to replace before publication

- ~~`APP_PUBLISHER`~~ – done: "SunJinDou" (EXE version info, installer)
- ~~`README.txt`: contact e-mail~~ – done: info@sunjindou.de (also installer and privacy notes)
- ~~`LICENSE.txt`~~ – done: GPL-3.0-or-later
- `README.txt`: add the GitHub link to the source code
- `PRIVACY.txt`: ~~e-mail~~ (done), check third-country transfer (name/address refer to the legal notice
  of the website)
- Logo/app icon: confirm the rights (entered: SunJinDou)

## 8. Inno Setup: commercial licence

Without a licence key the compiler reports "Non-commercial use only". According to the author
(https://jrsoftware.org/inno-setup/purchase, retrieved 4 Dec 2026) a "commercial user" is, among others,
an individual using Inno Setup for profit-oriented work with more than USD 5,000 annual revenue –
donations for freeware count. A purchase is then **requested, but not mandatory**; the Inno Setup licence
itself also allows commercial use (https://jrsoftware.org/files/is/license.txt). Setups created with it
are not marked as "unlicensed". If VOXA is distributed through monetized channels/the website and the
revenue is above the limit, a single-user licence (USD 155) is the fair solution.
**As of 4 Dec 2026: VOXA is not distributed commercially → no licence needed.**

## 9. GitHub limits (for the planned publication)

According to the GitHub documentation (retrieved 4 Dec 2026): files over **100 MB are rejected** in a
repository (https://docs.github.com/en/repositories/creating-and-managing-repositories/repository-limits),
files in a release must be **smaller than 2 GiB**
(https://docs.github.com/en/repositories/releasing-projects-on-github/about-releases).
- Repository: source code and small resources only; the voice models are excluded via `.gitignore`.
- **Implemented:** web installer (program only) + one voice pack per language; every file is below 1 GB
  and therefore also fits into a GitHub release. Only the optional full installer (approx. 3.3 GB) does
  not – offer it via sunjindou.de or leave it out.
- Note: the download address is fixed in the web installer (`VoxaDownloadBase`). If the packs should
  later come from GitHub, change the address and build again.
