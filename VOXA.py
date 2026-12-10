#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
#
# VOXA – Give Text a Voice
# Copyright (C) 2026 SunJinDou
#
# This program is free software: you can redistribute it and/or modify it under the terms of the
# GNU General Public License as published by the Free Software Foundation, either version 3 of the
# License, or (at your option) any later version.
# This program is distributed in the hope that it will be useful, but WITHOUT ANY WARRANTY; without
# even the implied warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE.txt or <https://www.gnu.org/licenses/>.
"""
VOXA – turns text into a spoken narration and saves it as audio.

  * 14 reading languages – fixed, or German/English detected automatically per paragraph
  * Speech engines:
      edge        Microsoft Edge neural voices – free, needs internet (unofficial, private use only)
      piper       Piper voices – free, runs completely offline
      kokoro      Kokoro voices – free, offline, very natural (German, English)
      elevenlabs  ElevenLabs API – needs an API key (costs depend on the plan)
  * Separate voice for dialogue in quotation marks (optional), voice 2 for marked text
  * Pronunciation dictionary (pronunciation.txt) for names and terms
  * Cleans up Markdown/Obsidian ([[links]], headings, front matter …)
  * Saves MP3 or WAV, optionally with subtitles (.srt) and loudness normalisation
  * Graphical user interface (start without arguments) or command line

Command line – examples:
  python VOXA.py chapter01.md --engine edge --language de
  python VOXA.py chapter*.md --output-dir Audiobook --language auto
  python VOXA.py --text "Hello world." --language en -o hello.mp3
  python VOXA.py --voices edge
"""
from __future__ import annotations

import argparse
import asyncio
import concurrent.futures as cf
import copy
import functools
import hashlib
import importlib.util
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
import threading
import time
import traceback
import urllib.error
import urllib.parse
import urllib.request
import wave
from dataclasses import asdict, dataclass, field
from pathlib import Path

try:  # the GUI is optional (the command line works without tkinter)
    import tkinter as tk
    from tkinter import filedialog, messagebox, simpledialog, ttk
except Exception:  # pragma: no cover
    tk = None

APP_NAME = "VOXA"
APP_VERSION = "1.0.1"
APP_PUBLISHER = "SunJinDou"             # publisher: version info of the EXE files and the installer
APP_LICENSE = "GPL-3.0-or-later"
APP_USER_MODEL_ID = "SunJinDou.VOXA"    # taskbar ID – never change it (shortcuts use it)
os.environ.setdefault("TRANSFORMERS_VERBOSITY", "error")   # add-on package for Chinese: no info output

# ── Paths ────────────────────────────────────────────────────────────────────
# Program resources (read only): next to Voxa.exe in the build, next to VOXA.py when run from source.
# User data (writable): build → %LOCALAPPDATA%\Voxa; source → the program folder.
# VOXA_DATA_DIR overrides the data folder (e.g. for tests).
FROZEN = bool(getattr(sys, "frozen", False))
if FROZEN:
    sys.dont_write_bytecode = True      # no __pycache__ folders in the (possibly read-only) program folder
APP_DIR = Path(sys.executable).resolve().parent if FROZEN else Path(__file__).resolve().parent
BUNDLE_DIR = Path(getattr(sys, "_MEIPASS", APP_DIR))    # Python runtime and packages (PyInstaller: _internal)


def _data_dir() -> Path:
    env = os.environ.get("VOXA_DATA_DIR", "").strip()
    if env:
        return Path(env).expanduser().resolve()
    if not FROZEN:
        return APP_DIR
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return Path(base) / "Voxa"


DATA_DIR = _data_dir()
UI_DIR = APP_DIR / "ui"                 # logo, fonts and design graphics
RES_VOICES_DIR = APP_DIR / "voices"     # bundled voices
VOICES_DIR = DATA_DIR / "voices"        # voices downloaded by the user (source mode: the same folder)
VOICE_DIRS = [VOICES_DIR] + ([RES_VOICES_DIR] if RES_VOICES_DIR.resolve() != VOICES_DIR.resolve() else [])
CACHE_DIR = DATA_DIR / "cache"
SETTINGS_FILE = DATA_DIR / "settings.json"
DEFAULT_LEXICON = DATA_DIR / "pronunciation.txt"
LEXICON_TEMPLATE = APP_DIR / "pronunciation.txt"
ERROR_LOG = DATA_DIR / "error.log"
OUTPUT_LOG = DATA_DIR / "output.log"    # console output of the windowed application
APP_ICON = next((p for p in (APP_DIR / "icon.ico", UI_DIR / "voxa.ico") if p.is_file()), None)

# Data names used by earlier (German) VOXA versions -> current names. Renamed once at start-up.
LEGACY_NAMES = (("einstellungen.json", "settings.json"), ("einstellungen.json.defekt", "settings.json.broken"),
                ("aussprache.txt", "pronunciation.txt"), ("edge_stimmen.json", "edge_voices.json"),
                ("fehler.log", "error.log"), ("fehler.alt.log", "error.old.log"), ("ausgabe.log", "output.log"),
                ("selbsttest.txt", "selftest.txt"), ("stimmen", "voices"))


def migrate_legacy_files() -> None:
    """Rename data files and folders from the earlier German names. Never overwrites, never deletes."""
    if not DATA_DIR.is_dir():
        return
    for old, new in LEGACY_NAMES + (("voices/kokoro/englisch", "voices/kokoro/english"),):
        src, dst = DATA_DIR / old, DATA_DIR / new
        try:
            if src.exists() and not dst.exists():
                src.rename(dst)
        except OSError:
            pass


def ensure_data_dir() -> Path:
    """Create the data folder; report errors clearly instead of failing silently."""
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        raise SystemExit(f"{APP_NAME}: cannot create the data folder: {DATA_DIR}\n{e}")
    return DATA_DIR


def default_lexicon_path() -> Path:
    """Personal pronunciation dictionary; copied from the bundled template the first time."""
    if not DEFAULT_LEXICON.exists() and LEXICON_TEMPLATE.is_file() and LEXICON_TEMPLATE != DEFAULT_LEXICON:
        try:
            ensure_data_dir()
            shutil.copyfile(LEXICON_TEMPLATE, DEFAULT_LEXICON)
        except OSError:
            return LEXICON_TEMPLATE
    return DEFAULT_LEXICON


def find_voice_file(name: str) -> Path | None:
    """Find a file/folder in the voice folders (user voices first, then bundled ones)."""
    for d in VOICE_DIRS:
        p = d / name
        if p.exists():
            return p
    return None


def _setup_hf_cache() -> None:
    """Chinese (Piper/g2pW) needs the bert-base-chinese tokenizer. If it is bundled in voices/hf-cache,
    it is used offline – otherwise transformers downloads it once."""
    hub = find_voice_file("hf-cache")
    if hub and (hub / "models--bert-base-chinese").is_dir() and "HF_HUB_CACHE" not in os.environ \
            and "HF_HOME" not in os.environ:
        os.environ["HF_HUB_CACHE"] = str(hub)
        os.environ.setdefault("HF_HUB_OFFLINE", "1")
        os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")


migrate_legacy_files()
_setup_hf_cache()

if FROZEN:   # windowed app without console: write output to a file instead of nowhere (avoids crashes)
    if sys.stdout is None or sys.stderr is None:
        try:
            ensure_data_dir()
            if OUTPUT_LOG.exists() and OUTPUT_LOG.stat().st_size > 1_000_000:
                OUTPUT_LOG.unlink()
            _out = open(OUTPUT_LOG, "a", encoding="utf-8", errors="replace", buffering=1)
        except (OSError, SystemExit):
            _out = open(os.devnull, "w", encoding="utf-8")
        if sys.stdout is None:
            sys.stdout = _out
        if sys.stderr is None:
            sys.stderr = _out

SAMPLE_RATE = 24000        # internal sample rate (Hz)
MAX_CHARS = 500            # max. characters per speech request
MAX_PAUSE_MS = 10000       # longest pause between paragraphs (a larger value would need gigabytes of memory)
SENTENCE_GAP_MS = 120      # pause between the pieces of a paragraph
SPAN_GAP_MS = 220          # pause between narration and dialogue
HEADING_PAUSE_MS = 1100    # pause after headings
BREAK_PAUSE_MS = 1600      # pause at scene breaks (***, ---, ~~~)
LEAD_MS = 300              # silence at the start
TAIL_MS = 900              # silence at the end

LANG_DIR = APP_DIR / "lang"
UI_LANGS = [("en", "English"), ("de", "Deutsch"), ("fr", "Français"), ("es", "Español"),
            ("it", "Italiano"), ("pt", "Português"), ("nl", "Nederlands"), ("pl", "Polski"),
            ("ru", "Русский"), ("tr", "Türkçe"), ("zh", "简体中文"), ("ja", "日本語"),
            ("ko", "한국어"), ("ar", "العربية")]
SPEECH_LANGS = ("en", "de", "fr", "es", "it", "pt", "nl", "pl", "ru", "tr", "zh", "ja", "ko", "ar")   # reading languages
UI_FONTS = {"zh": "Microsoft YaHei UI", "ja": "Yu Gothic UI", "ko": "Malgun Gothic"}

# ════════════════════════════════════════════════════════════════════════════
#  Translations: English is built in, other languages are in lang/<code>.json
# ════════════════════════════════════════════════════════════════════════════
TEXTS_EN = {
    # program / window
    "app.title": "{app} – Give Text a Voice",
    "app.slogan": "Give Text a Voice",
    "file.default": "Narration",
    "num.thousands": ",",
    "dur.min": "{m}:{s} min",
    "dur.h": "{h}:{m}:{s} h",
    # Engines
    "engine.edge": "Edge – free, online (unofficial)",
    "engine.piper": "Piper – free, offline",
    "engine.kokoro": "Kokoro – free, offline (German, English)",
    "engine.elevenlabs": "ElevenLabs – API key required",
    "engine.test": "Test tone (no speech)",
    # voice labels
    "g.m": "m",
    "g.f": "f",
    "lbl.multi": "multilingual",
    "reg.AT": "Austria",
    "reg.CH": "Switzerland",
    "reg.US": "US",
    "reg.UK": "UK",
    "reg.SCO": "Scotland",
    "reg.BE": "Belgium",
    "reg.CA": "Canada",
    "reg.MX": "Mexico",
    "reg.BR": "Brazil",
    "reg.TW": "Taiwan",
    "reg.EG": "Egypt",
    "q.basic": "basic",
    "q.verybasic": "very basic",
    "lic.pd": "public domain",
    "lic.jenny": "Jenny licence",
    "lic.unchecked": "licence not checked",
    "lbl.speaker": "speaker {name}",
    "same_as_narrator": "(same as narrator)",
    "lang.de": "German",
    "lang.en": "English",
    "lang.fr": "French",
    "lang.es": "Spanish",
    "lang.it": "Italian",
    "lang.pt": "Portuguese",
    "lang.nl": "Dutch",
    "lang.pl": "Polish",
    "lang.ru": "Russian",
    "lang.tr": "Turkish",
    "lang.zh": "Chinese",
    "lang.ja": "Japanese",
    "lang.ko": "Korean",
    "lang.ar": "Arabic",
    "role.narrator": "Voice 1",
    "role.dialog": "Voice 1 dialogue",
    "role.special": "Voice 2",
    # errors
    "err.ffmpeg_missing": "FFmpeg was not found. Please run install.bat (installs imageio-ffmpeg) or install FFmpeg.",
    "err.ffmpeg": "FFmpeg error: {detail}",
    "err.voice_gone": "These voices are not (or no longer) available in {engine}: {voices}.\nPlease choose a different one from the voice list.",
    "err.edge_pkg": "The package 'edge-tts' is missing. Please run install.bat.",
    "err.edge_invalid": "Edge voice '{voice}' is invalid: {detail}",
    "err.edge_noanswer": "Edge voice '{voice}' is not responding ({detail}). Check your internet connection; if that doesn't help, run install.bat again (updates edge-tts).",
    "err.edge_noaudio": "Microsoft's voice '{voice}' returned no audio here, even after several attempts (Microsoft sometimes throttles after many requests). Simply start again – finished passages are reused. If it keeps happening, choose a different voice.",
    "err.piper_missing": "Piper is not installed. Please run install.bat again.",
    "err.piper_voice_missing": "Piper voice '{voice}' not found. Download it via ⚙ Options → “Download Piper voice …” or put the .onnx and .onnx.json files into the 'voices' folder.",
    "err.piper_speaker": "Speaker '{speaker}' does not exist in {model}.",
    "err.piper_name": "'{name}' is not a Piper voice. Voice names look like this: de_DE-thorsten-medium (list: see VOICE-LICENSES.md).",
    "err.eleven_voices": "ElevenLabs voices could not be loaded (HTTP {code}). Please check the API key.",
    "err.eleven_unreachable": "ElevenLabs is not reachable: {detail}",
    "err.eleven_key": "ElevenLabs needs an API key (elevenlabs.io → Profile → API Keys). Enter it under ⚙ Options → ElevenLabs or set ELEVENLABS_API_KEY.",
    "err.eleven_http": "ElevenLabs error {code}: {hint}{detail}",
    "err.eleven_401": "Invalid API key. ",
    "err.eleven_402": "Not enough credits or your plan does not allow this. ",
    "err.eleven_404": "Unknown voice ID. ",
    "err.unknown_engine": "Unknown engine: {engine}",
    "err.segment": "Error in section {n} (“{text}…”): {detail}",
    "err.audio_format": "Unexpected audio format in {file}",
    "err.file_open": "“{file}” is currently open (e.g. in a media player). Please close it and try again.",
    "err.no_text": "No readable text found.",
    "err.details": "{error}\n\n(Details in error.log)",
    "err.unexpected": "Unexpected error: {error}\n(Details in error.log)",
    "err.no_tk": "tkinter is not available – please install Python from python.org (it includes tkinter).",
    # notes while generating
    "warn.missing_end": "A {start} marker has no matching {end} – voice 2 reads until the end of the text.",
    "warn.stray_end": "Found {count}× {end} without a preceding {start} – it will be read as normal text.",
    "warn.voice2_off": "Voice 2 is switched off – voice 1 reads the marked passages (the markers themselves are not read aloud).",
    "log.batch_retry": "{n} chapter(s) failed – Microsoft is probably slowing down. Waiting {s} seconds, then trying them again …",
    "log.note": "Note: {text}",
    "log.summary": "{segments} sections · {chars} characters · language: {langs} · {engine}",
    "log.voices": "Voices: {voices}",
    "prog.speaking": "Speaking section {done} of {total} …",
    "prog.joining": "Joining audio …",
    "log.saved": "Saved: {file} ({duration})",
    "cli.progress": "{done}/{total} sections spoken",
    "cli.error": "ERROR: {error}",
    "cli.not_found": "File not found: {path}",
    "cli.cancelled": "Cancelled.",
    # main window
    "btn.open": "Open file …",
    "btn.save_text": "Save text …",
    "btn.clear": "Clear",
    "btn.batch": "Narrate several chapters …",
    "count.chars": "{n} characters",
    "chk.dark": "Dark mode",
    "btn.options": "⚙  Options",
    "lbl.engine": "Speech engine:",
    "lbl.language": "Language:",
    "frm.voice1": "Voice 1",
    "lbl.narrator": "Narrator:",
    "lbl.dialogue": "Dialogue “…”:",
    "frm.voice2_on": "Voice 2 – active",
    "frm.voice2_off": "Voice 2 – off",
    "lbl.voice": "Voice:",
    "lbl.start": "Start:",
    "lbl.end": "End:",
    "info.title": "Voice 2 – how it works",
    "info.tooltip": "Text between “Start” and “End” is read by voice 2 – e.g. [System] Welcome, Host! [/System]. Switch it on or off with the tick next to “Voice 2”. Click for more info.",
    "info.text": "Voice 2 reads special passages with a different voice – for example system messages in a novel.\n\nHow it works:\nEnter the markers you use in your text or MD file under “Start” and “End”. Everything in between is read by voice 2. The markers themselves are not read aloud and do not appear in the subtitles.\n\nExample (Start: [System]   End: [/System]):\n\n    He opened his eyes.\n    [System] Welcome, Host! You have reached level 2. [/System]\n    “What was that?” he whispered.\n\n• Works in the middle of a paragraph and across several paragraphs.\n• Upper/lower case does not matter ([system] works too).\n• If the end marker is missing, voice 2 reads to the end – you will get a note.\n• Use the tick next to “Voice 2” to switch it on or off. Off = voice 1 reads everything; the markers are still not read aloud.\n• Leave both fields empty = no markers.",
    "adv.title": "Further settings",
    "adv.tempo": "Tempo {rate} %",
    "adv.subs_on": "subtitles on",
    "adv.subs_off": "subtitles off",
    "lbl.tempo": "Tempo:",
    "lbl.pause": "Pause between paragraphs:",
    "lbl.ms": "ms",
    "lbl.format": "Format:",
    "chk.srt": "Save subtitles (.srt) – e.g. for YouTube",
    "chk.norm": "Normalise loudness (−16 LUFS)",
    "chk.md": "Clean up Markdown / Obsidian",
    "chk.cache": "Reuse parts that were already spoken",
    "btn.lexicon": "Pronunciation dictionary …",
    "btn.clear_cache": "Clear cache",
    "btn.preview": "▶  Preview",
    "btn.generate": "Create & save …",
    "btn.cancel": "Cancel",
    "status.ready": "Ready.",
    "status.working": "Working …",
    "status.cancelled": "Cancelled.",
    "status.error": "Error – see message.",
    "log.welcome": "Welcome! Paste text or open a file, choose a voice, then “Preview” or “Create & save”.",
    "log.voice_replaced": "Note: the voice {old} no longer exists – replaced by {new}.",
    "log.voice2_on": "Voice 2 is on.",
    "log.voice2_off": "Voice 2 is off – voice 1 reads everything, the markers are not read aloud.",
    "hint.edge": "Edge: free neural voices, internet required – unofficial use of Microsoft's read-aloud service: for private, non-commercial use only.",
    "edge.notice_title": "Note on the Edge voices",
    "edge.notice_text": "The Edge voices use the read-aloud service of the Microsoft Edge browser. Microsoft has not officially permitted other programs to use it – this is a legal grey area, and Microsoft can change or block the service at any time.\n\nPlease use the Edge voices only privately and non-commercially – for example not for monetized videos, audiobooks you sell or advertising.\n\nFor commercial purposes: Piper or Kokoro voices (observe the licenses in VOICE-LICENSES.md) or a paid service such as ElevenLabs.\n\nYou use the Edge voices at your own responsibility. Please confirm that you have read this note.",
    "edge.notice_cli": "Note: the Edge voices are unofficial (legal grey area) – use them only privately and non-commercially, at your own responsibility.",
    "hint.piper_none": "Piper has no free voice for {lang} – please choose Edge (free) or ElevenLabs.",
    "hint.piper": "Piper: works offline. More voices via ⚙ Options → “Download Piper voice …”.",
    "hint.kokoro": "Kokoro: very natural offline voices (German: Thorsten, English: 28 voices) – no internet needed.",
    "hint.kokoro_none": "Kokoro only has German and English voices so far – for {lang} please choose Edge or Piper.",
    "err.kokoro_missing": "Kokoro is not fully installed (onnxruntime, misaki, phonemizer-fork, espeakng-loader). Please run install.bat again.",
    "hint.elevenlabs": "ElevenLabs: enter your API key under ⚙ Options – “Load my voices” is there too.",
    "log.edge_offline": "The Edge voice list could not be updated (offline?) – using the saved list.",
    "log.error": "ERROR: {error}",
    # files / dialogs
    "dlg.open_text": "Open text",
    "ft.text_md": "Text / Markdown",
    "ft.all": "All files",
    "ft.text": "Text",
    "ft.mp3": "MP3 audio",
    "ft.wav": "WAV audio",
    "log.opened": "Opened: {path}",
    "dlg.save_text": "Save text",
    "log.text_saved": "Text saved: {path}",
    "lex.header": "# Spelling = pronunciation   (optionally [de] or [en] in front)\n",
    "log.lexicon": "Pronunciation dictionary: {path} – save it after editing; it applies from the next run.",
    "log.cache_cleared": "Cache cleared ({mb} MB).",
    "log.cache_empty": "The cache is empty.",
    "msg.enter_text": "Please enter some text first.",
    "msg.enter_text_or_open": "Please enter some text or open a file first.",
    "log.preview": "Preview (first ~400 characters or the selected text) …",
    "log.direct_save": "Saving directly to the output folder: {file}",
    "dlg.save_audio": "Save audio as",
    "dlg.choose_chapters": "Choose chapter files",
    "dlg.target_folder": "Target folder for the audio files",
    "log.eleven_loaded": "{n} ElevenLabs voices loaded.",
    "log.eleven_loaded_hidden": "{n} ElevenLabs voices loaded – they appear as soon as “ElevenLabs” is selected as the speech engine at the top.",
    "dlg.piper_title": "Download Piper voice",
    "dlg.piper_prompt": "Name of the voice. Free to use (incl. YouTube) are e.g.:\n   de_DE-thorsten-medium   (German, male)\n   de_DE-kerstin-medium    (German, female)\n   en_GB-cori-high            (English UK, female)\n   en_US-norman-medium   (English US, male)\n\nAll checked voices: see VOICE-LICENSES.md.\nCheck the licence of any other voice first!",
    "log.piper_loading": "Downloading Piper voice {name} … (approx. 20–120 MB)",
    "log.piper_installed": "Voice {name} is installed.",
    "msg.batch_done": "{n} file(s) created, {duration} in total.",
    "msg.batch_errors": "{n} error(s):",
    "msg.saved": "Saved: {file} ({duration})",
    "msg.subtitles": "Subtitles: {file}",
    "msg.open_folder": "Open folder?",
    # options
    "opt.title": "Options",
    "opt.lang_section": "Language",
    "opt.ui_lang": "Interface language:",
    "opt.save_section": "Saving",
    "opt.folder": "Output folder:",
    "btn.browse": "Browse …",
    "btn.open_folder": "Open",
    "opt.direct": "Save there directly, without asking",
    "opt.direct_help": "Without the tick, “Save as” opens in this folder. With the tick, files are saved immediately – file name = name of the opened file or the first heading. Existing files are never overwritten but numbered, e.g. “Chapter 1 (2).mp3”. This also applies to “Narrate several chapters”.",
    "lbl.api_key": "API key:",
    "lbl.model": "Model:",
    "btn.load_voices": "Load my voices",
    "opt.eleven_help": "You will find the key on elevenlabs.io under Profile → API Keys. It is stored in settings.json – so do not pass that file on.",
    "btn.piper_dl": "Download Piper voice …",
    "btn.voices_folder": "Voices folder",
    "btn.data_folder": "Data folder",
    "btn.licences": "Voice licences",
    "btn.close": "Close",
    "dlg.choose_folder": "Choose output folder",
    "msg.choose_existing": "Please choose an existing output folder first.",
    "msg.folder_missing": "This folder does not exist:\n{path}\n\nCreate it now?",
    "msg.folder_failed": "The folder could not be created:\n{error}",
    "msg.need_folder": "Please enter an output folder for “Save there directly”.",
    "msg.busy": "Please wait until the current job has finished.",
    "opt.not_set": "(not set)",
    "log.options_saved": "Options saved. Output folder: {folder}",
    "log.options_direct": " – saves there directly.",
    "log.folder_not_found": "Note: output folder {path} not found – please check the options.",
    "log.ui_lang": "Interface language: {lang}",
    "sample.text": """# Chapter 1 – Sample

The rain fell softly on the rooftops of the old city. Lin Feng stopped at the gate and looked up at the sky.

“We are too late,” said the old woman beside him. “The gates close at sunset.”

[System] New task received: find a place to sleep before midnight. Reward: 50 experience points. [/System]

Lin Feng sighed. “That's all I needed.”

***

The next morning, the square in front of the gate was empty.
""",
}

_UI = {"lang": "en", "texts": {}}


