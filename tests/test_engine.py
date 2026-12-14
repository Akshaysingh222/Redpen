"""Tests for the RedPen engine. Run with:  python -m pytest -q"""

import pytest

from redpen.engine import analyse, analyse_reply
from redpen.privacy import mask
from redpen.textmatch import find_span

# Requests shared by freelancers during our research (names removed)
RESEARCH = [
    "Hi bro, I need a clean website for my real estate business. Just 4-5 pages like home, about, listings, contact. Need it fast, let me know the price.",
    "Hello, we are launching a new clothing brand next month and want an online store like Zara. How much will it cost and how many days?",
    "Hey got your number from a friend. Can you redesign our old company website? It looks very outdated right now.",
    "Need a logo for my cafe. Should look aesthetic and minimalist. Can you send some options by tomorrow?",
    "Hey I have 10 raw videos from my trip, need them edited for YouTube shorts. Make them viral style with captions.",
    "Bro need a poster for an event this weekend. Text and details I will send later, just start working on the design.",
    "Hi, looking for a developer to build an app similar to Uber but for local bike rentals. What is your best price?",
    "We need a custom CRM software for our sales team of 15 people. Should be easy to use and work on mobile also.",
    "Hey, my current developer left the project halfway. Need someone to fix some bugs and finish the app ASAP.",
    "Hi, we need someone to handle our Instagram page and grow our followers. Monthly package rate?",
    "Looking for a writer for 10 tech articles. Need good English and zero AI content. Let me know if available.",
    "Hey can you write the text for my landing page? It's an AI tool for students. Need it in 2 days.",
]
BAKERY = ("Hi! We need a modern website for our bakery with online ordering and UPI payments, plus a gallery. "
          "Keep it simple. My cousin will send the photos. Need it live ASAP, before Christmas if possible.")


def by_id(result, item_id):
    return next(i for i in result["items"] if i["id"] == item_id)


def labels(result, status=None, kind=None):
    return {i["label"] for i in result["items"]
            if (status is None or i["status"] == status) and (kind is None or i["kind"] == kind)}


@pytest.mark.parametrize("text", RESEARCH + [BAKERY])
def test_every_quote_is_in_the_request(text):
    """Core rule: nothing is labelled without the client's exact words."""
    r = analyse(text, use_ai=False)
    for item in r["items"]:
        for q in item["quotes"]:
            assert r["text"][q["start"]:q["end"]] == q["text"]
        if item["kind"] in ("feature", "vague", "conflict", "project"):
            assert item["quotes"], item["label"]
        if item["status"] == "missing":
            assert item["quotes"] == []
    assert "".join(s["text"] for s in r["segments"]) == r["text"]


def test_bakery_review():
    r = analyse(BAKERY, use_ai=False)
    assert r["project_type"]["key"] == "website"
    assert {"Online ordering", "Payments", "Gallery"} <= labels(r, "confirmed", "feature")
    assert by_id(r, "field-deadline")["status"] == "unclear"  # "ASAP, before Christmas if possible"
    assert by_id(r, "field-pages")["status"] == "missing"
    assert by_id(r, "field-content_owner")["status"] == "confirmed"
    assert any(i["kind"] == "conflict" for i in r["items"])  # simple vs UPI payments
    vague = {q["text"].lower() for i in r["items"] if i["kind"] == "vague" for q in i["quotes"]}
    assert {"modern", "simple"} <= vague


def test_page_range_is_unclear_not_confirmed():
    r = analyse(RESEARCH[0], use_ai=False)
    pages = by_id(r, "field-pages")
    assert pages["status"] == "unclear" and pages["quotes"][0]["text"] == "4-5 pages"
    assert by_id(r, "field-budget")["status"] == "unclear"


def test_firm_deadlines():
    assert by_id(analyse(RESEARCH[3], use_ai=False), "field-deadline")["status"] == "confirmed"   # by tomorrow
    assert by_id(analyse(RESEARCH[11], use_ai=False), "field-deadline")["status"] == "confirmed"  # in 2 days
    assert by_id(analyse(RESEARCH[1], use_ai=False), "field-deadline")["status"] == "unclear"     # next month


