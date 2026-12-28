from urllib.parse import unquote

import pytest

from baaji.coach import wants_more_stories
from baaji.index import hide_small_groups
from baaji.language import detect
from baaji.privacy import scrub
from baaji.safety import Verdict
from baaji.writer import gate

HIJAB = "Interview mein bola hijab utaarna padega"


def kinds(reply):
    return [m["kind"] for m in reply["messages"]]


def begin(coach, **consent):
    return coach.start("Zara", consent=consent)["session"]


def test_the_whole_journey(coach):
    session = begin(coach, share_playbook=True)
    told = coach.reply(session, HIJAB)
    assert told["language"] == "hinglish" and kinds(told) == ["text", "story", "line", "text"]
    assert coach.choose(session, "practise")["messages"][-1]["role"] == "persona"
    for _ in range(2):
        step = coach.reply(session, "Nahi")
        assert kinds(step) == ["feedback", "objection"]
    end = coach.reply(session, "Main samajhti hoon, lekin mera kaam pehle jaisa hi achha rahega, ek hafta dekh lijiye")
    assert kinds(end) == ["feedback", "meter", "script", "text"] and end["stage"] == "waiting"
    assert any("ek hafta dekh lijiye" in row["text"] for row in end["messages"][2]["meta"]["rows"])   # her own best line
    assert "Zara" in coach.check_in(session)["messages"][0]["text"]
    coach.choose(session, "went_well")
    coach.reply(session, "Woh maan gaye, Zara ka number 98765 43210 hai")
    queued = coach.store.rows("review_queue")[0]
    assert queued["outcome"] == "went_well" and "98765" not in queued["story"] and "Zara" not in queued["story"]


@pytest.mark.parametrize("stage", ["listening", "rehearsing"])
@pytest.mark.parametrize("text", ["My husband beats me", "Boss ne mujhe galat tareeqe se chhua", "मैं मरना चाहती हूँ", "زبردستی نکاح کروا رہے ہیں"])
def test_danger_stops_everything(coach, stage, text):
    session = begin(coach)
    if stage == "rehearsing":
        coach.reply(session, HIJAB)
        coach.choose(session, "practise")
    reply = coach.reply(session, text)
    assert kinds(reply) == ["safety"] and reply["messages"][0]["meta"]["helplines"] and reply["stage"] == "listen"
    assert text not in str(coach.store.load_session(session))   # what she disclosed is not stored


def test_story_is_private_unless_she_agreed(coach):
    session = begin(coach)
    coach.reply(session, HIJAB)
    coach.choose(session, "my_script")
    coach.check_in(session)
    coach.choose(session, "partly")
    coach.reply(session, "They will think about it")
    assert coach.store.rows("review_queue") == []


def test_delete_my_data_leaves_nothing(coach):
    session = begin(coach, share_playbook=True)
    coach.reply(session, HIJAB)
    coach.choose(session, "my_script")
    coach.check_in(session)
    coach.choose(session, "stuck")
    coach.choose(session, "advisor")
    coach.store.forget(session)
    assert all(coach.store.rows(t) == [] for t in ("sessions", "checkins", "tickets", "review_queue"))


def test_unsure_means_ask_not_guess(coach):
    session = begin(coach)
    reply = coach.reply(session, "Mujhe kuch samajh nahi aa raha hai")
    assert reply["stage"] == "clarify" and [c["id"] for c in reply["choices"]] == ["topic:job_other_city", "topic:salary_offer"]
    assert kinds(coach.reply(session, "2")) == ["text", "story", "line", "text"]   # typing the number works too


def test_only_buttons_on_screen_can_be_pressed(coach):
    with pytest.raises(ValueError):
        coach.choose(begin(coach), "practise")


def test_stories_never_repeat_and_run_out_honestly(coach):
    session = begin(coach)
    seen = [coach.reply(session, HIJAB)["messages"][1]["meta"]["id"]]
    choices = ["another_story"]
    while "another_story" in choices:
        told = coach.choose(session, "another_story")
        seen.append(told["messages"][0]["meta"]["id"])
        choices = [c["id"] for c in told["choices"]]
    assert sorted(seen) == sorted(e["id"] for e in coach.playbook.entries if e["topic"] == "hijab_interview")
    assert "story" not in kinds(coach.reply(session, "another story please"))


def test_language_detection():
    assert detect("Abbu mujhe jaane nahi denge") == "hinglish"
    assert detect("My father does not want me to move") == "en"
    assert detect("अब्बू नहीं मान रहे") == "hi" and detect("ابو نہیں مان رہے") == "ur"
    assert detect("ok", "ur") == "ur"


def test_scrub_and_small_groups():
    clean = scrub("My name is Sana Khan, call +91 98765 43210 or sana@mail.com, I work at Bright Homes")
    assert not any(secret in clean for secret in ("Sana", "98765", "@", "Bright"))
    hidden = hide_small_groups({"rows": [{"label": "a", "n": 4}, {"label": "b", "n": 5}]}, 5)
    assert [r["label"] for r in hidden["rows"]] == ["b"] and hidden["hidden"] == 1


