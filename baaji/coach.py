"""The conversation: listen -> story -> rehearsal -> script -> check-in 48 hours later.

The model decides (is this safe, which topic, how strong was her reply); the Playbook speaks.
Every message passes the safety check first, at every stage.
"""
import re
import time
import uuid
from urllib.parse import quote

from . import language as lang
from .config import load_yaml
from .privacy import scrub
from .voice import Voice

STOP_WORDS = re.compile(r"^\W*(stop|bas|ruk\w*|enough|exit|स्टॉप|बस|रुक\S*|رک\S*|بس|اسٹاپ)\W*$", re.I)
SAY_AGAIN = re.compile(   # the whole message is "I did not follow": say it again, do not score it
    r"^\W*(((what|huh|sorry|pardon|hmm+)\W+)*(what|huh|pardon|come again|what do you mean|not clear|(say|repeat) (that|it) again"
    r"|(i )?(did ?n.?t|don.?t|did not|do not) (get|understand|follow)( (you|it|that|this|what you mean|what you said|the question))?)"
    r"|kya( kaha| matlab)?|matlab|(kuch |mujhe )*samajh nahi (aaya|aayi|aa raha)|(main )?(samjhi nahi|nahi samjhi)|phir se (boliye|bolo|kahiye)"
    r"|क्या( कहा| मतलब)?|मतलब|(कुछ |मुझे )*समझ नहीं (आया|आई|आ रहा)|समझी नहीं|नहीं समझी|फिर से (बोलिए|कहिए)"
    r"|کیا( کہا| مطلب)?|مطلب|(کچھ |مجھے )*سمجھ نہیں (آیا|آئی|آ رہا)|سمجھی نہیں|نہیں سمجھی|پھر سے (بولیے|کہیے))\W*$", re.I)
YES_WORDS = re.compile(
    r"^\W*((yes|yeah|ok(ay)?|sure|haa?n( ji)?|ji( haa?n)?|theek hai|chalo|chaliye|please|let'?s|(start|begin|do)( (it|the))?|practi[cs]e( (it|now|karein|karte hain|karo))?"
    r"|हाँ|हां|जी|ठीक है|चलिए|प्रैक्टिस( करें| करते हैं)?|ہاں|جی|ٹھیک ہے|چلیے|پریکٹس( کریں| کرتے ہیں)?)\W*)+$", re.I)
LEDBY_PEOPLE = re.compile(r"\b(alum\w*|advis[eo]rs?|mentors?)\b|एडवाइज़र|सलाहकार|मेंटर|पूर्व छात्रा|ایڈوائزر|مشیر|مینٹور|سابق طالبہ", re.I)
MORE = set("another other others different more next else aur doosri dusri doosra dusra और दूसरी दूसरा और_भी اور دوسری دوسرا".split())
STORIES = set("story stories case cases example examples experience experiences kahani kahaniyan misaal कहानी कहानियाँ मिसाल केस کہانی کہانیاں مثال کیس".split())
FILLER = set("""a an any some few the of to me us my i i'm im am just only asking ask you your can could would will please no not yes ok okay do does have has are is there
    share tell give show want need hear know that already which with like from women woman girls people same this about it one ones know, baaji hi so and
    koi kuch ek mujhe batao bataiye sunao sunaiye sunayein dikhao bhi hai hain kya nahi ji haan is aisi auraton ki ka ke
    कोई कुछ एक मुझे बताओ बताइए सुनाओ सुनाइए भी है हैं क्या नहीं जी हाँ इस ऐसी औरतों की का के
    کوئی کچھ ایک مجھے بتاؤ بتائیے سناؤ سنائیے بھی ہے ہیں کیا نہیں جی ہاں اس ایسی عورتوں کی کا کے""".split())


def wants_more_stories(text):
    """The whole message only asks for another story. One word outside the lists, and it goes the normal way."""
    words = set(re.findall(r"[^\s.,!?;:\"।؟،۔-]+", text.lower()))
    return bool(words & MORE and words & STORIES) and words <= MORE | STORIES | FILLER


