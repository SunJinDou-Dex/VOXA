"""Regression tests for VOXA (text preparation, settings, error handling).

Run:  python tests/test_voxa.py      (plain asserts, no test framework needed; pytest works too)

The tests use the built-in test engine (tones instead of speech) – no internet, no voices.
Tests that create audio are skipped when FFmpeg is not available.
"""
from __future__ import annotations

import importlib.util
import os
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.environ["VOXA_DATA_DIR"] = tempfile.mkdtemp(prefix="voxa_test_")     # never touch the real settings
_argv, sys.argv = sys.argv, ["VOXA.py"]
_spec = importlib.util.spec_from_file_location("voxa", ROOT / "VOXA.py")
v = importlib.util.module_from_spec(_spec)
sys.modules["voxa"] = v
_spec.loader.exec_module(v)
sys.argv = _argv
v.set_ui_lang("en")


def segments(text: str, **settings):
    s = v.Settings(**settings)
    return v.prepare_segments(text, s, v.make_engine(s, "test"), [])


def spoken(text: str, **settings) -> list[str]:
    return [seg.spoken for seg in segments(text, **settings)]


def have_ffmpeg() -> bool:
    try:
        v.ffmpeg_exe()
        return True
    except v.NarrationError:
        return False


# ── text preparation ────────────────────────────────────────────────────────

def test_angle_bracket_names_are_read():
    # skill and item names in angle brackets are common in web novels – they must not vanish as "HTML"
    assert spoken("He used <Fireball> on the boss.") == ["He used Fireball on the boss."]
    assert spoken("[System] <Quest abgeschlossen> Du erhältst <Eisenschwert> x1 [/System]") == \
        ["Quest abgeschlossen Du erhältst Eisenschwert x1"]
    assert spoken("<a new skill has been acquired>") == ["a new skill has been acquired"]
    assert spoken("Wenn a<b und c>d gilt.") == ["Wenn a b und c d gilt."]


def test_real_html_is_still_removed():
    out = spoken('Eins<br>zwei <span style="color:red">rot</span> <u>drei</u> <BR/> vier '
                 '<a href="https://example.com/x">Link</a> <https://example.com/y> Ende.')
    assert out == ["Eins zwei rot drei vier Link Ende."], out


def test_numbers_at_the_start_of_a_paragraph_are_read():
    assert spoken("3. Tag der Reise begann.") == ["3. Tag der Reise begann."]
    assert spoken("1984. The year began.") == ["1984. The year began."]
    assert spoken("- Punkt eins\n* Punkt zwei\n+ [x] erledigt") == ["Punkt eins", "Punkt zwei", "erledigt"]


def test_soft_wrapped_lines_are_rejoined_in_every_language():
    for text in ("Es war einmal\nein König.", "Это была длинная строка\nпродолжение строки.",
                 "Il était une fois\nétait un roi."):
        assert len(segments(text)) == 1, text
    assert len(segments("Erster Absatz.\nZweiter Absatz.")) == 2


def test_markers_never_crash():
    texts = ["", "x", "a x a x a", "[S] a [S] b [S]", "[System][/System]", "[System] only open",
             "[/System] only close", "A [System] b\n\nc [/System] d", "[System] a [System] b [/System]"]
    for start, end in [("", ""), ("[S]", ""), ("x", "x"), ("[S]", "[S]"), (" ", " "), ("a", "aa"),
                       ("*", "*"), (".", "."), ("[System]", "[/System]")]:
        for text in texts:
            for on in (True, False):
                segments(text, special_start=start, special_end=end, special_enabled=on)


