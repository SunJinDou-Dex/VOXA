"""Regression tests for VOXA (text preparation, settings, error handling).

Run:  python tests/test_voxa.py      (plain asserts, no test framework needed; pytest works too)

The tests use the built-in test engine (tones instead of speech) – no internet, no voices.
Tests that create audio are skipped when FFmpeg is not available.
"""
from __future__ import annotations

import base64
import importlib.util
import io
import json
import os
import re
import sys
import tempfile
import threading
import time
from pathlib import Path
from xml.etree import ElementTree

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


def extra(role: str, start: str, end: str, enabled: bool = True) -> dict:
    return {"role": role, "start": start, "end": end, "enabled": enabled}


ANNA, BEN = extra("special3", "[Anna]", "[/Anna]"), extra("special4", "[Ben]", "[/Ben]")


def roles(text: str, **settings) -> list[tuple[str, str]]:
    return [(seg.role, seg.spoken) for seg in segments(text, **settings)]


def test_several_marked_voices():
    assert roles("One. [Anna] Two. [/Anna] [ben] Three. [/BEN]\n\n[System] Four. [/System] Five.",
                 extra_voices=[ANNA, BEN]) == \
        [("narrator", "One."), ("special3", "Two."), ("special4", "Three."), ("special", "Four."), ("narrator", "Five.")]
    # one voice inside the passage of another
    assert roles("[System] a [Anna] b [/Anna] c [/System] d", extra_voices=[ANNA]) == \
        [("special", "a"), ("special3", "b"), ("special", "c"), ("narrator", "d")]
    # switched off: voice 1 reads the passage, the markers are not read
    assert roles("a [Anna] b [/Anna] c", extra_voices=[{**ANNA, "enabled": False}]) == \
        [("narrator", "a"), ("narrator", "b"), ("narrator", "c")]
    # … or the voice around it
    assert roles("[System] a [Anna] b [/Anna] c [/System]", extra_voices=[{**ANNA, "enabled": False}]) == \
        [("special", "a"), ("special", "b"), ("special", "c")]
    # a longer marker is not mistaken for a shorter one
    assert roles("<<a>> <b>", extra_voices=[extra("special3", "<", ">"), extra("special4", "<<", ">>")]) == \
        [("special4", "a"), ("special3", "b")]


def test_marker_mistakes_are_reported():
    def warnings(text, *voices):
        s, out = v.Settings(extra_voices=list(voices)), []
        v.prepare_segments(text, s, v.make_engine(s, "test"), out)
        return out
    assert warnings("[Anna] a [/Anna] [System] b [/System]", ANNA) == []
    assert "voice 3" in warnings("[System] x [Anna] a [/System] b", ANNA)[0]
    assert "[/Ben]" in warnings("a [/Ben]", ANNA, BEN)[0]
    assert "only voice 2" in warnings("a", extra("special3", "[system]", "[/x]"))[0]


def test_extra_voices_get_their_own_default_voice():
    s = v.Settings(extra_voices=[ANNA, BEN])

    class Four(v.Engine):
        key = "edge"

        def voices(self, lang):
            return [(x, x) for x in "abcd"]
    segs = v.prepare_segments("n [System] s [/System] [Anna] a [/Anna] [Ben] b [/Ben]", s, Four(s), [])
    assert [seg.voice for seg in segs] == ["a", "b", "c", "d"]


def test_extra_voices_are_saved_and_checked():
    v.Settings(extra_voices=[ANNA, BEN]).save()
    assert v.Settings.load().extra_voices == [ANNA, BEN]
    v.SETTINGS_FILE.write_text('{"extra_voices": [1, {"role": "narrator", "start": "a", "end": "b"}, {"role": "special3"},'
                               ' {"role": "special5", "start": "<", "end": ">"}]}', encoding="utf-8")
    assert v.Settings.load().extra_voices == [extra("special5", "<", ">")]
    v.SETTINGS_FILE.unlink()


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
    # a lost connection is noticed after 8 failures in a row, not after all 40 sections
    err, calls, slept = _run_failing(v.NarrationError("throttled"))
    assert isinstance(err, v.NarrationError) and 9 <= calls <= 25 and slept == 30, (calls, slept)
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