def test_content_later_conflict():
    r = analyse(RESEARCH[5], use_ai=False)
    assert any(i["kind"] == "conflict" and "content" in i["label"] for i in r["items"])


def test_project_types():
    kinds = [analyse(t, use_ai=False)["project_type"]["key"] for t in RESEARCH]
    assert kinds[3] == "design" and kinds[4] == "video" and kinds[6] == "app" and kinds[10] == "content"


def test_ai_proposals_with_invented_quotes_are_dropped():
    def fake_ai(_text):
        return {
            "items": [
                {"status": "confirmed", "label": "Five pages", "quote": "we need five pages"},     # invented
                {"status": "unclear", "label": "Sales team size", "quote": "sales team of 15 people",
                 "question": "Will all 15 use it at once?"},                                       # real
            ],
            "missing": [{"label": "Data migration", "question": "Do you have existing customer data to import?"}],
        }, None

    r = analyse(RESEARCH[7], ai_fn=fake_ai)
    assert (r["ai"]["used"], r["ai"]["kept"], r["ai"]["dropped"]) == (True, 2, 1)
    assert "Five pages" not in labels(r)
    assert "Sales team size" in labels(r, "unclear")


def test_ai_failure_falls_back_to_rules():
    r = analyse(BAKERY, ai_fn=lambda _t: (None, "AI unavailable (TimeoutError)"))
    assert r["ai"]["used"] is False and r["items"]


def test_reply_settles_open_fields():
    r = analyse_reply("We need 5 pages. Deadline is 20th December. I'll send the text and photos. We already have a domain.", "website")
    settled = {f["field"]: f["status"] for f in r["fields"]}
    assert settled["pages"] == settled["deadline"] == settled["content_owner"] == settled["domain_hosting"] == "confirmed"
    assert all(q["source"] == "reply" for f in r["fields"] for q in f["quotes"])


def test_contact_details_are_masked():
    text, counts = mask("Call +91 98765 43210 or mail ravi.k@gmail.com. Budget ₹15,000 for 5 pages.")
    assert "98765" not in text and "ravi.k" not in text and "₹15,000" in text
    assert (counts["emails"], counts["phones"]) == (1, 1) and sum(counts.values()) == 2


def test_find_span_tolerates_case_and_spacing():
    assert find_span("Need it  ASAP, please", "need it asap") == (0, 13)
    assert find_span("Need it ASAP", "need it tomorrow") is None


# --- WhatsApp import -------------------------------------------------------

from redpen.whatsapp import parse as parse_chat  # noqa: E402

ANDROID = """12/08/26, 7:15 pm - Messages and calls are end-to-end encrypted.
12/08/26, 7:15 pm - Ravi Bakery: Hi! We need a website for our bakery
12/08/26, 7:16 pm - Ravi Bakery: with online ordering.
Need it ASAP
12/08/26, 7:17 pm - Akshay: Sure, a few questions
12/08/26, 7:18 pm - Ravi Bakery: <Media omitted>"""

IPHONE = """[12/08/26, 7:15:02 PM] Neha Cafe: Need a logo for my cafe
[12/08/26, 7:16:40 PM] Me: Okay!"""


def test_whatsapp_android_export():
    r = parse_chat(ANDROID)
    assert r["senders"][0]["name"] == "Ravi Bakery"
    assert r["messages"]["Ravi Bakery"] == ["Hi! We need a website for our bakery", "with online ordering.\nNeed it ASAP"]
    assert r["messages"]["Akshay"] == ["Sure, a few questions"]


def test_whatsapp_iphone_export():
    r = parse_chat(IPHONE)
    assert r["messages"]["Neha Cafe"] == ["Need a logo for my cafe"]


# --- Hinglish and test-set invariants ---------------------------------------

