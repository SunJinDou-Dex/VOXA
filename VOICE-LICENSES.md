# Voice licences (VOXA)

As of 18 November 2026 – checked against the model cards (MODEL_CARD) of all Piper voices for the 14 reading languages of VOXA and against the licences of the original recordings. Not legal advice; licences can change.

## What was checked

A voice only counts as **freely usable – also for monetized YouTube videos** if both are free:

1. the **recordings** it was trained on, and
2. the **base model** it was fine-tuned from.

Many Piper voices were fine-tuned from "lessac" (licence: non-commercial only) or "ryan" (CC BY-NC-SA) – even if their own recordings are free. Whether such voices may be used commercially is unclear. They are therefore **not** included.

## Included voices

### German

| Voice | File | Licence | Attribution |
|---|---|---|---|
| Thorsten (m) | de_DE-thorsten-medium | CC0 (Thorsten-Voice); base model CC0 | not needed |
| Kerstin (f) | de_DE-kerstin-medium | CC0; base model from Hi-Fi TTS (CC BY 4.0) | recommended |
| Ramona (f, basic quality) | de_DE-ramona-low | M-AILABS (BSD-style, commercial use allowed) | recommended |
| Eva K. (f, very basic quality) | de_DE-eva_k-x_low | M-AILABS (BSD-style, commercial use allowed) | recommended |

### English

| Voice | File | Licence | Attribution |
|---|---|---|---|
| Cori (f, UK) | en_GB-cori-high | public domain (LibriVox) | not needed |
| Alba (f, Scotland) | en_GB-alba-medium | CC BY 4.0 (Univ. of Edinburgh); base model Hi-Fi TTS (CC BY 4.0) | **required** |
| Jenny (f, UK) | en_GB-jenny_dioco-medium | Jenny licence (commercial use allowed); base model Hi-Fi TTS (CC BY 4.0) | recommended |
| Bryce (m, US) | en_US-bryce-medium | public domain | not needed |
| John (m, US) | en_US-john-medium | public domain (LibriVox) | not needed |
| Norman (m, US) | en_US-norman-medium | public domain (LibriVox) | not needed |
| Kristin (f, US) | en_US-kristin-medium | public domain (LibriVox) | not needed |
| LJ Speech (f, US) | en_US-ljspeech-high | public domain | not needed |
| Joe (m, US) | en_US-joe-medium | CC0; base model CC0 | not needed |
| Mike (m, US) | en_US-mike-medium | CC0; base model CC0 | not needed |
| Kathleen (f, US) | en_US-kathleen-medium | CC0; base model Hi-Fi TTS (CC BY 4.0) | recommended |
| LibriTTS (904 speakers) | en_US-libritts-high | CC BY 4.0 (LibriTTS) | **required** |

For LibriTTS the program shows the first 20 speakers. Others can be typed into the voice field: `en_US-libritts-high#<number>` (the numbers are in `voices/en_US-libritts-high.onnx.json` under `speaker_id_map`).

### Kokoro (separate engine, German)

| Voice | Folder | Licence | Attribution |
|---|---|---|---|
| Thorsten (m) | voices/kokoro/thorsten | model Apache 2.0 (Thorsten-Voice/Kokoro, fine-tuned from hexgrad/Kokoro-82M, Apache 2.0); recordings Thorsten-Voice dataset CC0 | recommended |

Thorsten Müller expressly allows the use of his voice, also commercially. The model was converted from PyTorch to ONNX on 22 November 2026 (Kokoro export function `KModelForONNX`) and checked against the original (same length, correlation 0.99). Pronunciation: misaki (fork semidark, commit 6d252a2e) with espeak-ng.

Text block: `Voice: Thorsten-Voice (Thorsten Müller), Kokoro model by Thorsten-Voice, Apache 2.0.`

### Kokoro English (28 voices, folder voices/kokoro/english)

| Voices | Licence | Attribution |
|---|---|---|
| US female: Heart, Bella, Nicole, Aoede, Kore, Sarah, Alloy, Nova, Sky, Jessica, River · US male: Fenrir, Michael, Puck, Echo, Eric, Liam, Onyx, Santa, Adam · UK female: Emma, Isabella, Alice, Lily · UK male: Fable, George, Lewis, Daniel | Apache 2.0 (hexgrad/Kokoro-82M v1.0; ONNX version onnx-community/Kokoro-82M-v1.0-ONNX) | recommended |

According to the model card (as of 4 December 2026) expressly released for any use, also commercially. Training data according to the author: public-domain recordings, freely licensed recordings (including SIWIS CC BY 4.0, Koniwa CC BY 3.0) and synthetic speech from large commercial providers. The letters A–F in the voice list are the quality grades of the Kokoro author (A = best). Pronunciation via espeak-ng (en-us or en-gb).