class FakeWeb:
    """Replaces urlopen: records the requests and returns the prepared answers (bytes or an exception)."""

    def __init__(self, *answers):
        self.answers, self.requests = list(answers), []

    def __call__(self, req, timeout=None):
        self.requests.append(req)
        answer = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if isinstance(answer, Exception):
            raise answer
        r = io.BytesIO(answer)
        r.headers = {"Content-Length": str(len(answer))}
        return r

    def __enter__(self):
        self.real, v.urllib.request.urlopen = v.urllib.request.urlopen, self
        return self

    def __exit__(self, *_):
        v.urllib.request.urlopen = self.real


def http_error(code, body=b"{}"):
    return v.urllib.error.HTTPError("https://x", code, "x", {}, io.BytesIO(body))


def speak(engine, text="Hallo & <Welt>", voice="V", lang="de", **settings):
    settings.setdefault(f"{engine}_key", "k")
    settings.setdefault("azure_region", "West Europe")
    eng = v.make_engine(v.Settings(**settings), engine)
    eng.wait = lambda seconds: None
    out = Path(tempfile.mkdtemp(prefix="voxa_web_")) / f"a{eng.ext}"
    eng.check()
    eng.synth(text, voice, lang, out)
    return out.read_bytes()


def test_online_providers_send_the_documented_request():
    audio = base64.b64encode(b"AUDIO").decode()
    with FakeWeb(b"AUDIO") as web:
        assert speak("azure", voice="de-DE-KatjaNeural", rate=10) == b"AUDIO"
        r = web.requests[0]
        assert r.full_url == "https://westeurope.tts.speech.microsoft.com/cognitiveservices/v1"
        assert r.get_header("Content-type") == "application/ssml+xml"
        assert "Hallo &amp; &lt;Welt&gt;" in r.data.decode() and "rate='+10%'" in r.data.decode()
        ElementTree.fromstring(r.data)
    with FakeWeb(json.dumps({"audioContent": audio}).encode()) as web:
        assert speak("google", voice="cmn-CN-Chirp3-HD-Kore", lang="zh", rate=-10) == b"AUDIO"
        body = json.loads(web.requests[0].data)
        assert body["voice"] == {"languageCode": "cmn-CN", "name": "cmn-CN-Chirp3-HD-Kore"}
        assert body["audioConfig"]["speakingRate"] == 0.9
    with FakeWeb(json.dumps({"steps": [{"type": "x"}, {"content": [{"data": audio}]}]}).encode()) as web:
        assert speak("gemini", voice="Kore") == b"AUDIO"
        body = json.loads(web.requests[0].data)
        assert "Welt" in str(body["input"]) and "<" not in str(body["input"])
        assert "k" == web.requests[0].get_header("X-goog-api-key") and "key=" not in web.requests[0].full_url
    with FakeWeb(b"AUDIO") as web:
        assert speak("fish", rate=20) == b"AUDIO"
        r = web.requests[0]
        assert r.get_header("Authorization") == "Bearer k" and r.get_header("Model") == "s3-pro"
        assert json.loads(r.data)["prosody"] == {"speed": 1.2}
    with FakeWeb(b"AUDIO") as web:
        # a voice ID is one path segment and must not change the address
        assert speak("elevenlabs", voice="../voices?x=1#") == b"AUDIO"
        assert web.requests[0].full_url.endswith(
            "/text-to-speech/..%2Fvoices%3Fx%3D1%23?output_format=mp3_44100_128"), web.requests[0].full_url