def set_ui_lang(code: str) -> str:
    """Set the UI language (missing texts fall back to English)."""
    code = code if code in dict(UI_LANGS) else "en"
    texts = {}
    if code != "en":
        try:
            texts = json.loads((LANG_DIR / f"{code}.json").read_text(encoding="utf-8"))
        except Exception:
            texts = {}
    _UI["lang"], _UI["texts"] = code, texts
    return code


def T(key: str, **kw) -> str:
    s = _UI["texts"].get(key) or TEXTS_EN.get(key, key)
    if not kw:
        return s
    try:
        return s.format(**kw)
    except (KeyError, IndexError, ValueError):
        return TEXTS_EN.get(key, key).format(**kw)


def fmt_int(n: int) -> str:
    return f"{n:,}".replace(",", T("num.thousands"))


def engine_label(key: str) -> str:
    return T(f"engine.{key}")


ENGINE_SHORT = {"edge": "Edge", "piper": "Piper", "kokoro": "Kokoro", "elevenlabs": "ElevenLabs", "test": "Test"}


class Cancelled(Exception):
    """Cancelled by the user."""


class NarrationError(Exception):
    """Understandable error message for the user."""


class FatalNarrationError(NarrationError):
    """An error that trying again cannot fix (e.g. wrong API key) – the job ends at once."""


# ════════════════════════════════════════════════════════════════════════════
#  Settings
# ════════════════════════════════════════════════════════════════════════════

def _empty_voices() -> dict:
    return {"de": {"narrator": "", "dialog": "", "special": ""},
            "en": {"narrator": "", "dialog": "", "special": ""}}


ROLE_RENAMES = {"erzaehler": "narrator", "spezial": "special"}   # German role names of earlier versions


def _migrate_voices(voices) -> dict:
    """Settings of earlier versions: German role names and the Kokoro folder 'englisch'.
    Everything that is not engine → language → role → voice name is dropped (hand-edited files)."""
    out: dict = {}
    for eng, langs in (voices.items() if isinstance(voices, dict) else ()):
        out[eng] = {}
        for lang, roles in (langs.items() if isinstance(langs, dict) else ()):
            if isinstance(roles, dict):
                out[eng][lang] = {ROLE_RENAMES.get(r, r): (v.replace("englisch/", "english/", 1)
                                                           if v.startswith("englisch/") else v)
                                  for r, v in roles.items() if isinstance(v, str)}
    return out or {k: _empty_voices() for k in ("edge", "piper", "elevenlabs")}


@dataclass
class Settings:
    engine: str = "edge"
    language: str = "en"            # reading language (auto: command line only)
    ui_lang: str = "en"             # UI language
    voices: dict = field(default_factory=lambda: {k: _empty_voices() for k in ("edge", "piper", "elevenlabs")})
    rate: int = 0                   # speaking rate in percent (-50 … +50)
    paragraph_pause: int = 600      # ms
    fmt: str = "mp3"                # mp3 | wav
    srt: bool = True
    normalize: bool = True
    clean_markdown: bool = True
    use_cache: bool = True
    lexicon_path: str = ""
    elevenlabs_key: str = ""
    elevenlabs_model: str = "eleven_multilingual_v2"
    last_dir: str = ""
    dark_mode: bool | None = None   # None = follow the Windows setting
    special_enabled: bool = True    # voice 2 on/off
    output_dir: str = ""            # save folder (options)
    direct_save: bool = False       # save directly into the save folder without asking
    panel_open: bool = True         # "More settings" panel expanded
    special_start: str = "[System]" # voice 2 reads the text between these markers
    special_end: str = "[/System]"
    edge_notice_ok: bool = False    # note "Edge voices unofficial – private use only" confirmed once

    def voice_for(self, engine: str, lang: str, role: str) -> str:
        return (self.voices.get(engine, {}).get(lang, {}).get(role) or "").strip()

    def set_voice(self, engine: str, lang: str, role: str, value: str) -> None:
        eng = self.voices.setdefault(engine, _empty_voices())
        eng.setdefault(lang, {"narrator": "", "dialog": "", "special": ""})[role] = value or ""

    @classmethod
    def load(cls) -> "Settings":
        s = cls()
        if not SETTINGS_FILE.exists():          # first start: language chosen in the installer, else Windows
            first_lang = installer_ui_lang() or system_ui_lang()
            if first_lang:
                s.ui_lang = s.language = first_lang
        if SETTINGS_FILE.exists():
            try:
                data = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
                if not isinstance(data, dict):
                    raise ValueError("not a JSON object")
                defaults = asdict(cls())
                for k, v in data.items():
                    # only known settings of the expected type – a hand-edited file must not crash VOXA
                    if k in defaults and (type(v) is type(defaults[k]) or (k == "dark_mode" and type(v) is bool)):
                        setattr(s, k, v)
                s.rate = max(-50, min(50, s.rate))
                s.paragraph_pause = max(0, min(MAX_PAUSE_MS, s.paragraph_pause))
                s.fmt = s.fmt if s.fmt in ("mp3", "wav") else "mp3"
                enc = data.get("elevenlabs_key_dpapi")
                if enc and isinstance(enc, str):
                    s.elevenlabs_key = unprotect_secret(enc) or ""
                s.voices = _migrate_voices(s.voices)
                lex = Path(s.lexicon_path) if s.lexicon_path else None
                if lex and lex.name == "aussprache.txt" and not lex.exists() \
                        and lex.with_name("pronunciation.txt").exists():
                    s.lexicon_path = str(lex.with_name("pronunciation.txt"))
            except Exception as e:      # whatever the file contains: start with the default settings
                s = cls()
                # keep a copy of a damaged file instead of silently overwriting it on the next save
                write_error_log(f"Settings not readable ({SETTINGS_FILE}): {e!r}")
                try:
                    shutil.copyfile(SETTINGS_FILE, SETTINGS_FILE.with_suffix(".json.broken"))
                except OSError:
                    pass
        if not s.elevenlabs_key:
            s.elevenlabs_key = os.environ.get("ELEVENLABS_API_KEY", "")
        return s

    def save(self) -> None:
        data = asdict(self)
        key = data.pop("elevenlabs_key", "")
        data["elevenlabs_key"] = ""
        if key and key != os.environ.get("ELEVENLABS_API_KEY"):   # never save a key from the environment variable
            enc = protect_secret(key)
            if enc:
                data["elevenlabs_key_dpapi"] = enc       # encrypted, readable only for this Windows account
            elif os.name != "nt":
                data["elevenlabs_key"] = key             # not Windows: plain text
            else:                                        # Windows refused to encrypt: rather ask again than store it openly
                write_error_log("ElevenLabs key not saved: Windows could not encrypt it (DPAPI).")
        try:
            ensure_data_dir()
            tmp = SETTINGS_FILE.with_name(SETTINGS_FILE.name + ".tmp")
            tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
            tmp.replace(SETTINGS_FILE)
        except (OSError, SystemExit) as e:
            write_error_log(f"Settings could not be saved ({SETTINGS_FILE}): {e!r}")


def installer_ui_lang() -> str | None:
    """Language chosen in the VOXA installer (written to the registry), if VOXA offers it."""
    if os.name != "nt":
        return None
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\SunJinDou\VOXA") as key:
            code = str(winreg.QueryValueEx(key, "Language")[0]).strip().lower()
    except (OSError, ImportError):
        return None
    return code if code in dict(UI_LANGS) else None


def system_ui_lang() -> str | None:
    """Display language of Windows (or the system), if VOXA offers it."""
    code = ""
    try:
        if os.name == "nt":
            import ctypes
            import locale
            code = locale.windows_locale.get(ctypes.windll.kernel32.GetUserDefaultUILanguage(), "")
        else:
            import locale
            code = (locale.getlocale()[0] or os.environ.get("LANG", ""))
    except Exception:
        return None
    code = code.split("_")[0].split("-")[0].lower()
    return code if code in dict(UI_LANGS) else None


def _dpapi(data: bytes, protect: bool) -> bytes | None:
    """Windows DPAPI: binds secrets to the signed-in Windows account (no key of our own needed)."""
    if os.name != "nt":
        return None
    try:
        import ctypes
        from ctypes import wintypes

        class Blob(ctypes.Structure):
            _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]
        crypt32, kernel32 = ctypes.windll.crypt32, ctypes.windll.kernel32
        fn = crypt32.CryptProtectData if protect else crypt32.CryptUnprotectData
        fn.argtypes = [ctypes.POINTER(Blob), ctypes.c_void_p, ctypes.POINTER(Blob), ctypes.c_void_p,
                       ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(Blob)]
        fn.restype = wintypes.BOOL
        kernel32.LocalFree.argtypes = [ctypes.c_void_p]
        buf = ctypes.create_string_buffer(data, len(data))
        src = Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
        dst = Blob()
        if not fn(ctypes.byref(src), None, None, None, None, 0x1, ctypes.byref(dst)):   # UI_FORBIDDEN
            return None
        try:
            return ctypes.string_at(dst.pbData, dst.cbData)
        finally:
            kernel32.LocalFree(ctypes.cast(dst.pbData, ctypes.c_void_p))
    except Exception:
        return None


def protect_secret(text: str) -> str | None:
    import base64
    raw = _dpapi(text.encode("utf-8"), True)
    return base64.b64encode(raw).decode("ascii") if raw else None


def unprotect_secret(enc: str) -> str | None:
    import base64
    try:
        raw = _dpapi(base64.b64decode(enc), False)
    except ValueError:
        return None
    return raw.decode("utf-8") if raw else None


# ════════════════════════════════════════════════════════════════════════════
#  Text preparation
# ════════════════════════════════════════════════════════════════════════════

SCENE_BREAK_RE = re.compile(r"^(?:[*\-_~#=·•◇◆○●★☆]\s*){3,}$")
QUOTE_RE = re.compile(r"„[^“”\"„]*[“”\"]|»[^«»]*«|«[^«»]*»|“[^“”]*”|\"[^\"]*\"|「[^「」]*」|『[^『』]*』")
# (?<!…): a run of dots is only tried from its first character – otherwise text like "a.......b"
# (100,000 dots) is searched again from every dot and VOXA stands still
SENTENCE_END_RE = re.compile(r"((?<![.!?…؟])[.!?…؟]+[“”\"»«’)」』]*\s+|[。！？]+[”」』）]*\s*)")
# HTML tags that occur in Markdown notes. Anything else in angle brackets is text: skill and item
# names such as <Fireball> are common in web novels and must be read, not deleted.
_HTML_TAGS = ("a|abbr|audio|b|big|blockquote|center|code|del|details|div|em|figcaption|figure|font|"
              "h[1-6]|hr|i|iframe|img|ins|kbd|li|mark|ol|p|pre|s|small|source|span|strike|strong|sub|"
              "summary|sup|table|tbody|td|th|thead|tr|u|ul|video")
# a tag is only <name>, </name>, <name/> or <name attribute=…> – "<a new skill>" stays text;
# the second part removes Markdown links in angle brackets (<https://…>)
HTML_TAG_RE = re.compile(rf"</?(?:{_HTML_TAGS})(?:\s*/?|\s[^<>=]*=[^<>]*)>|<(?:https?://|mailto:)[^<>\s]*>")
HTML_BREAK_RE = re.compile(r"<br\s*/?>", re.I)

DE_WORDS = set("""der die das und ist nicht ich sie er es ein eine einen einem einer zu mit auf den dem
sich von auch war wie aber dass noch nur wird hat bei aus im wenn schon mir mich wir ihr du um nach
oder sein seine ihre ihm ihn uns euch kein keine nichts sehr hier dort jetzt doch mal wieder immer
wurde waren habe hatte gibt alles über unter vor durch gegen ohne zum zur vom beim ja nein""".split())
EN_WORDS = set("""the and is not you he she it a to with on of were but that this what have has for
my me we they be are his her at if just from would could should there their them been had did
does do your our which who when where why how than then these those very into out up yes no""".split())


def has_speakable(s: str) -> bool:
    return any(ch.isalnum() for ch in s)


def _strip_frontmatter(text: str) -> str:
    m = re.match(r"\A---[ \t]*\n(.*?)\n---[ \t]*(?:\n|\Z)", text, re.S)
    if m and all(re.match(r"^(\s*$|\s+\S|-\s|[\w\- \"']+\s*:)", ln) for ln in m.group(1).split("\n")):
        return text[m.end():]
    return text


def clean_inline(s: str) -> str:
    """Removes Markdown/Obsidian formatting within a line."""
    # The searches stop at the next opening character ("[", "*", "<") or after 2000 characters:
    # otherwise a long line with many unclosed "[" or "*" is searched to its end again from every
    # one of them, and VOXA stands still for minutes.
    s = re.sub(r"!\[\[[^\[\]]*\]\]", "", s)                                # embeds ![[…]]
    s = re.sub(r"!\[[^\[\]]*\]\([^)]{0,2000}\)", "", s)                    # images
    s = re.sub(r"\[\[[^\[\]|]*\|([^\[\]]+)\]\]", r"\1", s)                 # [[target|label]]
    s = re.sub(r"\[\[([^\[\]#|]*)(?:#([^\[\]|]*))?\]\]",
               lambda m: (m.group(1).split("/")[-1] or (m.group(2) or "")), s)  # [[target]]
    s = re.sub(r"\[([^\[\]]+)\]\([^)]{0,2000}\)", r"\1", s)                # [Text](url)
    s = HTML_BREAK_RE.sub(" ", s)                                          # <br>: words stay apart
    s = HTML_TAG_RE.sub("", s)                                             # HTML tags, <https://…>
    s = re.sub(r"`([^`]*)`", r"\1", s)                                     # `code`
    s = re.sub(r"~~.*?~~", "", s)                                          # strikethrough
    s = re.sub(r"==(.+?)==", r"\1", s)                                     # ==highlight==
    s = re.sub(r"(\*\*|__)(.+?)\1", r"\2", s)                              # **bold**
    s = re.sub(r"(?<![\w*])\*(?!\s)([^*]+?)(?<!\s)\*(?![\w*])", r"\1", s)  # *italic*
    s = re.sub(r"(?<![\w_])_(?!\s)([^_]+?)(?<!\s)_(?![\w_])", r"\1", s)    # _italic_
    s = re.sub(r"\[\^[^\[\]]*\]", "", s)                                   # footnote references
    s = re.sub(r"(?<!\S)#[A-Za-zÄÖÜäöüß][\w/\-]*", "", s)                  # #tags
    s = re.sub(r"\s\^[\w-]+$", "", s)                                      # block IDs
    return re.sub(r"\s{2,}", " ", s).strip()


def clean_document(raw: str, clean_md: bool = True) -> str:
    """Clean-up that runs once for the whole document (line endings, front matter, comments)."""
    text = raw.replace("\r\n", "\n").replace("\r", "\n").replace("\ufeff", "")
    if clean_md:
        text = _strip_frontmatter(text)
        text = re.sub(r"%%.*?%%", "", text, flags=re.S)                   # Obsidian comments
        text = re.sub(r"<!--(?:(?!<!--).)*?-->", "", text, flags=re.S)    # HTML comments (stops at the next "<!--")
        text = re.sub(r"^`{3,}[^\n]*\n.*?^`{3,}[ \t]*$", "", text, flags=re.S | re.M)  # code blocks
    return text


def split_special(text: str, start: str, end: str) -> tuple[list[tuple[bool, str, bool]], list[str]]:
    """Splits text at the markers for voice 2.
    Returns [(is_special, text, in_same_paragraph_as_before)] and any warnings."""
    start, end = (start or "").strip(), (end or "").strip()
    if not start or not end:
        return [(False, text, False)], []
    s_re, e_re = re.compile(re.escape(start), re.I), re.compile(re.escape(end), re.I)
    parts: list[tuple[bool, str]] = []
    pos, special = 0, False
    while True:
        m = (e_re if special else s_re).search(text, pos)
        if not m:
            parts.append((special, text[pos:]))
            break
        parts.append((special, text[pos:m.start()]))
        pos, special = m.end(), not special
    warnings = []
    if special:
        warnings.append(T("warn.missing_end", start=start, end=end))
    stray = sum(len(e_re.findall(t)) for sp, t in parts if not sp)
    if stray:
        warnings.append(T("warn.stray_end", count=stray, start=start, end=end))
    out = []
    for i, (sp, t) in enumerate(parts):
        inline = False
        if i > 0:
            prev = parts[i - 1][1]
            prev_break = (not prev.strip()) or prev.rstrip(" \t").endswith("\n")
            cur_break = (not t.strip()) or t.lstrip(" \t").startswith("\n")
            inline = not prev_break and not cur_break
        out.append((sp, t, inline))
    return out, warnings


def parse_blocks(raw: str, clean_md: bool = True, whole_document: bool = True) -> list[tuple[str, str]]:
    """Splits text into blocks: ("heading"|"para"|"break", text)."""
    text = clean_document(raw, clean_md) if whole_document else raw

    blocks: list[tuple[str, str]] = []
    para = ""

    def flush():
        nonlocal para
        if para and has_speakable(para):
            blocks.append(("para", para))
        para = ""

    for line in text.split("\n"):
        s, item = line.strip(), 0
        if not s:
            flush()
            continue
        if SCENE_BREAK_RE.match(s):
            flush()
            blocks.append(("break", ""))
            continue
        if clean_md:
            m = re.match(r"^(#{1,6})\s+(.*)$", s)
            if m:
                flush()
                h = clean_inline(m.group(2).rstrip("#").strip())
                if has_speakable(h):
                    blocks.append(("heading", h))
                continue
            if re.match(r"^\[\^[^\]]+\]:", s):                            # footnote definition
                continue
            if s.startswith("|"):                                          # tables
                if re.fullmatch(r"\|?[\s:\-|]+\|?", s):
                    continue
                s = ", ".join(c for c in (clean_inline(x) for x in s.strip("|").split("|")) if c)
            s = re.sub(r"^(>\s*)+", "", s)                                 # quotes/callouts
            s = re.sub(r"^\[![\w-]+\][+-]?\s*", "", s)
            # list bullets; numbers stay and are read ("3. Mai", "1984." at the start of a paragraph)
            s, item = re.subn(r"^[-*+]\s+(\[[ xX]\]\s+)?", "", s)
            s = clean_inline(s)
            if not s:
                continue
        # rejoin soft-wrapped lines (mid-sentence), but not list items; the length limit keeps huge files fast
        if para and not item and len(para) < 5000 and para[-1] not in ".!?…:;“”\"»«)]–—" and s[:1].islower():
            para = f"{para} {s}"
            continue
        flush()
        para = s
    flush()
    return blocks


def detect_language(text: str, fallback: str) -> str:
    low = text.lower()
    words = re.findall(r"[a-zäöüß']+", low)
    de = sum(w in DE_WORDS for w in words) + 2 * len(re.findall(r"[äöüß]", low))
    en = sum(w in EN_WORDS for w in words) + sum(1 for w in words if "'" in w)
    if de == en:
        return fallback
    return "de" if de > en else "en"


def split_sentences(text: str) -> list[str]:
    """Split into sentences – not before lower-case letters (e.g. after abbreviations)."""
    parts = SENTENCE_END_RE.split(text)
    out, cur = [], ""
    for i in range(0, len(parts), 2):
        cur += parts[i]
        if i + 1 < len(parts):
            cur += parts[i + 1]
            nxt = (parts[i + 2] if i + 2 < len(parts) else "").lstrip()[:1]
            # "z. B.", "J. K." – not the end of a sentence (only the end of cur is looked at: fast)
            abbrev = re.search(r"(?:^|\s)\w\.\s*$", cur[-(len(parts[i + 1]) + 2):])
            if nxt and not nxt.islower() and not abbrev:
                out.append(cur.strip())
                cur = ""
    if cur.strip():
        out.append(cur.strip())
    return out


def chunk_text(text: str, max_chars: int = MAX_CHARS) -> list[str]:
    text = text.strip()
    if not text:
        return []
    if len(text) <= max_chars:
        return [text]
    out, cur = [], ""
    for s in split_sentences(text):
        while len(s) > max_chars:
            cut = max(s.rfind(", ", 0, max_chars), s.rfind("，", 0, max_chars),
                      s.rfind("、", 0, max_chars), s.rfind("، ", 0, max_chars))
            if cut < max_chars // 3:
                cut = s.rfind(" ", 0, max_chars)
            if cut <= 0:
                cut = max_chars - 1
            head, s = s[:cut + 1].strip(), s[cut + 1:].strip()
            if cur:
                out.append(cur)
                cur = ""
            out.append(head)
        if cur and len(cur) + 1 + len(s) > max_chars:
            out.append(cur)
            cur = s
        else:
            cur = f"{cur} {s}".strip()
    if cur:
        out.append(cur)
    return out


def split_dialogue(text: str) -> list[tuple[str, str]]:
    """Splits a paragraph into narration and dialogue (speech in quotation marks)."""
    parts: list[tuple[str, str]] = []
    pos = 0

    def narr(piece: str):
        piece = re.sub(r"^[\s,;:.–—-]+", "", piece).strip()
        if has_speakable(piece):
            parts.append(("narrator", piece))

    for m in QUOTE_RE.finditer(text):
        narr(text[pos:m.start()])
        if has_speakable(m.group(0)):
            parts.append(("dialog", m.group(0).strip()))
        pos = m.end()
    narr(text[pos:])
    return parts or [("narrator", text)]


def speakable(text: str) -> str:
    """Removes characters that should not be read aloud."""
    t = re.sub(r"[„“”\"»«「」『』]", "", text)
    t = re.sub(r"[*_#|~^\[\]{}<>]", " ", t)
    return re.sub(r"\s{2,}", " ", t).strip()


class Lexicon:
    """Pronunciation dictionary: "spelling = pronunciation", optionally prefixed with [de]/[en]."""

    def __init__(self, path: str | Path | None):
        self.rules: dict[str, tuple[re.Pattern, dict] | None] = {k: None for k in SPEECH_LANGS}
        entries: list[tuple[str | None, str, str]] = []
        p = Path(path) if path else None
        if p and p.is_file():
            for raw in read_text_file(p).splitlines():
                line = raw.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                lang = None
                m = re.match(r"^\[([a-z]{2})\]\s*(.+)$", line, re.I)
                if m:
                    lang, line = m.group(1).lower(), m.group(2)
                src, dst = (x.strip() for x in line.split("=", 1))
                if src:
                    entries.append((lang, src, dst))
        entries.sort(key=lambda e: e[0] is not None)          # language-specific entries win
        for lang in SPEECH_LANGS:
            mapping = {src: dst for l, src, dst in entries if l in (None, lang)}
            if mapping:
                keys = sorted(mapping, key=len, reverse=True)
                pat = re.compile(r"(?<!\w)(" + "|".join(re.escape(k) for k in keys) + r")(?!\w)")
                self.rules[lang] = (pat, mapping)
        self.count = len(entries)

    def apply(self, text: str, lang: str) -> str:
        rule = self.rules.get(lang)
        if not rule:
            return text
        pat, mapping = rule
        return pat.sub(lambda m: mapping[m.group(1)], text)


def read_text_file(path: str | Path) -> str:
    data = Path(path).read_bytes()
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):       # UTF-16 with byte order mark (Notepad "Unicode", Word)
        return data.decode("utf-16", errors="replace")
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


# ════════════════════════════════════════════════════════════════════════════
#  FFmpeg
# ════════════════════════════════════════════════════════════════════════════

_FFMPEG: str | None = None


def ffmpeg_exe() -> str:
    global _FFMPEG
    if _FFMPEG:
        return _FFMPEG
    exe = None
    try:
        import imageio_ffmpeg
        exe = imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        pass
    exe = exe or shutil.which("ffmpeg")
    if not exe:
        raise NarrationError(T("err.ffmpeg_missing"))
    _FFMPEG = exe
    return exe


def run_ffmpeg(args: list[str]) -> None:
    cmd = [ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-nostdin", "-y", *args]
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                       errors="replace", creationflags=flags)
    if p.returncode != 0:
        raise NarrationError(T("err.ffmpeg", detail=p.stderr.strip()[-600:] or f"Code {p.returncode}"))