Not included: the 9 Kyutai/Pocket TTS voices from offlinetts.com – Pocket TTS would need PyTorch, and the voices have mixed licences (partly non-commercial only).

Text block: `Voice: Kokoro-82M (hexgrad), Apache 2.0.`

### French

| Voice | File | Licence | Attribution |
|---|---|---|---|
| Siwis (f) | fr_FR-siwis-medium | CC BY 4.0 (SIWIS, Univ. of Edinburgh); base model Hi-Fi TTS (CC BY 4.0) | **required** |

### Spanish

| Voice | File | Licence | Attribution |
|---|---|---|---|
| Dave (m) | es_ES-davefx-medium | CC0 (OHF-Voice); base model rdh (CC0) | not needed |
| Sharvard (speakers M and F) | es_ES-sharvard-medium | CC BY 3.0 (Sharvard Corpus, Univ. of Edinburgh); base model Hi-Fi TTS (CC BY 4.0) | **required** |
| Ald (m, Mexico) | es_MX-ald-medium | Unlicense (public domain); base model rdh (CC0) | not needed |
| Carl (m, very basic quality) | es_ES-carlfm-x_low | public domain, trained from scratch | not needed |

### Italian

| Voice | File | Licence | Attribution |
|---|---|---|---|
| Paola (f) | it_IT-paola-medium | CC0 (OHF-Voice); base model Hi-Fi TTS (CC BY 4.0) | recommended |
| Serena (f) | it_IT-serena-high | CC BY 4.0 (synthetic dataset, created with Qwen3-TTS, Apache 2.0); trained from scratch | **required** |
| Riccardo (m, very basic quality) | it_IT-riccardo-x_low | M-AILABS (BSD-style, commercial use allowed) | recommended |

### Portuguese

| Voice | File | Licence | Attribution |
|---|---|---|---|
| Tugão (Portugal) | pt_PT-tugão-medium | CC0 (OHF-Voice); base model Hi-Fi TTS (CC BY 4.0) | recommended |
| Cadu (m, Brazil) | pt_BR-cadu-medium | CC0 (OHF-Voice); base model rdh (CC0) | not needed |
| Faber (m, Brazil) | pt_BR-faber-medium | CC0 (OHF-Voice); base model Hi-Fi TTS (CC BY 4.0) | recommended |
| Jeff (m, Brazil) | pt_BR-jeff-medium | CC0 (OHF-Voice); base model rdh (CC0) | not needed |

### Dutch

| Voice | File | Licence | Attribution |
|---|---|---|---|
| Pim (m) | nl_NL-pim-medium | CC0 (OHF-Voice); base model rdh (CC0) | not needed |
| Ronnie (m) | nl_NL-ronnie-medium | CC0 (OHF-Voice); base model rdh (CC0) | not needed |
| Alex (m) | nl_NL-alex-medium | CC0 (OHF-Voice); base model rdh (CC0) | not needed |
| Nathalie (f, Belgium) | nl_BE-nathalie-medium | CC0 (OHF-Voice); base model Hi-Fi TTS (CC BY 4.0) | recommended |
| RDH (m, Belgium) | nl_BE-rdh-medium | CC0, trained from scratch | not needed |
| Flemish Guy (m, Belgium) | nl_BE-flemishguy-medium | CC0 (OHF-Voice); base model rdh (CC0) | not needed |

### Polish

| Voice | File | Licence | Attribution |
|---|---|---|---|
| Darkman (m) | pl_PL-darkman-medium | CC0 (OHF-Voice); base model rdh (CC0) | not needed |
| Gosia (f) | pl_PL-gosia-medium | CC0 (OHF-Voice); base model Hi-Fi TTS (CC BY 4.0) | recommended |

### Russian

| Voice | File | Licence | Attribution |
|---|---|---|---|
| Denis (m) | ru_RU-denis-medium | CC0 (OHF-Voice); base model rdh (CC0) | not needed |
| Dmitri (m) | ru_RU-dmitri-medium | CC0 (OHF-Voice); base model Hi-Fi TTS (CC BY 4.0) | recommended |

### Chinese

| Voice | File | Licence | Attribution |
|---|---|---|---|
| Chaowen 超文 (m) | zh_CN-chaowen-medium | CC0 (OHF-Voice); base model Hi-Fi TTS (CC BY 4.0) | recommended |

Chinese also needs the packages unicode-rbnf, sentence-stream, transformers and g2pW (without torch). The Windows version (installer) contains everything, including the g2pW pronunciation model and the bert-base-chinese tokenizer (Apache 2.0, folder voices/hf-cache). When running from source, install.bat sets up the packages.

### Turkish, Japanese, Korean, Arabic

No freely usable Piper voice available (see below) – use Edge or ElevenLabs for these languages.

