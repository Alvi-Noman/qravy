"""Nov 21 (the last 10 days' conversations, Cortex): the answers that went wrong, as the waiter now gets them right.

- "ভর্তা কি আছে? ভাত আরেকটা এক্সট্রা দিন।" — rice added, the bhorta list cut as a pitch: the question went unanswered.
- "কি কি আছে আজকে খবরে?" (খাবারে misheard) — the bare menu, where "আজকে কি কি খাবার আছে?" got what's on now.
- "পরোটা" switched off at 9:49 — "পরোটা এখন পাওয়া যাচ্ছে না।" and nothing else: no bread that IS on.
- "এখন কী খেতে পারি?" at breakfast with no bread on — "বুটের ডাল, মুগ ডাল, ভাজি আর ডিম ভাজি": the নেহারি left out.
"""
import asyncio
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import availability  # noqa: E402
import brain  # noqa: E402
from waiter_knowledge import MenuIndex  # noqa: E402

PERIODS = [{k: p[k] for k in ("id", "name", "start", "end")} for p in availability.DEFAULT_PERIODS]
MORNING, CURRY, SIDES = "ভোরের শহর", "কারির কাহিনী", "ভর্তা ভাজির মাখামাখি"
ITEMS = [
    {"id": "porota", "name": "পরোটা", "price": 15, "category": MORNING, "categoryId": "c2", "periods": ["breakfast"]},
    {"id": "ruti", "name": "তান্দুরি রুটি", "price": 15, "category": MORNING, "categoryId": "c2", "periods": ["breakfast"]},
    {"id": "butdal", "name": "বুটের ডাল", "price": 30, "category": MORNING, "categoryId": "c2", "periods": ["breakfast"]},
    {"id": "mugdal", "name": "মুগ ডাল", "price": 40, "category": MORNING, "categoryId": "c2", "periods": ["breakfast"]},
    {"id": "bhaji", "name": "ভাজি", "price": 30, "category": MORNING, "categoryId": "c2", "periods": ["breakfast"]},
    {"id": "dimbhaji", "name": "ডিম ভাজি", "price": 25, "category": MORNING, "categoryId": "c2", "periods": ["breakfast"]},
    {"id": "nehari", "name": "পেয়ারি গরুর নেহারি", "price": 180, "category": MORNING, "categoryId": "c2", "periods": ["breakfast"]},
    {"id": "rice", "name": "সাদা ভাত (মিনিকেট)", "price": 30, "category": CURRY, "categoryId": "c3", "periods": ["lunch", "dinner"]},
    {"id": "beef", "name": "গরুর লাল ভুনা", "price": 250, "category": CURRY, "categoryId": "c3", "periods": ["lunch", "dinner"]},
    {"id": "begun", "name": "বেগুন ভর্তা", "price": 40, "category": SIDES, "categoryId": "c4", "periods": ["lunch", "dinner"]},
    {"id": "dimbhorta", "name": "ডিম ভর্তা", "price": 40, "category": SIDES, "categoryId": "c4", "periods": ["lunch", "dinner"]},
]


def run(text, at, items=ITEMS, model_reply="MODEL", ops=(), cart=(), history=()):
    calls = []

    async def fake(messages):
        calls.append(messages)
        return json.dumps({"topic": "other", "intent": "order" if ops else "menu", "language": "bn", "mentionedItems": [],
                           "cartOps": list(ops), "clearCart": False, "confirmOrder": False, "checkout": "none",
                           "understood": True, "answerItems": [], "serviceRequest": None, "suggestions": [],
                           "foodsNamed": [], "guestPrefs": None, "replyText": model_reply})

    async def no_reading(*a, **k):
        return None

    saved = brain._call_openai, brain._understand, brain.AI_FIRST
    brain._call_openai, brain._understand, brain.AI_FIRST = fake, no_reading, True
    try:
        out = asyncio.run(brain.generate_reply(text, menu_snapshot={"items": items, "periods": PERIODS}, locale="bn",
                                               history=list(history), dialog_state=None,
                                               context={"cartItems": list(cart), "table": "3", "localTime": at}))
    finally:
        brain._call_openai, brain._understand, brain.AI_FIRST = saved
    return out, calls


def test_a_kind_asked_with_an_order_is_answered_not_cut_as_a_pitch():
    add_rice = [{"op": "add", "item": "rice", "name": "সাদা ভাত (মিনিকেট)", "line": "", "quantity": 1, "variant": "",
                 "note": "", "removeNote": False, "choices": []}]
    rice = {"itemId": "rice", "id": "rice", "name": "সাদা ভাত (মিনিকেট)", "qty": 1, "variation": "", "price": 30}
    out, _ = run("ভর্তা কি আছে? ভাত আরেকটা এক্সট্রা দিন।", "Sat 14:00", ops=add_rice, cart=[rice],
                 model_reply="আরেকটা সাদা ভাত (মিনিকেট) যোগ করলাম। ভর্তার মধ্যে বেগুন ভর্তা আর ডিম ভর্তা আছে — কোনটা দেব?")
    assert "বেগুন ভর্তা" in out["replyText"] and "ডিম ভর্তা" in out["replyText"], out["replyText"]
    assert "model_pitch_removed" not in (out["meta"].get("guards") or [])


def test_whats_there_today_is_whats_on_now_even_misheard():
    out, calls = run("কি কি আছে আজকে খবরে?", "Sat 14:51")
    assert "open_menu" not in (out["meta"].get("guards") or []), out["replyText"]
    # (what is on now — as the owner says it at a rice house, or as the AI's fact elsewhere)
    told = out["replyText"] + "\n".join(m["content"] for m in (calls[-1] if calls else []))
    assert "What is served at the time asked" in told or "গরুর লাল ভুনা" in out["replyText"], told[-600:]
    # "মেনু দেখান" still opens the menu
    shown, _ = run("মেনু দেখান", "Sat 14:51")
    assert shown["meta"]["decision"].get("openMenu")


def test_a_named_dish_switched_off_comes_with_what_is_on_instead():
    index = MenuIndex(ITEMS)
    orderable = {i["id"]: True for i in ITEMS}
    orderable["porota"] = False
    porota = index.by_id["porota"]
    porota["unavailableReason"] = "পরোটা এখন পাওয়া যাচ্ছে না।"
    [fact] = brain._named_unavailable_facts("পরোটা", None, index, orderable)
    assert fact.startswith("ASKED FOR, NOT ORDERABLE NOW:") and "পরোটা এখন পাওয়া যাচ্ছে না" in fact
    assert "তান্দুরি রুটি" in fact  # the bread that IS on
    porota.pop("unavailableReason")
    assert brain._named_unavailable_facts("তান্দুরি রুটি", None, index, orderable) == []  # (on now — nothing to say)


def test_breakfast_with_no_bread_on_leads_with_the_dishes_not_the_dals():
    no_bread = [dict(i, available=False) if i["id"] in ("porota", "ruti") else i for i in ITEMS]
    out, calls = run("এখন কী খেতে পারি?", "Sat 09:30", items=no_bread)
    told = "\n".join(m["content"] for m in (calls[-1] if calls else []))
    said = next((l for l in told.splitlines() if "What is served at the time asked" in l), out["replyText"])
    assert "নেহারি" in said, said
    assert said.index("নেহারি") < said.index("ডাল") if "ডাল" in said else True, said