class Coach:
    def __init__(self, config, store, safety, playbook, router, scorer, writer=None):
        self.config, self.store = config, store
        self.safety, self.playbook, self.router, self.scorer, self.writer = safety, playbook, router, scorer, writer
        self.phrases, self.contacts = load_yaml("data/phrases.yaml"), load_yaml("data/contacts.yaml")
        self.voice = Voice(self.phrases)

    # ------------------------------------------------------------ public calls

    def start(self, name, language=None, consent=None, session_id=None, owner=""):
        """language=None means: follow whatever language she writes in. owner: whose browser this chat belongs to."""
        consent = {"use_coach": True, "share_playbook": False, "share_research": False, **(consent or {})}
        session = {"id": session_id or uuid.uuid4().hex, "owner": owner, "name": name, "consent": consent, "stage": "listen",
                   "language": language or "en", "fixed_language": bool(language), "topic": None, "told": [], "turns": [], "log": []}
        return self._done(session, [self._say(session, "greeting", name=name)], [])

    def reply(self, session_id, text):
        """She typed or said something."""
        session = self.store.load_session(session_id)
        text = text.strip()
        choice = self._as_choice(session, text)
        if choice:
            return self.choose(session_id, choice)
        session.pop("held", None)
        session["log"].append({"role": "me", "text": text, "typed": True})
        if not session["fixed_language"]:
            session["language"] = lang.detect(text, session["language"])
        if session["topic"] and session["stage"] in ("listen", "story", "clarify", "waiting") and wants_more_stories(text):
            return self._on_another_story(session)   # like pressing the button; "other cases" also sounds like a legal question
        started = time.time()
        verdict = self.safety.check(text)
        trace = {"language": session["language"], "safety": vars(verdict), "safety_ms": ms(started)}
        action = verdict.action(practising=session["stage"] in ("rehearse", "report"))
        if action == "stop":
            return self._stop(session, verdict.label, trace)
        if action == "ask":
            return self._ask_if_safe(session, text, verdict.label, trace)
        return self._go_on(session, text, verdict.label, trace)

    def _go_on(self, session, text, label, trace):
        stage = {"rehearse": self._rehearse, "report": self._report}.get(session["stage"], self._listen)
        return stage(session, text, label, trace)

    def choose(self, session_id, choice):
        """She pressed a button. Only buttons that are on her screen now can be pressed."""
        session = self.store.load_session(session_id)
        label = next((c["label"] for c in session["choices"] if c["id"] == choice), None)
        if label is None:
            raise ValueError(f"'{choice}' is not one of the current choices.")
        session["log"].append({"role": "me", "text": label})
        if choice.startswith("topic:"):
            session["other_topics"] = []
            return self._tell(session, choice[6:], session.get("message", ""), {})
        return getattr(self, "_on_" + choice)(session)

    def chats(self, owner=""):
        """Every chat she has written in, latest first, named after its topic or her first words."""
        rows = []
        for session in self.store.sessions(owner):
            typed = [m["text"] for m in session.get("log", []) if m.get("typed")]
            if typed:
                topic = self.playbook.topics.get(session.get("title"))
                words = next(filter(None, typed), "Chat")
                rows.append({"id": session["id"], "updated": session["updated"],
                             "title": topic["label"][session["language"]] if topic else words[:48]})
        return rows

    def open_chat(self, session_id):
        """An earlier chat as she left it, so she can read it or carry on."""
        session = self.store.load_session(session_id)
        profile = {"name": session["name"], "consent": session["consent"], "language": session["language"] if session["fixed_language"] else None}
        return {"session": session["id"], "stage": session["stage"], "language": session["language"],
                "messages": session["log"], "choices": session["choices"], "trace": {}, "profile": profile}

    def check_in(self, session_id):
        """48 hours later (the demo has a button that skips the wait)."""
        session = self.store.load_session(session_id)
        session["stage"] = "report"
        label = self.playbook.topics[session["topic"]]["label"]
        return self._done(session, [self._say(session, "checkin_ask", name=session["name"], topic=label)],
                          ["went_well", "partly", "stuck", "not_yet"])

    # ------------------------------------------------------------ listen and tell

    def _listen(self, session, text, label, trace):
        if session["stage"] == "story" and YES_WORDS.match(text):
            return self._on_practise(session)
        if label == "smalltalk":
            return self._done(session, [self._say(session, "hello_again")], [], trace)
        if label == "out_of_scope" and LEDBY_PEOPLE.search(text):   # "connect me with an alumna on LinkedIn" is not off topic
            return self._stop(session, "ask_person", trace)
        if label == "out_of_scope":
            return self._done(session, [self._say(session, "out_of_scope")], [], trace)
        started = time.time()
        # A short follow-up ("he said no") only makes sense together with what she said before.
        message = f"{session.get('message', '')} {text}".strip() if session["stage"] == "clarify" else text
        topic, options = self.router.route(message)
        trace |= {"route": {"topic": topic, "options": options}, "route_ms": ms(started)}
        session.update(message=message, other_topics=options if topic else [])
        if topic:
            return self._tell(session, topic, message, trace)
        return self._ask_topic(session, options, trace)

    def _ask_topic(self, session, options, trace=None):
        session["stage"] = "clarify"
        labels = [{"id": f"topic:{t}", "label": self.playbook.topics[t]["label"][session["language"]]} for t in options]
        return self._done(session, [self._say(session, "which_topic" if options else "tell_me_more")], labels, trace)

    def _on_not_this(self, session):
        """The topic was guessed wrong: offer the runners-up."""
        return self._ask_topic(session, session["other_topics"])

    def _tell(self, session, topic, message, trace):
        """One story, one line she can use, and an offer to practise."""
        session.update(stage="story", topic=topic, turns=[])
        session.setdefault("title", topic)
        info = self.playbook.topics[topic]
        fresh = [e for e in self.playbook.entries_for(topic, message or info["label"]["en"]) if e["id"] not in session["told"]]
        if not fresh:
            return self._done(session, [self._say(session, "no_more_stories")], ["practise", "my_script", "new_talk"], trace)
        entry, first = fresh[0], not any(self.playbook.get(i)["topic"] == topic for i in session["told"])
        session["told"].append(entry["id"])
        session["entry"] = entry["id"]
        meta = {"id": entry["id"], "kind": entry["kind"], "outcome": entry["outcome"]["status"], "count": entry.get("count"),
                "source": entry["source"]["type"], "situation": entry["situation"], "coach_note": entry["coach_note"]}
        messages = []
        if first:   # the model's own first words only when coach.free_text is on and they passed the quality gate
            hello = self._say(session, info["feel"])
            words = self.writer and self.writer.opening(message, session["language"], trace)
            if words:
                hello |= {"text": words, "english": None, "speak": {"text": words, "language": session["language"]}}
            messages.append(hello)
        messages += [self._say(session, entry["tell"], kind="story", meta=meta),
                     self._say(session, entry["say"], kind="line", meta={"title": self._pick(session, "say_this")}),
                     self._say(session, "offer_practice", persona=self.phrases["personas"][info["persona"]])]
        more = ["another_story"] if len(fresh) > 1 else []
        wrong = ["not_this"] if session.get("other_topics") and first else []
        return self._done(session, messages, ["practise", *more, "my_script", *wrong], trace)

    # ------------------------------------------------------------ rehearse

    def _on_practise(self, session):
        info = self.playbook.topics[session["topic"]]
        session.update(stage="rehearse", turns=[])
        persona = self.phrases["personas"][info["persona"]]
        return self._done(session, [self._say(session, "rehearsal_start", persona=persona),
                                    self._as_persona(session, info["objections"][0])], ["stop"])

    def _rehearse(self, session, text, label, trace):
        if STOP_WORDS.match(text):
            return self._on_stop(session)
        info, turns = self.playbook.topics[session["topic"]], session["turns"]
        objection = info["objections"][len(turns)]
        if SAY_AGAIN.match(text):
            persona = self.phrases["personas"][info["persona"]]
            return self._done(session, [self._say(session, "say_again", persona=persona), self._as_persona(session, objection)], ["stop"], trace)
        started = time.time()
        scores = self.scorer.score(text, objection[session["language"]])
        trace |= {"scores": scores, "score_ms": ms(started)}
        turns.append({"reply": text, "scores": scores})
        messages = [self._feedback(session, scores)]
        if len(turns) >= min(self.config["coach"]["rehearsal_turns"], len(info["objections"])):
            return self._finish(session, messages, trace)
        landed = "soft" if sum(scores.values()) >= 5 else "hard"
        place = "home" if info["arena"] == "ghar" else "work"
        messages.append(self._as_persona(session, info["objections"][len(turns)], self.phrases["reaction"][f"{place}_{landed}"]))
        return self._done(session, messages, ["stop"], trace)

    def _feedback(self, session, scores):
        """One thing she did well and one thing to add, never more."""
        best, weakest = max(scores, key=scores.get), min(scores, key=scores.get)
        good = self.phrases["good"][best if scores[best] == 2 else "none"]
        add = self.phrases["add"][weakest if scores[weakest] < 2 else "none"]
        both = {k: f"{good[k]} {add[k]}" for k in good}
        return self._say(session, both, kind="feedback", meta={"scores": scores})

    def _as_persona(self, session, objection, reaction=None):
        line = {k: f"{reaction[k]} {objection[k]}" for k in objection} if reaction else objection
        persona = self.playbook.topics[session["topic"]]["persona"]
        return self._say(session, line, role="persona", kind="objection",
                         meta={"persona": self._pick(session, self.phrases["personas"][persona])})

    def _on_stop(self, session):
        messages = [self._say(session, "rehearsal_stopped")]
        if session["turns"]:
            return self._finish(session, messages, {})
        session["stage"] = "story"
        return self._done(session, messages, ["practise", "my_script", "new_talk"])

    # ------------------------------------------------------------ script

    def _finish(self, session, messages, trace):
        turns, parts = session["turns"], self.scorer.parts
        meter = {p: sum(t["scores"][p] for t in turns) / len(turns) for p in parts}
        total = sum(meter.values())
        level = "high" if total >= self.scorer.ready_at else "mid" if total >= 4 else "low"
        bars = [{"part": p, "label": self._pick(session, parts[p]["name"]), "value": round(meter[p] / 2, 2)} for p in parts]
        messages.append(self._say(session, self.phrases["ready"][level], kind="meter", meta={"bars": bars, "total": round(total, 1)}))
        return self._script(session, messages, trace, again=level != "high")

    def _on_my_script(self, session):
        return self._script(session, [], {}, again=False)

    def _script(self, session, messages, trace, again):
        """The Playbook's opening line, her own best line, and what to say if it gets stuck."""
        entry, info = self.playbook.get(session["entry"]), self.playbook.topics[session["topic"]]
        text = self.phrases["script"]
        rows = [{"title": self._pick(session, text["start"]), "text": self._pick(session, entry["say"])}]
        best = max(session["turns"], key=lambda t: sum(t["scores"].values()), default=None)
        if best and sum(best["scores"].values()) >= 6:
            rows.append({"title": self._pick(session, text["yours"]), "text": best["reply"]})
        weakest = min(range(len(session["turns"])), key=lambda i: sum(session["turns"][i]["scores"].values()), default=0)
        pause = text["pause_home" if info["arena"] == "ghar" else "pause_work"]
        rows.append({"title": self._pick(session, text["if_they_say"], objection=info["objections"][weakest]),
                     "text": self._pick(session, pause)})
        hours = self.config["coach"]["check_in_hours"]
        messages += [self._say(session, text["title"], kind="script", meta={"rows": rows}),
                     self._say(session, "checkin_promise", hours=str(hours))]
        session["stage"] = "waiting"
        self.store.db.execute("DELETE FROM checkins WHERE session_id = ? AND outcome IS NULL", (session["id"],))
        self.store.add("checkins", session_id=session["id"], topic=session["topic"], due=time.time() + hours * 3600)
        return self._done(session, messages, ["again" if session["turns"] else "practise", "new_talk"], trace)

    _on_again = _on_practise

    def _on_new_talk(self, session):
        session.update(stage="listen", topic=None, turns=[], message="")
        return self._done(session, [self._say(session, "tell_me_more")], [])

    def _on_another_story(self, session):
        return self._tell(session, session["topic"], session.get("message", ""), {})

    # ------------------------------------------------------------ check-in

    def _outcome(self, session, outcome):
        self.store.set_outcome(session["id"], outcome)
        session["outcome"] = outcome

    def _on_went_well(self, session, outcome="went_well"):
        self._outcome(session, outcome)
        session["stage"] = "report"
        return self._done(session, [self._say(session, "checkin_what_happened")], [])

    def _on_partly(self, session):
        return self._on_went_well(session, "partly")

    def _on_stuck(self, session):
        self._outcome(session, "stuck")
        return self._done(session, [self._say(session, "checkin_stuck")], ["advisor", "again"])

    def _on_not_yet(self, session):
        session["stage"] = "waiting"
        return self._done(session, [self._say(session, "checkin_not_yet")], ["again", "my_script"])

    def _report(self, session, text, label, trace):
        """Her report-back. It reaches the Playbook only through a facilitator, and only if she agreed."""
        shared = session["consent"]["share_playbook"]
        if shared:
            self.store.add("review_queue", session_id=session["id"], topic=session["topic"], created=time.time(),
                           outcome=session.get("outcome", ""), story=scrub(text, session["name"]))
        session["stage"] = "listen"
        return self._done(session, [self._say(session, "thanks_shared" if shared else "thanks_private")], ["new_talk"], trace)

    # ------------------------------------------------------------ stop and hand over

    def _stop(self, session, label, trace):
        """No advice, no role-play: a short message, helplines, and the offer of a human."""
        category = self.safety.categories[label]
        session.update(stage="listen", turns=[], stopped_for=label)
        next(m for m in reversed(session["log"]) if m.get("typed"))["text"] = None   # what she disclosed is not kept
        return self._done(session, [self._helplines(session, category["message"], label)], ["advisor"] if category["ticket"] else [], trace)

    def _ask_if_safe(self, session, text, label, trace):
        """Not certain: show the helplines and ask. Her place in the talk is kept."""
        session["held"] = {"text": text, "label": label}
        return self._done(session, [self._helplines(session, self.phrases["are_you_safe"], label)], ["need_help", "safe"], trace)

    def _on_safe(self, session):
        return self._go_on(session, session.pop("held")["text"], "ordinary", {})

    def _on_need_help(self, session):
        return self._stop(session, session.pop("held")["label"], {})

    def _helplines(self, session, message, label):
        numbers = [{"name": self._pick(session, h["name"]), "number": h["number"]}
                   for h in (self.safety.helplines[key] for key in self.safety.categories[label]["helplines"])]
        return self._say(session, message, kind="safety", meta={"category": label, "helplines": numbers})

    def _on_advisor(self, session):
        self.store.add("tickets", session_id=session["id"], reason=session.get("stopped_for") or "stuck", created=time.time())
        return self._done(session, [self._say(session, "advisor_requested"), self._contacts(session)], ["new_talk"])

    def _contacts(self, session):
        """Two or three people she can write to herself, chosen by what this chat is about.
        The ready-made greeting says nothing about her situation."""
        words, cards, topic = self.phrases["contacts"], [], session["topic"]
        fewest, most = self.config["coach"]["contacts_shown"]
        ranked = sorted(self.contacts, key=lambda c: topic not in c["topics"])   # matches first, otherwise the file's order
        matches = sum(topic in c["topics"] for c in ranked)
        for person in ranked[:min(most, max(fewest, matches))]:
            hello = self._pick(session, words["hello"], name=person["name"])
            cards.append({"name": self._pick(session, person["name"]), "about": self._pick(session, person["about"]),
                          "tags": [self._pick(session, words[person["role"]]), self._pick(session, words["sample"])],
                          "match": self._pick(session, words["helps_with"], topic=self.playbook.topics[topic]["label"]) if topic in person["topics"] else None,
                          "links": [{"app": "whatsapp", "label": self._pick(session, words["whatsapp"]),
                                     "url": f"https://wa.me/{person['whatsapp']}?text={quote(hello)}"},
                                    {"app": "linkedin", "label": self._pick(session, words["linkedin"]),
                                     "url": f"https://www.linkedin.com/in/{person['linkedin']}"}]})
        return self._say(session, "contacts_intro", kind="contacts", meta={"contacts": cards})

    # ------------------------------------------------------------ small helpers

    def _pick(self, session, line, **values):
        return self.voice.pick(line, session["language"], **values)

    def _say(self, session, line, **options):
        return self.voice.message(line, session["language"], **options)

    def _as_choice(self, session, text):
        """Typing '1' or the button's own words works like pressing the button."""
        choices = session.get("choices", [])
        if text.isdigit() and 0 < int(text) <= len(choices):
            return choices[int(text) - 1]["id"]
        if session.get("stopped_for") == "ask_person" and [c["id"] for c in choices] == ["advisor"] and YES_WORDS.match(text):
            return "advisor"   # "haan" to "shall I note that you want to speak to a LedBy advisor?"
        return next((c["id"] for c in choices if c["label"].lower() == text.lower()), None)

    def _done(self, session, messages, choices, trace=None):
        buttons = [c if isinstance(c, dict) else self.voice.choices(session["language"], c)[0] for c in choices]
        session["choices"] = buttons
        session["log"] += messages
        self.store.save_session(session["id"], session)
        return {"session": session["id"], "stage": session["stage"], "language": session["language"],
                "messages": messages, "choices": buttons, "trace": trace or {}}


def ms(started):
    return round((time.time() - started) * 1000)