def test_online_providers_report_errors_clearly():
    def error(engine, *answers, **settings):
        with FakeWeb(*answers) as web:
            try:
                speak(engine, **settings)
            except v.NarrationError as e:
                return type(e), str(e), len(web.requests)
        raise AssertionError("no error reported")
    invalid = b'{"error": {"message": "API key not valid.", "details": [{"reason": "API_KEY_INVALID"}]}}'
    kind, text, n = error("google", http_error(400, invalid))
    assert kind is v.FatalNarrationError and "Invalid API key" in text and n == 1, text
    assert error("fish", http_error(402))[0] is v.FatalNarrationError
    assert error("azure", http_error(400, b"bad ssml"))[0] is v.NarrationError       # only this section
    assert error("azure", TimeoutError("timed out"))[2] == 5                          # tried again
    assert error("gemini", b"{}")[0] is v.NarrationError
    for key in ("", "my key", "schl\u00fcssel", "a\nb"):                               # never sent
        assert error("elevenlabs", b"x", elevenlabs_key=key)[2] == 0
    for region in ("", "evil.com/", "x@evil"):
        assert error("azure", b"x", azure_region=region)[2] == 0
    with FakeWeb(http_error(429), http_error(503), ConnectionResetError(), b"AUDIO"):
        assert speak("elevenlabs") == b"AUDIO"


def test_online_voice_lists():
    def load(engine, answer):
        eng = v.make_engine(v.Settings(**{f"{engine}_key": "k", "azure_region": "westeurope"}), engine)
        assert all(eng.voices(lang) and eng.default_voice(lang) for lang in v.SPEECH_LANGS), engine
        with FakeWeb(json.dumps(answer).encode()):
            eng.fetch_voices()
        v.OnlineEngine._lists = None                      # as after a restart
        return eng
    e = load("google", {"voices": [{"name": "de-DE-Standard-A", "ssmlGender": "FEMALE"}, {"name": "Kore"},
                                   {"name": "de-DE-Chirp3-HD-Kore", "ssmlGender": "FEMALE"},
                                   {"name": "cmn-TW-Wavenet-A", "ssmlGender": "FEMALE"}]})
    assert [i for i, _ in e.voices("de")] == ["de-DE-Chirp3-HD-Kore", "de-DE-Standard-A"]
    assert e.voices("zh") == [("cmn-TW-Wavenet-A", "Wavenet-A (f, Taiwan)")], e.voices("zh")
    e = load("gemini", {"voices": [{"id": "kore", "display_name": "Kore"}, {"id": "voice_1", "display_name": "Me"}]})
    assert len(e.voices("de")) == 31 and ("voice_1", "Me") in e.voices("ja")
    e = load("fish", {"items": [{"_id": "abc", "title": "Erz\u00e4hler \n A"}]})
    assert ("abc", "Erz\u00e4hler A") in e.voices("de")
    e = load("azure", [{"ShortName": "de-DE-KatjaNeural", "Locale": "de-DE", "Gender": "Female"}])
    assert [i for i, _ in e.voices("de")] == ["de-DE-KatjaNeural"]
    e = load("elevenlabs", {"voices": [{"voice_id": "x1", "name": "Mine"}]})
    assert e.voices("de") == [("x1", "Mine")]
    v.ONLINE_VOICES_FILE.unlink()
    v.OnlineEngine._lists = None


def test_keys_are_stored_encrypted_and_never_from_the_environment():
    keys = {f"{k}_key": f"secret-{k}" for k in v.ONLINE_KEYS}
    v.Settings(**keys, azure_region="westeurope").save()
    if os.name == "nt":
        assert "secret-" not in v.SETTINGS_FILE.read_text(encoding="utf-8")
    s = v.Settings.load()
    assert all(getattr(s, k) == val for k, val in keys.items()) and s.azure_region == "westeurope"
    v.SETTINGS_FILE.unlink()
    os.environ["GEMINI_API_KEY"] = "from-env"
    try:
        s = v.Settings.load()
        assert s.gemini_key == "from-env"
        s.save()
        assert '"gemini_key_dpapi"' not in v.SETTINGS_FILE.read_text(encoding="utf-8")
    finally:
        del os.environ["GEMINI_API_KEY"]
        v.SETTINGS_FILE.unlink()