def test_crafted_text_does_not_freeze():
    # each of these took 10 s to minutes before (the search restarted at every opening character)
    n = 200_000
    cases = {"italic": "*a " * (n // 3), "underscore": " _a" * (n // 3), "brackets": "[" * n,
             "wikilink": "[[a|" * (n // 4), "link": "[a](" * (n // 4), "footnote": "[^" * (n // 2),
             "comment": "<!--" * (n // 4), "tag": "<p " * (n // 3), "tag_eq": "<p " + "=" * n,
             "abbrev": "a. " * (n // 3), "dots": "a" + "." * n + "b", "lower": "ab cd. " * (n // 7),
             "wrapped": "ab\n" * (n // 3), "embed": "![[" * (n // 3), "image": "![" * (n // 2)}
    for name, text in cases.items():
        start = time.perf_counter()
        segments(text)
        segments(text, clean_markdown=False)
        took = time.perf_counter() - start
        assert took < 8, f"{name}: {took:.1f} s"


def test_text_files_in_common_encodings():
    text = "Hällo Wörld. „Zitat“ – Ende"
    folder = Path(tempfile.mkdtemp(prefix="voxa_enc_"))
    for enc in ("utf-8", "utf-8-sig", "utf-16", "cp1252"):
        p = folder / f"{enc}.txt"
        p.write_bytes(text.encode(enc))
        assert v.read_text_file(p).lstrip("\ufeff") == text, enc
    p = folder / "utf-16-be.txt"
    p.write_bytes(b"\xfe\xff" + text.encode("utf-16-be"))
    assert v.read_text_file(p).lstrip("\ufeff") == text


def test_pronunciation_file_saved_as_ansi():
    p = Path(tempfile.mkdtemp(prefix="voxa_lex_")) / "lex.txt"
    p.write_bytes("Müller = Mjuller\nGu Tian = Gu Tiän\n".encode("cp1252"))
    assert v.Lexicon(p).apply("Herr Müller und Gu Tian.", "de") == "Herr Mjuller und Gu Tiän."


def test_file_names():
    assert v.safe_filename("Kapitel 1: Der Anfang?") == "Kapitel 1 Der Anfang"
    for reserved in ("Con", "nul", "COM1", "aux.txt", "LPT9"):
        assert v.safe_filename(reserved) == "_" + reserved          # Windows device names
    assert v.safe_filename("a" * 79 + " .b") == "a" * 79            # no space or dot at the end
    assert sorted(["Kap 10.md", "Kap 2.md", "1²2.md", "Kap 1.md"], key=v.natural_key)[-3:] == \
        ["Kap 1.md", "Kap 2.md", "Kap 10.md"]


# ── settings ────────────────────────────────────────────────────────────────

def test_damaged_settings_do_not_crash():
    cases = ['[]', 'null', '{"voices": {"edge": [1]}}', '{"voices": {"edge": {"en": null}}}',
             '{"voices": {"edge": {"de": {"narrator": 5}}}}', '{"voices": "x"}', '{"rate": null}',
             '{"rate": "fast"}', '{"rate": true}', '{"paragraph_pause": 99999999999}', '{"engine": 5}',
             '{"language": ["de"]}', '{"engine": "ed', '{"elevenlabs_key_dpapi": 12}',
             '{"elevenlabs_key_dpapi": "!!!"}', '{"lexicon_path": 5}', '{"srt": "no"}',
             '{"special_start": 1, "special_end": null}', '{"save": 1, "load": 2, "voice_for": 3}']
    for body in cases:
        v.SETTINGS_FILE.write_text(body, encoding="utf-8")
        s = v.Settings.load()
        assert isinstance(s.rate, int) and -50 <= s.rate <= 50, body
        assert 0 <= s.paragraph_pause <= 10000, body
        s.voice_for("edge", "en", "narrator")
        v.prepare_segments("Hallo Welt. [System] x [/System]", s, v.make_engine(s, "test"), [])
        s.save()
    v.SETTINGS_FILE.write_text('{"rate": 20, "fmt": "wav", "dark_mode": true, "special_start": "<<"}',
                               encoding="utf-8")
    s = v.Settings.load()
    assert (s.rate, s.fmt, s.dark_mode, s.special_start) == (20, "wav", True, "<<")
    v.SETTINGS_FILE.unlink()


# ── narration ───────────────────────────────────────────────────────────────

class CountingEngine(v.Engine):
    key, ext, concurrency = "test", ".wav", 2

    def __init__(self, settings, error):
        super().__init__(settings)
        self.error, self.calls = error, 0

    def voices(self, lang):
        return [("ton", "Testton")]

    def synth(self, text, voice, lang, out_path):
        self.calls += 1
        raise self.error


def _run_failing(error) -> tuple[Exception, int, float]:
    s = v.Settings(use_cache=False)
    engine = CountingEngine(s, error)
    segs = v.prepare_segments("\n\n".join(f"Satz Nummer {i}." for i in range(40)), s, engine, [])
    slept, real_sleep = [], time.sleep
    v.time.sleep = slept.append
    try:
        v.synthesize_all(segs, engine, s, Path(tempfile.mkdtemp(prefix="voxa_w_")), lambda *a: None, None)
    except Exception as e:
        return e, engine.calls, sum(slept)
    finally:
        v.time.sleep = real_sleep
    raise AssertionError("no error raised")


def test_permanent_errors_are_reported_at_once():
    # e.g. wrong API key: before, every section was tried, then 30 s pause, then the message
    err, calls, slept = _run_failing(v.FatalNarrationError("HTTP 401"))
    assert isinstance(err, v.NarrationError) and "401" in str(err)
    assert calls <= 4 and slept == 0, (calls, slept)


def test_temporary_errors_are_retried_once():
    err, calls, slept = _run_failing(v.NarrationError("throttled"))
    assert isinstance(err, v.NarrationError) and calls == 41 and slept == 30, (calls, slept)
    assert "throttled" in str(err) and "Satz Nummer" in str(err), err      # names the section and its text


def test_waiting_between_attempts_ends_when_the_job_is_over():
    engine = v.make_engine(v.Settings(), "test")
    engine.stop = threading.Event()
    start = time.perf_counter()
    engine.wait(0.05)                       # job still running: normal pause
    assert time.perf_counter() - start >= 0.04
    engine.stop.set()
    try:
        engine.wait(60)
    except v.Cancelled:
        pass
    else:
        raise AssertionError("wait() must raise Cancelled after stop")
    assert time.perf_counter() - start < 5


def test_elevenlabs_voice_id_cannot_change_the_address():
    paths = []

    class Probe(v.ElevenLabsEngine):
        def _request(self, method, path, body=None, timeout=180):
            paths.append(path)
            raise v.urllib.error.HTTPError(path, 404, "nf", None, None)

    try:
        Probe(v.Settings(elevenlabs_key="k")).synth("Hi", "../voices?x=1#", "en", Path("unused.mp3"))
    except v.NarrationError:
        pass
    assert paths == ["/text-to-speech/..%2Fvoices%3Fx%3D1%23?output_format=mp3_44100_128"], paths


def test_piper_voice_names_are_checked_before_any_download():
    def no_network(*a, **k):
        raise AssertionError("network must not be used")
    real, v.urllib.request.urlopen = v.urllib.request.urlopen, no_network
    dest = Path(tempfile.mkdtemp(prefix="voxa_piper_"))
    try:
        for name in ("", "thorsten", "../../x-y-medium", "de_DE-..\\..\\x-medium", "de_DE-thorsten/x-medium",
                     "de_DE-thorsten-medium.onnx", "C:\\x\\de_DE-a-low", "de_DE-thorsten-huge"):
            try:
                v.download_piper_voice(name, dest)
            except v.NarrationError:
                continue
            raise AssertionError(f"accepted: {name!r}")
        for name in ("de_DE-thorsten-medium", "pt_PT-tugão-medium", "en_US-libritts_r-medium", "en_GB-alan-x_low"):
            assert v.PIPER_NAME_RE.fullmatch(name), name
    finally:
        v.urllib.request.urlopen = real
    assert not any(dest.iterdir())


def test_output_file_keeps_its_name():
    if not have_ffmpeg():
        print("   (skipped: FFmpeg not available)")
        return
    folder = Path(tempfile.mkdtemp(prefix="voxa_out_"))
    s = v.Settings(engine="test", use_cache=False, normalize=False)
    text = "# Kapitel\n\nHallo Welt. „Ein Zitat“, sagte er.\n\n[System] Stufe 2 erreicht [/System]"
    res = v.narrate(text, folder / "Kapitel 3. Teil", s)
    assert res["audio"].name == "Kapitel 3. Teil.mp3" and res["audio"].stat().st_size > 1000
    assert res["srt"].name == "Kapitel 3. Teil.srt" and "Stufe 2" in res["srt"].read_text(encoding="utf-8")
    assert v.narrate("Hallo.", folder / "b.WAV", s)["audio"].name == "b.wav"
    assert v.narrate("Hallo.", folder / "c.mp3", s)["audio"].name == "c.mp3"
    assert sorted(p.name for p in folder.iterdir()) == ["Kapitel 3. Teil.mp3", "Kapitel 3. Teil.srt",
                                                        "b.srt", "b.wav", "c.mp3", "c.srt"]


if __name__ == "__main__":
    failed = 0
    for name, func in sorted(globals().items()):
        if name.startswith("test_") and callable(func):
            try:
                func()
                print(f"ok    {name}")
            except Exception as e:                      # show every failure, not only the first
                failed += 1
                print(f"FAIL  {name}: {type(e).__name__}: {e}")
    print(f"\n{failed} failed" if failed else "\nall tests passed")
    sys.exit(1 if failed else 0)
