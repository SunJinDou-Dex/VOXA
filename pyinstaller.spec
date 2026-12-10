# -*- mode: python ; coding: utf-8 -*-
"""
PyInstaller configuration for VOXA – one-folder build for Windows (64-bit).

Run via build.bat (recommended) or directly in the build environment:
    python -m PyInstaller --noconfirm --clean pyinstaller.spec

Result: dist/Voxa/
    Voxa.exe          the program (window, no console)
    voxa-cli.exe      the same application as a command-line program (console, e.g. --selftest)
    _internal/        Python runtime and packages (managed by PyInstaller)
    lang/ ui/ images/ voices/   program resources (VOXA.py finds them next to the EXE)
    README.txt LICENSE.txt THIRD-PARTY-NOTICES.txt CHANGELOG.md PRIVACY.txt licenses/ …

Environment variable VOXA_NO_VOICES=1: do not copy the voices (approx. 3.3 GB) – for quick test builds only.
"""
import importlib.metadata as md
import os
import re
import shutil
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, collect_submodules, copy_metadata
from PyInstaller.utils.win32.versioninfo import (FixedFileInfo, StringFileInfo, StringStruct, StringTable,
                                                 VarFileInfo, VarStruct, VSVersionInfo)

ROOT = Path(SPECPATH).resolve()
ENTRY = ROOT / "VOXA.py"
SRC = ENTRY.read_text(encoding="utf-8")


def const(name: str) -> str:
    m = re.search(rf'^{name}\s*=\s*"([^"]*)"', SRC, re.M)
    if not m:
        raise SystemExit(f"ERROR: {name} not found in VOXA.py")
    return m.group(1)


APP_NAME, VERSION, PUBLISHER = const("APP_NAME"), const("APP_VERSION"), const("APP_PUBLISHER")
ICON = ROOT / "icon.ico"
for need in (ICON, ROOT / "lang", ROOT / "ui", ROOT / "voices"):
    if not need.exists():
        raise SystemExit(f"ERROR: {need} is missing")
if sys.version_info[:2] != (3, 14) or sys.maxsize <= 2 ** 32:
    raise SystemExit("ERROR: the build needs Python 3.14 (64-bit) – the tested environment")

# ── Package data and binaries ────────────────────────────────────────────────
datas, binaries = [], []
# Piper: espeak-ng data and Arabic diacritics; VOXA needs no training code, web server or Hebrew
datas += collect_data_files("piper", excludes=["train/**", "templates/**", "img/**", "hebrew/**"])
# espeak-ng for Kokoro/misaki: DLL and language data must be in the package folder (espeakng_loader looks there)
datas += collect_data_files("espeakng_loader")
binaries += collect_dynamic_libs("espeakng_loader")
datas += collect_data_files("misaki")          # dictionaries (importlib.resources)
datas += collect_data_files("phonemizer")
datas += collect_data_files("sv_ttk")           # Tcl theme (fallback design)
datas += collect_data_files("imageio_ffmpeg")   # ffmpeg.exe (MP3, loudness)
datas += collect_data_files("unicode_rbnf")     # number words, Chinese
datas += collect_data_files("language_tags")
datas += collect_data_files("csvw")
datas += collect_data_files("segments")
# g2pW: only the lookup tables (Piper finds them via importlib.util.find_spec without importing g2pw)
datas += collect_data_files("g2pw")
# package metadata queried at run time via importlib.metadata
for dist in ("transformers", "tokenizers", "huggingface_hub", "safetensors", "regex", "tqdm", "numpy",
             "packaging", "filelock", "pyyaml", "edge_tts", "piper_tts", "onnxruntime", "phonemizer_fork",
             "certifi", "aiohttp"):
    try:
        datas += copy_metadata(dist)
    except Exception as e:
        print(f"NOTE: metadata of {dist} not copied: {e}")

# ── Hidden imports (only modules that are demonstrably loaded dynamically) ───
hiddenimports = []
# transformers loads BertTokenizer lazily via importlib; only the tokenizer modules, not the PyTorch models
hiddenimports += collect_submodules("transformers.models.bert", filter=lambda n: "tokeniz" in n or n.endswith(".bert"))
hiddenimports += ["piper.phonemize_chinese", "piper.g2pw_onnx", "piper.phonemize_espeak",
                  "misaki.de", "misaki.espeak", "phonemizer.backend.espeak.wrapper"]

excludes = [
    "torch", "tensorflow", "jax", "flax", "keras", "matplotlib", "IPython", "pytest", "PIL", "cv2",
    "flask", "onnx", "pyopenjtalk", "tltk", "spacy", "g2pw",            # the g2pw code would pull in PyTorch
    "piper.train", "piper.http_server", "piper.__main__", "piper.patch_voice_with_alignment",
    "piper.phonemize_hebrew", "piper.hebrew",
]