def test_signs_in_system_messages_are_read():
    assert spoken("[System]\n- 10 HP\n+ 5 St\u00e4rke\n- 3 Ausdauer\n[/System]", special_enabled=True) == [
        "-10 HP", "+5 St\u00e4rke", "-3 Ausdauer"]
    assert spoken("- 20 MP\n- 15 %\n+ 1 Kraft") == ["-20 MP", "-15 %", "+1 Kraft"]
    assert spoken("- 10 \u00c4pfel\n- Brot\n+ Milch") == ["10 \u00c4pfel", "Brot", "Milch"]      # an ordinary list


def test_error_window_shows_only_the_cause():
    try:
        try:
            with FakeWeb(http_error(401, b'{"error": {"message": "secret internals"}}')):
                speak("elevenlabs")
        except v.NarrationError as e:
            raise v.NarrationError("Error in section 3 (novel text): " + str(e)) from e
    except v.NarrationError as e:
        assert v.short_cause(e) == "ElevenLabs: Invalid API key.", v.short_cause(e)
    assert v.short_cause(ValueError("x")) == v.T("cause.unexpected")
    assert v.short_cause(v.NarrationError("One. Two. Three.")) == "One. Two."


def test_report_contains_no_secrets_and_fits_the_address():
    s = v.Settings(engine="fish", fish_key="top-secret")
    home = str(Path.home())
    d = v.report_details(s, f"key top-secret in {home}\\x and {home!r}")
    assert "top-secret" not in d and home.lower() not in d.lower() and Path.home().name not in d, d
    assert v.APP_VERSION in d and "fish s3-pro" in d
    d = v.report_details(v.Settings(output_dir="D:\\Mein Buch"), f'File "{ROOT}", D:\\Mein Buch\\1.mp3')
    assert str(ROOT) not in d and "Mein Buch" not in d, d
    url = v.github_url("T & x", "Gr\u00fc\u00dfe?", "D")
    assert url.startswith(f"{v.REPORT_GITHUB}?title=T%20%26%20x&body=Gr%C3%BC%C3%9Fe%3F%0A%0A"), url
    url = v.github_url("T" * 80, "\u4f60" * 5000, "D")
    assert len(url) < 8000 and v.T("report.paste").split()[0] in url


def test_report_is_sent_only_to_the_website():
    with FakeWeb(b'{"ok":true}') as web:
        assert v.send_report("T", "Gr\u00fc\u00dfe", "TOP" + "x" * 20000 + "END")
        r = web.requests[0]
        assert r.full_url == v.REPORT_URL and r.get_header("X-voxa-report") == "1"
        sent = json.loads(r.data)
        assert set(sent) == {"title", "text", "details"} and len(sent["details"]) < 10000
        assert sent["details"].startswith("TOP") and sent["details"].endswith("END")
    for answer in (b'{"ok":false}', b"<html>", b"[]", http_error(429), TimeoutError()):
        with FakeWeb(answer):
            assert not v.send_report("T", "x", "")


def test_remaining_time():
    assert [v.fmt_left(x) for x in (30, 61, 3599, 3900)] == ["almost done", "2 min left", "1:00 h left", "1:05 h left"]


