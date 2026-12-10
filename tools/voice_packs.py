"""
VOXA – create the voice packs for the web installer.

Usage (from release.bat):
    python tools/voice_packs.py <Release\\voices> <output folder> <Inno include file>

Creates one ZIP archive per language (stored, not compressed – ONNX models hardly compress),
plus SHA256SUMS.txt, voice_packs.json and an Inno Setup include file with [Types], [Components],
[Files] (download + extract + SHA-256 check) and [InstallDelete] (remove deselected packs).
The texts shown in the installer come from tools/installer_texts.py ({cm:...} messages).
Unchanged packs are not packed again, and the archives use fixed time stamps: the same voices
always give byte-identical ZIPs with the same SHA-256.
Python standard library only.
"""
from __future__ import annotations

import fnmatch
import hashlib
import json
import shutil
import sys
import zipfile
from pathlib import Path

PACK_VERSION = "v1"   # raise when the voices change (new file names; old downloads stay valid)

# id, component, English name, patterns (relative to voices\), default setup types
PACKS = [
    ("de-piper", "de_piper", "German – Piper", ["de_*"], "recommended all"),
    ("de-kokoro", "de_kokoro", "German – Kokoro (Thorsten)", ["kokoro/thorsten/*"], "recommended all"),
    ("en-piper", "en_piper", "English – Piper", ["en_*"], "all"),
    ("en-kokoro", "en_kokoro", "English – Kokoro", ["kokoro/english/*", "kokoro/english/*/*"], "recommended all"),
    ("fr", "fr", "French – Piper", ["fr_*"], "all"),
    ("es", "es", "Spanish – Piper", ["es_*"], "all"),
    ("it", "it", "Italian – Piper", ["it_*"], "all"),
    ("pt", "pt", "Portuguese – Piper", ["pt_*"], "all"),
    ("nl", "nl", "Dutch – Piper", ["nl_*"], "all"),
    ("pl", "pl", "Polish – Piper", ["pl_*"], "all"),
    ("ru", "ru", "Russian – Piper", ["ru_*"], "all"),
    ("zh", "zh", "Chinese – Piper", ["zh_*", "g2pW/*", "hf-cache/*", "hf-cache/*/*", "hf-cache/*/*/*",
                                      "hf-cache/*/*/*/*"], "all"),
]
IGNORE = ("__pycache__", ".packs", ".locks")
# Fixed time stamp and attributes inside the archives: the same content gives byte-identical ZIPs and
# therefore the same SHA-256 – even if the files were copied again during the build.
FIXED_TIME = (2026, 1, 1, 0, 0, 0)


def files_of(root: Path, patterns: list[str]) -> list[Path]:
    out = []
    for p in sorted(root.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(root).as_posix()
        if any(part in IGNORE for part in rel.split("/")):
            continue
        if any(fnmatch.fnmatchcase(rel, pat) for pat in patterns):
            out.append(p)
    return out


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(4 << 20), b""):
            h.update(block)
    return h.hexdigest()