# ════════════════════════════════════════════════════════════════════════════
#  Speech engines
# ════════════════════════════════════════════════════════════════════════════

class Engine:
    key = ""
    label = ""
    ext = ".wav"
    concurrency = 1

    stop: threading.Event | None = None      # set by synthesize_all once the job is cancelled or has failed

    def __init__(self, settings: Settings):
        self.settings = settings

    def wait(self, seconds: float) -> None:
        """Pause before the next attempt – ends at once (Cancelled) when the job is over,
        so no request is sent for a job that nobody waits for any more."""
        if self.stop is None:
            time.sleep(seconds)
        elif self.stop.wait(seconds):
            raise Cancelled()

    def voices(self, lang: str) -> list[tuple[str, str]]:
        return []

    def default_voice(self, lang: str) -> str:
        v = self.voices(lang)
        return v[0][0] if v else ""

    def cache_tag(self) -> str:
        return f"rate={self.settings.rate}"

    def check(self) -> None:
        pass

    def available(self, voice: str) -> bool | None:
        """True/False if it is known whether the voice exists; None if unknown."""
        return None

    def other_voice(self, lang: str, not_this: str) -> str:
        """Default for voice 2: the first voice in the list that is not voice 1."""
        base = not_this.split("#")[0]
        for vid, _ in self.voices(lang):
            if vid != not_this and vid.split("#")[0] != base:
                return vid
        return not_this

    def validate(self, voices: set[str]) -> None:
        missing = sorted(v for v in voices if self.available(v) is False)
        if missing:
            raise NarrationError(T("err.voice_gone", engine=ENGINE_SHORT.get(self.key, self.key),
                                   voices=", ".join(missing)))

    def synth(self, text: str, voice: str, lang: str, out_path: Path) -> None:
        raise NotImplementedError


# Fallback list (as of Nov. 2026). Normally the program fetches the current list
# from Microsoft and stores it in edge_voices.json.
def _ev(short: str, gender: str) -> dict:
    return {"ShortName": short, "Gender": gender, "Locale": short[:5]}


EDGE_FALLBACK = [_ev(n, g) for n, g in (
    ("de-DE-ChristophNeural", "Male"), ("de-DE-TanjaNeural", "Female"),
    ("de-AT-JonasNeural", "Male"), ("de-AT-IngridNeural", "Female"),
    ("de-CH-JanNeural", "Male"), ("de-CH-LeniNeural", "Female"),
    ("en-US-AndrewMultilingualNeural", "Male"), ("en-US-BrianMultilingualNeural", "Male"),
    ("en-US-AvaMultilingualNeural", "Female"), ("en-US-EmmaMultilingualNeural", "Female"),
    ("en-US-AndrewNeural", "Male"), ("en-US-AvaNeural", "Female"), ("en-US-BrianNeural", "Male"),
    ("en-US-EmmaNeural", "Female"), ("en-US-ChristopherNeural", "Male"), ("en-US-AriaNeural", "Female"),
    ("en-US-GuyNeural", "Male"), ("en-US-JennyNeural", "Female"), ("en-GB-RyanNeural", "Male"),
    ("en-GB-SoniaNeural", "Female"), ("en-GB-ThomasNeural", "Male"), ("en-GB-LibbyNeural", "Female"),
    ("fr-FR-HenriNeural", "Male"), ("fr-FR-DeniseNeural", "Female"), ("fr-FR-RemyMultilingualNeural", "Male"),
    ("fr-FR-VivienneMultilingualNeural", "Female"), ("es-ES-AlvaroNeural", "Male"), ("es-ES-ElviraNeural", "Female"),
    ("es-MX-JorgeNeural", "Male"), ("es-MX-DaliaNeural", "Female"), ("it-IT-DiegoNeural", "Male"),
    ("it-IT-ElsaNeural", "Female"), ("it-IT-IsabellaNeural", "Female"), ("pt-PT-DuarteNeural", "Male"),
    ("pt-PT-RaquelNeural", "Female"), ("pt-BR-AntonioNeural", "Male"), ("pt-BR-FranciscaNeural", "Female"),
    ("nl-NL-MaartenNeural", "Male"), ("nl-NL-FennaNeural", "Female"), ("nl-NL-ColetteNeural", "Female"),
    ("nl-BE-ArnaudNeural", "Male"), ("nl-BE-DenaNeural", "Female"), ("pl-PL-MarekNeural", "Male"),
    ("pl-PL-ZofiaNeural", "Female"), ("ru-RU-DmitryNeural", "Male"), ("ru-RU-SvetlanaNeural", "Female"),
    ("tr-TR-AhmetNeural", "Male"), ("tr-TR-EmelNeural", "Female"), ("zh-CN-YunxiNeural", "Male"),
    ("zh-CN-YunjianNeural", "Male"), ("zh-CN-XiaoxiaoNeural", "Female"), ("zh-CN-XiaoyiNeural", "Female"),
    ("zh-TW-YunJheNeural", "Male"), ("zh-TW-HsiaoChenNeural", "Female"), ("ja-JP-KeitaNeural", "Male"),
    ("ja-JP-NanamiNeural", "Female"), ("ko-KR-InJoonNeural", "Male"), ("ko-KR-SunHiNeural", "Female"),
    ("ar-SA-HamedNeural", "Male"), ("ar-SA-ZariyahNeural", "Female"), ("ar-EG-ShakirNeural", "Male"),
    ("ar-EG-SalmaNeural", "Female"))]
EDGE_VOICES_FILE = DATA_DIR / "edge_voices.json"
EDGE_VOICES_SEED = APP_DIR / "edge_voices.json"      # bundled list for the first start without internet
EDGE_LOCALES = {"de": ["de-DE", "de-AT", "de-CH"], "en": ["en-US", "en-GB"],
                "fr": ["fr-FR", "fr-CA", "fr-BE", "fr-CH"], "es": ["es-ES", "es-MX"], "it": ["it-IT"],
                "pt": ["pt-PT", "pt-BR"], "nl": ["nl-NL", "nl-BE"], "pl": ["pl-PL"], "ru": ["ru-RU"],
                "tr": ["tr-TR"], "zh": ["zh-CN", "zh-TW"], "ja": ["ja-JP"], "ko": ["ko-KR"],
                "ar": ["ar-SA", "ar-EG"]}
# Voices that return no audio for some sentences (Microsoft bug, checked Nov. 2026):
# still selectable, but never suggested automatically
EDGE_FLAKY = {"ru-RU-DmitryNeural"}
EDGE_REGION = {"de-AT": "reg.AT", "de-CH": "reg.CH", "en-US": "reg.US", "en-GB": "reg.UK",
               "fr-CA": "reg.CA", "fr-BE": "reg.BE", "fr-CH": "reg.CH", "es-MX": "reg.MX",
               "pt-BR": "reg.BR", "nl-BE": "reg.BE", "zh-TW": "reg.TW", "ar-EG": "reg.EG"}
EDGE_DEFAULT = {"de": "de-DE-ChristophNeural", "en": "en-US-AndrewNeural", "fr": "fr-FR-HenriNeural",
                "es": "es-ES-AlvaroNeural", "it": "it-IT-DiegoNeural", "pt": "pt-PT-DuarteNeural",
                "nl": "nl-NL-MaartenNeural", "pl": "pl-PL-MarekNeural", "ru": "ru-RU-SvetlanaNeural",
                "tr": "tr-TR-AhmetNeural", "zh": "zh-CN-YunxiNeural", "ja": "ja-JP-KeitaNeural",
                "ko": "ko-KR-InJoonNeural", "ar": "ar-SA-HamedNeural"}


def _edge_label(v: dict) -> str:
    short, loc = v["ShortName"], v.get("Locale", "")
    name = short[len(loc) + 1:] if short.startswith(loc + "-") else short
    multi = "Multilingual" in name
    name = name.replace("MultilingualNeural", "").replace("Neural", "")
    bits = [T("g.m") if v.get("Gender") == "Male" else T("g.f")]
    if multi:
        bits.append(T("lbl.multi"))
    if EDGE_REGION.get(loc) and not (multi and loc == "en-US"):
        bits.append(T(EDGE_REGION[loc]))
    return f"{name} ({', '.join(bits)})"


def _group_edge(data: list) -> dict:
    """Sort voices per reading language: region, male before female, multilingual last."""
    live = {}
    for lang, locales in EDGE_LOCALES.items():
        # own voices (incl. multilingual ones of the own region); English multilingual voices go last
        own = [v for v in data if v.get("Locale") in locales
               and not ("Multilingual" in v["ShortName"] and v.get("Locale") == "en-US")]
        own.sort(key=lambda v: (locales.index(v["Locale"]), v.get("Gender") != "Male", v["ShortName"]))
        multi = [v for v in data if "Multilingual" in v["ShortName"] and v.get("Locale") == "en-US"]
        multi.sort(key=lambda v: (v.get("Gender") != "Male", v["ShortName"]))
        live[lang] = own + multi
    return live


def _person(short: str) -> str:
    return short.split("-")[-1].replace("MultilingualNeural", "").replace("Neural", "")


class EdgeEngine(Engine):
    key = "edge"
    label = "Edge"
    ext = ".mp3"
    concurrency = 4
    TIMEOUT_BASE = 40.0        # seconds per request (+ 0.12 s per character, at most 150 s)
    _live: dict | None = None        # {"de": [raw voice data], "en": [...]}
    _all: set | None = None          # all voice IDs Microsoft currently offers
    _lock = threading.Lock()

    @classmethod
    def load_voice_list(cls, refresh: bool = False) -> bool:
        """Load the current voice list (refresh=True: ask Microsoft). True if a list is available."""
        if cls._live is not None and not refresh:
            return True
        data = None
        if refresh:            # network request without the lock so the UI does not hang
            try:
                import edge_tts
                data = asyncio.run(edge_tts.list_voices())
                ensure_data_dir()
                EDGE_VOICES_FILE.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            except Exception as e:      # offline or service unreachable: use the saved list
                write_error_log(f"Edge voice list not available: {e!r}")
                data = None
        with cls._lock:
            if data is None:
                if cls._live is not None:
                    return True
                data = None
                for f in (EDGE_VOICES_FILE, EDGE_VOICES_SEED):
                    try:
                        data = json.loads(f.read_text(encoding="utf-8"))
                        break
                    except (OSError, ValueError):
                        continue
                if data is None:
                    return False
            live = _group_edge(data)
            cls._all = {v["ShortName"] for v in data}
            cls._live = live
            return True

    def _raw(self, lang) -> list:
        if self.load_voice_list() and self._live and self._live.get(lang):
            return self._live[lang]
        return _group_edge(EDGE_FALLBACK).get(lang, [])

    def voices(self, lang):
        return [(v["ShortName"], _edge_label(v)) for v in self._raw(lang)]

    def other_voice(self, lang, not_this):
        """Voice 2: preferably a different person of a different gender than voice 1."""
        # never suggest child/cartoon voices (e.g. "Ana") automatically
        raw = [v for v in self._raw(lang) if "Cartoon" not in str(v.get("VoiceTag", ""))
               and v["ShortName"] not in EDGE_FLAKY] or self._raw(lang)
        gender = next((v.get("Gender") for v in self._raw(lang) if v["ShortName"] == not_this), None)
        for v in raw:
            if v.get("Gender") != gender and _person(v["ShortName"]) != _person(not_this):
                return v["ShortName"]
        for v in raw:
            if _person(v["ShortName"]) != _person(not_this):
                return v["ShortName"]
        return not_this

    def default_voice(self, lang):
        ids = [v for v, _ in self.voices(lang)]
        want = EDGE_DEFAULT.get(lang, "")
        return want if want in ids or not ids else ids[0]

    def available(self, voice):
        if not self.load_voice_list() or not self._all:
            return None
        return voice in self._all

    def check(self):
        if importlib.util.find_spec("edge_tts") is None:
            raise NarrationError(T("err.edge_pkg"))

    def synth(self, text, voice, lang, out_path):
        import edge_tts
        rate = f"{int(self.settings.rate):+d}%"

        # Hard time limit: Microsoft's server sometimes stops answering – without a limit
        # VOXA would wait forever and never save (observed Nov. 2026).
        limit = min(150.0, self.TIMEOUT_BASE + len(text) * 0.12)

        async def run():
            await asyncio.wait_for(edge_tts.Communicate(text, voice, rate=rate).save(str(out_path)), limit)

        def run_once():
            loop = asyncio.new_event_loop()
            try:
                loop.run_until_complete(run())
            finally:
                try:
                    loop.run_until_complete(loop.shutdown_asyncgens())
                except Exception:
                    pass
                loop.close()          # does not wait for hanging background threads

        last, no_audio = "", False
        attempts = 6
        for attempt in range(attempts):
            try:
                run_once()
                if out_path.exists() and out_path.stat().st_size > 0:
                    return
                last = "empty response"
            except ValueError as e:          # e.g. invalid voice name
                raise NarrationError(T("err.edge_invalid", voice=voice, detail=e))
            except (asyncio.TimeoutError, TimeoutError):
                last = f"TimeoutError: > {limit:.0f} s"
                no_audio = False
            except Exception as e:
                last = f"{type(e).__name__}: {e}"
                no_audio = type(e).__name__ == "NoAudioReceived"
            if attempt < attempts - 1:
                # Microsoft throttles after many requests ("no audio") – then wait longer
                self.wait((2.5 if no_audio else 1.5) * (attempt + 1))
        if no_audio:       # connected, but the voice fails on this text
            raise NarrationError(T("err.edge_noaudio", voice=voice))
        raise NarrationError(T("err.edge_noanswer", voice=voice, detail=last))


# Freely usable Piper voices (also commercially, e.g. YouTube) – checked Nov. 2026:
# recordings AND base model free (not fine-tuned from "lessac"/"ryan"). Details: VOICE-LICENSES.md
# name: (display name, gender, region, quality, licence)
PIPER_FREE = {
    "de_DE-thorsten-medium": ("Thorsten", "m", None, None, "CC0"),
    "de_DE-kerstin-medium": ("Kerstin", "f", None, None, "CC0"),
    "de_DE-ramona-low": ("Ramona", "f", None, "basic", "M-AILABS"),
    "de_DE-eva_k-x_low": ("Eva K.", "f", None, "verybasic", "M-AILABS"),
    "en_GB-cori-high": ("Cori", "f", "UK", None, "pd"),
    "en_GB-alba-medium": ("Alba", "f", "SCO", None, "CC BY 4.0"),
    "en_GB-jenny_dioco-medium": ("Jenny", "f", "UK", None, "jenny"),
    "en_US-bryce-medium": ("Bryce", "m", "US", None, "pd"),
    "en_US-john-medium": ("John", "m", "US", None, "pd"),
    "en_US-norman-medium": ("Norman", "m", "US", None, "pd"),
    "en_US-joe-medium": ("Joe", "m", "US", None, "CC0"),
    "en_US-mike-medium": ("Mike", "m", "US", None, "CC0"),
    "en_US-kristin-medium": ("Kristin", "f", "US", None, "pd"),
    "en_US-ljspeech-high": ("LJ Speech", "f", "US", None, "pd"),
    "en_US-kathleen-medium": ("Kathleen", "f", "US", None, "CC0"),
    "en_US-libritts-high": ("LibriTTS", None, None, None, "CC BY 4.0"),
    "fr_FR-siwis-medium": ("Siwis", "f", None, None, "CC BY 4.0"),
    "es_ES-davefx-medium": ("Dave", "m", None, None, "CC0"),
    "es_ES-sharvard-medium": ("Sharvard", None, None, None, "CC BY 3.0"),
    "es_MX-ald-medium": ("Ald", "m", "MX", None, "Unlicense"),
    "es_ES-carlfm-x_low": ("Carl", "m", None, "verybasic", "pd"),
    "it_IT-paola-medium": ("Paola", "f", None, None, "CC0"),
    "it_IT-serena-high": ("Serena", "f", None, None, "CC BY 4.0"),
    "it_IT-riccardo-x_low": ("Riccardo", "m", None, "verybasic", "M-AILABS"),
    "pt_PT-tug\u00e3o-medium": ("Tug\u00e3o", None, None, None, "CC0"),
    "pt_BR-cadu-medium": ("Cadu", "m", "BR", None, "CC0"),
    "pt_BR-faber-medium": ("Faber", "m", "BR", None, "CC0"),
    "pt_BR-jeff-medium": ("Jeff", "m", "BR", None, "CC0"),
    "nl_NL-pim-medium": ("Pim", "m", None, None, "CC0"),
    "nl_NL-ronnie-medium": ("Ronnie", "m", None, None, "CC0"),
    "nl_NL-alex-medium": ("Alex", "m", None, None, "CC0"),
    "nl_BE-nathalie-medium": ("Nathalie", "f", "BE", None, "CC0"),
    "nl_BE-rdh-medium": ("RDH", "m", "BE", None, "CC0"),
    "nl_BE-flemishguy-medium": ("Flemish Guy", "m", "BE", None, "CC0"),
    "pl_PL-darkman-medium": ("Darkman", "m", None, None, "CC0"),
    "pl_PL-gosia-medium": ("Gosia", "f", None, None, "CC0"),
    "ru_RU-denis-medium": ("Denis", "m", None, None, "CC0"),
    "ru_RU-dmitri-medium": ("Dmitri", "m", None, None, "CC0"),
    "zh_CN-chaowen-medium": ("Chaowen", "m", None, None, "CC0"),
}
PIPER_SPEAKER_GENDER = {"es_ES-sharvard-medium#M": "m", "es_ES-sharvard-medium#F": "f"}
PIPER_BASE_URL = "https://huggingface.co/rhasspy/piper-voices/resolve/main/"


def piper_gender(vid: str) -> str | None:
    if vid in PIPER_SPEAKER_GENDER:
        return PIPER_SPEAKER_GENDER[vid]
    base, _, spk = vid.partition("#")
    return None if spk else (PIPER_FREE.get(base) or (None, None))[1]


# language_REGION-name-quality, e.g. de_DE-thorsten-medium. The name becomes part of a file name and of
# the download address, so nothing else is accepted (no "/", "\\", ".." or drive letters).
PIPER_NAME_RE = re.compile(r"[a-z]{2,3}_[A-Z]{2}-[\w-]+-(?:x_low|low|medium|high)")


def download_piper_voice(name: str, dest: Path = VOICES_DIR) -> None:
    """Download a Piper voice (also names with special characters such as "tugão")."""
    if not PIPER_NAME_RE.fullmatch(name):
        raise NarrationError(T("err.piper_name", name=name))
    lang_code, speaker_quality = name.split("-", 1)
    speaker, quality = speaker_quality.rsplit("-", 1)
    folder = f"{lang_code.split('_')[0]}/{lang_code}/{speaker}/{quality}/"
    dest.mkdir(parents=True, exist_ok=True)
    for suffix in (".onnx.json", ".onnx"):
        url = urllib.parse.quote(PIPER_BASE_URL + folder + name + suffix, safe=":/")
        target = dest / f"{name}{suffix}"
        tmp = target.with_name(target.name + ".part")
        try:
            with urllib.request.urlopen(url, timeout=60) as r, open(tmp, "wb") as f:
                shutil.copyfileobj(r, f, 1 << 20)
            tmp.replace(target)
        except urllib.error.HTTPError as e:
            if e.code == 404:                   # well-formed name, but Piper has no such voice
                raise NarrationError(T("err.piper_name", name=name)) from e
            raise
        finally:
            tmp.unlink(missing_ok=True)         # no half-downloaded file stays behind


def _piper_label(stem: str) -> tuple[str, str]:
    """(display name with attributes, licence) in the current UI language."""
    if stem not in PIPER_FREE:
        return stem, T("lic.unchecked")
    name, g, reg, q, lic = PIPER_FREE[stem]
    bits = ([T("g.m") if g == "m" else T("g.f")] if g else []) + \
           ([T(f"reg.{reg}")] if reg else []) + ([T(f"q.{q}")] if q else [])
    lic_txt = {"pd": T("lic.pd"), "jenny": T("lic.jenny")}.get(lic, lic)
    return (f"{name} ({', '.join(bits)})" if bits else name), lic_txt


PIPER_MAX_SPEAKERS = 20   # speakers shown per multi-speaker voice


class PiperEngine(Engine):
    key = "piper"
    label = "Piper"
    ext = ".wav"
    concurrency = 1
    DEFAULTS = {"de": "de_DE-thorsten-medium", "en": "en_GB-cori-high", "fr": "fr_FR-siwis-medium",
                "es": "es_ES-davefx-medium", "it": "it_IT-paola-medium", "pt": "pt_PT-tug\u00e3o-medium",
                "nl": "nl_NL-pim-medium", "pl": "pl_PL-darkman-medium", "ru": "ru_RU-denis-medium",
                "zh": "zh_CN-chaowen-medium"}
    _loaded: dict = {}
    _meta: dict = {}
    _lock = threading.Lock()

    @staticmethod
    def _split(voice: str) -> tuple[str, str]:
        base, _, spk = voice.partition("#")
        return base.strip(), spk.strip()

    def _speakers(self, model: Path) -> dict:
        """Speaker names -> ID from the .onnx.json (empty for single-speaker voices)."""
        cfg = model.with_suffix(".onnx.json")
        key = (str(cfg), cfg.stat().st_mtime if cfg.exists() else 0)
        if key not in PiperEngine._meta:
            try:
                data = json.loads(cfg.read_text(encoding="utf-8"))
                m = data.get("speaker_id_map") or {}
                PiperEngine._meta[key] = m if data.get("num_speakers", 1) > 1 else {}
            except Exception:
                PiperEngine._meta[key] = {}
        return PiperEngine._meta[key]

    def voices(self, lang):
        prefix = f"{lang}_"
        out, seen = [], set()
        for p in sorted((q for d in VOICE_DIRS if d.is_dir() for q in d.glob("*.onnx")), key=lambda q: q.name):
            if not p.name.startswith(prefix) or p.stem in seen:
                continue
            seen.add(p.stem)
            name, lic = _piper_label(p.stem)
            spk = self._speakers(p)
            if not spk:
                out.append((p.stem, f"{name} · {lic}"))
                continue
            for sname, _ in sorted(spk.items(), key=lambda kv: kv[1])[:PIPER_MAX_SPEAKERS]:
                out.append((f"{p.stem}#{sname}", f"{name}, {T('lbl.speaker', name=sname)} · {lic}"))
        # known free voices first, in the order of PIPER_FREE
        order = {k: i for i, k in enumerate(PIPER_FREE)}
        out.sort(key=lambda v: (order.get(self._split(v[0])[0], 999), v[0]))
        return out

    def default_voice(self, lang):
        ids = [v[0] for v in self.voices(lang)]
        want = self.DEFAULTS.get(lang, "")
        return want if want in ids or not ids else ids[0]

    def other_voice(self, lang, not_this):
        """Voice 2: preferably a different voice of a different gender than voice 1."""
        g = piper_gender(not_this)
        base = not_this.split("#")[0]
        if g:
            for vid, _ in self.voices(lang):
                if vid.split("#")[0] != base and piper_gender(vid) not in (None, g):
                    return vid
                if vid.split("#")[0] == base and vid != not_this and piper_gender(vid) not in (None, g):
                    return vid
        return super().other_voice(lang, not_this)

    def available(self, voice):
        base, spk = self._split(voice)
        p = Path(base)
        model = p if (p.suffix == ".onnx" and p.is_file()) else find_voice_file(f"{base}.onnx")
        if model is None or not model.is_file():
            return False
        return (spk in self._speakers(model)) if spk else True

    def check(self):
        if importlib.util.find_spec("piper") is None:
            raise NarrationError(T("err.piper_missing"))

    def _model_path(self, voice: str) -> Path:
        base, _ = self._split(voice)
        p = Path(base)
        if p.suffix == ".onnx" and p.is_file():
            return p
        cand = find_voice_file(f"{base}.onnx")
        if cand is not None and cand.is_file():
            return cand
        raise NarrationError(T("err.piper_voice_missing", voice=base))

    def synth(self, text, voice, lang, out_path):
        from piper import PiperVoice
        length_scale = 1.0 / max(0.3, 1.0 + self.settings.rate / 100.0)
        with PiperEngine._lock:
            model = self._model_path(voice)
            path = str(model)
            if path not in PiperEngine._loaded:
                # put extra models (e.g. g2pW for Chinese) into the voice folder, not the working folder
                g2pw = find_voice_file("g2pW")      # bundled or already downloaded; otherwise download into the user folder
                PiperEngine._loaded[path] = PiperVoice.load(path, download_dir=g2pw.parent if g2pw else VOICES_DIR)
            pv = PiperEngine._loaded[path]
            _, spk = self._split(voice)
            speaker_id = None
            if spk:
                spk_map = self._speakers(model)
                if spk not in spk_map:
                    raise NarrationError(T("err.piper_speaker", speaker=spk, model=model.stem))
                speaker_id = int(spk_map[spk])
            with wave.open(str(out_path), "wb") as wf:
                # format first: text without any sound (e.g. only "①") then gives silence instead of an error
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(pv.config.sample_rate)
                if hasattr(pv, "synthesize_wav"):
                    from piper import SynthesisConfig
                    pv.synthesize_wav(text, wf, syn_config=SynthesisConfig(
                        length_scale=length_scale, speaker_id=speaker_id))
                else:  # older piper-tts versions
                    pv.synthesize(text, wf, length_scale=length_scale, speaker_id=speaker_id)