def test_online_costs():
    cost, real = v.online_cost, v.GEMINI_DOUBLED
    text = "a" * 1_000_000
    assert cost("elevenlabs", "eleven_v3", text) == 80 and cost("elevenlabs", "eleven_flash_v2_5", text) == 40
    assert cost("azure", "de-DE-KatjaNeural", text) == 15 and cost("azure", "de-DE-Seraphina:DragonHDLatestNeural", text) == 22
    assert cost("azure", "zh-CN-XiaoxiaoNeural", "中" * 1_000_000) == 30           # counted twice
    assert cost("google", "de-DE-Chirp3-HD-Kore", text) == 30 and cost("google", "de-DE-Studio-B", text) == 160
    assert cost("fish", "s3-pro", "中" * 1_000_000) == 45 and cost("fish", "s3-pro-free", text) == 0      # bytes
    assert cost("fish", "unknown", text) is None and cost("google", "", text) is None
    try:
        v.GEMINI_DOUBLED = v.datetime.date.max
        assert round(cost("gemini", "gemini-3.8-flash-tts", text), 2) == 15
        v.GEMINI_DOUBLED = v.datetime.date.min
        assert round(cost("gemini", "gemini-3.8-flash-tts", text), 2) == 30
    finally:
        v.GEMINI_DOUBLED = real
    for key in v.ONLINE_KEYS:                    # every selectable model and preset voice has a price
        assert set(v.ENGINES[key].MODELS) <= set(v.PRICES[key])
        for lang in v.SPEECH_LANGS:
            assert v.job_cost(v.Settings(engine=key, language=lang), ["Hallo"]) is not None, (key, lang)
    s = v.Settings(engine="google", language="de")        # an empty dialog voice is the narrator; voice 2 is not in the text
    s.set_voice("google", "de", "narrator", "de-DE-Standard-A")
    s.set_voice("google", "de", "special", "de-DE-Studio-B")
    long = "„Hallo“, sagte er. " * 1000
    assert 0.8 < v.job_cost(s, [long]) / (4 * len(long) / 1e6) <= 1


def test_languages_have_the_same_texts():
    for code, _ in v.UI_LANGS:
        texts = json.loads((ROOT / "lang" / f"{code}.json").read_text(encoding="utf-8"))
        assert set(texts) == set(v.TEXTS_EN), (code, set(texts) ^ set(v.TEXTS_EN))
        for k, en in v.TEXTS_EN.items():
            assert set(re.findall(r"{\w+}", texts[k])) == set(re.findall(r"{\w+}", en)), (code, k)
        if code == "en":
            assert texts == v.TEXTS_EN, [k for k in texts if texts[k] != v.TEXTS_EN[k]]


def test_incomplete_piper_download_is_not_installed():
    dest = Path(tempfile.mkdtemp(prefix="voxa_piper_"))
    with FakeWeb(b"short") as web:
        def cut_off(req, timeout=None):
            r = web(req)
            r.headers = {"Content-Length": "5000"}
            return r
        v.urllib.request.urlopen = cut_off
        try:
            v.download_piper_voice("de_DE-thorsten-medium", dest)
        except v.NarrationError:
            pass
        else:
            raise AssertionError("accepted an incomplete file")
    assert not any(dest.iterdir())


def test_scene_break_at_the_start_is_read():
    assert "Name: Li Wei" in " ".join(spoken("---\n\nName: Li Wei\n\n---\n\nText."))
    assert spoken("---\ntitle: X\ntags:\n  - a\n---\nText.") == ["Text."]


def test_abbreviations_do_not_end_a_sentence():
    assert v.split_sentences("Er kam am 13. Mai zu Dr. Weber, Nr. 5 wartete. Dann ging er.") == [
        "Er kam am 13. Mai zu Dr. Weber, Nr. 5 wartete.", "Dann ging er."]


def _run_with(synth, n, cancel=None):
    class Probe(v.Engine):
        key, concurrency = "test", 1
    Probe.synth = synth
    s = v.Settings(engine="test", use_cache=False)
    segs = v.prepare_segments("\n\n".join(f"Absatz {i}." for i in range(n)), s, v.make_engine(s, "test"), [])
    return v.synthesize_all(segs, Probe(s), s, Path(tempfile.mkdtemp(prefix="voxa_run_")),
                            lambda *a: None, cancel)


def test_a_job_survives_a_short_interruption():
    if not have_ffmpeg():
        print("   (skipped: FFmpeg not available)")
        return
    calls, real = [], v.time.sleep

    def synth(self, text, voice, lang, out):
        calls.append(text)
        if len(calls) <= 8:
            raise v.NarrationError("offline")
        v.TestEngine.synth(self, text, voice, lang, out)
    v.time.sleep = lambda s: None
    try:
        parts = _run_with(synth, 30)
    finally:
        v.time.sleep = real
    assert len(parts) == 30 and all(p and p.is_file() for p in parts)