def test_hinglish_request():
    r = analyse("Bhai ek website chahiye, simple sa. Online booking bhi. Kal tak ho jayega? Budget kam hai.", use_ai=False)
    assert by_id(r, "field-deadline")["status"] == "confirmed"
    assert by_id(r, "field-budget")["status"] == "unclear"


def test_reply_loop_meets_round1_target():
    from redpen.evaluate import reply_results
    r = reply_results()
    assert r["passed"] / r["total"] >= 0.9   # Round 1 target: 90%+ fields updated correctly


def test_testset_quotes_exact_and_no_false_alarms():
    from redpen.evaluate import results
    r = results()
    for part in ("built", "held_out"):
        s = r[part]
        assert s["quotes_exact"] == s["quotes_total"]   # never quotes words the client didn't write
        assert s["false_alarms"] == 0                   # clear requests stay clean


# --- Your own rules ------------------------------------

def test_custom_checklist_and_words():
    custom = {"fields": [{"label": "Shoot hours", "question": "How many hours?", "keywords": ["hours", "full day"]}],
              "vague": [{"word": "candid", "question": "How many candid vs posed shots?"}]}
    r = analyse("Wedding shoot, candid style, full day coverage.", use_ai=False, custom=custom)
    assert by_id(r, "custom-0")["status"] == "confirmed"
    assert by_id(r, "cvague-0")["quotes"][0]["text"] == "candid"
    reply = analyse_reply("We need 6 hours.", "general", custom)
    assert any(f["id"] == "custom-0" and f["status"] == "confirmed" for f in reply["fields"])



def test_llm_asks_for_low_thinking_and_retries_without_it(monkeypatch):
    import io, json, urllib.error
    from redpen import llm
    bodies = []

    def fake_post(model, key, body, timeout):
        bodies.append(json.loads(json.dumps(body)))
        if "thinkingConfig" in body["generationConfig"]:
            raise urllib.error.HTTPError("u", 400, "bad", {}, io.BytesIO(b""))
        return {"candidates": [{"content": {"parts": [{"text": "thinking...", "thought": True},
                                                      {"text": '{"items": [], "missing": []}'}]}}]}

    monkeypatch.setattr(llm, "_post", fake_post)
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    data, err = llm.extract("Need a logo")
    assert err is None and data["items"] == []
    assert bodies[0]["generationConfig"]["thinkingConfig"] == {"thinkingLevel": "low"}
    assert "thinkingConfig" not in bodies[1]["generationConfig"]


# --- Round 3: approvals, AI field filling, ignore list, type override, zip -----

def test_approval_message():
    r = analyse("Looks good to me. You can start working on it. We will finalize the remaining details once the first version is ready.", use_ai=False)
    assert r["project_type"]["key"] == "approval"
    assert by_id(r, "field-approved_scope")["status"] == "confirmed"
    assert by_id(r, "field-next_step")["status"] == "unclear"


def test_meeting_is_not_a_deadline():
    r = analyse("The homepage looks good. We can discuss the remaining things tomorrow.", use_ai=False)
    assert by_id(r, "field-deadline")["status"] == "missing"


def test_ai_fills_missing_checklist_item_only_with_real_quote():
    def fake_ai(_t):
        return {"items": [{"status": "confirmed", "label": "Deadline", "field": "deadline", "quote": "Deadline Friday-ish"},
                          {"status": "confirmed", "label": "Budget", "field": "budget", "quote": "fifty thousand"}], "missing": []}, None
    r = analyse("Need a website for my shop, budget fifty thousand.", ai_fn=fake_ai)
    assert by_id(r, "field-budget")["status"] == "confirmed" and by_id(r, "field-budget")["source"] == "ai"
    assert by_id(r, "field-deadline")["status"] == "missing"      # invented quote dropped
    assert (r["ai"]["kept"], r["ai"]["dropped"]) == (1, 1)