a = Analysis(
    [str(ENTRY)],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

parts = [int(x) for x in re.findall(r"\d+", VERSION)[:3]] + [0, 0, 0]
FILEVERS = tuple(parts[:3]) + (0,)


def version_info(description: str, filename: str) -> VSVersionInfo:
    return VSVersionInfo(
        ffi=FixedFileInfo(filevers=FILEVERS, prodvers=FILEVERS, mask=0x3F, flags=0x0, OS=0x40004,
                          fileType=0x1, subtype=0x0, date=(0, 0)),
        kids=[
            StringFileInfo([StringTable("040904B0", [   # English (US), Unicode
                StringStruct("CompanyName", PUBLISHER),
                StringStruct("FileDescription", description),
                StringStruct("FileVersion", VERSION),
                StringStruct("InternalName", Path(filename).stem),
                StringStruct("LegalCopyright", f"© 2026 {PUBLISHER} – GPL-3.0-or-later"),
                StringStruct("OriginalFilename", filename),
                StringStruct("ProductName", "Voxa"),
                StringStruct("ProductVersion", VERSION),
            ])]),
            VarFileInfo([VarStruct("Translation", [0x0409, 1200])]),
        ],
    )


common = dict(exclude_binaries=True, debug=False, bootloader_ignore_signals=False, strip=False, upx=False,
              icon=str(ICON), contents_directory="_internal")
exe_gui = EXE(pyz, a.scripts, [], name="Voxa", console=False, disable_windowed_traceback=False,
              version=version_info("Voxa – Give Text a Voice", "Voxa.exe"), **common)
exe_cli = EXE(pyz, a.scripts, [], name="voxa-cli", console=True,
              version=version_info("Voxa – command line and self-test", "voxa-cli.exe"), **common)
coll = COLLECT(exe_gui, exe_cli, a.binaries, a.datas, strip=False, upx=False, upx_exclude=[], name="Voxa")

# ── Copy the program resources next to the EXE (release structure) ──────────
DIST = Path(DISTPATH) / "Voxa"
IGNORE = shutil.ignore_patterns("__pycache__", "*.pyc", "*.part", "*.tmp", ".locks", "desktop.ini", "Thumbs.db")


def copy_dir(name: str) -> None:
    shutil.copytree(ROOT / name, DIST / name, dirs_exist_ok=True, ignore=IGNORE)


for folder in ("lang", "ui", "images"):
    copy_dir(folder)
if os.environ.get("VOXA_NO_VOICES") == "1":
    print("NOTE: VOXA_NO_VOICES=1 – voices are not copied (test build only!)")
else:
    copy_dir("voices")
for f in ("icon.ico", "pronunciation.txt", "edge_voices.json", "VOICE-LICENSES.md", "README.txt", "LICENSE.txt",
          "THIRD-PARTY-NOTICES.txt", "CHANGELOG.md", "PRIVACY.txt"):
    if (ROOT / f).is_file():
        shutil.copy2(ROOT / f, DIST / f)
    else:
        print(f"WARNING: {f} is missing in the project folder")

# ── Collect the licence texts of all bundled packages ───────────────────────
LIC = DIST / "licenses"
shutil.rmtree(LIC, ignore_errors=True)
LIC.mkdir()
BUILD_ONLY = {"pyinstaller", "pyinstaller-hooks-contrib", "pip", "setuptools", "altgraph", "pefile",
              "pywin32-ctypes", "macholib"}
lic_pat = re.compile(r"(^|/)(LICEN[CS]E|COPYING|NOTICE|AUTHORS|gpl-3\.0)[^/]*$", re.I)
listing = []
for d in sorted(md.distributions(), key=lambda d: (d.metadata["Name"] or "").lower()):
    name = d.metadata["Name"] or "?"
    if name.lower() in BUILD_ONLY:
        continue
    files = [f for f in (d.files or []) if lic_pat.search(str(f).replace("\\", "/"))]
    target = LIC / f"{name}-{d.version}"
    for f in files:
        src = Path(d.locate_file(f))
        if src.is_file():
            target.mkdir(exist_ok=True)
            shutil.copy2(src, target / src.name)
    lic = d.metadata.get("License-Expression") or d.metadata.get("License") or ""
    lic = lic.splitlines()[0][:80] if lic else ""
    listing.append(f"{name} {d.version}\t{lic}\t{'licence text: licenses/' + target.name if files else 'no licence text in the package'}")
# Python itself and Tcl/Tk
base = Path(sys.base_prefix)
for src, dst in ((base / "LICENSE.txt", "Python-LICENSE.txt"),
                 (base / "tcl" / "tcl8.6" / "license.terms", "Tcl-license.terms"),
                 (base / "tcl" / "tk8.6" / "license.terms", "Tk-license.terms")):
    if src.is_file():
        (LIC / "_python").mkdir(exist_ok=True)
        shutil.copy2(src, LIC / "_python" / dst)
(LIC / "PACKAGES.txt").write_text(
    "Bundled Python packages (collected automatically during the build)\n"
    f"Python {sys.version.split()[0]}\n\n" + "\n".join(listing) + "\n", encoding="utf-8")
print(f"VOXA {VERSION}: build finished in {DIST}")