Note on m/f: for the OHF-Voice voices the gender is not stated in the model card. The details in the program come from a measurement of the voice pitch plus the name; for "Tugão" both were ambiguous, so nothing is shown there.

## Text blocks for the YouTube description

Only use the lines of the voices that appear in the video:

- General: `Speech output: Piper TTS (offline).`
- Kerstin, Kathleen, Jenny, Alba (base model): `Base model trained on the Hi-Fi Multi-Speaker English TTS Dataset (NVIDIA), CC BY 4.0.`
- LibriTTS: `Voice "en_US-libritts", trained on LibriTTS (Zen et al., 2019), CC BY 4.0.`
- Alba: `Voice "Alba", recordings: University of Edinburgh, CC BY 4.0.`
- Jenny: `Voice "Jenny (Dioco)".`
- Ramona / Eva K. / Riccardo: `Recordings: M-AILABS Speech Dataset, © M-AILABS.`
- Siwis, Sharvard, Paola, Tugão, Faber, Nathalie, Gosia, Dmitri, Chaowen (base model): `Base model trained on the Hi-Fi Multi-Speaker English TTS Dataset (NVIDIA), CC BY 4.0.`
- Siwis: `Voice "Siwis", recordings: SIWIS French Speech Synthesis Database (University of Edinburgh), CC BY 4.0.`
- Sharvard: `Voice "Sharvard", recordings: Sharvard Corpus (Aubanel et al., University of Edinburgh), CC BY 3.0.`
- Serena: `Voice "Serena", trained on the dataset serena-synthetic-it-27h (committa), CC BY 4.0.`

## Not included – and why

### Other languages (checked 18 November 2026)

- **Fine-tuned from "lessac"** (licence unclear): ar_JO-kareem (both), es_AR-daniela-high, fr_FR-upmc-medium, pl_PL-bass-high, pl_PL-mc_speech-medium, ru_RU-irina-medium, ru_RU-ruslan-medium, tr_TR-dfki-medium, zh_CN-huayan-medium.
- **Fine-tuned from "ryan"** (CC BY-NC-SA): fr_FR-gilles-low, fr_FR-siwis-low, pt_BR-edresson-low – and all MLS single voices (es_ES-mls_*, fr_FR-mls_1840, nl_NL-mls_*, pl_PL-mls_6892).
- **Removed because of sound quality (MLS)**: fr_FR-mls-medium, nl_NL-mls-medium.
- **Recordings non-commercial only**: ja_JP-hi_fi_captain-medium (CC BY-NC-SA), ko_KR-kss-medium (CC BY-NC-SA), zh_CN-xiao_ya-medium (Data Baker, non-commercial), ru_RU-ruslan, tr_TR-dfki.
- **Origin not documented**: fr_FR-tom-medium (base model and data licence not documented), es_MX-claude-high (training not documented), zh_CN-huayan-x_low (licence unknown).
- **Duplicates in lower quality**: es_MX-ald-x_low, it_IT-serena-medium, nl_BE-nathalie-x_low, nl_BE-rdh-x_low.

### German and English

- **Removed because of sound quality**: de_DE-mls-medium (the CC BY 4.0 licence would have been free).
- **Fine-tuned from "lessac"** (licence unclear): de_DE-thorsten-high, en_GB-alan-medium, en_GB-aru, en_GB-northern_english_male, en_GB-vctk, en_US-arctic, en_US-kusal, en_US-libritts_r, en_US-reza_ibrahim, en_US-sam, en_US-hfc_male – and **en_US-lessac** itself (non-commercial only; removed).
- **Fine-tuned from "ryan"** (CC BY-NC-SA): de_DE-thorsten-low, de_DE-kerstin-low, de_DE-karlsson-low, en_GB-alan-low, en_GB-southern_english_female-low, en_US-amy-low, en_US-danny-low, en_US-kathleen-low.
- **Recordings non-commercial only**: de_DE-pavoque, en_GB-semaine, en_US-hfc_female, en_US-l2arctic, en_US-ryan.
- **Origin not documented**: en_US-amy-medium (source of the recordings unclear), de_DE-thorsten_emotional (base model not clearly documented) – unproblematic for private projects, not covered for YouTube.
- **Duplicates**: en_GB-cori-medium and en_US-hifi_tts_92-medium are the same speaker as "Cori", but in lower quality and with a stricter licence.

## Other engines in VOXA

- **Edge**: unofficial use of the Microsoft Edge read-aloud service – private, non-commercial use only; not covered for published videos.
- **ElevenLabs**: the free plan may not be used commercially; paid plans include a commercial licence.
- **Microsoft Azure, Google Cloud, Google Gemini, Fish Audio**: the terms of your account with the provider apply; check them before commercial use, above all with free quotas.
- **Fish Audio**: many voices were uploaded by other users. Before publishing, check whether you may use the voice – it may imitate a real person.