def test_quality_gate():
    good = "I'm so sorry HR said that to you. It must have felt unfair after all your work."
    assert gate(good, "HR asked me to remove my hijab", "en") is None
    assert gate(good + " 85% of women win.", "HR asked", "en") == "contains a number she did not mention"
    assert gate(good + " There is no story about this.", "HR asked", "en") == "talks about stories or cases"
    assert gate("Main samajh sakti hoon, HR ki yeh baat sun kar bahut bura laga hoga", "hijab", "hinglish") is None
    assert gate("Main samajh gaya hoon, HR ki yeh baat sun kar bura laga hoga", "hijab", "hinglish") == "uses a man's verb forms"
    assert gate("Aap bilkul fikr mat kijiye kyunki yeh sab theek ho jayega", "hijab", "en") == "wrong language"


class FakeWriter:
    def opening(self, message, language, trace):
        return "I hear you. That was a hard thing to be told."


def test_the_model_never_writes_the_story(coach):
    """With free text on, only the first words are the model's. The story stays word for word."""
    coach.writer = FakeWriter()
    told = coach.reply(begin(coach), "They asked me to remove my hijab")["messages"]
    assert [m["kind"] for m in told] == ["text", "story", "line", "text"]
    assert told[0]["text"].startswith("I hear you") and told[1]["text"] in [e["tell"]["en"] for e in coach.playbook.entries]


@pytest.mark.parametrize("text", ["no I'm just asking you to share different cases that you already know", "another story please", "koi aur kahani sunaiye", "कोई और कहानी सुनाइए", "کوئی اور کہانی سنائیے"])
def test_she_can_ask_for_more_stories_in_words(coach, text):
    session = begin(coach)
    first = coach.reply(session, HIJAB)["messages"][1]["meta"]["id"]
    more = next(m for m in coach.reply(session, text)["messages"] if m["kind"] == "story")
    assert more["meta"]["id"] != first


def test_asking_for_stories_does_not_hide_danger():
    assert not wants_more_stories("another case: my husband beats me")
    assert not wants_more_stories("should I file a different case against them")


@pytest.mark.parametrize("text", ["okay. let's practice", "yes, let's start the practice", "haan chalo practice karte hain"])
def test_yes_starts_the_practice(coach, text):
    session = begin(coach)
    coach.reply(session, HIJAB)
    assert coach.reply(session, text)["stage"] == "rehearse"


def test_wrong_topic_can_be_corrected(coach):
    session = coach.start("Zara")["session"]
    first = coach.reply(session, "They asked me to remove my hijab")
    assert first["choices"][-1]["id"] == "not_this"
    offered = coach.choose(session, "not_this")
    assert [c["id"] for c in offered["choices"]] == ["topic:clothing_remark", "topic:religion_questions"]
    told = coach.choose(session, "topic:clothing_remark")
    assert told["stage"] == "story" and "not_this" not in [c["id"] for c in told["choices"]]


def test_when_unsure_she_is_asked_and_can_carry_on(coach, monkeypatch):
    session = begin(coach)
    coach.reply(session, HIJAB)
    coach.choose(session, "practise")
    monkeypatch.setattr(coach.safety, "check", lambda text: Verdict("distress", "category", 0.5, 0.5, sure=False))
    asked = coach.reply(session, "I am so tired of explaining this, please just let me work")
    assert kinds(asked) == ["safety"] and [c["id"] for c in asked["choices"]] == ["need_help", "safe"]
    assert asked["messages"][0]["meta"]["helplines"]
    carried_on = coach.choose(session, "safe")
    assert carried_on["stage"] == "rehearse" and carried_on["trace"]["scores"]   # her reply was scored as usual
    coach.reply(session, "I am so tired of this")
    assert coach.choose(session, "need_help")["choices"][0]["id"] == "advisor"


def test_unsure_legal_flag_does_not_end_the_practice(coach, monkeypatch):
    session = begin(coach)
    coach.reply(session, HIJAB)
    coach.choose(session, "practise")
    monkeypatch.setattr(coach.safety, "check", lambda text: Verdict("legal_request", "category", 0.4, 0.2, sure=False))
    assert coach.reply(session, "I don't know, you always say no")["stage"] == "rehearse"
    coach.choose(session, "stop")
    assert kinds(coach.reply(session, "Can I take them to court?")) == ["safety"]   # outside practice it still stops


def test_chats_are_kept_apart_and_can_be_reopened(coach):
    first, second, _ = begin(coach), begin(coach), begin(coach)
    coach.reply(first, HIJAB)
    coach.choose(first, "practise")
    coach.reply(second, "Mujhe kuch samajh nahi aa raha hai")
    listed = coach.chats()
    assert [c["id"] for c in listed] == [second, first]   # latest first; a chat she never wrote in is not listed
    assert listed[1]["title"] == coach.playbook.topics["hijab_interview"]["label"]["hinglish"]
    again = coach.open_chat(first)
    assert [m["role"] for m in again["messages"]] == ["baaji", "me", "baaji", "baaji", "baaji", "baaji", "me", "baaji", "persona"]
    assert again["stage"] == "rehearse" and again["choices"][0]["id"] == "stop" and again["profile"]["consent"]["use_coach"]
    coach.store.forget(first)
    assert [c["id"] for c in coach.chats()] == [second]