def test_ignore_list_and_type_override():
    text = "Need a modern landing page copy for our app. 500 words."
    r = analyse(text, use_ai=False, custom={"ignore": ["modern"]})
    assert not any(i["kind"] == "vague" and i["quotes"][0]["text"].lower() == "modern" for i in r["items"])
    assert analyse(text, use_ai=False, force_type="content")["project_type"]["key"] == "content"


def test_iphone_zip_export():
    import io, zipfile
    from redpen.whatsapp import from_zip, parse as parse_chat
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("_chat.txt", "[12/08/26, 7:15:02 PM] Neha Cafe: Need a logo for my cafe\n")
    assert parse_chat(from_zip(buf.getvalue()))["messages"]["Neha Cafe"] == ["Need a logo for my cafe"]


def test_transcribe_needs_key(monkeypatch):
    from redpen import llm
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    chat, err = llm.transcribe("x" * 200, "audio/ogg")
    assert chat is None and "AI" in err


def test_fresh_set_has_no_false_alarms_and_exact_quotes():
    from redpen.evaluate import results
    s = results()["fresh"]
    assert s["quotes_exact"] == s["quotes_total"] and s["false_alarms"] == 0


def test_privacy_no_leaks_to_ai():
    from redpen.evaluate import privacy_results
    r = privacy_results()
    assert r["planted"] == 24 and r["leaks"] == 0, r["leaked"]


def test_mask_kinds():
    from redpen.privacy import mask
    t, c = mask("PAN ABCDE1234F, Aadhaar 2345 6789 0123, card 4111 1111 1111 1111, pay me@okaxis. Budget ₹1,50,000")
    assert (c["pan"], c["aadhaar"], c["cards"], c["upi"]) == (1, 1, 1, 1) and "1,50,000" in t


def test_ai_can_correct_type_only_with_real_quote():
    text = "Need a cinematic brand film for our resort, drone shots, 2 minutes, for website and Instagram."
    good = lambda t: ({"items": [], "missing": [], "project_type": {"key": "video", "quote": "brand film for our resort"}}, None)
    bad = lambda t: ({"items": [], "missing": [], "project_type": {"key": "video", "quote": "a promo video please"}}, None)
    gen = lambda t: ({"items": [], "missing": [], "project_type": {"key": "general", "quote": "drone shots"}}, None)
    r = analyse(text, ai_fn=good)
    assert r["project_type"]["key"] == "video" and r["ai"]["type_from"] == "website"
    assert any(i["field"] == "video_length" for i in r["items"])
    assert analyse(text, ai_fn=bad)["project_type"]["key"] == "website"
    assert analyse(text, ai_fn=gen)["project_type"]["key"] == "general"
    assert analyse(text, ai_fn=good, force_type="design")["project_type"]["key"] == "design"   # the user's choice wins


def test_client_changed_mind_in_chat():
    r = analyse("Budget ₹15,000. Deadline 20th December.\nActually budget is now ₹12,000 and we need it by 15th December.", use_ai=False)
    labels = {i["label"] for i in r["items"] if i["kind"] == "conflict"}
    assert {"The budget changed", "The deadline changed"} <= labels
    for t in ["₹800 per post, 4 posts. Budget ₹3,200.", "Budget ₹6,000. Pay ₹2,000 advance.", "Budget is 15k. Final budget 15,000."]:
        assert not [i for i in analyse(t, use_ai=False)["items"] if i["id"].startswith("change-")], t


def test_word_brief_is_read_in_code():
    import io, zipfile
    from redpen.docs import docx_text
    x = ('<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'
         '<w:p><w:r><w:t>Need a logo</w:t></w:r></w:p><w:p><w:r><w:t>Budget ₹3,000</w:t></w:r></w:p></w:body></w:document>')
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("word/document.xml", x)
    assert docx_text(b.getvalue()) == "Need a logo\nBudget ₹3,000"


def test_precision_recall_reported():
    from redpen.evaluate import results
    f = results()["fresh"]
    assert f["requests"] == 35 and f["precision"][1] > 0 and f["recall"][1] > 0
