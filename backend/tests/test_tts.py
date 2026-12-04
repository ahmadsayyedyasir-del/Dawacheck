import io
import wave
from types import SimpleNamespace as NS

import pytest

from app.config import get_settings
from app.services import tts
from tests.test_api import AUG, BRU, PNG, _item, _mock_extract, _mock_rx, _rx, client  # noqa: F401
from app.schemas import PackScan

PCM = b"\x01\x00" * 2400


@pytest.fixture
def cache_dir(tmp_path, monkeypatch):
    from app import config
    monkeypatch.setattr(config, "CACHE_DIR", tmp_path / "cache")
    return tmp_path / "cache"


@pytest.fixture
def settings(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(s, "GEMINI_TTS_MODEL", "tts-model")
    monkeypatch.setattr(s, "DEMO_CACHE", False)
    return s


def _fake_genai(monkeypatch, outcome, mime="audio/L16;codec=pcm;rate=24000"):
    calls = []

    class Models:
        def generate_content(self, model, contents, config):
            calls.append((model, contents, config))
            if isinstance(outcome, Exception):
                raise outcome
            part = NS(inline_data=NS(data=outcome, mime_type=mime))
            return NS(candidates=[NS(content=NS(parts=[part]))])

    def client(api_key, http_options=None):
        # speech_config only exists on the v1beta API (the SDK's default is v1): a real bug found in the live test
        assert http_options is not None and http_options.api_version == "v1beta"
        return NS(models=Models())

    monkeypatch.setattr(tts.genai, "Client", client)
    return calls


def _frames(wav: bytes):
    with wave.open(io.BytesIO(wav)) as w:
        return w.getnchannels(), w.getsampwidth(), w.getframerate(), w.readframes(w.getnframes())


def test_speech_text_is_urdu_only():
    compare = {"results": [
        {"line_id": 7, "schedule_ur": "صبح ایک، رات ایک، ۵ دن تک\nیہ بیچ ڈریپ الرٹ No.59/2024 میں شامل ہے۔ https://drap.gov.pk دیکھیں",
         "schedule_en": "Morning: 1"},
        {"line_id": 8, "schedule_ur": "Panadol 500mg", "schedule_en": "x"},
        {"line_id": 9, "schedule_ur": "ضرورت کے وقت", "schedule_en": "When needed"},
    ]}
    text = tts.speech_text(compare, {7: "Panadol", 8: "Brufen", 9: "www.x.pk"})
    lines = text.splitlines()
    assert lines[0].startswith("Panadol: صبح ایک، رات ایک، ۵ دن تک۔ یہ بیچ ڈریپ الرٹ میں شامل ہے")
    assert lines[1] == "دوا ۳: ضرورت کے وقت۔"  # name was only a URL: numbered instead
    assert len(lines) == 2 and "Brufen" not in text  # no Urdu schedule: line skipped
    assert "59" not in text and "No." not in text and "http" not in text and "www" not in text


def test_wav_uses_rate_from_mime(settings, cache_dir, monkeypatch):
    calls = _fake_genai(monkeypatch, PCM, mime="audio/L16;codec=pcm;rate=16000")
    wav = tts.speak_urdu("صبح ایک")
    assert _frames(wav) == (1, 2, 16000, PCM)
    cfg = calls[0][2]
    assert cfg.response_modalities == ["AUDIO"]
    assert cfg.speech_config.voice_config.prebuilt_voice_config.voice_name == tts.VOICE
    assert tts.pcm_to_wav(PCM)[:4] == b"RIFF" and _frames(tts.pcm_to_wav(PCM))[2] == 24000


def test_cache_written_then_replayed_on_failure(settings, cache_dir, monkeypatch):
    _fake_genai(monkeypatch, PCM)
    wav = tts.speak_urdu("رات ایک")
    assert (cache_dir / f"{tts.cache_key('tts-model', 'رات ایک')}.wav").read_bytes() == wav
    _fake_genai(monkeypatch, RuntimeError("down"))
    assert tts.speak_urdu("رات ایک") == wav  # Gemini fails: saved audio replayed
    calls = _fake_genai(monkeypatch, PCM)
    monkeypatch.setattr(settings, "DEMO_CACHE", True)
    assert tts.speak_urdu("رات ایک") == wav and calls == []  # DEMO_CACHE=1: no call


def test_failures_raise_unavailable(settings, cache_dir, monkeypatch):
    _fake_genai(monkeypatch, RuntimeError("quota"))
    with pytest.raises(tts.TTSUnavailable):
        tts.speak_urdu("صبح ایک")
    _fake_genai(monkeypatch, b"")
    with pytest.raises(tts.TTSUnavailable):
        tts.speak_urdu("صبح ایک")
    monkeypatch.setattr(settings, "GEMINI_TTS_MODEL", "")
    with pytest.raises(tts.TTSUnavailable):
        tts.speak_urdu("صبح ایک")


def _compared_check(client, monkeypatch):
    _mock_rx(monkeypatch, _rx(AUG))
    check_id = client.post("/api/checks").json()["check_id"]
    ln = client.post(f"/api/checks/{check_id}/prescription", files={"image": ("rx.png", PNG, "image/png")}).json()["lines"][0]
    assert client.post(f"/api/checks/{check_id}/speak").status_code == 422  # before compare
    client.put(f"/api/checks/{check_id}/prescription", json={"lines": [{"id": ln["id"], "drug_text": "Augmentin",
               "strength": "625mg", "frequency_raw": "1+0+1", "duration_raw": "5 days"}]})
    _mock_extract(monkeypatch, PackScan(items=[_item(brand_name="Augmentin", strength="625mg")], image_issue="none"))
    client.post(f"/api/checks/{check_id}/packs", files=[("images", ("a.png", PNG, "image/png"))])
    assert client.post(f"/api/checks/{check_id}/compare").status_code == 200
    return check_id


def test_speak_endpoint(client, settings, cache_dir, monkeypatch):  # noqa: F811
    assert client.post("/api/checks/999/speak").status_code == 404
    check_id = _compared_check(client, monkeypatch)
    calls = _fake_genai(monkeypatch, PCM)
    r = client.post(f"/api/checks/{check_id}/speak")
    assert r.status_code == 200 and r.headers["content-type"] == "audio/wav" and r.content[:4] == b"RIFF"
    assert calls[0][1] == "Augmentin: صبح ایک، رات ایک، ۵ دن تک۔"  # confirmed name + Urdu schedule

    _fake_genai(monkeypatch, RuntimeError("down"))
    monkeypatch.setattr(settings, "GEMINI_TTS_MODEL", "other-model")  # no saved audio for this model
    r = client.post(f"/api/checks/{check_id}/speak")
    body = r.json()
    assert r.status_code == 501 and body["error"] == "tts_unavailable" and body["text"]