KOKORO_DIRS = [d / "kokoro" for d in VOICE_DIRS]
BATCH_RETRY_WAIT = 120      # seconds to wait before failed chapters of a batch are retried


class KokoroEngine(Engine):
    """Kokoro voices as ONNX (without PyTorch). Pronunciation via misaki/espeak-ng.
    Single voice:  voices/kokoro/<name>/   kokoro.onnx, voice.npy, config.json, meta.json
    Voice pack:    voices/kokoro/<pack>/   kokoro.onnx, config.json, meta.json, voices/<id>.bin
                   (meta.json: {"lang": "en", "voices": {"af_heart": {"name", "gender", "region", "grade", "g2p"}}})"""
    key = "kokoro"
    label = "Kokoro"
    ext = ".wav"
    concurrency = 1
    SAMPLE_RATE = 24000
    MAX_TOKENS = 500            # Kokoro handles at most ~510 phoneme tokens at once
    GRADE_ORDER = ["A", "A-", "B+", "B", "B-", "C+", "C", "C-", "D+", "D", "D-", "F+", "F"]
    DEFAULTS = {"de": "thorsten", "en": "english/am_michael"}
    _sessions: dict = {}
    _packs: dict = {}
    _vocab: dict = {}
    _g2p: dict = {}
    _lock = threading.Lock()

    @staticmethod
    def _meta(d: Path) -> dict:
        try:
            return json.loads((d / "meta.json").read_text(encoding="utf-8"))
        except Exception:
            return {"name": d.name, "lang": "de"}

    def _entries(self) -> list[tuple[str, dict]]:
        """All installed voices: (voice ID, details)."""
        out, seen = [], set()
        dirs = sorted((d for k in KOKORO_DIRS if k.is_dir() for d in k.iterdir()), key=lambda d: d.name)
        for d in dirs:
            if not (d / "kokoro.onnx").is_file() or d.name in seen:
                continue
            seen.add(d.name)
            m = self._meta(d)
            if (d / "voice.npy").is_file():
                out.append((d.name, {"name": m.get("name", d.name), "gender": m.get("gender"),
                                     "lang": m.get("lang", "de"), "license": m.get("license", ""),
                                     "g2p": m.get("g2p", m.get("lang", "de"))}))
            for vid, v in (m.get("voices") or {}).items():
                if (d / "voices" / f"{vid}.bin").is_file() or (d / "voices" / f"{vid}.npy").is_file():
                    out.append((f"{d.name}/{vid}", {**v, "lang": v.get("lang", m.get("lang", "en")),
                                                    "license": v.get("license", m.get("license", ""))}))
        return out

    def voices(self, lang):
        rank = {g: i for i, g in enumerate(self.GRADE_ORDER)}
        found = [(vid, m) for vid, m in self._entries() if m.get("lang") == lang]
        found.sort(key=lambda e: (rank.get(e[1].get("grade", ""), 99), e[1].get("name", "")))
        out = []
        for vid, m in found:
            bits = [T(f"g.{m['gender']}")] if m.get("gender") in ("m", "f") else []
            if m.get("region"):
                bits.append(T(f"reg.{m['region']}"))
            name = m.get("name", vid) + (f" ({', '.join(bits)})" if bits else "")
            extra = " · ".join(x for x in (m.get("grade", ""), m.get("license", "")) if x)
            out.append((vid, f"{name} · {extra}" if extra else name))
        return out

    def default_voice(self, lang):
        ids = [v[0] for v in self.voices(lang)]
        want = self.DEFAULTS.get(lang, "")
        return want if want in ids or not ids else ids[0]

    def other_voice(self, lang, not_this):
        """Voice 2: preferably a voice of a different gender."""
        meta = dict(self._entries())
        g = (meta.get(not_this) or {}).get("gender")
        for vid, _ in self.voices(lang):
            if vid != not_this and g and (meta.get(vid) or {}).get("gender") not in (None, g):
                return vid
        return super().other_voice(lang, not_this)

    def available(self, voice):
        return voice in dict(self._entries())

    def check(self):
        for mod in ("onnxruntime", "numpy", "misaki", "phonemizer", "espeakng_loader"):
            if importlib.util.find_spec(mod) is None:
                raise NarrationError(T("err.kokoro_missing"))

    def _phonemes(self, text: str, g2p: str) -> str:
        if g2p not in KokoroEngine._g2p:
            if g2p == "de":
                from misaki.de import DEG2P
                KokoroEngine._g2p[g2p] = DEG2P()
            else:                                   # e.g. en-us, en-gb: espeak-ng with Kokoro phonemes
                from misaki.espeak import EspeakG2P
                KokoroEngine._g2p[g2p] = EspeakG2P(language=g2p)
        ps, _ = KokoroEngine._g2p[g2p](text)
        return (ps or "").replace("ʏ", "y")    # Kokoro does not know "ʏ" (short ü) – tip from Thorsten-Voice

    def _load(self, voice: str):
        meta = dict(self._entries()).get(voice)
        if meta is None:
            raise NarrationError(T("err.voice_gone", engine="Kokoro", voices=voice))
        folder, _, vid = voice.partition("/")
        d = next((k / folder for k in KOKORO_DIRS if (k / folder / "kokoro.onnx").is_file()), KOKORO_DIRS[-1] / folder)
        import numpy as np
        mkey = str(d / "kokoro.onnx")
        if mkey not in KokoroEngine._sessions:
            import onnxruntime as ort
            KokoroEngine._sessions[mkey] = ort.InferenceSession(mkey, providers=["CPUExecutionProvider"])
            KokoroEngine._vocab[mkey] = json.loads((d / "config.json").read_text(encoding="utf-8"))["vocab"]
        if voice not in KokoroEngine._packs:
            if not vid:
                pack = np.load(d / "voice.npy")
            elif (d / "voices" / f"{vid}.npy").is_file():
                pack = np.load(d / "voices" / f"{vid}.npy")
            else:
                pack = np.fromfile(d / "voices" / f"{vid}.bin", dtype="<f4")
            KokoroEngine._packs[voice] = pack.reshape(-1, 256).astype(np.float32)
        return KokoroEngine._sessions[mkey], KokoroEngine._packs[voice], KokoroEngine._vocab[mkey], meta

    def _pieces(self, text: str, g2p: str, vocab: dict) -> list[list[int]]:
        """Phoneme IDs; split overly long parts at sentence, comma or word boundaries."""
        ids = [vocab[c] for c in self._phonemes(text, g2p) if c in vocab]
        if len(ids) <= self.MAX_TOKENS:
            return [ids] if ids else []
        parts = split_sentences(text)
        if len(parts) < 2:
            parts = [p for p in re.split(r"(?<=[,;:–—])\s+", text) if p.strip()]
        if len(parts) < 2:
            words = text.split()
            if len(words) < 2:
                return [ids[: self.MAX_TOKENS]]
            half = len(words) // 2
            parts = [" ".join(words[:half]), " ".join(words[half:])]
        out: list[list[int]] = []
        for part in parts:
            out += self._pieces(part, g2p, vocab)
        return out

    def synth(self, text, voice, lang, out_path):
        import numpy as np
        speed = float(min(2.0, max(0.5, 1.0 + self.settings.rate / 100.0)))
        chunks = []
        with KokoroEngine._lock:
            sess, pack, vocab, meta = self._load(voice)
            gap = np.zeros(int(0.12 * self.SAMPLE_RATE), np.float32)
            for ids in self._pieces(text, meta.get("g2p", "de"), vocab):
                style = pack[min(len(ids), len(pack)) - 1][None, :]
                wav = sess.run(["waveform"], {"input_ids": np.array([[0, *ids, 0]], np.int64),
                                              "style": style, "speed": np.array([speed], np.float32)})[0]
                if chunks:
                    chunks.append(gap)
                chunks.append(np.asarray(wav, np.float32).ravel())
        audio = np.concatenate(chunks) if chunks else np.zeros(int(0.2 * self.SAMPLE_RATE), np.float32)
        pcm = (np.clip(audio, -1.0, 1.0) * 32767).astype("<i2")
        with wave.open(str(out_path), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(self.SAMPLE_RATE)
            w.writeframes(pcm.tobytes())


ELEVEN_PRESET = [
    ("JBFqnCBsd6RMkjVDRZzb", "George"),
    ("EXAVITQu4vr4xnSDxMaL", "Sarah"),
    ("pNInz6obpgDQGcFmaJgB", "Adam"),
    ("onwK4e9ZLuTAKqWW03F9", "Daniel"),
    ("21m00Tcm4TlvDq8ikWAM", "Rachel"),
]


class ElevenLabsEngine(Engine):
    key = "elevenlabs"
    label = "ElevenLabs"
    ext = ".mp3"
    concurrency = 2
    API = "https://api.elevenlabs.io/v1"
    MODELS = ["eleven_multilingual_v2", "eleven_v3", "eleven_flash_v2_5", "eleven_turbo_v2_5"]
    _voice_list: list | None = None

    def _request(self, method: str, path: str, body=None, timeout: int = 180):
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(self.API + path, data=data, method=method, headers={
            "xi-api-key": (self.settings.elevenlabs_key or "").strip(),
            "Content-Type": "application/json",
            "Accept": "audio/mpeg, application/json",
        })
        return urllib.request.urlopen(req, timeout=timeout)

    def fetch_voices(self) -> list[tuple[str, str]]:
        self.check()
        try:
            with self._request("GET", "/voices", timeout=30) as r:
                data = json.load(r)
        except urllib.error.HTTPError as e:
            raise NarrationError(T("err.eleven_voices", code=e.code))
        except urllib.error.URLError as e:
            raise NarrationError(T("err.eleven_unreachable", detail=e.reason))
        ElevenLabsEngine._voice_list = [(v["voice_id"], v.get("name") or v["voice_id"])
                                        for v in data.get("voices", [])]
        return ElevenLabsEngine._voice_list

    def voices(self, lang):
        return list(ElevenLabsEngine._voice_list or ELEVEN_PRESET)

    def cache_tag(self):
        return f"rate={self.settings.rate};model={self.settings.elevenlabs_model}"

    def check(self):
        if not (self.settings.elevenlabs_key or "").strip():
            raise NarrationError(T("err.eleven_key"))

    def synth(self, text, voice, lang, out_path):
        model = self.settings.elevenlabs_model or "eleven_multilingual_v2"
        body = {"text": text, "model_id": model,
                "voice_settings": {"stability": 0.5, "similarity_boost": 0.75}}
        if self.settings.rate:
            body["voice_settings"]["speed"] = round(min(1.2, max(0.7, 1 + self.settings.rate / 100)), 2)
        if model in ("eleven_flash_v2_5", "eleven_turbo_v2_5"):
            body["language_code"] = lang
        last = ""
        for attempt in range(4):
            try:
                # quote: a voice ID is one path segment – "/" or "?" in it must not change the address
                with self._request("POST", f"/text-to-speech/{urllib.parse.quote(voice, safe='')}"
                                           "?output_format=mp3_44100_128", body) as r:
                    out_path.write_bytes(r.read())
                return
            except urllib.error.HTTPError as e:
                detail = e.read().decode("utf-8", "replace")[:300]
                temporary = e.code in (429, 500, 502, 503, 504)
                if temporary and attempt < 3:
                    last = f"HTTP {e.code}"
                    self.wait(3 * (attempt + 1))
                    continue
                hint = T(f"err.eleven_{e.code}") if e.code in (401, 402, 404) else ""
                # wrong key, no credits, unknown voice …: the other sections would fail the same way
                raise (NarrationError if temporary else FatalNarrationError)(
                    T("err.eleven_http", code=e.code, hint=hint, detail=detail))
            except urllib.error.URLError as e:
                last = str(e.reason)
                self.wait(3 * (attempt + 1))
        raise NarrationError(T("err.eleven_unreachable", detail=last))


class TestEngine(Engine):
    """Generates test tones instead of speech – to check the installation without internet/voices."""
    key = "test"
    label = "Test"
    ext = ".wav"
    concurrency = 2

    def voices(self, lang):
        return [("ton", "Testton")]

    def synth(self, text, voice, lang, out_path):
        dur = max(0.3, len(text) / 15.0 / max(0.3, 1 + self.settings.rate / 100))
        freq = 440 + 40 * SPEECH_LANGS.index(lang) if lang in SPEECH_LANGS else 660
        run_ffmpeg(["-f", "lavfi", "-i", f"sine=frequency={freq}:duration={dur:.3f}",
                    "-ac", "1", "-ar", "22050", str(out_path)])


ENGINES: dict[str, type[Engine]] = {
    "edge": EdgeEngine, "piper": PiperEngine, "kokoro": KokoroEngine, "elevenlabs": ElevenLabsEngine,
    "test": TestEngine,
}
GUI_ENGINES = ["edge", "piper", "kokoro", "elevenlabs"]


def make_engine(settings: Settings, key: str | None = None) -> Engine:
    k = key or settings.engine
    if k not in ENGINES:
        raise NarrationError(T("err.unknown_engine", engine=k))
    return ENGINES[k](settings)


# ════════════════════════════════════════════════════════════════════════════
#  Narration
# ════════════════════════════════════════════════════════════════════════════

@dataclass
class Segment:
    display: str       # original text (for subtitles)
    spoken: str        # text that is spoken (after the pronunciation dictionary)
    lang: str
    role: str          # narrator | dialog | special
    voice: str
    pause_after: int   # ms


def prepare_segments(text: str, settings: Settings, engine: Engine,
                     warnings: list | None = None) -> list[Segment]:
    regions, warn = split_special(clean_document(text, settings.clean_markdown),
                                  settings.special_start, settings.special_end)
    if not settings.special_enabled:
        if any(sp for sp, _, _ in regions) and warnings is not None:
            warnings.append(T("warn.voice2_off"))
        regions = [(False, t, inline) for _, t, inline in regions]
    elif warnings is not None:
        warnings.extend(warn)
    # blocks with flags: (kind, text, special, belongs_to_previous_paragraph)
    blocks: list[tuple[str, str, bool, bool]] = []
    for special, region, inline in regions:
        rb = parse_blocks(region, settings.clean_markdown, whole_document=False)
        for i, (kind, body) in enumerate(rb):
            blocks.append((kind, body, special, inline and i == 0 and bool(blocks)))
    lex = Lexicon(settings.lexicon_path or default_lexicon_path())
    fixed = settings.language if settings.language in SPEECH_LANGS else None
    # main language of the whole text – used for paragraphs without clear features (headings, names …)
    dominant = fixed or detect_language(" ".join(b[1] for b in blocks if b[0] != "break"), "de")
    segs: list[Segment] = []

    @functools.lru_cache(maxsize=None)       # Piper/Kokoro read the voice folders for every lookup
    def voice(lang: str, role: str) -> str:
        v = settings.voice_for(engine.key, lang, role)
        if v:
            return v
        if role == "dialog":
            return voice(lang, "narrator")
        if role == "special":
            return engine.other_voice(lang, voice(lang, "narrator"))
        return engine.default_voice(lang)

    for kind, body, special, joined in blocks:
        if kind == "break":
            if segs:
                segs[-1].pause_after = max(segs[-1].pause_after, BREAK_PAUSE_MS)
            continue
        if joined and segs:                      # switch in mid-paragraph: only a short pause
            segs[-1].pause_after = SPAN_GAP_MS
        lang = fixed or detect_language(body, dominant)
        voices = {"narrator": voice(lang, "narrator"), "dialog": voice(lang, "dialog"),
                  "special": voice(lang, "special")}
        if special:
            parts = [("special", body)]
        elif kind == "para" and voices["dialog"] != voices["narrator"]:
            parts = split_dialogue(body)
        else:
            parts = [("narrator", body)]
        start_i = len(segs)
        for role, span in parts:
            before = len(segs)
            for chunk in chunk_text(span):
                spoken = speakable(lex.apply(chunk, lang))
                if has_speakable(spoken):
                    segs.append(Segment(chunk, spoken, lang, role, voices[role], SENTENCE_GAP_MS))
            if len(segs) > before:
                segs[-1].pause_after = SPAN_GAP_MS
        if len(segs) > start_i:
            segs[-1].pause_after = HEADING_PAUSE_MS if kind == "heading" else int(settings.paragraph_pause)
    return segs


def _segment_hash(engine: Engine, seg: Segment) -> str:
    raw = json.dumps([engine.key, engine.cache_tag(), seg.voice, seg.lang, seg.spoken], ensure_ascii=False)
    return hashlib.sha1(raw.encode("utf-8"), usedforsecurity=False).hexdigest()   # cache key, not a secret


def synthesize_all(segs, engine, settings, work: Path, progress, cancel) -> list[Path]:
    store = CACHE_DIR if settings.use_cache else work
    store.mkdir(parents=True, exist_ok=True)
    stop = threading.Event()
    engine.stop = stop
    results: list[Path | None] = [None] * len(segs)

    def job(i: int):
        if stop.is_set() or (cancel and cancel.is_set()):
            raise Cancelled()
        seg = segs[i]
        h = _segment_hash(engine, seg)
        target = store / f"{h}.wav"
        if target.is_file() and target.stat().st_size > 44:
            return i, target
        raw = work / f"{i:05d}{engine.ext}"
        try:
            engine.synth(seg.spoken, seg.voice, seg.lang, raw)
        except FatalNarrationError:
            stop.set()                   # the other sections would fail the same way – do not start them
            raise
        except Cancelled:
            raise
        except NarrationError as e:      # name the section, so the text that causes it can be found
            raise NarrationError(T("err.segment", n=i + 1, text=seg.display[:50], detail=e)) from e
        except Exception as e:
            raise NarrationError(T("err.segment", n=i + 1, text=seg.display[:50],
                                   detail=f"{type(e).__name__}: {e}")) from e
        part = store / f"{h}.{i}.part.wav"
        run_ffmpeg(["-i", str(raw), "-ac", "1", "-ar", str(SAMPLE_RATE), "-c:a", "pcm_s16le", str(part)])
        os.replace(part, target)
        raw.unlink(missing_ok=True)
        return i, target

    done = 0
    failed: list[int] = []
    ex = cf.ThreadPoolExecutor(max_workers=max(1, engine.concurrency))
    try:
        index = {ex.submit(job, i): i for i in range(len(segs))}
        pending = set(index)
        while pending:
            if cancel and cancel.is_set():
                raise Cancelled()
            finished, pending = cf.wait(pending, timeout=0.3, return_when=cf.FIRST_COMPLETED)
            for f in finished:
                try:
                    i, path = f.result()
                except FatalNarrationError:
                    raise                        # e.g. wrong API key: do not try every section first
                except Cancelled:
                    continue                     # not started after a permanent error elsewhere (raised above)
                except NarrationError:
                    failed.append(index[f])      # try again later
                    continue
                results[i] = path
                done += 1
                progress(done, len(segs), T("prog.speaking", done=done, total=len(segs)))
        # second round: single failures (e.g. Microsoft throttling briefly) should not abort everything
        if failed:
            for _ in range(60):                  # 30 s pause, cancelling stays possible
                if cancel and cancel.is_set():
                    raise Cancelled()
                time.sleep(0.5)
            for i in sorted(failed):
                if cancel and cancel.is_set():
                    raise Cancelled()
                i, path = job(i)                 # if it fails again, the error is reported
                results[i] = path
                done += 1
                progress(done, len(segs), T("prog.speaking", done=done, total=len(segs)))
    except BaseException:
        stop.set()
        ex.shutdown(wait=False, cancel_futures=True)   # do not wait for running requests
        raise
    ex.shutdown(wait=True)
    return results  # type: ignore[return-value]


def assemble(parts: list[tuple[Path, int]], out_wav: Path) -> list[tuple[float, float]]:
    """Joins all parts with pauses into one WAV; returns start/end per part (seconds)."""
    timings = []
    with wave.open(str(out_wav), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SAMPLE_RATE)
        pos = 0

        def write(data: bytes):
            nonlocal pos
            w.writeframes(data)
            pos += len(data) // 2

        def silence(ms: int) -> bytes:
            return b"\x00\x00" * int(SAMPLE_RATE * ms / 1000)

        write(silence(LEAD_MS))
        for path, pause in parts:
            with wave.open(str(path), "rb") as r:
                if (r.getnchannels(), r.getsampwidth(), r.getframerate()) != (1, 2, SAMPLE_RATE):
                    raise NarrationError(T("err.audio_format", file=path.name))
                frames = r.readframes(r.getnframes())
            start = pos / SAMPLE_RATE
            write(frames)
            timings.append((start, pos / SAMPLE_RATE))
            write(silence(pause))
        write(silence(TAIL_MS))
    return timings


def export_audio(src: Path, dst: Path, fmt: str, normalize: bool, title: str = "") -> None:
    args = ["-i", str(src)]
    if normalize:
        args += ["-af", "loudnorm=I=-16:TP=-1.5:LRA=11"]
    args += ["-ar", "44100", "-ac", "1"]
    if fmt == "mp3":
        args += ["-c:a", "libmp3lame", "-b:a", "128k", "-id3v2_version", "3"]
    else:
        args += ["-c:a", "pcm_s16le"]
    if title:
        args += ["-metadata", f"title={title}"]
    tmp = dst.with_name(dst.stem + ".part" + dst.suffix)
    run_ffmpeg(args + [str(tmp)])
    try:
        os.replace(tmp, dst)
    except PermissionError:
        tmp.unlink(missing_ok=True)
        raise NarrationError(T("err.file_open", file=dst.name))


def _srt_time(t: float) -> str:
    ms = int(round(max(0.0, t) * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def split_cues(text: str, max_len: int = 84) -> list[str]:
    cues = []
    for s in split_sentences(text) or [text]:
        while len(s) > max_len:
            cut = max(s.rfind(", ", 0, max_len), s.rfind("; ", 0, max_len),
                      s.rfind(": ", 0, max_len), s.rfind(" – ", 0, max_len))
            if cut < max_len * 0.4:
                cut = s.rfind(" ", 0, max_len)
            if cut <= 0:
                cut = max_len - 1
            cues.append(s[:cut + 1].strip())
            s = s[cut + 1:].strip()
        if s:
            cues.append(s)
    return cues


def write_srt(segs: list[Segment], timings: list[tuple[float, float]], path: Path) -> int:
    cues = []
    for seg, (start, end) in zip(segs, timings):
        pieces = split_cues(seg.display)
        weights = [len(p) + 6 for p in pieces]
        total = sum(weights) or 1
        t = start
        for piece, wgt in zip(pieces, weights):
            d = (end - start) * wgt / total
            cues.append((t, t + d, piece))
            t += d
    out = []
    for n, (a, b, txt) in enumerate(cues, 1):
        out.append(f"{n}\n{_srt_time(a)} --> {_srt_time(b)}\n" + "\n".join(textwrap.wrap(txt, 42) or [txt]) + "\n")
    path.write_text("\n".join(out), encoding="utf-8")
    return len(cues)


def fmt_duration(sec: float) -> str:
    sec = int(round(sec))
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    return T("dur.h", h=h, m=f"{m:02d}", s=f"{s:02d}") if h else T("dur.min", m=m, s=f"{s:02d}")


def narrate(text: str, out_path: str | Path, settings: Settings, *, title: str = "",
            limit_chars: int = 0, progress=None, log=None, cancel: threading.Event | None = None) -> dict:
    """Main function: text → audio file (+ optional .srt). Returns a summary."""
    progress = progress or (lambda done, total, msg="": None)
    log = log or (lambda msg: None)
    out_path = Path(out_path)
    fmt = "wav" if out_path.suffix.lower() == ".wav" else "mp3"
    # "Chapter 1.5" or "Kapitel 3. Teil" carry no file type: append it instead of cutting the name at the dot
    out_path = out_path.with_suffix("." + fmt) if out_path.suffix.lower() in (".mp3", ".wav") \
        else out_path.with_name(f"{out_path.name}.{fmt}")

    engine = make_engine(settings)
    engine.check()
    ffmpeg_exe()
    warnings: list[str] = []
    segs = prepare_segments(text, settings, engine, warnings)
    for w in warnings:
        log(T("log.note", text=w))
    if limit_chars:
        kept, n = [], 0
        for s in segs:
            kept.append(s)
            n += len(s.spoken)
            if n >= limit_chars:
                break
        segs = kept
    if not segs:
        raise NarrationError(T("err.no_text"))
    engine.validate({s.voice for s in segs})
    chars = sum(len(s.spoken) for s in segs)
    langs = sorted({s.lang for s in segs})
    log(T("log.summary", segments=len(segs), chars=fmt_int(chars), langs=", ".join(langs),
          engine=engine_label(engine.key)))
    used = []
    for seg in segs:
        tag = f"{seg.voice} ({T('role.' + seg.role)})"
        if tag not in used:
            used.append(tag)
    log(T("log.voices", voices=", ".join(used)))

    work = Path(tempfile.mkdtemp(prefix="voxa_work_"))
    try:
        wavs = synthesize_all(segs, engine, settings, work, progress, cancel)
        if cancel and cancel.is_set():
            raise Cancelled()
        progress(len(segs), len(segs), T("prog.joining"))
        joined = work / "gesamt.wav"
        timings = assemble([(w, s.pause_after) for w, s in zip(wavs, segs)], joined)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        export_audio(joined, out_path, fmt, settings.normalize, title or out_path.stem)
        srt_path = None
        if settings.srt and not limit_chars:
            srt_path = out_path.with_suffix(".srt")
            write_srt(segs, timings, srt_path)
        duration = timings[-1][1] + TAIL_MS / 1000
        log(T("log.saved", file=out_path, duration=fmt_duration(duration)) + (f" + {srt_path.name}" if srt_path else ""))
        return {"audio": out_path, "srt": srt_path, "dauer": duration, "abschnitte": len(segs), "zeichen": chars}
    finally:
        shutil.rmtree(work, ignore_errors=True)


def unique_path(p: Path) -> Path:
    """Returns a free file name: name.mp3, name (2).mp3, name (3).mp3 …"""
    if not p.exists():
        return p
    i = 2
    while True:
        cand = p.with_name(f"{p.stem} ({i}){p.suffix}")
        if not cand.exists():
            return cand
        i += 1


def safe_filename(name: str) -> str:
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", name).strip(" .")[:80].strip(" .")
    if re.fullmatch(r"(?i)(con|prn|aux|nul|com\d|lpt\d)(\..*)?", name):     # Windows device names
        name = "_" + name
    return name


def natural_key(p: str | Path):
    return [int(t) if t.isdecimal() else t.lower() for t in re.split(r"(\d+)", Path(p).name)]


def open_path(p: str | Path) -> None:
    p = str(p)
    try:
        if sys.platform.startswith("win"):
            os.startfile(p)  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", p])
        else:
            subprocess.Popen(["xdg-open", p])
    except Exception:
        pass


def write_error_log(text: str) -> None:
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        if ERROR_LOG.exists() and ERROR_LOG.stat().st_size > 2_000_000:   # do not let it grow forever
            ERROR_LOG.replace(ERROR_LOG.with_suffix(".old.log"))
        with open(ERROR_LOG, "a", encoding="utf-8") as f:
            f.write(f"\n=== {time.strftime('%Y-%m-%d %H:%M:%S')} · {APP_NAME} {APP_VERSION} ===\n{text}\n")
    except OSError:
        pass


def voice_display(vid: str, name: str) -> str:
    return name if name == vid else f"{name} – {vid}"


def voice_id_from_display(s: str) -> str:
    s = (s or "").strip()
    # voice IDs are never in brackets – that is how "(same as narrator)" is recognised in every language
    if not s or s == T("same_as_narrator") or (s.startswith("(") and s.endswith(")")):
        return ""
    return s.rsplit(" – ", 1)[1].strip() if " – " in s else s


# ════════════════════════════════════════════════════════════════════════════
#  User interface
# ════════════════════════════════════════════════════════════════════════════

def sample_text(code: str) -> str:
    """Sample text for the text box in the requested language (fallback: English)."""
    if code == _UI["lang"]:
        return T("sample.text")
    if code != "en":
        try:
            t = json.loads((LANG_DIR / f"{code}.json").read_text(encoding="utf-8")).get("sample.text")
            if t:
                return t
        except Exception:
            pass
    return TEXTS_EN["sample.text"]


def is_sample_text(text: str) -> bool:
    """True if the text box still contains an unchanged sample text (in any language)."""
    norm = " ".join((text or "").split())
    return bool(norm) and any(norm == " ".join(sample_text(c).split()) for c, _ in UI_LANGS)


GUI_LANGS = SPEECH_LANGS    # reading languages


THEMES = {      # colours of sunjindou.de: violet black + gold (novel) + mint (interaction)
    "dark": {"bg": "#0B0A10", "bg2": "#121019", "bg3": "#1A1725", "field": "#121019",
               "field_fill": "#0B0A0F", "fg": "#F0EBE1", "ink2": "#CFC7BC", "muted": "#968FA6",
               "button": "#1A1725", "button_active": "#24212F", "border": "#27262E", "line": "#212026",
               "line2": "#323136", "accent": "#D8A34A", "gold": "#D8A34A", "gold_text": "#D8A34A",
               "mint": "#5FE3C0", "select": "#513F29", "log": "#968FA6", "on_gold": "#160F04",
               "acc_dis_fg": "#2E2414"},
    "light": {"bg": "#F3EEE4", "bg2": "#FBF8F2", "bg3": "#ECE5D8", "field": "#FBF8F2",
             "field_fill": "#FEFEFD", "fg": "#1A1622", "ink2": "#3B3546", "muted": "#6F6880",
             "button": "#FBF8F2", "button_active": "#ECE5D8", "border": "#E2DFDA", "line": "#DDD9D0",
             "line2": "#CFCAC1", "accent": "#9A6B1E", "gold": "#D8A34A", "gold_text": "#9A6B1E",
             "mint": "#1E9E80", "select": "#EFDAB7", "log": "#6F6880", "on_gold": "#160F04",
             "acc_dis_fg": "#8A7350"},
}

_FONTS_LOADED = False


def _voxa_design_ok() -> bool:
    return all((UI_DIR / t / "card.png").exists() for t in ("dark", "light"))


def _load_brand_fonts() -> None:
    """Load the website fonts (Archivo, Spectral, IBM Plex Mono – OFL) for this program only."""
    global _FONTS_LOADED
    if _FONTS_LOADED or not sys.platform.startswith("win"):
        return
    _FONTS_LOADED = True
    try:
        import ctypes
        for f in sorted((UI_DIR / "fonts").glob("*.ttf")):
            ctypes.windll.gdi32.AddFontResourceExW(str(f), 0x10, 0)      # FR_PRIVATE: not installed system-wide
    except Exception:
        pass


def _have_sun_valley() -> bool:
    return importlib.util.find_spec("sv_ttk") is not None


def system_prefers_dark() -> bool:
    """Windows: is the "default app mode" in the colour settings set to dark?"""
    if not sys.platform.startswith("win"):
        return False
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
            return winreg.QueryValueEx(k, "AppsUseLightTheme")[0] == 0
    except Exception:
        return False


class Tooltip:
    """Small tooltip when hovering with the mouse."""

    def __init__(self, widget, text: str, colors):
        self.widget, self.text, self.colors, self.tip = widget, text, colors, None
        widget.bind("<Enter>", self.show, add="+")
        widget.bind("<Leave>", self.hide, add="+")
        widget.bind("<ButtonPress>", self.hide, add="+")

    def show(self, _=None):
        if self.tip:
            return
        c = self.colors()
        x = self.widget.winfo_rootx() - 260
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + 6
        self.tip = tk.Toplevel(self.widget)
        self.tip.wm_overrideredirect(True)
        self.tip.wm_geometry(f"+{max(0, x)}+{y}")
        try:
            from tkinter import font as tkfont
            fnt = tkfont.Font(root=self.widget, name="VoxaBody", exists=True)
        except tk.TclError:
            fnt = ("Segoe UI", 9)
        tk.Label(self.tip, text=self.text, justify="left", wraplength=320, padx=12, pady=8,
                 background=c.get("bg3", c["field"]), foreground=c.get("ink2", c["fg"]), relief="flat",
                 borderwidth=0, highlightthickness=1, highlightbackground=c.get("line2", c["border"]),
                 font=fnt).pack()

    def hide(self, _=None):
        if self.tip:
            self.tip.destroy()
            self.tip = None


class App:
    def __init__(self, _selftest: bool = False):
        self.s = Settings.load()
        self.s.ui_lang = set_ui_lang(self.s.ui_lang)
        _load_brand_fonts()
        self.root = tk.Tk()
        self._theme_imgs: dict = {}
        self._card_styles: set = set()
        self._fonts: dict = {}
        self._brand = self._load_brand_images()
        self.root.title(T("app.title", app=APP_NAME))
        self.root.geometry("1280x840")
        self.root.minsize(1080, 700)
        self.q: queue.Queue = queue.Queue()
        self.cancel = threading.Event()
        self.busy = False
        self.current_file: Path | None = None
        self.opt_win = None
        self.voice_widgets: dict[tuple[str, str], ttk.Combobox] = {}
        self.cur_engine = self.s.engine if self.s.engine in GUI_ENGINES else "edge"
        self._build()
        self._apply_settings_to_ui()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.root.report_callback_exception = self._tk_error
        self.root.after(100, self._poll)
        if not _selftest:
            threading.Thread(target=self._refresh_edge_voices, daemon=True).start()

    def _refresh_edge_voices(self):
        ok = EdgeEngine.load_voice_list(refresh=True)
        self.q.put(("edge_voices", ok, None))

    # ── Layout ──────────────────────────────────────────────────────────────
    def _load_brand_images(self) -> dict:
        """Load logo, word mark, aura and window icon (missing files are skipped)."""
        out: dict = {}

        def img(path):
            try:
                return tk.PhotoImage(master=self.root, file=str(path)) if path.exists() else None
            except tk.TclError:
                return None
        out["v"] = img(UI_DIR / "logo_v.png")
        for t in ("dark", "light"):
            out["word_" + t] = img(UI_DIR / f"logo_word_{t}.png")
            out["aura_" + t] = img(UI_DIR / t / "aura.png")
        icons = [i for i in (img(UI_DIR / "voxa_64.png"), img(UI_DIR / "voxa_32.png"), img(UI_DIR / "voxa_16.png")) if i]
        out["icons"] = icons
        try:
            if sys.platform.startswith("win") and APP_ICON is not None:
                self.root.iconbitmap(default=str(APP_ICON))
            elif icons:
                self.root.iconphoto(True, *icons)
        except tk.TclError:
            pass
        return out

    def _side_wheel(self, e):
        """The mouse wheel over the sidebar scrolls it (only if it overflows)."""
        try:
            w, sb, cv = e.widget, self.side_sb, self.side_canvas
            if isinstance(w, str) or not sb.winfo_exists() or not sb.winfo_ismapped():
                return
            if w.winfo_toplevel() is not self.root or not str(w).startswith(str(self.side_wrap)):
                return
            if w.winfo_class() in ("TCombobox", "TSpinbox", "TScale"):
                return
            step = -1 if (getattr(e, "num", 0) == 4 or getattr(e, "delta", 0) > 0) else 1
            cv.yview_scroll(step * 3, "units")
        except (tk.TclError, AttributeError):
            pass

    def _make_fonts(self):
        """Fonts as on sunjindou.de – with fallbacks for languages they do not cover."""
        from tkinter import font as tkfont
        fam = set(tkfont.families(self.root))
        default = tkfont.nametofont("TkDefaultFont", root=self.root).actual("family")

        def pick(*names):
            return next((n for n in names if n and n in fam), default)
        lang = _UI["lang"]
        cjk = UI_FONTS.get(lang) if UI_FONTS.get(lang) in fam else None
        latin = not cjk and lang not in ("ru", "ar")
        body = cjk or pick("Archivo" if latin else "", "Segoe UI")
        strong = cjk or pick("Archivo SemiBold" if latin else "", "Segoe UI Semibold")
        mono = pick("IBM Plex Mono", "Cascadia Mono", "Consolas", "Courier New")
        kicker = cjk or (strong if lang == "ar" else pick("IBM Plex Mono Medium", "IBM Plex Mono", "Consolas"))
        editor = cjk or (body if lang == "ar" else pick("Spectral", "Georgia", "Cambria"))
        title = pick("Spectral", "Georgia")
        bold_strong = "bold" if strong in (body, cjk, default, "Segoe UI") else "normal"
        spec = {"VoxaBody": (body, 10, "normal"), "VoxaStrong": (strong, 10, bold_strong),
                "VoxaKicker": (kicker, 9, "bold" if kicker == cjk else "normal"),
                "VoxaMono": (mono, 9, "normal"), "VoxaEditor": (editor, 13, "normal"),
                "VoxaTitle": (title, 20, "bold")}
        for name, (f, size, weight) in spec.items():
            # keep the first Font object: replacing it makes Python delete the named font
            # on clean-up – Tk then falls back to a large default font.
            if name in self._fonts:
                self._fonts[name].configure(family=f, size=size, weight=weight)
            else:
                self._fonts[name] = tkfont.Font(root=self.root, name=name, family=f, size=size, weight=weight)
        for n in ("TkDefaultFont", "TkTextFont", "TkMenuFont"):
            try:
                tkfont.nametofont(n, root=self.root).configure(family=body, size=10)
            except tk.TclError:
                pass

    def _build(self):
        r = self.root
        sv = _have_sun_valley()
        self._make_fonts()

        def card(parent, **kw):
            return ttk.Frame(parent, style="Card.TFrame", padding=kw.pop("padding", (16, 12, 16, 14)), **kw)

        # ── Header: logo, word mark, aura as on sunjindou.de ──
        hdr = self.header = tk.Canvas(r, height=78, highlightthickness=0, borderwidth=0)
        hdr.pack(fill="x")
        B, H = self._brand, {}
        H["aura"] = hdr.create_image(0, 0, anchor="nw")
        x = 24
        if B.get("v") and B.get("word_dark"):
            H["v"] = hdr.create_image(x, 39, anchor="w", image=B["v"])
            x += B["v"].width() + 10
            H["word"] = hdr.create_image(x, 41, anchor="w", image=B["word_dark"])
            x += B["word_dark"].width() + 20
        else:
            H["title"] = hdr.create_text(x, 39, anchor="w", text=APP_NAME, font="VoxaTitle")
            x += self._fonts["VoxaTitle"].measure(APP_NAME) + 20
        H["div"] = hdr.create_line(x, 29, x, 51)
        sub = T("app.slogan")
        H["kick"] = hdr.create_text(x + 18, 40, anchor="w", text=sub.upper(), font="VoxaKicker")
        H["line"] = hdr.create_line(0, 77, 6000, 77)
        self._hdr = H
        right = ttk.Frame(hdr)
        self.dark_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(right, text=T("chk.dark"), variable=self.dark_var, style="Switch.TCheckbutton",
                        command=self._toggle_dark).pack(side="right")
        ttk.Button(right, text=T("btn.options"), command=self.open_options).pack(side="right", padx=(0, 18))
        win = hdr.create_window(1200, 39, anchor="e", window=right)
        hdr.bind("<Configure>", lambda e: hdr.coords(win, e.width - 24, 39))

        # ── Toolbar ──
        bar = ttk.Frame(r, padding=(22, 14, 22, 12))
        bar.pack(fill="x")
        ttk.Button(bar, text=T("btn.open"), command=self.open_file).pack(side="left")
        ttk.Button(bar, text=T("btn.save_text"), command=self.save_text).pack(side="left", padx=6)
        ttk.Button(bar, text=T("btn.clear"), command=self.clear_text).pack(side="left")
        ttk.Separator(bar, orient="vertical").pack(side="left", fill="y", padx=14, pady=6)
        ttk.Button(bar, text=T("btn.batch"), command=self.batch).pack(side="left")
        self.count_var = tk.StringVar(value="")
        ttk.Label(bar, textvariable=self.count_var, style="Mono.TLabel").pack(side="right")

        # ── Bottom: progress + log (packed first so it always stays visible) ──
        bottom = ttk.Frame(r, padding=(22, 2, 22, 16))
        bottom.pack(side="bottom", fill="x")
        act = ttk.Frame(bottom)
        act.pack(fill="x", pady=(0, 10))
        self.btn_go = ttk.Button(act, text=T("btn.generate"),
                                 style="Accent.TButton" if (sv or _voxa_design_ok()) else "Big.TButton",
                                 command=self.generate)
        self.btn_go.pack(side="right", ipadx=10)
        self.btn_cancel = ttk.Button(act, text=T("btn.cancel"), command=self.cancel.set, state="disabled")
        self.btn_cancel.pack(side="right", padx=(0, 8))
        self.btn_preview = ttk.Button(act, text=T("btn.preview"), command=self.preview)
        self.btn_preview.pack(side="right", padx=(0, 8))
        stf = ttk.Frame(act)
        stf.pack(side="left", fill="x", expand=True, padx=(0, 24))
        self.status_var = tk.StringVar(value=T("status.ready"))
        ttk.Label(stf, textvariable=self.status_var, style="Muted.TLabel").pack(anchor="w")
        self.prog = ttk.Progressbar(stf, mode="determinate")
        self.prog.pack(fill="x", pady=(4, 0))
        lc = card(bottom, padding=(14, 8, 8, 8))
        lc.pack(fill="x")
        self.log_box = tk.Text(lc, height=3, font="VoxaMono", state="disabled", wrap="word",
                               relief="flat", borderwidth=0, highlightthickness=0, padx=2, pady=2)
        self.log_box.pack(fill="x")

        # ── Main area ──
        body = ttk.Frame(r, padding=(22, 0, 22, 10))
        body.pack(fill="both", expand=True)
        wrap = self.side_wrap = ttk.Frame(body)
        wrap.pack(side="right", fill="y", padx=(16, 0))
        cv = self.side_canvas = tk.Canvas(wrap, highlightthickness=0, borderwidth=0)
        ssb = ttk.Scrollbar(wrap, orient="vertical", command=cv.yview)
        cv.configure(yscrollcommand=ssb.set)
        cv.pack(side="left", fill="y", expand=True)
        side = ttk.Frame(cv)
        cv.create_window(0, 0, window=side, anchor="nw")

        def sync(_e=None):
            w, h = side.winfo_reqwidth(), side.winfo_reqheight()
            cv.configure(width=w, scrollregion=(0, 0, w, h))
            need = h > cv.winfo_height() + 2
            if need and not ssb.winfo_ismapped():
                ssb.pack(side="right", fill="y", padx=(6, 0))
            elif not need and ssb.winfo_ismapped():
                ssb.pack_forget()
                cv.yview_moveto(0)
        side.bind("<Configure>", sync)
        cv.bind("<Configure>", sync)

        self.side_sb = ssb
        # without add="+": after a language switch (rebuild) this replaces the old binding
        for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            r.bind_all(seq, self._side_wheel)
        tf = card(body, padding=(6, 6, 4, 6))
        tf.pack(side="left", fill="both", expand=True)
        self.text = tk.Text(tf, wrap="word", undo=True, font="VoxaEditor", padx=22, pady=16,
                            spacing1=0, spacing2=4, spacing3=4, relief="flat", borderwidth=0,
                            highlightthickness=0, insertwidth=2)
        sb = ttk.Scrollbar(tf, command=self.text.yview)
        self.text.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y", pady=4)
        self.text.pack(side="left", fill="both", expand=True)
        self.text.bind("<<Modified>>", self._on_modified)

        # sidebar – card 1: engine and language
        c1 = card(side)
        c1.grid(row=0, column=0, sticky="ew")
        ttk.Label(c1, text=T("lbl.engine")).grid(row=0, column=0, sticky="w", pady=(0, 2))
        self.engine_var = tk.StringVar()
        cb = ttk.Combobox(c1, textvariable=self.engine_var, state="readonly", width=36,
                          values=[engine_label(k) for k in GUI_ENGINES])
        cb.grid(row=1, column=0, sticky="ew")
        cb.bind("<<ComboboxSelected>>", lambda e: self._engine_changed())
        ttk.Label(c1, text=T("lbl.language")).grid(row=2, column=0, sticky="w", pady=(8, 2))
        self.lang_var = tk.StringVar()
        lcb = ttk.Combobox(c1, textvariable=self.lang_var, state="readonly", width=36,
                           values=[T(f"lang.{k}") for k in GUI_LANGS])
        lcb.grid(row=3, column=0, sticky="ew")
        lcb.bind("<<ComboboxSelected>>", lambda e: self._lang_changed())
        c1.columnconfigure(0, weight=1)

        # card 2: voice 1
        c2 = card(side)
        c2.grid(row=1, column=0, sticky="ew", pady=(8, 0))
        ttk.Label(c2, text=T("frm.voice1").upper(), style="Kicker.TLabel").grid(row=0, column=0, columnspan=2,
                                                                                sticky="w", pady=(0, 8))
        for i, (role, rtitle) in enumerate((("narrator", T("lbl.narrator")), ("dialog", T("lbl.dialogue"))), 1):
            ttk.Label(c2, text=rtitle).grid(row=i, column=0, sticky="w", pady=3)
            c = ttk.Combobox(c2, width=30)
            c.grid(row=i, column=1, sticky="ew", pady=3, padx=(10, 0))
            self.voice_widgets[role] = c
        c2.columnconfigure(1, weight=1)

        # card 3: voice 2 with switch
        c3 = card(side)
        c3.grid(row=2, column=0, sticky="ew", pady=(8, 0))
        top = ttk.Frame(c3)
        top.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 6))
        self.sp_on_var = tk.BooleanVar(value=True)
        self.sp_switch = ttk.Checkbutton(top, text=T("frm.voice2_on"), variable=self.sp_on_var,
                                         style="Switch.TCheckbutton", command=self._special_toggled)
        self.sp_switch.pack(side="left")
        info = self.info_lbl = ttk.Label(top, text="ⓘ", style="Info.TLabel", cursor="hand2")
        info.pack(side="right")
        info.bind("<Enter>", lambda e: self._info_icon(True), add="+")
        info.bind("<Leave>", lambda e: self._info_icon(False), add="+")
        info.bind("<Button-1>", lambda e: messagebox.showinfo(T("info.title"), T("info.text"),
                                                              parent=self.root))
        Tooltip(info, T("info.tooltip"),
                lambda: THEMES["dark" if self.dark_var.get() else "light"])
        ttk.Label(c3, text=T("lbl.voice")).grid(row=1, column=0, sticky="w", pady=3)
        c = ttk.Combobox(c3, width=30)
        c.grid(row=1, column=1, sticky="ew", pady=3, padx=(10, 0))
        self.voice_widgets["special"] = c
        mk = ttk.Frame(c3)
        mk.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(6, 0))
        self.sp_start_var, self.sp_end_var = tk.StringVar(), tk.StringVar()
        ttk.Label(mk, text=T("lbl.start")).pack(side="left")
        self.sp_entries = [ttk.Entry(mk, textvariable=self.sp_start_var, width=12)]
        self.sp_entries[0].pack(side="left", padx=(8, 16))
        ttk.Label(mk, text=T("lbl.end")).pack(side="left")
        self.sp_entries.append(ttk.Entry(mk, textvariable=self.sp_end_var, width=12))
        self.sp_entries[1].pack(side="left", padx=(8, 0))
        c3.columnconfigure(1, weight=1)

        # card 4: collapsible "More settings"
        c4 = card(side, padding=(14, 8, 14, 10))
        c4.grid(row=3, column=0, sticky="ew", pady=(8, 0))
        self.adv_head = ttk.Label(c4, style="Section.TLabel", cursor="hand2")
        self.adv_head.grid(row=0, column=0, sticky="ew")
        self.adv_head.bind("<Button-1>", lambda e: self._toggle_advanced())
        self.adv_head.bind("<Enter>", lambda e: self.adv_head.configure(
            style=str(self.adv_head.cget("style")).replace("Section.", "SectionHover.")))
        self.adv_head.bind("<Leave>", lambda e: self.adv_head.configure(
            style=str(self.adv_head.cget("style")).replace("SectionHover.", "Section.")))
        adv = self.adv_frame = ttk.Frame(c4, padding=(0, 8, 0, 0))
        adv.grid(row=1, column=0, sticky="ew")
        c4.columnconfigure(0, weight=1)
        arow = 0
        f = ttk.Frame(adv)
        f.grid(row=arow, column=0, sticky="ew", pady=(0, 4))
        arow += 1
        ttk.Label(f, text=T("lbl.tempo")).pack(side="left")
        self.rate_lbl = ttk.Label(f, width=6, anchor="e")
        self.rate_scale = ttk.Scale(f, from_=-50, to=50, orient="horizontal",
                                    command=lambda v: self.rate_lbl.configure(text=f"{round(float(v)):+d} %"))
        self.rate_scale.pack(side="left", fill="x", expand=True, padx=8)
        self.rate_lbl.pack(side="left")
        f = ttk.Frame(adv)
        f.grid(row=arow, column=0, sticky="ew", pady=4)
        arow += 1
        ttk.Label(f, text=T("lbl.pause")).pack(side="left")
        self.pause_var = tk.StringVar()
        ttk.Spinbox(f, from_=0, to=5000, increment=100, width=6, textvariable=self.pause_var).pack(side="left", padx=6)
        ttk.Label(f, text=T("lbl.ms")).pack(side="left")
        f = ttk.Frame(adv)
        f.grid(row=arow, column=0, sticky="ew", pady=4)
        arow += 1
        ttk.Label(f, text=T("lbl.format")).pack(side="left")
        self.fmt_var = tk.StringVar()
        ttk.Radiobutton(f, text="MP3", value="mp3", variable=self.fmt_var).pack(side="left", padx=(10, 6))
        ttk.Radiobutton(f, text="WAV", value="wav", variable=self.fmt_var).pack(side="left")
        self.srt_var, self.norm_var = tk.BooleanVar(), tk.BooleanVar()
        self.md_var, self.cache_var = tk.BooleanVar(), tk.BooleanVar()
        for var, txt in ((self.srt_var, T("chk.srt")), (self.norm_var, T("chk.norm")),
                         (self.md_var, T("chk.md")), (self.cache_var, T("chk.cache"))):
            ttk.Checkbutton(adv, text=txt, variable=var).grid(row=arow, column=0, sticky="w", pady=2)
            arow += 1
        f = ttk.Frame(adv)
        f.grid(row=arow, column=0, sticky="ew", pady=(8, 0))
        arow += 1
        ttk.Button(f, text=T("btn.lexicon"), command=self.edit_lexicon).pack(side="left")
        ttk.Button(f, text=T("btn.clear_cache"), command=self.clear_cache).pack(side="left", padx=6)
        adv.columnconfigure(0, weight=1)

        # ElevenLabs settings are in the options window
        self.key_var, self.model_var = tk.StringVar(), tk.StringVar()

        side.columnconfigure(0, weight=1)
        self._cardify(r)

    # ── Settings <-> UI ─────────────────────────────────────────────────────
    def _apply_settings_to_ui(self, first: bool = True):
        s = self.s
        self.engine_var.set(engine_label(self.cur_engine))
        self.cur_lang = s.language if s.language in GUI_LANGS else "de"
        self.lang_var.set(T(f"lang.{self.cur_lang}"))
        self.sp_start_var.set(s.special_start)
        self.sp_end_var.set(s.special_end)
        self.sp_on_var.set(bool(s.special_enabled))
        self._special_toggled(log=False)
        self._update_advanced()
        self.rate_scale.set(int(s.rate))
        self.rate_lbl.configure(text=f"{int(s.rate):+d} %")
        self.pause_var.set(str(s.paragraph_pause))
        self.fmt_var.set(s.fmt)
        self.srt_var.set(s.srt)
        self.norm_var.set(s.normalize)
        self.md_var.set(s.clean_markdown)
        self.cache_var.set(s.use_cache)
        self.key_var.set(s.elevenlabs_key)
        self.model_var.set(s.elevenlabs_model)
        self._fill_voices(self.cur_engine)
        if first:
            self.text.insert("1.0", sample_text(_UI["lang"]))
            self.text.edit_modified(False)
            self._update_count()
            self._log(T("log.welcome"))
        dark = self.s.dark_mode if self.s.dark_mode is not None else system_prefers_dark()
        self.dark_var.set(bool(dark))
        self._apply_theme(bool(dark))
        self.root.after(80, lambda: self._titlebar_dark(bool(dark)))

    # ── Light / dark ────────────────────────────────────────────────────────
    def _toggle_dark(self):
        dark = bool(self.dark_var.get())
        self.s.dark_mode = dark
        self._apply_theme(dark)
        self._titlebar_dark(dark)
        if self.opt_win is not None and self.opt_win.winfo_exists():
            self._titlebar_dark(dark, self.opt_win)
        self.s.save()

    # ── VOXA design (sunjindou.de) ──────────────────────────────────────────
    def _voxa_theme(self, dark: bool) -> dict:
        """Own ttk design from the graphics in ui/<dark|light> (created once, then switched)."""
        t = "dark" if dark else "light"
        name = "voxa_" + t
        st = ttk.Style(self.root)
        if name in self._theme_imgs:
            st.theme_use(name)
            return self._theme_imgs[name]
        # Speed: Tk TILES the middle of an image element (it does not stretch it) and draws semi-transparent
        # images very slowly on Windows. So the sprites are opaque – one set pre-composited onto the page
        # background, the set in card/ onto the card background – and have a large middle; width/height
        # below keep the natural (small) minimum size of the widgets.
        im = {p.stem: tk.PhotoImage(master=self.root, file=str(p))
              for p in (UI_DIR / t).glob("*.png") if p.stem != "aura"}
        card = {p.stem: tk.PhotoImage(master=self.root, file=str(p)) for p in (UI_DIR / t / "card").glob("*.png")}
        im.update({"card:" + k: v for k, v in card.items()})
        self._theme_imgs[name] = im
        st.theme_create(name, parent="clam")
        st.theme_use(name)
        E, L = st.element_create, st.layout
        inner = [("Button.padding", {"sticky": "nsew", "children": [("Button.label", {"sticky": "nsew"})]})]
        for el, pre, g in (("vx", "", im), ("vxc", "Card.", {**im, **card})):
            E(f"{el}.btn", "image", g["btn_n"], ("disabled", g["btn_d"]), ("pressed", g["btn_p"]),
              ("active", g["btn_h"]), border=(16, 15), padding=0, sticky="nsew", width=36, height=32)
            E(f"{el}.acc", "image", g["acc_n"], ("disabled", g["acc_d"]), ("pressed", g["acc_p"]),
              ("active", g["acc_h"]), border=(16, 15), padding=0, sticky="nsew", width=36, height=32)
            # right padding 2: the arrows stay clear of the field border (their sprites are opaque)
            E(f"{el}.field", "image", g["field_n"], ("disabled", g["field_d"]), ("focus", "!readonly", g["field_f"]),
              ("hover", g["field_h"]), ("focus", g["field_h"]), border=9, padding=(0, 0, 2, 0), sticky="nsew",
              width=40, height=32)
            E(f"{el}.arrow", "image", g["arrow_n"], ("disabled", g["arrow_d"]), ("pressed", g["arrow_h"]),
              ("hover", g["arrow_h"]), sticky="")
            E(f"{el}.uparrow", "image", g["up_n"], ("pressed", g["up_h"]), sticky="")
            E(f"{el}.downarrow", "image", g["down_n"], ("pressed", g["down_h"]), sticky="")
            for kind in ("check", "radio", "switch"):
                E(f"{el}.{kind}", "image", g[f"{kind}_off"],
                  ("disabled", "selected", g[f"{kind}_on_d"]), ("disabled", g[f"{kind}_off_d"]),
                  ("selected", "active", g[f"{kind}_on_h"]), ("selected", g[f"{kind}_on"]),
                  ("active", g[f"{kind}_off_h"]), sticky="")
            E(f"{el}scale.trough", "image", g["scale_trough"], border=(8, 0), padding=0, sticky="ew", width=24)
            E(f"{el}scale.slider", "image", g["slider_n"], ("pressed", g["slider_p"]), ("active", g["slider_h"]),
              sticky="")
            E(f"{el}prog.trough", "image", g["prog_trough"], border=(3, 0), padding=0, sticky="ew", width=20)
            E(f"{el}prog.pbar", "image", g["prog_bar"], border=(3, 0), padding=0, sticky="ew", width=20)
            E(f"{el}vsb.trough", "image", g["sb_trough"], border=(0, 6), padding=0, sticky="ns", height=24)
            E(f"{el}vsb.thumb", "image", g["sb_n"], ("pressed", g["sb_p"]), ("active", g["sb_h"]),
              border=(0, 6), sticky="nsew", height=30)
            E(f"{el}hsb.trough", "image", g["hsb_trough"], border=(6, 0), padding=0, sticky="ew", width=24)
            E(f"{el}hsb.thumb", "image", g["hsb_n"], ("pressed", g["hsb_p"]), ("active", g["hsb_h"]),
              border=(6, 0), sticky="nsew", width=30)
            L(pre + "TButton", [(f"{el}.btn", {"sticky": "nsew", "children": inner})])
            L(pre + "Accent.TButton", [(f"{el}.acc", {"sticky": "nsew", "children": inner})])
            L(pre + "Big.TButton", [(f"{el}.acc", {"sticky": "nsew", "children": inner})])
            L(pre + "TEntry", [(f"{el}.field", {"sticky": "nsew", "children": [
                ("Entry.padding", {"sticky": "nsew", "children": [("Entry.textarea", {"sticky": "nsew"})]})]})])
            L(pre + "TCombobox", [(f"{el}.field", {"sticky": "nsew", "children": [
                (f"{el}.arrow", {"side": "right", "sticky": "ns"}),
                ("Combobox.padding", {"expand": "1", "sticky": "nsew", "children": [
                    ("Combobox.textarea", {"sticky": "nsew"})]})]})])
            L(pre + "TSpinbox", [(f"{el}.field", {"sticky": "nsew", "children": [
                (f"{el}.downarrow", {"side": "right", "sticky": "ns"}),
                (f"{el}.uparrow", {"side": "right", "sticky": "ns"}),
                ("Spinbox.padding", {"expand": "1", "sticky": "nsew", "children": [
                    ("Spinbox.textarea", {"sticky": "nsew"})]})]})])
            for style, kind, base in (("TCheckbutton", "check", "Checkbutton"),
                                      ("Switch.TCheckbutton", "switch", "Checkbutton"),
                                      ("TRadiobutton", "radio", "Radiobutton")):
                L(pre + style, [(f"{base}.padding", {"sticky": "nsew", "children": [
                    (f"{el}.{kind}", {"side": "left", "sticky": ""}),
                    (f"{base}.label", {"side": "left", "expand": "1", "sticky": "nsew"})]})])
            L(pre + "Horizontal.TScale", [(f"{el}scale.trough", {"sticky": "ew", "children": [
                (f"{el}scale.slider", {"side": "left", "sticky": ""})]})])
            L(pre + "Horizontal.TProgressbar", [(f"{el}prog.trough", {"sticky": "ew", "children": [
                (f"{el}prog.pbar", {"side": "left", "sticky": "ns"})]})])
            L(pre + "Vertical.TScrollbar", [(f"{el}vsb.trough", {"sticky": "ns", "children": [
                (f"{el}vsb.thumb", {"expand": "1", "sticky": "nsew"})]})])
            L(pre + "Horizontal.TScrollbar", [(f"{el}hsb.trough", {"sticky": "ew", "children": [
                (f"{el}hsb.thumb", {"expand": "1", "sticky": "nsew"})]})])
        E("vx.card", "image", im["card"], border=14, padding=0, sticky="nsew", width=32, height=32)
        L("Card.TFrame", [("vx.card", {"sticky": "nsew"})])
        return im

    def _apply_theme_voxa(self, dark: bool):
        c = THEMES["dark" if dark else "light"]
        t = "dark" if dark else "light"
        self._cur_imgs = self._voxa_theme(dark)
        st = ttk.Style(self.root)
        bg, bg2, ink, ink2, muted = c["bg"], c["bg2"], c["fg"], c["ink2"], c["muted"]
        st.configure(".", background=bg, foreground=ink2, font="VoxaBody", bordercolor=c["line"],
                     troughcolor=bg, focuscolor=c["mint"], selectbackground=c["select"], selectforeground=ink,
                     insertcolor=ink, lightcolor=bg, darkcolor=bg, fieldbackground=c["field_fill"])
        for cls in ("TButton", "TCheckbutton", "TRadiobutton", "TCombobox", "TEntry", "TSpinbox", "TScale",
                    "TScrollbar", "TProgressbar", "TLabel", "TFrame"):
            st.map(cls, background=[], foreground=[], fieldbackground=[], bordercolor=[],
                   lightcolor=[], darkcolor=[])
        st.configure("TLabel", foreground=ink2)
        st.configure("Muted.TLabel", foreground=muted)
        st.configure("Mono.TLabel", foreground=muted, font="VoxaMono")
        st.configure("Kicker.TLabel", foreground=c["gold_text"], font="VoxaKicker")
        st.configure("Section.TLabel", foreground=ink, font="VoxaStrong")
        st.configure("SectionHover.TLabel", foreground=c["mint"], font="VoxaStrong")
        st.configure("Info.TLabel", foreground=muted, font=("Segoe UI Symbol", 12))
        st.configure("Title.TLabel", foreground=ink, font="VoxaTitle")
        st.configure("TButton", foreground=ink, font="VoxaStrong", padding=(16, 5), anchor="center")
        st.map("TButton", foreground=[("disabled", muted)])
        for sty in ("Accent.TButton", "Big.TButton"):
            st.configure(sty, foreground=c["on_gold"], font="VoxaStrong", padding=(22, 5))
            st.map(sty, foreground=[("disabled", c["acc_dis_fg"])])
        for sty in ("TCheckbutton", "TRadiobutton", "Switch.TCheckbutton"):
            st.configure(sty, foreground=ink2 if sty != "Switch.TCheckbutton" else ink, padding=(0, 3))
            st.map(sty, foreground=[("disabled", muted)])
        for sty in ("TEntry", "TCombobox", "TSpinbox"):
            st.configure(sty, foreground=ink, padding=(10, 5), insertcolor=ink, insertwidth=1,
                         selectbackground=c["select"], selectforeground=ink)
            st.map(sty, foreground=[("disabled", muted)],
                   selectbackground=[("readonly", c["field_fill"])], selectforeground=[("readonly", ink)])
        st.configure("TSeparator", background=c["line2"])
        st.configure("ComboboxPopdownFrame", background=c["bg3"], bordercolor=c["line2"], relief="solid",
                     borderwidth=1)
        for sty in sorted(self._card_styles | {"Card.TLabel", "Card.Section.TLabel", "Card.SectionHover.TLabel"}):
            st.configure(sty, background=bg2)
        self.root.configure(background=bg)
        self.side_canvas.configure(background=bg)
        if getattr(self, "opt_win", None) is not None and self.opt_win.winfo_exists():
            self.opt_win.configure(background=bg)
        # header
        hdr, H, B = self.header, self._hdr, self._brand
        hdr.configure(background=bg)
        if B.get("aura_" + t):
            hdr.itemconfigure(H["aura"], image=B["aura_" + t])
        if "word" in H and B.get("word_" + t):
            hdr.itemconfigure(H["word"], image=B["word_" + t])
        if "title" in H:
            hdr.itemconfigure(H["title"], fill=ink)
        hdr.itemconfigure(H["div"], fill=c["line2"])
        hdr.itemconfigure(H["kick"], fill=c["gold_text"])
        hdr.itemconfigure(H["line"], fill=c["line"])
        # texts
        self.text.configure(background=bg2, foreground=c["ink2"], insertbackground=c["gold"],
                            selectbackground=c["select"], selectforeground=ink, inactiveselectbackground=c["select"])
        self.log_box.configure(background=bg2, foreground=c["log"], selectbackground=c["select"],
                               selectforeground=ink, insertbackground=ink)
        self._info_icon(False)
        fnt = self._fonts.get("VoxaBody")
        for opt, val in (("*TCombobox*Listbox.background", c["bg3"]), ("*TCombobox*Listbox.foreground", ink),
                         ("*TCombobox*Listbox.selectBackground", c["select"]),
                         ("*TCombobox*Listbox.selectForeground", ink),
                         ("*TCombobox*Listbox.font", fnt), ("*TCombobox*Listbox.borderWidth", 0),
                         ("*Background", bg), ("*Foreground", ink),
                         ("*Entry.Background", c["field_fill"]), ("*Entry.insertBackground", ink)):
            self.root.option_add(opt, val)
        for cb in self._all_comboboxes(self.root):
            try:
                pop = cb.tk.call("ttk::combobox::PopdownWindow", cb)
                cb.tk.call(f"{pop}.f.l", "configure", "-background", c["bg3"], "-foreground", ink,
                           "-selectbackground", c["select"], "-selectforeground", ink, "-font", fnt,
                           "-borderwidth", 0, "-highlightthickness", 0, "-activestyle", "none")
            except tk.TclError:
                pass

    def _info_icon(self, hover: bool):
        lbl = getattr(self, "info_lbl", None)
        if lbl is None or not lbl.winfo_exists():
            return
        imgs = getattr(self, "_cur_imgs", None) if ttk.Style(self.root).theme_use().startswith("voxa_") else None
        if imgs and "info_n" in imgs:
            key = "info_h" if hover else "info_n"
            lbl.configure(image=imgs.get("card:" + key, imgs[key]), text="")   # the label sits on a card
        else:
            lbl.configure(image="", text="ⓘ")

    def _cardify(self, widget, inside: bool = False):
        """Widgets inside cards get the card background (style prefix "Card.")."""
        st = ttk.Style(self.root)
        card_bg = None
        if ttk.Style(self.root).theme_use().startswith("voxa_"):
            card_bg = THEMES["dark" if self.dark_var.get() else "light"]["bg2"]
        for ch in widget.winfo_children():
            cls = ch.winfo_class()
            if isinstance(ch, (tk.Toplevel, tk.Canvas)) and not inside:
                self._cardify(ch, False)
                continue
            try:
                style = str(ch.cget("style"))
            except tk.TclError:
                style = None
            if style is None:
                self._cardify(ch, inside)
                continue
            is_card = style == "Card.TFrame"
            if inside and not is_card and not style.startswith(("Card.", "Cardbg.")):
                base = style
                if not base:
                    base = cls
                    if cls in ("TScrollbar", "TScale", "TProgressbar"):
                        base = ("Vertical." if str(ch.cget("orient")) == "vertical" else "Horizontal.") + cls
                # inner frames must not inherit the card layout
                new = ("Cardbg." if base.endswith("TFrame") else "Card.") + base
                self._card_styles.add(new)
                if card_bg:
                    st.configure(new, background=card_bg)
                ch.configure(style=new)
            self._cardify(ch, inside or is_card)

    def _apply_theme(self, dark: bool):
        self.side_canvas.configure(background=THEMES["dark" if dark else "light"]["bg"])
        if _voxa_design_ok():
            self._apply_theme_voxa(dark)
            return
        if hasattr(self, "header"):
            self.header.configure(background=THEMES["dark" if dark else "light"]["bg"])
            for k in ("div", "line"):
                self.header.itemconfigure(self._hdr[k], fill=THEMES["dark" if dark else "light"]["line"])
            self.header.itemconfigure(self._hdr["kick"], fill=THEMES["dark" if dark else "light"]["muted"])
            if "title" in self._hdr:
                self.header.itemconfigure(self._hdr["title"], fill=THEMES["dark" if dark else "light"]["fg"])
            if "word" in self._hdr:
                self.header.itemconfigure(self._hdr["word"],
                                          image=self._brand.get("word_dark" if dark else "word_light") or "")
        if not _have_sun_valley():
            self._apply_theme_classic(dark)
            return
        import sv_ttk
        c = THEMES["dark" if dark else "light"]
        sv_ttk.set_theme("dark" if dark else "light", self.root)
        st = ttk.Style(self.root)
        if _UI["lang"] in UI_FONTS:           # Chinese/Japanese/Korean UI
            for f in ("SunValleyCaptionFont", "SunValleyBodyFont", "SunValleyBodyStrongFont",
                      "SunValleyBodyLargeFont", "SunValleySubtitleFont", "SunValleyTitleFont"):
                try:
                    self.root.tk.call("font", "configure", f, "-family", UI_FONTS[_UI["lang"]])
                except tk.TclError:
                    pass
        bg, fg = c["bg"], c["fg"]
        st.configure("Title.TLabel", font="SunValleySubtitleFont", foreground=fg)
        st.configure("Muted.TLabel", foreground=c["muted"])
        st.configure("Section.TLabel", font="SunValleyBodyStrongFont", foreground=fg)
        st.configure("SectionHover.TLabel", font="SunValleyBodyStrongFont", foreground=c["accent"])
        st.configure("Info.TLabel", foreground=c["accent"], font=("Segoe UI", 13))
        st.configure("Accent.TButton", font="SunValleyBodyStrongFont")
        st.configure("Horizontal.TProgressbar", thickness=4)
        self.root.configure(background=bg)
        if getattr(self, "opt_win", None) is not None and self.opt_win.winfo_exists():
            self.opt_win.configure(background=bg)
        for t in (self.text, self.log_box):
            t.configure(background=c["field"], foreground=fg, insertbackground=fg,
                        selectbackground=c["select"], selectforeground="#ffffff" if dark else fg)
        self.log_box.configure(foreground=c["log"])
        for opt, val in (("*TCombobox*Listbox.background", c["button"]), ("*TCombobox*Listbox.foreground", fg),
                         ("*TCombobox*Listbox.selectBackground", c["select"]),
                         ("*TCombobox*Listbox.selectForeground", "#ffffff" if dark else fg)):
            self.root.option_add(opt, val)

    def _apply_theme_classic(self, dark: bool):
        c = THEMES["dark" if dark else "light"]
        st = ttk.Style()
        st.theme_use("clam")      # 'clam' can be fully recoloured
        bg, fg, field = c["bg"], c["fg"], c["field"]
        st.configure(".", background=bg, foreground=fg, fieldbackground=field, bordercolor=c["border"],
                     lightcolor=bg, darkcolor=bg, troughcolor=field, focuscolor=c["accent"],
                     selectbackground=c["select"], selectforeground=fg, insertcolor=fg,
                     font=(UI_FONTS.get(_UI["lang"], "Segoe UI"), 9))
        st.map(".", foreground=[("disabled", c["muted"])])
        st.configure("TFrame", background=bg)
        st.configure("TLabel", background=bg, foreground=fg)
        st.configure("Muted.TLabel", background=bg, foreground=c["muted"])
        st.configure("Info.TLabel", background=bg, foreground=c["accent"], font=("Segoe UI", 13))
        st.configure("Section.TLabel", background=bg, foreground=fg, font=("Segoe UI", 9, "bold"))
        st.configure("SectionHover.TLabel", background=bg, foreground=c["accent"], font=("Segoe UI", 9, "bold"))
        if getattr(self, "opt_win", None) is not None and self.opt_win.winfo_exists():
            self.opt_win.configure(background=bg)
        st.configure("TLabelframe", background=bg, bordercolor=c["border"])
        st.configure("TLabelframe.Label", background=bg, foreground=fg)
        st.configure("TButton", background=c["button"], foreground=fg, bordercolor=c["border"],
                     lightcolor=c["button"], darkcolor=c["button"], padding=(8, 4))
        st.map("TButton", background=[("disabled", bg), ("pressed", c["button_active"]),
                                      ("active", c["button_active"])],
               foreground=[("disabled", c["muted"])])
        st.configure("Big.TButton", font=("Segoe UI", 10, "bold"), padding=(10, 6),
                     background=c["accent"], foreground="#ffffff",
                     lightcolor=c["accent"], darkcolor=c["accent"], bordercolor=c["accent"])
        st.map("Big.TButton", background=[("disabled", c["button"]), ("pressed", c["select"]),
                                          ("active", c["select"] if dark else "#245bb8")],
               foreground=[("disabled", c["muted"])])
        for w in ("TCheckbutton", "TRadiobutton"):
            st.configure(w, background=bg, foreground=fg, indicatorbackground=field,
                         indicatorforeground=fg, upperbordercolor=c["border"], lowerbordercolor=c["border"])
            st.map(w, background=[("active", bg)],
                   indicatorbackground=[("selected", c["accent"]), ("pressed", c["button_active"])],
                   indicatorforeground=[("selected", "#ffffff")])
        for w in ("TCombobox", "TSpinbox", "TEntry"):
            st.configure(w, fieldbackground=field, foreground=fg, background=c["button"],
                         arrowcolor=fg, bordercolor=c["border"], lightcolor=field, darkcolor=field,
                         insertcolor=fg)
            st.map(w, fieldbackground=[("readonly", field), ("disabled", bg)],
                   foreground=[("readonly", fg), ("disabled", c["muted"])],
                   selectbackground=[("readonly", field)], selectforeground=[("readonly", fg)],
                   background=[("active", c["button_active"]), ("pressed", c["button_active"])])
        st.configure("Horizontal.TScale", background=c["button"], troughcolor=field,
                     bordercolor=c["border"], lightcolor=c["button"], darkcolor=c["button"])
        st.configure("Horizontal.TProgressbar", background=c["accent"], troughcolor=field,
                     bordercolor=c["border"], lightcolor=c["accent"], darkcolor=c["accent"])
        st.configure("Vertical.TScrollbar", background=c["button"], troughcolor=bg,
                     bordercolor=bg, arrowcolor=fg, lightcolor=c["button"], darkcolor=c["button"])
        st.map("Vertical.TScrollbar", background=[("active", c["button_active"])])
        st.configure("TSeparator", background=c["border"])
        # replacement for the Sun Valley styles
        st.configure("Card.TFrame", background=bg, borderwidth=1, relief="solid", bordercolor=c["border"])
        st.layout("Switch.TCheckbutton", st.layout("TCheckbutton"))
        st.configure("Switch.TCheckbutton", background=bg, foreground=fg)
        st.configure("Title.TLabel", background=bg, foreground=fg, font=("Segoe UI", 16, "bold"))
        # classic Tk widgets
        self.root.configure(background=bg)
        for t in (self.text, self.log_box):
            t.configure(background=field, foreground=fg, insertbackground=fg,
                        selectbackground=c["select"], selectforeground=fg,
                        highlightbackground=c["border"], highlightcolor=c["accent"])
        self.log_box.configure(foreground=c["muted"] if dark else "#333333")
        # drop-down lists of combo boxes (also those already created)
        for opt, val in (("*TCombobox*Listbox.background", field), ("*TCombobox*Listbox.foreground", fg),
                         ("*TCombobox*Listbox.selectBackground", c["select"]),
                         ("*TCombobox*Listbox.selectForeground", fg),
                         ("*Background", bg), ("*Foreground", fg),
                         ("*Entry.Background", field), ("*Entry.insertBackground", fg)):
            self.root.option_add(opt, val)
        for cb in self._all_comboboxes(self.root):
            try:
                pop = cb.tk.call("ttk::combobox::PopdownWindow", cb)
                cb.tk.call(f"{pop}.f.l", "configure", "-background", field, "-foreground", fg,
                           "-selectbackground", c["select"], "-selectforeground", fg)
            except tk.TclError:
                pass

    def _all_comboboxes(self, w):
        for child in w.winfo_children():
            if isinstance(child, ttk.Combobox):
                yield child
            yield from self._all_comboboxes(child)

    def _titlebar_dark(self, dark: bool, win=None):
        """Windows 10/11: colour the title bar to match."""
        if not sys.platform.startswith("win"):
            return
        win = win or self.root
        try:
            import ctypes
            win.update_idletasks()
            hwnd = ctypes.windll.user32.GetParent(win.winfo_id())
            val = ctypes.c_int(1 if dark else 0)
            for attr in (20, 19):   # DWMWA_USE_IMMERSIVE_DARK_MODE (new / older Windows 10 builds)
                if ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(val),
                                                              ctypes.sizeof(val)) == 0:
                    break
            if _voxa_design_ok():   # Windows 11: title bar, text and border in the VOXA colours
                c = THEMES["dark" if dark else "light"]

                def ref(hexcol):
                    r_, g_, b_ = (int(hexcol[i:i + 2], 16) for i in (1, 3, 5))
                    return ctypes.c_uint(r_ | (g_ << 8) | (b_ << 16))
                for attr, col in ((35, c["bg"]), (36, c["fg"]), (34, c["line2"])):
                    v = ref(col)
                    ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(v), ctypes.sizeof(v))
            # redraw the frame (without changing size/position)
            ctypes.windll.user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0004 | 0x0020)
            if win is self.root and self.root.state() == "normal":
                w, h = self.root.winfo_width(), self.root.winfo_height()
                self.root.geometry(f"{w + 1}x{h}")
                self.root.after(30, lambda: self.root.geometry(f"{w}x{h}"))
        except Exception:
            pass

    def _store_voices(self, engine_key: str):
        for role, c in self.voice_widgets.items():
            self.s.set_voice(engine_key, self.cur_lang, role, voice_id_from_display(c.get()))

    def _fill_voices(self, engine_key: str):
        eng = make_engine(self.s, engine_key)
        lang = self.cur_lang
        opts_all = [voice_display(v, n) for v, n in eng.voices(lang)]
        if engine_key == "piper" and not opts_all and not any(k.startswith(lang + "_") for k in PIPER_FREE):
            self._log(T("hint.piper_none", lang=T(f"lang.{lang}")))
        if engine_key == "kokoro" and not opts_all and lang not in ("de", "en"):
            self._log(T("hint.kokoro_none", lang=T(f"lang.{lang}")))
        narr_now = ""
        for role in ("narrator", "dialog", "special"):
            c = self.voice_widgets[role]
            opts = ([T("same_as_narrator")] + opts_all) if role == "dialog" else list(opts_all)
            c["values"] = opts
            cur = self.s.voice_for(engine_key, lang, role)
            if cur and eng.available(cur) is False:
                new = "" if role == "dialog" else (eng.default_voice(lang) if role == "narrator"
                                                   else eng.other_voice(lang, narr_now))
                self._log(T("log.voice_replaced", old=cur, new=new or T("same_as_narrator")))
                self.s.set_voice(engine_key, lang, role, new)
                cur = new
            if role == "dialog" and not cur:
                c.set(T("same_as_narrator"))
                continue
            if not cur:
                cur = eng.default_voice(lang) if role == "narrator" else eng.other_voice(lang, narr_now)
            if role == "narrator":
                narr_now = cur
            c.set(next((o for o in opts if voice_id_from_display(o) == cur), cur))

    def _update_advanced(self):
        if self.s.panel_open:
            self.adv_frame.grid()
            self.adv_head.configure(text="▾  " + T("adv.title"))
        else:
            self.adv_frame.grid_remove()
            rate = round(float(self.rate_scale.get()))
            bits = [T("adv.tempo", rate=f"{rate:+d}"), (self.fmt_var.get() or "mp3").upper(),
                    T("adv.subs_on") if self.srt_var.get() else T("adv.subs_off")]
            self.adv_head.configure(text="▸  " + T("adv.title") + "   ·   " + " · ".join(bits))

    def _toggle_advanced(self):
        self.s.panel_open = not self.s.panel_open
        self._update_advanced()

    # ── Options window ──────────────────────────────────────────────────────
    def open_options(self):
        if self.opt_win is not None and self.opt_win.winfo_exists():
            self.opt_win.lift()
            self.opt_win.focus_force()
            return
        c = THEMES["dark" if self.dark_var.get() else "light"]
        w = self.opt_win = tk.Toplevel(self.root, background=c["bg"])
        w.title(T("opt.title"))
        w.transient(self.root)
        w.resizable(False, False)
        body = ttk.Frame(w, padding=(22, 16, 22, 18))
        body.pack(fill="both", expand=True)

        def section(title, first=False):
            ttk.Label(body, text=title.upper(), style="Kicker.TLabel").pack(anchor="w", pady=(0 if first else 16, 6))
            f = ttk.Frame(body, style="Card.TFrame", padding=(16, 12, 16, 14))
            f.pack(fill="x")
            return f

        gf = section(T("opt.lang_section") + ("" if _UI["lang"] == "en" else " / Language"), first=True)
        ttk.Label(gf, text=T("opt.ui_lang")).grid(row=0, column=0, sticky="w")
        self.ui_lang_var = tk.StringVar(value=dict(UI_LANGS)[_UI["lang"]])
        uc = ttk.Combobox(gf, textvariable=self.ui_lang_var, state="readonly", width=22,
                          values=[name for _, name in UI_LANGS])
        uc.grid(row=0, column=1, sticky="w", padx=6)
        uc.bind("<<ComboboxSelected>>", lambda e: self._ui_lang_changed())

        lf = section(T("opt.save_section"))
        ttk.Label(lf, text=T("opt.folder")).grid(row=0, column=0, sticky="w")
        self.outdir_var = tk.StringVar(value=self.s.output_dir)
        ttk.Entry(lf, textvariable=self.outdir_var, width=48).grid(row=0, column=1, sticky="ew", padx=10)
        ttk.Button(lf, text=T("btn.browse"), command=self._choose_outdir).grid(row=0, column=2)
        ttk.Button(lf, text=T("btn.open_folder"), command=self._open_outdir).grid(row=0, column=3, padx=(8, 0))
        self.direct_var = tk.BooleanVar(value=bool(self.s.direct_save))
        ttk.Checkbutton(lf, text=T("opt.direct"), variable=self.direct_var).grid(
            row=1, column=0, columnspan=4, sticky="w", pady=(8, 0))
        ttk.Label(lf, style="Muted.TLabel", wraplength=560, justify="left",
                  text=T("opt.direct_help")).grid(
            row=2, column=0, columnspan=4, sticky="w", pady=(2, 0))
        lf.columnconfigure(1, weight=1)

        ef = section("ElevenLabs")
        ttk.Label(ef, text=T("lbl.api_key")).grid(row=0, column=0, sticky="w")
        ttk.Entry(ef, textvariable=self.key_var, show="•", width=48).grid(row=0, column=1, sticky="ew", padx=10, pady=3)
        ttk.Label(ef, text=T("lbl.model")).grid(row=1, column=0, sticky="w")
        ttk.Combobox(ef, textvariable=self.model_var, values=ElevenLabsEngine.MODELS,
                     width=30).grid(row=1, column=1, sticky="w", padx=10, pady=3)
        ttk.Button(ef, text=T("btn.load_voices"), command=self.load_eleven_voices).grid(
            row=1, column=2, sticky="e", pady=2)
        ttk.Label(ef, style="Muted.TLabel", wraplength=560, justify="left",
                  text=T("opt.eleven_help")).grid(
            row=2, column=0, columnspan=3, sticky="w", pady=(4, 0))
        ef.columnconfigure(1, weight=1)

        pf = section("Piper (offline)")
        ttk.Button(pf, text=T("btn.piper_dl"), command=self.download_piper).pack(side="left")
        ttk.Button(pf, text=T("btn.voices_folder"),
                   command=lambda: (VOICES_DIR.mkdir(exist_ok=True), open_path(VOICES_DIR))).pack(side="left", padx=8)
        ttk.Button(pf, text=T("btn.licences"),
                   command=lambda: open_path(APP_DIR / "VOICE-LICENSES.md")).pack(side="left")
        ttk.Button(pf, text=T("btn.data_folder"),
                   command=lambda: (ensure_data_dir(), open_path(DATA_DIR))).pack(side="left", padx=(8, 0))

        btns = ttk.Frame(body)
        btns.pack(fill="x", pady=(18, 0))
        ttk.Label(btns, text=f"{APP_NAME} {APP_VERSION} · {APP_LICENSE}", style="Mono.TLabel").pack(side="left")
        ttk.Button(btns, text=T("btn.close"), command=self._close_options,
                   style="Accent.TButton" if _voxa_design_ok() else "TButton").pack(side="right")
        self._cardify(w)
        w.protocol("WM_DELETE_WINDOW", self._close_options)
        w.bind("<Escape>", lambda e: self._close_options())
        self.root.update_idletasks()
        w.update_idletasks()
        x = self.root.winfo_rootx() + max(0, (self.root.winfo_width() - w.winfo_reqwidth()) // 2)
        y = self.root.winfo_rooty() + 90
        w.geometry(f"+{x}+{y}")
        self.root.after(60, lambda: self._titlebar_dark(bool(self.dark_var.get()), w))

    def _choose_outdir(self):
        start = self.outdir_var.get().strip() or self.s.last_dir or str(Path.home())
        d = filedialog.askdirectory(title=T("dlg.choose_folder"), initialdir=start, parent=self.opt_win)
        if d:
            self.outdir_var.set(str(Path(d)))

    def _open_outdir(self):
        d = self.outdir_var.get().strip()
        if d and Path(d).is_dir():
            open_path(d)
        else:
            messagebox.showinfo(T("opt.title"), T("msg.choose_existing"),
                                parent=self.opt_win)

    def _close_options(self):
        d = self.outdir_var.get().strip()
        direct = bool(self.direct_var.get())
        if d and not Path(d).is_dir():
            if not messagebox.askyesno(T("opt.title"), T("msg.folder_missing", path=d),
                                       parent=self.opt_win):
                return
            try:
                Path(d).mkdir(parents=True, exist_ok=True)
            except OSError as e:
                messagebox.showerror(T("opt.title"), T("msg.folder_failed", error=e), parent=self.opt_win)
                return
        if direct and not d:
            messagebox.showinfo(T("opt.title"), T("msg.need_folder"),
                                parent=self.opt_win)
            return
        self.s.output_dir, self.s.direct_save = (str(Path(d)) if d else ""), direct
        self.s.elevenlabs_key = self.key_var.get().strip()
        self.s.elevenlabs_model = self.model_var.get().strip() or "eleven_multilingual_v2"
        self.s.save()
        self.opt_win.destroy()
        self.opt_win = None
        self._log(T("log.options_saved", folder=self.s.output_dir or T("opt.not_set"))
                  + (T("log.options_direct") if self.s.direct_save and self.s.output_dir else ""))

    def _target_dir(self) -> str:
        d = (self.s.output_dir or "").strip()
        if d and not Path(d).is_dir():
            self._log(T("log.folder_not_found", path=d))
            return ""
        return d

    def _suggest_name(self, text: str) -> str:
        if self.current_file:
            return self.current_file.stem
        m = re.search(r"^[ \t]*#{1,6}[ \t]+(.+)$", text, re.M)
        return (safe_filename(clean_inline(m.group(1))) if m else "") or T("file.default")

    def _special_toggled(self, log: bool = True):
        on = bool(self.sp_on_var.get())
        self.sp_switch.configure(text=T("frm.voice2_on") if on else T("frm.voice2_off"))
        self.voice_widgets["special"].configure(state="normal" if on else "disabled")
        for e in self.sp_entries:
            e.configure(state="normal" if on else "disabled")
        if log:
            self._log(T("log.voice2_on") if on else T("log.voice2_off"))

    def _lang_changed(self):
        new = next((k for k in GUI_LANGS if T(f"lang.{k}") == self.lang_var.get()), "de")
        if new == self.cur_lang:
            return
        self._store_voices(self.cur_engine)
        self.cur_lang = new
        self._fill_voices(self.cur_engine)
        if is_sample_text(self.text.get("1.0", "end-1c")):
            self.text.delete("1.0", "end")
            self.text.insert("1.0", sample_text(new))
            self.text.edit_modified(False)
            self._update_count()

    def _collect(self) -> Settings:
        s = self.s
        self._store_voices(self.cur_engine)
        s.engine = self.cur_engine
        s.language = self.cur_lang
        s.special_enabled = bool(self.sp_on_var.get())
        s.special_start = self.sp_start_var.get().strip()
        s.special_end = self.sp_end_var.get().strip()
        s.rate = int(round(float(self.rate_scale.get())))
        try:
            s.paragraph_pause = max(0, min(MAX_PAUSE_MS, int(float(self.pause_var.get()))))
        except (ValueError, OverflowError):      # OverflowError: "inf", "1e999"
            s.paragraph_pause = 600
        s.fmt = self.fmt_var.get() or "mp3"
        s.srt, s.normalize = bool(self.srt_var.get()), bool(self.norm_var.get())
        s.clean_markdown, s.use_cache = bool(self.md_var.get()), bool(self.cache_var.get())
        s.elevenlabs_key = self.key_var.get().strip()
        s.elevenlabs_model = self.model_var.get().strip() or "eleven_multilingual_v2"
        return copy.deepcopy(s)

    def _edge_notice(self) -> bool:
        """Note: the Edge voices use Microsoft's read-aloud service unofficially (grey area) –
        private, non-commercial use only. True = confirmed, False = cancelled."""
        if not messagebox.askokcancel(T("edge.notice_title"), T("edge.notice_text"), icon="warning",
                                      parent=self.root):
            return False
        if not self.s.edge_notice_ok:
            self.s.edge_notice_ok = True
            self.s.save()
        return True

    def _edge_check(self, s: Settings) -> bool:
        """Before generating: users who never selected Edge themselves (it is the default) see the note once."""
        return s.engine != "edge" or self.s.edge_notice_ok or self._edge_notice()

    def _engine_changed(self):
        new = next((k for k in GUI_ENGINES if engine_label(k) == self.engine_var.get()), "edge")
        if new == self.cur_engine:
            return
        if new == "edge" and not self._edge_notice():      # every time Edge is selected
            self.engine_var.set(engine_label(self.cur_engine))
            return
        self._store_voices(self.cur_engine)
        self.cur_engine = new
        self._fill_voices(new)
        self._log(T(f"hint.{new}"))

    # ── Text ────────────────────────────────────────────────────────────────
    def _on_modified(self, _=None):
        if self.text.edit_modified():
            self._update_count()
            self.text.edit_modified(False)

    def _update_count(self):
        n = len(self.text.get("1.0", "end-1c"))
        self.count_var.set(T("count.chars", n=fmt_int(n)))

    def clear_text(self):
        self.text.delete("1.0", "end")
        self.current_file = None
        self.root.title(T("app.title", app=APP_NAME))

    def open_file(self):
        p = filedialog.askopenfilename(title=T("dlg.open_text"), initialdir=self.s.last_dir or str(Path.home()),
                                       filetypes=[(T("ft.text_md"), "*.txt *.md *.markdown"), (T("ft.all"), "*.*")])
        if not p:
            return
        self.text.delete("1.0", "end")
        self.text.insert("1.0", read_text_file(p))
        self.current_file = Path(p)
        self.s.last_dir = str(Path(p).parent)
        self.root.title(f"{APP_NAME} – {Path(p).name}")
        self._log(T("log.opened", path=p))

    def save_text(self):
        p = filedialog.asksaveasfilename(title=T("dlg.save_text"), defaultextension=".txt",
                                         initialfile=(self.current_file.name if self.current_file else "text.txt"),
                                         initialdir=self.s.last_dir or str(Path.home()),
                                         filetypes=[(T("ft.text"), "*.txt"), ("Markdown", "*.md")])
        if p:
            Path(p).write_text(self.text.get("1.0", "end-1c"), encoding="utf-8")
            self._log(T("log.text_saved", path=p))

    def edit_lexicon(self):
        path = Path(self.s.lexicon_path or default_lexicon_path())
        if not path.exists():
            path.write_text(T("lex.header"), encoding="utf-8")
        open_path(path)
        self._log(T("log.lexicon", path=path))

    def clear_cache(self):
        if self.busy:                   # the running job writes into the cache – it would fail
            messagebox.showinfo(APP_NAME, T("msg.busy"),
                                parent=self.opt_win if (self.opt_win is not None and self.opt_win.winfo_exists()) else self.root)
            return
        if CACHE_DIR.exists():
            size = sum(f.stat().st_size for f in CACHE_DIR.glob("*") if f.is_file())
            shutil.rmtree(CACHE_DIR, ignore_errors=True)
            self._log(T("log.cache_cleared", mb=f"{size / 1e6:.1f}"))
        else:
            self._log(T("log.cache_empty"))

    # ── Actions ─────────────────────────────────────────────────────────────
    def preview(self):
        if self.busy:
            return
        try:
            text = self.text.get("sel.first", "sel.last")
        except tk.TclError:
            text = self.text.get("1.0", "end-1c")
        if not text.strip():
            return messagebox.showinfo(APP_NAME, T("msg.enter_text"))
        s = self._collect()
        if not self._edge_check(s):
            return
        s.srt = False
        out = Path(tempfile.gettempdir()) / f"voxa_preview_{int(time.time())}.mp3"
        self._log(T("log.preview"))
        self._start(lambda: narrate(text, out, s, limit_chars=400, progress=self._progress,
                                    log=self._log, cancel=self.cancel),
                    on_done=lambda res: open_path(res["audio"]))

    def generate(self):
        if self.busy:
            return
        text = self.text.get("1.0", "end-1c")
        if not text.strip():
            return messagebox.showinfo(APP_NAME, T("msg.enter_text_or_open"))
        s = self._collect()
        if not self._edge_check(s):
            return
        ext = "." + s.fmt
        stem = self._suggest_name(text) or T("file.default")
        outdir = self._target_dir()
        if s.direct_save and outdir:
            path = str(unique_path(Path(outdir) / f"{stem}{ext}"))
            self._log(T("log.direct_save", file=Path(path).name))
        else:
            path = filedialog.asksaveasfilename(
                title=T("dlg.save_audio"), defaultextension=ext, initialfile=stem + ext,
                initialdir=outdir or s.last_dir or str(Path.home()),
                filetypes=[(T("ft.mp3"), "*.mp3"), (T("ft.wav"), "*.wav")] if s.fmt == "mp3"
                else [(T("ft.wav"), "*.wav"), (T("ft.mp3"), "*.mp3")])
            if not path:
                return
            self.s.last_dir = s.last_dir = str(Path(path).parent)
            self.s.save()
        self._start(lambda: narrate(text, path, s, title=stem, progress=self._progress,
                                    log=self._log, cancel=self.cancel),
                    on_done=self._finished)

    def batch(self):
        if self.busy:
            return
        files = filedialog.askopenfilenames(title=T("dlg.choose_chapters"), initialdir=self.s.last_dir or str(Path.home()),
                                            filetypes=[(T("ft.text_md"), "*.txt *.md *.markdown"), (T("ft.all"), "*.*")])
        if not files:
            return
        s = self._collect()
        if not self._edge_check(s):
            return
        outdir = self._target_dir()
        direct = bool(s.direct_save and outdir)
        if not direct:
            outdir = filedialog.askdirectory(title=T("dlg.target_folder"),
                                             initialdir=outdir or str(Path(files[0]).parent))
            if not outdir:
                return
        files = sorted(files, key=natural_key)

        def job():
            results, failed = [], {}

            def one(n, f, total):
                p = Path(f)
                self._log(f"[{n}/{total}] {p.name}")
                try:
                    # never overwrite: without the "save directly" tick nobody was asked about each file either
                    target = unique_path(Path(outdir) / f"{p.stem}.{s.fmt}")
                    results.append(narrate(read_text_file(p), target, s, title=p.stem,
                                           progress=lambda d, t, m="": self._progress(d, t, f"[{n}/{total}] {m}"),
                                           log=self._log, cancel=self.cancel))
                    failed.pop(f, None)
                except Cancelled:
                    raise
                except Exception as e:
                    failed[f] = f"{p.name}: {e}"
                    self._log("   " + T("log.error", error=e))

            for n, f in enumerate(files, 1):
                if self.cancel.is_set():
                    raise Cancelled()
                one(n, f, len(files))
            # long batches: Microsoft sometimes throttles towards the end – retry failed chapters after a pause
            retry = [f for f in files if f in failed]
            if retry and len(retry) < len(files) and s.engine == "edge":
                self._log(T("log.batch_retry", n=len(retry), s=BATCH_RETRY_WAIT))
                for _ in range(BATCH_RETRY_WAIT * 2):
                    if self.cancel.is_set():
                        raise Cancelled()
                    time.sleep(0.5)
                for n, f in enumerate(retry, 1):
                    if self.cancel.is_set():
                        raise Cancelled()
                    one(n, f, len(retry))
            return {"batch": results, "errors": [failed[f] for f in files if f in failed], "ordner": outdir}

        self._start(job, on_done=self._finished)

    def load_eleven_voices(self):
        if self.busy:
            return
        s = self._collect()

        def done(voices):
            if self.cur_engine == "elevenlabs":
                self._fill_voices("elevenlabs")
                self._log(T("log.eleven_loaded", n=len(voices)))
            else:
                self._log(T("log.eleven_loaded_hidden", n=len(voices)))
        self._start(lambda: ElevenLabsEngine(s).fetch_voices(), on_done=done)

    def download_piper(self):
        if self.busy:
            return
        name = simpledialog.askstring(
            T("dlg.piper_title"), T("dlg.piper_prompt"),
            initialvalue="de_DE-thorsten-medium",
            parent=self.opt_win if (self.opt_win is not None and self.opt_win.winfo_exists()) else self.root)
        if not name or not name.strip():
            return
        name = name.strip()

        def job():
            if importlib.util.find_spec("piper") is None:
                raise NarrationError(T("err.piper_missing"))
            self._log(T("log.piper_loading", name=name))
            download_piper_voice(name)
            return name

        def done(n):
            self._fill_voices(self.cur_engine)
            self._log(T("log.piper_installed", name=n))
        self._start(job, on_done=done)

    def _finished(self, res):
        if "batch" in res:
            ok, errs = res["batch"], res["errors"]
            total = sum(r["dauer"] for r in ok)
            msg = T("msg.batch_done", n=len(ok), duration=fmt_duration(total))
            if errs:
                msg += "\n\n" + T("msg.batch_errors", n=len(errs)) + "\n" + "\n".join(errs[:8])
            folder = res["ordner"]
        else:
            msg = T("msg.saved", file=Path(res['audio']).name, duration=fmt_duration(res['dauer']))
            if res.get("srt"):
                msg += "\n" + T("msg.subtitles", file=Path(res['srt']).name)
            folder = Path(res["audio"]).parent
        self.status_var.set(msg.split("\n")[0])
        if messagebox.askyesno(APP_NAME, msg + "\n\n" + T("msg.open_folder")):
            open_path(folder)

    # ── Background work ─────────────────────────────────────────────────────
    def _start(self, func, on_done=None):
        self.cancel.clear()
        self._set_busy(True)

        def run():
            try:
                res = func()
                self.q.put(("done", res, on_done))
            except Cancelled:
                self.q.put(("cancelled", None, None))
            except NarrationError as e:
                self.q.put(("error", str(e), None))
            except Exception as e:
                write_error_log(traceback.format_exc())
                self.q.put(("error", T("err.details", error=f"{type(e).__name__}: {e}"), None))
        threading.Thread(target=run, daemon=True).start()

    def _progress(self, done, total, msg=""):
        self.q.put(("progress", (done, total, msg), None))

    def _log(self, msg):
        self.q.put(("log", msg, None))

    def _poll(self):
        try:
            while True:
                kind, data, cb = self.q.get_nowait()
                try:
                    if kind == "progress":
                        done, total, msg = data
                        self.prog.configure(maximum=max(1, total), value=done)
                        if msg:
                            self.status_var.set(msg)
                    elif kind == "log":
                        self._append_log(data)
                    elif kind == "edge_voices":
                        if self.cur_engine == "edge":
                            self._store_voices("edge")
                            self._fill_voices("edge")
                        if not data:
                            self._append_log(T("log.edge_offline"))
                    elif kind == "done":
                        self._set_busy(False)
                        self.prog.configure(value=self.prog["maximum"])
                        if cb:
                            cb(data)
                    elif kind == "cancelled":
                        self._set_busy(False)
                        self.status_var.set(T("status.cancelled"))
                        self._append_log(T("status.cancelled"))
                    elif kind == "error":
                        self._set_busy(False)
                        self.status_var.set(T("status.error"))
                        self._append_log(T("log.error", error=data))
                        messagebox.showerror(APP_NAME, data)
                except Exception:       # an error in one message must not stop the display for good
                    write_error_log(traceback.format_exc())
        except queue.Empty:
            pass
        self.root.after(100, self._poll)

    def _append_log(self, msg):
        self.log_box.configure(state="normal")
        self.log_box.insert("end", msg + "\n")
        self.log_box.see("end")
        self.log_box.configure(state="disabled")

    def _set_busy(self, busy: bool):
        self.busy = busy
        self.btn_go.configure(state="disabled" if busy else "normal")
        self.btn_preview.configure(state="disabled" if busy else "normal")
        self.btn_cancel.configure(state="normal" if busy else "disabled")
        if busy:
            self.prog.configure(value=0)
            self.status_var.set(T("status.working"))

    def _tk_error(self, exc, val, tb):
        write_error_log("".join(traceback.format_exception(exc, val, tb)))
        messagebox.showerror(APP_NAME, T("err.unexpected", error=val))

    # ── UI language ─────────────────────────────────────────────────────────
    def _ui_lang_changed(self):
        code = next((c for c, name in UI_LANGS if name == self.ui_lang_var.get()), "en")
        if code == _UI["lang"]:
            return
        if self.busy:
            self.ui_lang_var.set(dict(UI_LANGS)[_UI["lang"]])
            messagebox.showinfo(T("opt.title"), T("msg.busy"), parent=self.opt_win)
            return
        # take over the other fields of the options window (without questions)
        d = self.outdir_var.get().strip()
        self.s.output_dir = str(Path(d)) if d else ""
        self.s.direct_save = bool(self.direct_var.get()) and bool(d)
        self.s.elevenlabs_key = self.key_var.get().strip()
        self.s.elevenlabs_model = self.model_var.get().strip() or "eleven_multilingual_v2"
        self._collect()                       # read the selection while the old language is still active
        self.s.ui_lang = set_ui_lang(code)
        self.s.save()
        self._rebuild_ui(collect=False)
        self._log(T("log.ui_lang", lang=dict(UI_LANGS)[code]))
        self.open_options()

    def _rebuild_ui(self, collect: bool = True):
        """Rebuild the UI in the new language – text, log and settings are kept."""
        text = self.text.get("1.0", "end-1c")
        log = self.log_box.get("1.0", "end-1c")
        if collect:
            self._collect()
        for child in list(self.root.winfo_children()):
            child.destroy()
        self.opt_win = None
        self.voice_widgets = {}
        self._build()
        self._apply_settings_to_ui(first=False)
        if is_sample_text(text):
            text = sample_text(_UI["lang"])   # the sample text switches too, the user's own text never does
        self.text.insert("1.0", text)
        self.text.edit_modified(False)
        self._update_count()
        if log:
            self._append_log(log)
        self.root.title(f"{APP_NAME} – {self.current_file.name}" if self.current_file
                        else T("app.title", app=APP_NAME))

    def _on_close(self):
        try:
            self._collect()
            self.s.save()
        finally:
            self.cancel.set()
            self.root.destroy()


def run_gui() -> None:
    if tk is None:
        print(T("err.no_tk"))
        sys.exit(1)
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)  # sharp text on Windows
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_USER_MODEL_ID)  # own taskbar icon
    except Exception:
        pass
    _cleanup_old_workdirs()
    try:
        app = App()
    except Exception:                   # leave a trace for support before the start fails
        write_error_log(traceback.format_exc())
        raise
    app.root.mainloop()
    # window closed: do not wait for hanging background requests, otherwise VOXA
    # keeps running invisibly (the settings have already been saved at this point).
    os._exit(0)


