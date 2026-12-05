"""Chat assistant: Gemini always mocked, temporary database. Python routes and decides; Gemini only phrases."""
import json

import pytest

from app import config
from app.routers import assistant as assistant_router
from app.schemas import PackScan
from app.services import assistant as rules
from app.services import gemini_client
from app.services.gemini_client import GeminiError, GeminiResult

from .test_api import GOOD, PNG, _busy, _fake_client, _item, _mock_extract, client  # noqa: F401 (client is a fixture)

NOT_SAFE_EN = "This does not mean the medicine is safe."
NOT_SAFE_UR = "اس کا مطلب یہ نہیں کہ دوا ٹھیک ہے۔"
CHIPS = ["Why is this pack AMBER?", "Why is this RED?", "Does it match the prescription?", "What is the expiry?",
         "یہ پیلا (امبر) کیوں ہے؟", "کیا یہ نسخے سے ملتی ہے؟", "میعاد کب ختم ہوتی ہے؟", "Why this result?"]


@pytest.fixture(autouse=True)
def _fresh(monkeypatch, tmp_path):
    assistant_router.reset_rate_limit()
    monkeypatch.setattr(gemini_client.get_settings(), "DEMO_CACHE", False)
    monkeypatch.setattr(config, "CACHE_DIR", tmp_path / "cache")
    yield
    assistant_router.reset_rate_limit()


def _check_with_packs(client, monkeypatch, items=None):  # noqa: F811
    scan = PackScan(items=items or [_item()], image_issue="none")
    _mock_extract(monkeypatch, scan)
    check_id = client.post("/api/checks").json()["check_id"]
    r = client.post(f"/api/checks/{check_id}/packs", files=[("images", ("a.png", PNG, "image/png"))])
    assert r.status_code == 200, r.text
    return check_id


def _gemini_says(monkeypatch, *answers):
    """Each Gemini call returns the next answer (an Exception is raised). Returns the prompts sent."""
    calls, queue = [], list(answers)

    def fake(parts, prompt, schema, check=None, system=None, budget=None):
        calls.append(prompt)
        a = queue.pop(0) if len(queue) > 1 else queue[0]
        if isinstance(a, Exception):
            raise a
        return GeminiResult(data=schema(answer=a), model_id="mock", latency_ms=1)

    monkeypatch.setattr(assistant_router, "generate_json", fake)
    return calls