def test_cancel_works_in_the_second_round():
    cancel, calls, real = threading.Event(), [], v.time.sleep

    def synth(self, text, voice, lang, out):
        calls.append(text)
        if len(calls) > 1:
            cancel.set()
            self.wait(60)
        raise v.NarrationError("x")
    v.time.sleep = lambda s: None
    start = time.perf_counter()
    try:
        _run_with(synth, 1, cancel)
    except v.Cancelled:
        pass
    else:
        raise AssertionError("not cancelled")
    finally:
        v.time.sleep = real
    assert len(calls) == 2 and time.perf_counter() - start < 10


def test_cancel_during_export_leaves_no_file():
    if not have_ffmpeg():
        print("   (skipped: FFmpeg not available)")
        return
    folder, cancel = Path(tempfile.mkdtemp(prefix="voxa_cancel_")), threading.Event()

    def progress(done, total, msg=""):
        if msg == v.T("prog.joining"):
            cancel.set()
    try:
        v.narrate("Hallo.", folder / "a.mp3", v.Settings(engine="test", use_cache=False),
                  progress=progress, cancel=cancel)
    except v.Cancelled:
        pass
    else:
        raise AssertionError("not cancelled")
    assert not any(folder.iterdir())


def test_command_line_wildcards_and_equal_names():
    if not have_ffmpeg():
        print("   (skipped: FFmpeg not available)")
        return
    root = Path(tempfile.mkdtemp(prefix="voxa_cli_"))
    for d in ("a", "b"):
        (root / d).mkdir()
        (root / d / "01.md").write_text("Hallo.", encoding="utf-8")
    assert v.cli([str(root / "a" / "0*.md"), str(root / "b" / "01.md"), "--engine", "test", "--no-srt",
                   "--format", "wav", "--output-dir", str(root / "out")]) == 0
    assert sorted(p.name for p in (root / "out").iterdir()) == ["01 (2).wav", "01.wav"]
    assert v.cli(["--text", "Hallo.", "--engine", "test", "--no-srt", "--format", "wav",
                   "-o", str(root / "name")]) == 0
    assert (root / "name.wav").is_file()
    v.set_ui_lang("en")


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


def test_cache_stays_below_the_limit():
    real, v.CACHE_DIR = v.CACHE_DIR, Path(tempfile.mkdtemp(prefix="voxa_cache_"))
    try:
        for i in range(6):
            f = v.CACHE_DIR / f"{i}.wav"
            f.write_bytes(b"x" * 100)
            os.utime(f, (1000 + i, 1000 + i))
        (v.CACHE_DIR / "note.txt").write_bytes(b"x" * 1000)
        v.trim_cache(600)
        assert len(list(v.CACHE_DIR.glob("*.wav"))) == 6
        os.utime(v.CACHE_DIR / "0.wav")                                  # used again: must stay
        v.trim_cache(250)
        assert sorted(p.name for p in v.CACHE_DIR.iterdir()) == ["0.wav", "5.wav", "note.txt"]
        # a part taken from the cache counts as new
        s, e = v.Settings(engine="test"), v.make_engine(v.Settings(engine="test"))
        seg = v.prepare_segments("Hallo.", s, e, [], [])[0]
        hit = v.CACHE_DIR / f"{v._segment_hash(e, seg)}.wav"
        hit.write_bytes(b"x" * 100)
        os.utime(hit, (1000, 1000))
        v.synthesize_all([seg], e, s, v.CACHE_DIR, lambda *a: None, None)
        assert hit.stat().st_mtime > 2000
        v.CACHE_DIR = v.CACHE_DIR / "missing"
        v.trim_cache(0)
    finally:
        v.CACHE_DIR = real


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