def _cleanup_old_workdirs(max_age_h: float = 6) -> None:
    """Remove working folders left over from earlier, cancelled runs."""
    try:
        cutoff = time.time() - max_age_h * 3600
        tmp = Path(tempfile.gettempdir())
        for d in [*tmp.glob("voxa_work_*"), *tmp.glob("erzaehler_*")]:    # erzaehler_*: earlier versions
            if d.is_dir() and d.stat().st_mtime < cutoff:
                shutil.rmtree(d, ignore_errors=True)
    except Exception:
        pass


# ════════════════════════════════════════════════════════════════════════════
#  Command line
# ════════════════════════════════════════════════════════════════════════════

def selftest(full: bool = False) -> int:
    """Checks resources, UI, ffmpeg and the speech engines – for build tests and troubleshooting.
    Result on the console and in <data folder>/selftest.txt. Return value 0 = everything OK."""
    lines: list[str] = []
    fails = 0

    def rep_(ok: bool | None, what: str, detail: str = "") -> None:
        nonlocal fails
        tag = {True: "OK   ", False: "ERROR", None: "INFO "}[ok]
        if ok is False:
            fails += 1
        line = f"[{tag}] {what}" + (f" – {detail}" if detail else "")
        lines.append(line)
        print(line, flush=True)

    import platform
    rep_(None, f"{APP_NAME} {APP_VERSION}", f"Python {platform.python_version()}, {platform.platform()}, "
         f"{'built application' if FROZEN else 'source code'}")
    rep_(None, "Program folder", str(APP_DIR))
    try:
        ensure_data_dir()
        probe = DATA_DIR / ".write_test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        rep_(True, "Data folder writable", str(DATA_DIR))
    except (OSError, SystemExit) as e:
        rep_(False, "Data folder writable", f"{DATA_DIR}: {e}")
    # language files
    bad = []
    for code, _ in UI_LANGS:
        try:
            t = json.loads((LANG_DIR / f"{code}.json").read_text(encoding="utf-8"))
            if set(TEXTS_EN) - set(t):
                bad.append(f"{code} (incomplete)")
        except (OSError, ValueError) as e:
            bad.append(f"{code} ({e.__class__.__name__})")
    rep_(not bad, f"Language files ({len(UI_LANGS)})", ", ".join(bad))
    # design, logo, fonts, icon
    fonts = sorted(p.name for p in (UI_DIR / "fonts").glob("*.ttf"))
    rep_(_voxa_design_ok(), "Design graphics (ui/dark, light)")
    rep_(len(fonts) >= 6, "Fonts", f"{len(fonts)} files")
    rep_(APP_ICON is not None, "Program icon", str(APP_ICON or "missing"))
    rep_(LEXICON_TEMPLATE.is_file(), "Template pronunciation.txt")
    # ffmpeg
    try:
        exe = ffmpeg_exe()
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        out = subprocess.run([exe, "-hide_banner", "-version"], capture_output=True, text=True,
                             encoding="utf-8", errors="replace", creationflags=flags, timeout=30).stdout
        rep_(True, "ffmpeg", (out.splitlines() or ["?"])[0])
    except Exception as e:
        rep_(False, "ffmpeg", repr(e))
    # UI (build it invisibly, apply the design, close it again)
    if tk is None:
        rep_(False, "User interface (tkinter)", "tkinter missing")
    else:
        try:
            _load_brand_fonts()
            app = App(_selftest=True)
            app.root.withdraw()
            app.root.update()
            from tkinter import font as tkfont
            fams = {tkfont.Font(root=app.root, name=n, exists=True).actual("family")
                    for n in ("VoxaBody", "VoxaEditor", "VoxaMono")}
            theme = ttk.Style(app.root).theme_use()
            app.root.destroy()
            rep_(True, "User interface", f"design {theme}, fonts: {', '.join(sorted(fams))}")
        except Exception as e:
            write_error_log("Self-test user interface:\n" + traceback.format_exc())
            rep_(False, "User interface", repr(e))
    # speech engines: a short sample per engine (WAV → MP3 via ffmpeg)
    samples = {"de": "Hallo, das ist ein kurzer Test.", "en": "Hello, this is a short test.",
               "zh": "你好，这是一个简短的测试。"}
    plan = [("piper", "de"), ("kokoro", "de"), ("kokoro", "en"), ("edge", "de")]
    if full:
        plan += [("piper", "en"), ("piper", "zh"), ("edge", "en")]
    work = Path(tempfile.mkdtemp(prefix="voxa_selftest_"))
    try:
        for key, lang in plan:
            name = f"{engine_label(key)} [{lang}]"
            s = Settings()
            s.engine, s.language, s.use_cache, s.srt, s.special_enabled = key, lang, False, False, False
            eng = make_engine(s)
            try:
                eng.check()
                voices = eng.voices(lang)
            except NarrationError as e:
                rep_(False, name, str(e))
                continue
            if not voices:
                rep_(None, name, "no voice installed – skipped")
                continue
            vid = eng.default_voice(lang)
            for role in ("narrator", "dialog", "special"):
                s.set_voice(key, lang, role, vid)
            out = work / f"{key}_{lang}.mp3"
            t0 = time.time()
            try:
                narrate(samples[lang], out, s, title="Self-test")
                size = out.stat().st_size if out.exists() else 0
                rep_(size > 1000, name, f"voice {vid}, {size // 1024} KB, {time.time() - t0:.1f} s")
            except Exception as e:
                hint = " (internet required)" if key == "edge" else ""
                rep_(False, name + hint, f"{e.__class__.__name__}: {e}")
    finally:
        shutil.rmtree(work, ignore_errors=True)
    rep_(fails == 0, "Result", "everything OK" if fails == 0 else f"{fails} error(s)")
    try:
        ensure_data_dir()
        (DATA_DIR / "selftest.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    except (OSError, SystemExit):
        pass
    return 0 if fails == 0 else 1


def cli(argv: list[str]) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            if stream.isatty():
                stream.reconfigure(errors="replace")
            else:                   # redirected (file, pipe): UTF-8 instead of the Windows code page
                stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    ap = argparse.ArgumentParser(prog="voxa", description=f"{APP_NAME} {APP_VERSION} – turn text into a spoken narration and save it as audio (14 languages).")
    ap.add_argument("--version", action="version",
                    version=f"{APP_NAME} {APP_VERSION} – {APP_LICENSE} – © {APP_PUBLISHER}")
    ap.add_argument("--selftest", nargs="?", const="short", choices=["short", "full"],
                    help="check resources, engines and audio output (full: also online voices and Chinese)")
    ap.add_argument("files", nargs="*", help="text or Markdown files")
    ap.add_argument("--text", help="text given directly instead of a file")
    ap.add_argument("-o", "--output", help="output file (for a single input or --text)")
    ap.add_argument("--output-dir", help="output folder (default: next to the input file)")
    ap.add_argument("--engine", choices=list(ENGINES))
    ap.add_argument("--language", choices=list(SPEECH_LANGS) + ["auto"], help="reading language (auto: German/English)")
    ap.add_argument("--voice", help="narrator voice for the language given with --language")
    ap.add_argument("--dialog", help="dialogue voice for the language given with --language")
    ap.add_argument("--voice-de", help="narrator voice, German")
    ap.add_argument("--dialog-de", help="dialogue voice, German")
    ap.add_argument("--voice-en", help="narrator voice, English")
    ap.add_argument("--dialog-en", help="dialogue voice, English")
    ap.add_argument("--voice2", help="voice 2 for marked text (e.g. system messages)")
    ap.add_argument("--start-marker", help="start marker for voice 2 (default: [System])")
    ap.add_argument("--end-marker", help="end marker for voice 2 (default: [/System])")
    ap.add_argument("--no-voice2", action="store_true", help="switch voice 2 off (voice 1 reads everything)")
    ap.add_argument("--speed", type=int, help="speaking rate in percent, e.g. -10 or 15")
    ap.add_argument("--pause", type=int, help="pause between paragraphs in ms")
    ap.add_argument("--format", choices=["mp3", "wav"])
    ap.add_argument("--no-srt", action="store_true", help="no subtitle file")
    ap.add_argument("--no-normalize", action="store_true", help="do not normalise loudness")
    ap.add_argument("--raw", action="store_true", help="do not clean up Markdown")
    ap.add_argument("--no-cache", action="store_true", help="do not use the cache")
    ap.add_argument("--pronunciation", help="path to the pronunciation dictionary")
    ap.add_argument("--elevenlabs-key", help="API key; safer: set the environment variable ELEVENLABS_API_KEY "
                    "(other programs of this user can read the command line)")
    ap.add_argument("--elevenlabs-model", choices=ElevenLabsEngine.MODELS)
    ap.add_argument("--voices", metavar="ENGINE", choices=list(ENGINES), help="list the voices of an engine")
    ap.add_argument("--download-piper", nargs="*", metavar="NAME",
                    help="download Piper voices (without names: all free voices that are missing)")
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest(a.selftest == "full")

    s = Settings.load()
    set_ui_lang(s.ui_lang)
    if a.engine: s.engine = a.engine
    if a.language: s.language = a.language
    if a.speed is not None: s.rate = max(-50, min(50, a.speed))
    if a.pause is not None: s.paragraph_pause = max(0, min(MAX_PAUSE_MS, a.pause))
    if a.format: s.fmt = a.format
    if a.no_srt: s.srt = False
    if a.no_normalize: s.normalize = False
    if a.raw: s.clean_markdown = False
    if a.no_cache: s.use_cache = False
    if a.pronunciation:
        if not Path(a.pronunciation).is_file():          # a typing error must not be ignored silently
            print(T("cli.not_found", path=a.pronunciation))
            return 1
        s.lexicon_path = a.pronunciation
    if a.elevenlabs_key: s.elevenlabs_key = a.elevenlabs_key
    if a.elevenlabs_model: s.elevenlabs_model = a.elevenlabs_model
    for lang in ("de", "en"):
        for role, val in (("narrator", getattr(a, f"voice_{lang}")), ("dialog", getattr(a, f"dialog_{lang}"))):
            if val:
                s.set_voice(s.engine, lang, role, val)

    if a.start_marker is not None: s.special_start = a.start_marker
    if a.no_voice2: s.special_enabled = False
    if a.end_marker is not None: s.special_end = a.end_marker
    if s.language in SPEECH_LANGS:
        if a.voice: s.set_voice(s.engine, s.language, "narrator", a.voice)
        if a.dialog: s.set_voice(s.engine, s.language, "dialog", a.dialog)
    if a.voice2:
        for lang in SPEECH_LANGS:
            s.set_voice(s.engine, lang, "special", a.voice2)

    if a.download_piper is not None:
        names = a.download_piper or [k for k in PIPER_FREE if find_voice_file(f"{k}.onnx") is None]
        failed = 0
        for i, n in enumerate(names, 1):
            print(f"[{i}/{len(names)}] {n} …", flush=True)
            try:
                download_piper_voice(n)
            except Exception as e:
                failed += 1
                print(T("cli.error", error=e))
        return 1 if failed else 0

    if a.voices:
        eng = make_engine(s, a.voices)
        if isinstance(eng, EdgeEngine):
            EdgeEngine.load_voice_list(refresh=True)
        if isinstance(eng, ElevenLabsEngine) and s.elevenlabs_key:
            eng.fetch_voices()
        for lang in SPEECH_LANGS:
            print(f"\n{T('lang.' + lang)}:")
            for vid, name in eng.voices(lang):
                print(f"  {vid:42s} {name if name != vid else ''}")
        return 0

    if s.engine == "edge":
        print(T("edge.notice_cli"), file=sys.stderr)
    jobs: list[tuple[str, Path, str]] = []
    fails = 0
    if a.text:
        out = Path(a.output or f"narration.{s.fmt}")
        jobs.append((a.text, out, out.stem))
    for f in sorted(a.files, key=natural_key):
        p = Path(f)
        if not p.is_file():
            print(T("cli.not_found", path=p))
            fails += 1
            continue
        if a.output and len(a.files) == 1 and not a.text:
            out = Path(a.output)
        else:
            out = Path(a.output_dir or p.parent) / f"{p.stem}.{s.fmt}"
        try:
            jobs.append((read_text_file(p), out, p.stem))
        except OSError as e:
            print(T("cli.error", error=e))
            fails += 1
    if not jobs:
        if not fails:
            ap.print_help()
        return 1

    for n, (text, out, title) in enumerate(jobs, 1):
        print(f"[{n}/{len(jobs)}] {title} → {out}")

        def prog(d, t, m=""):
            print("\r   " + T("cli.progress", done=d, total=t) + " ", end="", flush=True)

        def log(m):
            print(f"\r   {m}" + " " * 12, flush=True)
        try:
            narrate(text, out, s, title=title, progress=prog, log=log)
        except (NarrationError, Cancelled) as e:
            print("\r   " + T("cli.error", error=e))
            fails += 1
        except Exception as e:                   # unexpected: note it, go on with the next file
            write_error_log(traceback.format_exc())
            print("\r   " + T("cli.error", error=T("err.details", error=f"{type(e).__name__}: {e}")))
            fails += 1
        except KeyboardInterrupt:
            print("\n" + T("cli.cancelled"))
            return 130
    return 1 if fails else 0


def ensure_own_python() -> None:
    """If the file was started with another Python (e.g. by double-click), restart it with the
    program's own environment (.venv) – only there are edge-tts, Piper etc. installed."""
    if FROZEN:
        return                      # the built application brings its own runtime
    venv = APP_DIR / ".venv"
    scripts = venv / ("Scripts" if os.name == "nt" else "bin")
    try:
        if Path(sys.prefix).resolve() == venv.resolve() or os.environ.get("VOXA_RESTARTED"):
            return
    except Exception:
        return
    cli_mode = len(sys.argv) > 1
    if os.name == "nt":
        exe = scripts / ("python.exe" if cli_mode else "pythonw.exe")
    else:
        exe = scripts / "python"
    if not exe.is_file():
        return                      # no own environment -> just continue
    env = dict(os.environ, VOXA_RESTARTED="1")
    cmd = [str(exe), str(Path(__file__).resolve()), *sys.argv[1:]]
    if cli_mode:
        sys.exit(subprocess.call(cmd, env=env))
    subprocess.Popen(cmd, env=env, cwd=str(APP_DIR))
    sys.exit(0)


def main() -> None:
    import multiprocessing
    multiprocessing.freeze_support()          # needed if a library starts subprocesses (PyInstaller)
    ensure_own_python()
    ensure_data_dir()
    if len(sys.argv) > 1:
        sys.exit(cli(sys.argv[1:]))
    run_gui()


if __name__ == "__main__":
    main()