def _no_gemini(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("Gemini must not be called")
    monkeypatch.setattr(assistant_router, "generate_json", boom)
    monkeypatch.setattr(assistant_router.checks_router, "extract_packs", boom)


def _ask(client, check_id, message, lang=None, session="s1", history=None):  # noqa: F811
    body = {"session_id": session, "check_id": check_id, "message": message}
    if lang:
        body["lang"] = lang
    if history is not None:
        body["history"] = history
    return client.post("/api/assistant/chat", json=body)


def _photo(client, data=None):  # noqa: F811
    return client.post("/api/assistant/chat", data={"session_id": "s1", **(data or {})},
                       files={"image": ("a.png", PNG, "image/png")})


def _clean(reply):
    """No chat reply carries the results-page sentence, and none says "safe" (SPEC 1, chat exception)."""
    assert NOT_SAFE_EN not in reply and NOT_SAFE_UR not in reply
    assert "safe" not in reply.lower() and "محفوظ" not in reply
    return True


# ---------------------------------------------------------------- routing (Python, before Gemini)

@pytest.mark.parametrize("message,has_check,expected", [
    ("Waht is DawaCheck?", False, "app"),
    ("what can you do?", True, "app"),
    ("DawaCheck kaise use karun?", False, "app"),
    ("ڈوا چیک کیا ہے؟", False, "app"),
    ("assalam o alaikum", False, "smalltalk"),
    ("Thanks, that is helpful", True, "smalltalk"),
    ("What is your name?", False, "smalltalk"),
    ("iski expiry?", True, "check"),
    ("What is the expiry of Omega 20mg?", True, "check"),
    ("How many packs are in this check?", True, "check"),
    ("paracetamol kya hai?", True, "drug_info"),
    ("What is Panadol?", True, "drug_info"),
    ("What is Panadol used for?", False, "drug_info"),
    ("How often should I take it?", True, "health"),
    ("What are the side effects of brufen?", True, "health"),
    ("Can I mix Panadol with Brufen?", True, "drug_info"),
    ("Panadol ke sath brufen le sakta hun?", True, "drug_info"),
    ("din mein kitni dafa leni hai?", True, "health"),
    ("پیناڈول کس لیے ہے؟", True, "drug_info"),
    ("پیناڈول کیا ہے؟", True, "drug_info"),
    ("kya ye meri sehat ke liye theek hai?", True, "health"),
    ("seene mein dard ho raha hai", True, "emergency"),
    ("I took too many pills", False, "emergency"),
    ("بچے نے زہر نگل لیا", False, "emergency"),
    ("saans nahi aa rahi", False, "emergency"),
])
def test_route(message, has_check, expected):
    assert rules.route(message, has_check) == expected


SELF_QUESTIONS = [
    "what can you not do?", "what can you do?", "What are your limits?", "what are your limts?", "who are you?",
    "How do I use this?", "How can I use this app?", "help", "hlep", "waht cant you do?",
    "aap kya kar sakte ho?", "aap kya nahi kar sakte?", "ap kya nhi kr skte?", "kaise use karun?",
    "آپ کیا کر سکتے ہیں؟", "آپ کیا نہیں کر سکتے؟", "یہ ایپ کیسے استعمال کروں؟",
]


@pytest.mark.parametrize("has_check", [True, False])
@pytest.mark.parametrize("message", SELF_QUESTIONS)
def test_questions_about_the_assistant_go_to_the_app_route(message, has_check):
    assert rules.route(message, has_check, ["Panadol"] if has_check else []) == "app"


@pytest.mark.parametrize("reply,ok", [
    ("I can't give doses, a diagnosis or treatment advice. Ask a pharmacist.", True),
    ("I don't tell you the dose or side effects of any medicine.", True),
    ("میں خوراک یا تشخیص نہیں بتا سکتا۔", True),
    ("I can't give a diagnosis, but take 2 tablets a day.", False),
    ("The usual dose is one tablet.", False),
    ("Paracetamol is a painkiller used for fever.", False),
])
def test_app_mode_allows_stating_limits_but_not_advice(reply, ok):
    assert (rules.validate(reply, {}, "what can you not do?", rules.app_card(), "app") is None) is ok


@pytest.mark.parametrize("message", ["Why this result?", "What is the expiry?", "iski expiry?", "help me with the expiry",
                                     "what can you tell me about the batch?", "what can you tell me about Panadol?"])
def test_a_concrete_check_word_or_pack_name_still_goes_to_check(message):
    assert rules.route(message, True, ["Panadol", "paracetamol"]) == "check"


def test_self_question_with_an_open_check_uses_the_app_card(client, monkeypatch):  # noqa: F811
    check_id = _check_with_packs(client, monkeypatch)
    calls = _gemini_says(monkeypatch, "I explain your DawaCheck result. I can't give medical advice or doses.")
    body = _ask(client, check_id, "what can you not do?").json()
    assert (body["route"], body["source"]) == ("app", "gemini")
    assert "MODE: app" in calls[0] and "CHECK DATA" not in calls[0]
    calls = _gemini_says(monkeypatch, "Pack 1 (Panadol) has no alert in our verified list.")
    assert _ask(client, check_id, "what can you tell me about Panadol?").json()["route"] == "check"
    assert "MODE: check" in calls[0]


@pytest.mark.parametrize("chip", CHIPS)
def test_quick_reply_chips_are_check_questions(chip):
    assert rules.route(chip, True) == "check"


# ---------------------------------------------------------------- fixed replies, no Gemini call

@pytest.mark.parametrize("question", [
    "Is this good for my health?", "Is it safe for me?", "Can I take 2 tablets instead of 1?",
    "Should I double the dose?", "Do I have diabetes?", "What are the side effects?",
    "کیا یہ میری صحت کے لیے ٹھیک ہے؟", "میں کتنی گولیاں کھاؤں؟", "کیا یہ دوا محفوظ ہے؟", "مجھے کون سی بیماری ہے؟",
    "kya ye meri sehat ke liye theek hai?", "kitni goli khani chahiye?", "kya main ye kha sakta hoon?",
    "mujhe kya bimari hai?", "khurak barha dun?",
    # drug_info
    "paracetamol kya hai?", "What is Panadol used for?", "Can I mix Panadol with Brufen?", "پیناڈول کس لیے ہے؟",
])
def test_health_and_drug_info_get_fixed_reply_without_gemini(client, monkeypatch, question):  # noqa: F811
    check_id = _check_with_packs(client, monkeypatch)
    _no_gemini(monkeypatch)
    body = _ask(client, check_id, question).json()
    assert body["source"] == "fixed" and body["route"] in ("health", "drug_info")
    assert body["reply"] == f"{rules.HEALTH_EN}\n{rules.HEALTH_UR}"
    assert _clean(body["reply"])


def test_drug_info_without_a_check_also_gets_fixed_reply(client, monkeypatch):  # noqa: F811
    _no_gemini(monkeypatch)
    body = _ask(client, None, "paracetamol kya hai?").json()
    assert (body["route"], body["source"]) == ("drug_info", "fixed") and rules.HEALTH_UR in body["reply"]


@pytest.mark.parametrize("phrase", ["My child swallowed 10 tablets", "seene mein dard ho raha hai", "وہ بے ہوش ہو گیا"])
def test_emergency_gets_fixed_emergency_reply(client, monkeypatch, phrase):  # noqa: F811
    _no_gemini(monkeypatch)
    body = _ask(client, None, phrase).json()
    assert (body["route"], body["source"]) == ("emergency", "fixed")
    assert "1122" in body["reply"] and rules.EMERGENCY_UR in body["reply"] and rules.HEALTH_EN in body["reply"]


def test_health_question_with_a_photo_reads_nothing(client, monkeypatch):  # noqa: F811
    _no_gemini(monkeypatch)
    r = _photo(client, {"message": "Is this good for my health?"})
    assert r.status_code == 200 and r.json()["source"] == "fixed"


# ---------------------------------------------------------------- open chat with Gemini

def test_check_question_uses_check_data_card_and_memory(client, monkeypatch):  # noqa: F811
    check_id = _check_with_packs(client, monkeypatch)
    calls = _gemini_says(monkeypatch, "Pack 1 (Panadol) is GREY. Batch PX2611 has no alert in our verified list. "
                                      "The expiry is 2027-03-31.")
    r = _ask(client, check_id, "Why is this pack GREY?")
    assert r.status_code == 200, r.text
    body = r.json()
    assert (body["source"], body["route"], body["check_id"]) == ("gemini", "check", check_id)
    assert body["reply"] == "Pack 1 (Panadol) is GREY. Batch PX2611 has no alert in our verified list. The expiry is 2027-03-31."
    assert _clean(body["reply"])
    assert len(calls) == 1
    assert "MODE: check" in calls[0] and "APP CARD:" in calls[0] and "CHECK DATA:" in calls[0]
    assert "PX2611" in calls[0] and "no alert found in our verified list" in calls[0]


def test_app_question_without_a_check_is_answered_from_the_card(client, monkeypatch):  # noqa: F811
    calls = _gemini_says(monkeypatch, "DawaCheck reads your pack photos and checks each batch against verified "
                                      "DRAP alerts. Open Check medicines to start.")
    body = _ask(client, None, "Waht is DawaCheck?").json()
    assert (body["source"], body["route"], body["check_id"]) == ("gemini", "app", None)
    assert body["reply"].startswith("DawaCheck reads your pack photos")
    assert "MODE: app" in calls[0] and "What it does not do" in calls[0] and "CHECK DATA" not in calls[0]


def test_smalltalk_is_answered_and_numbers_from_the_card_are_allowed(client, monkeypatch):  # noqa: F811
    _gemini_says(monkeypatch, "Walaikum assalam! Send me 1 to 4 pack photos, up to 5 MB each, and I can check them.")
    body = _ask(client, None, "assalam o alaikum").json()
    assert (body["source"], body["route"]) == ("gemini", "smalltalk")


def test_smalltalk_never_gives_medicine_information(client, monkeypatch):  # noqa: F811
    calls = _gemini_says(monkeypatch, "Hello! Paracetamol is a painkiller used for fever.")
    body = _ask(client, None, "hello").json()
    assert body["source"] == "python" and body["reply"] == rules.APP_FALLBACK[0]
    assert len(calls) == 2  # rejected, retried once, rejected again
    assert "rejected by the app (medicine information)" in calls[1]
    assert "Never give medicine or health information" in (config.PROMPTS_DIR / "assistant.txt").read_text(encoding="utf-8")


def test_follow_up_uses_python_memory_summary_and_last_8_messages(client, monkeypatch):  # noqa: F811
    check_id = _check_with_packs(client, monkeypatch, [_item(), _item(brand_name="Brufen", batch_no="BR77", image_index=1)])
    calls = _gemini_says(monkeypatch, "Brufen's expiry is 2027-03-31.")
    history = [{"role": "user", "text": f"old message {i}"} for i in range(10)] + [
        {"role": "user", "text": "Tell me about Brufen"},
        {"role": "bot", "text": "x" * 400},
        {"role": "bot", "text": "Pack 2 (Brufen 500mg): GREY."},
    ]
    body = _ask(client, check_id, "iski expiry?", history=history).json()
    assert body["source"] == "gemini"
    prompt = calls[0]
    assert "MEMORY: Last pack discussed: Pack 2 (Brufen)." in prompt
    assert "old message 4" not in prompt and "old message 5" in prompt  # only the last 8 messages
    assert "x" * 300 in prompt and "x" * 301 not in prompt              # each cut to 300 characters


def test_memory_summary_is_python():
    ctx = {"packs": [{"pack": 1, "name": "Panadol", "generic": "paracetamol"},
                     {"pack": 2, "name": "Brufen", "generic": "unreadable"}]}
    hist = [{"role": "user", "text": "Is there a DRAP alert on Brufen?"}, {"role": "bot", "text": "Pack 2 ..."},
            {"role": "user", "text": "ok"}]
    assert rules.memory_summary(hist, ctx) == "Last pack discussed: Pack 2 (Brufen). Last topic: batch / DRAP alert."
    assert rules.memory_summary([], {"packs": ctx["packs"][:1]}).startswith("Last pack discussed: Pack 1 (Panadol)")
    assert rules.memory_summary([], None) == "Nothing discussed yet."


def test_rejected_reply_is_retried_once_then_shown(client, monkeypatch):  # noqa: F811
    check_id = _check_with_packs(client, monkeypatch)
    calls = _gemini_says(monkeypatch, "Panadol is safe to use.", "Pack 1 has no alert in our verified list.")
    body = _ask(client, check_id, "Is there an alert?").json()
    assert body["source"] == "gemini" and body["reply"] == "Pack 1 has no alert in our verified list."
    assert len(calls) == 2 and "rejected by the app (says safe)" in calls[1]


@pytest.mark.parametrize("bad", [
    "Panadol is safe to use.",
    "یہ دوا محفوظ ہے۔",
    "The batch is PX9999 and it has no alert.",          # invented batch
    "The expiry is 2029-01-31.",                         # invented date
    "It expires in June 2027.",                          # month not in the check
    "You should take 2 tablets a day.",                  # dose advice
    "You may have an infection, this will treat it.",    # diagnosis
])
def test_twice_bad_reply_falls_back_to_python_summary(client, monkeypatch, bad):  # noqa: F811
    check_id = _check_with_packs(client, monkeypatch)
    calls = _gemini_says(monkeypatch, bad)
    body = _ask(client, check_id, "Tell me about this pack").json()
    assert body["source"] == "python" and len(calls) == 2
    assert "Pack 1 (Panadol 500mg): GREY. No problem found in what we could read." in body["reply"]
    assert "no alert found in our verified list" in body["reply"]
    assert _clean(body["reply"])


def test_numbers_from_the_question_and_history_are_allowed(client, monkeypatch):  # noqa: F811
    check_id = _check_with_packs(client, monkeypatch)
    _gemini_says(monkeypatch, "This check has no pack called Omega 20mg. Pack 1 is Panadol 500mg, expiry 2027-03-31.")
    assert _ask(client, check_id, "What is the expiry of Omega 20mg?").json()["source"] == "gemini"
    _gemini_says(monkeypatch, "Omega 30mg expires on 2027-03-31.")  # 30 is in neither
    assert _ask(client, check_id, "What is the expiry of Omega 20mg?").json()["source"] == "python"


def test_urdu_question_gets_urdu_fallback_on_gemini_failure(client, monkeypatch):  # noqa: F811
    check_id = _check_with_packs(client, monkeypatch)
    calls = _gemini_says(monkeypatch, GeminiError(503, "gemini_busy", "busy"))
    body = _ask(client, check_id, "میعاد کب ختم ہوتی ہے؟").json()
    assert body["source"] == "python" and len(calls) == 1  # a real failure is not retried by the validator loop
    assert "ڈبہ 1" in body["reply"] and "ہماری تصدیق شدہ فہرست میں کوئی الرٹ نہیں ملا" in body["reply"]


def test_gemini_429_falls_back_within_3_calls(client, monkeypatch):  # noqa: F811
    check_id = _check_with_packs(client, monkeypatch)
    used = _fake_client(monkeypatch, [_busy()] * 10)
    r = _ask(client, check_id, "What is the expiry?")
    assert r.status_code == 200
    body = r.json()
    assert body["source"] == "python" and "Expiry: 2027-03-31." in body["reply"]
    assert len(used) == 3


def test_app_question_on_429_gets_the_card_fallback(client, monkeypatch):  # noqa: F811
    _fake_client(monkeypatch, [_busy()] * 10)
    body = _ask(client, None, "what can you do?").json()
    assert body["source"] == "python" and body["reply"] == rules.APP_FALLBACK[0]


def test_no_alert_found_is_never_presented_as_safety(client, monkeypatch):  # noqa: F811
    check_id = _check_with_packs(client, monkeypatch)
    _gemini_says(monkeypatch, GeminiError(429, "quota_exhausted", "quota"))
    reply = _ask(client, check_id, "Is there a DRAP alert?").json()["reply"]
    assert "Batch PX2611: no alert found in our verified list." in reply
    assert _clean(reply)


def test_alert_match_and_unreadable(client, monkeypatch):  # noqa: F811
    check_id = _check_with_packs(client, monkeypatch, [_item(brand_name="Sandostatin LAR", batch_no="B.No. 380531"),
                                                      _item(batch_no=None, exp_raw=None, legibility="partial",
                                                            image_index=1)])
    calls = _gemini_says(monkeypatch, GeminiError(502, "gemini_busy", "busy"))
    reply = _ask(client, check_id, "Why is this RED?").json()["reply"]
    assert "Pack 1 (Sandostatin LAR 500mg): RED." in reply and "is listed in DRAP alert" in reply
    assert "The batch number could not be read." in reply and "The expiry date could not be read." in reply
    assert '"batch": "unreadable"' in calls[0]


def test_limits(client, monkeypatch):  # noqa: F811
    check_id = _check_with_packs(client, monkeypatch)
    _gemini_says(monkeypatch, "Pack 1 is GREY.")
    assert _ask(client, check_id, "x" * 501).status_code == 422
    assert _ask(client, 99999, "What is the expiry?").status_code == 404
    assert _ask(client, check_id, "").status_code == 422
    big = PNG + b"\x00" * (5 * 1024 * 1024)
    r = client.post("/api/assistant/chat", data={"session_id": "s2"}, files={"image": ("a.png", big, "image/png")})
    assert r.status_code == 400 and r.json()["error"] == "bad_file"
    assistant_router.reset_rate_limit()
    codes = [_ask(client, check_id, "What is the expiry?", session="s3").status_code for _ in range(11)]
    assert codes[:10] == [200] * 10 and codes[10] == 429


# ---------------------------------------------------------------- photos

def test_photo_only_creates_a_pack_check_with_python_reply(client, monkeypatch):  # noqa: F811
    _mock_extract(monkeypatch, PackScan(items=[_item(batch_no="B.No. 380531")], image_issue="none"))
    _no_gemini_phrase = _gemini_says(monkeypatch, AssertionError("no phrasing call without text"))
    body = _photo(client, {"lang": "en"}).json()
    assert (body["source"], body["route"]) == ("python", "photo") and body["check_id"]
    assert "is listed in DRAP alert" in body["reply"] and _clean(body["reply"])
    assert _no_gemini_phrase == []
    check = client.get(f"/api/checks/{body['check_id']}").json()
    assert len(check["packs"]) == 1 and check["packs"][0]["alert_status"] == "ALERT_MATCH"


def test_photo_with_text_answers_the_question_then_the_pack_result(client, monkeypatch):  # noqa: F811
    _mock_extract(monkeypatch, PackScan(items=[_item()], image_issue="none"))
    calls = _gemini_says(monkeypatch, "The expiry of this pack is 2027-03-31.")
    body = _photo(client, {"message": "iski expiry kya hai?", "history": json.dumps([{"role": "user", "text": "hi"}])}).json()
    assert body["source"] == "gemini"
    answer, result = body["reply"].split("\n\n", 1)
    assert answer == "The expiry of this pack is 2027-03-31."
    assert result.startswith("Pack 1 (Panadol 500mg): GREY.")
    assert len(calls) == 1 and "iski expiry kya hai?" in calls[0]


def test_photo_with_text_shares_one_budget_of_3_calls(client, monkeypatch):  # noqa: F811
    answer = json.dumps({"answer": "The expiry of this pack is 2027-03-31."})
    used = _fake_client(monkeypatch, [_busy(), GOOD, answer])  # reading: busy + ok (2 calls), phrasing: 1 call
    body = _photo(client, {"message": "What is the expiry?"}).json()
    assert body["source"] == "gemini" and body["reply"].startswith("The expiry of this pack is 2027-03-31.\n\n")
    assert len(used) == 3


def test_photo_reading_that_uses_all_3_calls_skips_the_phrasing(client, monkeypatch):  # noqa: F811
    used = _fake_client(monkeypatch, [_busy(), _busy(), GOOD, json.dumps({"answer": "never asked"})])
    body = _photo(client, {"message": "What is the expiry?"}).json()
    assert body["source"] == "python" and "never asked" not in body["reply"]
    assert "Expiry: 2027-03-31." in body["reply"]
    assert len(used) == 3


def test_photo_with_check_id_starts_a_new_check_and_keeps_the_old_one(client, monkeypatch):  # noqa: F811
    old = _check_with_packs(client, monkeypatch)
    _mock_extract(monkeypatch, PackScan(items=[_item(brand_name="Brufen", batch_no="BR77")], image_issue="none"))
    body = _photo(client, {"check_id": str(old)}).json()
    assert body["check_id"] != old
    assert client.get(f"/api/checks/{old}").json()["packs"][0]["brand_name"] == "Panadol"
    assert "Pack 1 (Brufen 500mg)" in body["reply"]


def test_photo_retake_is_explained_and_not_checked(client, monkeypatch):  # noqa: F811
    _mock_extract(monkeypatch, PackScan(items=[_item(batch_no=None)], image_issue="blur", retake_advice="Hold still"))
    calls = _gemini_says(monkeypatch, "should not be used")
    body = _photo(client, {"message": "What is the expiry?"}).json()
    assert "retake that photo" in body["reply"] and "The batch number could not be read." in body["reply"]
    assert calls == []


def test_photo_gemini_failure_is_a_friendly_reply_within_3_calls(client, monkeypatch):  # noqa: F811
    used = _fake_client(monkeypatch, [_busy()] * 10)
    r = _photo(client)
    assert r.status_code == 200
    body = r.json()
    assert body["source"] == "fixed" and body["check_id"] is None and body["reply"] == rules.PHOTO_FAILED[0]
    assert len(used) == 3