def voices_in(rels: list[str]) -> int:
    piper = sum(1 for r in rels if r.endswith(".onnx") and "/" not in r)
    kokoro_bins = sum(1 for r in rels if r.startswith("kokoro/") and r.endswith(".bin"))
    kokoro_single = sum(1 for r in rels if r.startswith("kokoro/") and r.endswith("voice.npy"))
    return piper + kokoro_bins + kokoro_single


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass
    if len(sys.argv) != 4:
        print(__doc__)
        return 2
    src, out_root, iss = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
    if not src.is_dir():
        print(f"ERROR: voice folder missing: {src}")
        return 3
    out = out_root / PACK_VERSION
    out.mkdir(parents=True, exist_ok=True)
    old = {}
    manifest_file = out / "voice_packs.json"
    if manifest_file.exists():
        old = {p["id"]: p for p in json.loads(manifest_file.read_text(encoding="utf-8"))["packs"]}

    used, manifest = set(), []
    for pid, comp, name_en, patterns, types in PACKS:
        files = files_of(src, patterns)
        if not files:
            print(f"WARNING: pack {pid} is empty – skipped")
            continue
        rels = [f.relative_to(src).as_posix() for f in files]
        used.update(rels)
        listing = [[r, f.stat().st_size, int(f.stat().st_mtime)] for r, f in zip(rels, files)]
        name = f"voxa-voices-{pid}-{PACK_VERSION}.zip"
        target = out / name
        marker = f".packs/{pid}.{PACK_VERSION}"
        size = sum(f.stat().st_size for f in files) + len(marker)
        if target.exists() and old.get(pid, {}).get("files") == listing:
            digest = old[pid]["sha256"]
            print(f"unchanged: {name}")
        else:
            tmp = target.with_suffix(".zip.tmp")
            with zipfile.ZipFile(tmp, "w", compression=zipfile.ZIP_STORED, allowZip64=True) as z:
                for r, f in zip(rels, files):
                    info = zipfile.ZipInfo(r, date_time=FIXED_TIME)
                    info.compress_type = zipfile.ZIP_STORED
                    info.external_attr = 0o644 << 16
                    info.file_size = f.stat().st_size
                    with open(f, "rb") as source, z.open(info, "w") as dest:
                        shutil.copyfileobj(source, dest, 4 << 20)
                info = zipfile.ZipInfo(marker, date_time=FIXED_TIME)
                info.external_attr = 0o644 << 16
                z.writestr(info, f"VOXA voice pack {pid} {PACK_VERSION}\n")
            tmp.replace(target)
            digest = sha256(target)
            print(f"created:   {name}  ({target.stat().st_size / 1e6:,.1f} MB)")
        manifest.append({"id": pid, "component": comp, "file": name, "sha256": digest,
                         "zip_bytes": target.stat().st_size, "unpacked_bytes": size,
                         "voices": voices_in(rels), "name": name_en, "types": types, "files": listing})

    rest = sorted(set(f.relative_to(src).as_posix() for f in src.rglob("*") if f.is_file()
                      and not any(part in IGNORE for part in f.relative_to(src).parts)) - used)
    if rest:
        print("ERROR: these voice files belong to no pack:", *rest[:20], sep="\n  ")
        return 4

    manifest_file.write_text(json.dumps({"version": PACK_VERSION, "packs": manifest}, ensure_ascii=False,
                                        indent=1), encoding="utf-8")
    (out / "SHA256SUMS.txt").write_text("".join(f"{p['sha256']}  {p['file']}\n" for p in manifest),
                                        encoding="utf-8")

    # ── Inno Setup include ──
    total = sum(p["zip_bytes"] for p in manifest)
    L = ["; Generated by tools\\voice_packs.py – do not edit by hand.",
         "; Texts ({cm:...}) come from build\\installer_texts.iss (tools\\installer_texts.py).", ""]
    L += ["[Types]",
          'Name: "recommended"; Description: "{cm:TypeRecommended}"',
          'Name: "all"; Description: "{cm:TypeAll}"',
          'Name: "online"; Description: "{cm:TypeOnline}"',
          'Name: "custom"; Description: "{cm:TypeCustom}"; Flags: iscustom', "",
          "[Components]",
          'Name: "program"; Description: "{cm:CompProgram}"; Types: recommended all online custom; Flags: fixed',
          'Name: "voices"; Description: "{cm:CompVoices}"; Types: recommended all']
    for p in manifest:
        L.append(f'Name: "voices\\{p["component"]}"; Description: "{{cm:Pack_{p["component"]}}}"; '
                 f'Types: {p["types"]}; ExtraDiskSpaceRequired: {p["zip_bytes"]}')
    L += ["", "[Files]"]
    for p in manifest:
        L.append(f'Source: "{{#VoxaDownloadBase}}{p["file"]}"; DestName: "{p["file"]}"; DestDir: "{{app}}\\voices"; '
                 f'ExternalSize: {p["unpacked_bytes"]}; Hash: "{p["sha256"]}"; Components: voices\\{p["component"]}; '
                 f"Check: PackMissing('{p['id']}.{PACK_VERSION}'); "
                 "Flags: external download extractarchive ignoreversion recursesubdirs createallsubdirs")
    L += ["", "[InstallDelete]", "; remove deselected packs when changing/updating"]
    all_files = {p["id"]: [r for r, _, _ in p["files"]] for p in manifest}
    for p in manifest:
        comp = f'not voices\\{p["component"]}'
        others = [r for pid, rels in all_files.items() if pid != p["id"] for r in rels]
        roots = {}
        for r in all_files[p["id"]]:
            parts = r.split("/")
            for k in range(1, len(parts) + 1):   # shortest path that no other pack uses
                pre = "/".join(parts[:k])
                if not any(f == pre or f.startswith(pre + "/") for f in others):
                    roots[pre] = "files" if k == len(parts) else "filesandordirs"
                    break
            else:
                raise SystemExit(f"ERROR: {r} belongs to several packs")
        for root_path, kind in sorted(roots.items()):
            L.append(f'Type: {kind}; Name: "{{app}}\\voices\\{root_path.replace("/", chr(92))}"; Components: {comp}')
        L.append(f'Type: files; Name: "{{app}}\\voices\\.packs\\{p["id"]}.{PACK_VERSION}"; Components: {comp}')
    iss.parent.mkdir(parents=True, exist_ok=True)
    iss.write_text("\r\n".join(L) + "\r\n", encoding="utf-8-sig")
    print(f"{len(manifest)} packs, together {total / 1e9:.2f} GB -> {out}")
    print(f"Inno include: {iss}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