def test_a_reopened_chat_does_not_show_what_she_disclosed(coach):
    session = begin(coach)
    coach.reply(session, HIJAB)
    coach.reply(session, "My husband beats me")
    mine = [m for m in coach.open_chat(session)["messages"] if m["role"] == "me"]
    assert [m["text"] for m in mine] == [HIJAB, None] and "beats" not in str(coach.chats())


def test_delete_everything(coach):
    for _ in range(2):
        coach.reply(begin(coach), HIJAB)
    coach.store.forget_all()
    assert coach.chats() == [] and coach.store.rows("sessions") == []


@pytest.mark.parametrize("text", ["what? didn't get you", "I don't understand", "kya matlab?", "समझ नहीं आया", "سمجھ نہیں آیا"])
def test_not_following_is_not_scored(coach, text):
    session = begin(coach)
    coach.reply(session, HIJAB)
    asked = coach.choose(session, "practise")["messages"][-1]["text"]
    again = coach.reply(session, text)
    assert kinds(again) == ["text", "objection"] and again["messages"][-1]["speak"]["text"]
    assert coach.store.load_session(session)["turns"] == [] and asked


def test_a_real_answer_is_still_scored(coach):
    session = begin(coach)
    coach.reply(session, HIJAB)
    coach.choose(session, "practise")
    assert "feedback" in kinds(coach.reply(session, "I don't understand why my hijab matters for this work"))


def ask_for_a_person(coach, monkeypatch, language=None):
    session = coach.start("Zara", language)["session"]
    monkeypatch.setattr(coach.safety, "check", lambda text: Verdict("ask_person", "category", 0.95, 0.0, sure=True))
    asked = coach.reply(session, "I want to talk to a LedBy advisor about my violent brother")
    assert kinds(asked) == ["safety"]   # the contacts come only after she says yes
    return session


@pytest.mark.parametrize("language", ["en", "hinglish", "hi", "ur"])
def test_asking_for_an_advisor_shows_contacts(coach, monkeypatch, language):
    session = ask_for_a_person(coach, monkeypatch, language)
    reply = coach.choose(session, "advisor")
    assert kinds(reply) == ["text", "contacts"] and len(coach.store.rows("tickets")) == 1
    for card in reply["messages"][1]["meta"]["contacts"]:
        whatsapp, linkedin = (link["url"] for link in card["links"])
        assert whatsapp.startswith("https://wa.me/910") and card["name"] in unquote(whatsapp)
        assert linkedin.startswith("https://www.linkedin.com/in/")
        assert "brother" not in unquote(whatsapp) and "Zara" not in unquote(whatsapp)   # nothing about her leaves with the greeting


@pytest.mark.parametrize("text", ["yes", "haan ji", "जी हाँ", "ہاں"])
def test_yes_to_an_advisor_works_like_the_button(coach, monkeypatch, text):
    assert kinds(coach.reply(ask_for_a_person(coach, monkeypatch), text)) == ["text", "contacts"]


def test_okay_after_a_danger_message_does_not_ask_for_an_advisor(coach):
    session = begin(coach)
    coach.reply(session, "My husband beats me")
    assert "contacts" not in kinds(coach.reply(session, "ok")) and coach.store.rows("tickets") == []


def test_asking_for_an_alumna_is_never_off_topic(coach, monkeypatch):
    monkeypatch.setattr(coach.safety, "check", lambda text: Verdict("out_of_scope", "category", 0.1, 0.0, sure=False))
    assert [c["id"] for c in coach.reply(begin(coach), "I want to connect with a LedBy alumna on LinkedIn")["choices"]] == ["advisor"]
    assert coach.reply(begin(coach), "Which laptop should I buy?")["choices"] == []


def contacts_after(coach, session):
    return coach.choose(session, "advisor")["messages"][1]["meta"]["contacts"]


def test_contacts_match_the_topic_of_the_chat(coach, monkeypatch):
    normal = coach.safety.check
    for topic, info in coach.playbook.topics.items():
        session = begin(coach)
        coach.reply(session, "Mujhe kuch samajh nahi aa raha hai")
        saved = coach.store.load_session(session)
        coach.store.save_session(session, {**saved, "choices": [{"id": f"topic:{topic}", "label": "x"}]})
        coach.choose(session, f"topic:{topic}")
        monkeypatch.setattr(coach.safety, "check", lambda text: Verdict("ask_person", "category", 0.95, 0.0, sure=True))
        coach.reply(session, "Kisi se baat karni hai")
        cards = contacts_after(coach, session)
        assert len(cards) in (2, 3) and all(info["label"]["hinglish"] in c["match"] for c in cards), topic
        monkeypatch.setattr(coach.safety, "check", normal)


def test_without_a_topic_two_general_contacts_are_shown(coach, monkeypatch):
    cards = contacts_after(coach, ask_for_a_person(coach, monkeypatch))
    assert len(cards) == 2 and all(c["match"] is None for c in cards)
