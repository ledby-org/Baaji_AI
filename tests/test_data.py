"""The data files are edited by people, so check them the way the app will read them."""
import re

from baaji.config import LANGUAGES, load_yaml

PLAYBOOK, TOPICS = load_yaml("data/playbook.yaml"), load_yaml("data/topics.yaml")
SAFETY, PHRASES = load_yaml("data/safety.yaml"), load_yaml("data/phrases.yaml")
CONTACTS = load_yaml("data/contacts.yaml")


def lines(node, path=""):
    """Every {en, hinglish, hi, ur} dict in a data file."""
    if isinstance(node, dict) and "en" in node:
        yield path, node
    elif isinstance(node, dict):
        for key, value in node.items():
            yield from lines(value, f"{path}/{key}")
    elif isinstance(node, list):
        for i, value in enumerate(node):
            yield from lines(value, f"{path}[{i}]")


def test_every_line_exists_in_all_languages_with_the_same_placeholders():
    for name, data in [("playbook", PLAYBOOK), ("topics", TOPICS), ("safety", SAFETY), ("phrases", PHRASES), ("contacts", CONTACTS)]:
        for path, line in lines(data, name):
            assert set(line) == set(LANGUAGES), path
            holes = {language: set(re.findall(r"\{\w+\}", text)) for language, text in line.items()}
            assert len(set(map(frozenset, holes.values()))) == 1, path


def test_scripts_are_right():
    for path, line in [*lines(PLAYBOOK, "playbook"), *lines(TOPICS, "topics"), *lines(PHRASES, "phrases"), *lines(CONTACTS, "contacts")]:
        assert re.search(r"[\u0900-\u097F]", line["hi"]), path
        assert re.search(r"[\u0600-\u06FF]", line["ur"]) and not re.search(r"[\u0900-\u097F]", line["ur"]), path
        assert not re.search(r"[\u0600-\u06FF\u0900-\u097F]", line["hinglish"] + line["en"]), path


def test_every_topic_can_be_coached():
    for key, topic in TOPICS.items():
        assert any(e["topic"] == key for e in PLAYBOOK), key
        assert len(topic["objections"]) == 3 and topic["persona"] in PHRASES["personas"]


def test_playbook_is_honest_about_its_sources():
    for entry in PLAYBOOK:
        assert entry["source"]["type"] and entry["outcome"]["status"], entry["id"]
        assert entry["kind"] != "theme" or entry["count"] >= 5, entry["id"]
        assert entry["kind"] != "technique" or "don't have a LedBy story" in entry["tell"]["en"] or "don't have a story" in entry["tell"]["en"] \
            or "not one woman's story" in entry["tell"]["en"], entry["id"]


def test_every_story_is_introduced():
    """She should know who the story is about, and that the name is not real."""
    for entry in PLAYBOOK:
        if entry["kind"] == "story":
            told = entry["tell"]
            composite = "may be a composite" in entry["source"].get("note", "")
            assert "LedBy" in told["en"][:140], entry["id"]
            assert ("We'll call her" if composite else "name changed") in told["en"], entry["id"]
            assert composite or ("naam badla" in told["hinglish"] and "नाम बदला" in told["hi"] and "نام بدلا" in told["ur"]), entry["id"]


def test_playbook_has_no_contact_details():
    text = str(PLAYBOOK)
    assert not re.search(r"\d{10}|[\w.]+@[\w.]+\.\w+", text)


def test_theme_counts_match_the_coding_file():
    coding = load_yaml("data/theme_coding.yaml")
    for entry in PLAYBOOK:
        if entry["kind"] == "theme":
            assert entry["count"] == len(set(coding[entry.get("coding", entry["topic"])]["rows"])), entry["id"]


def test_the_two_demo_topics_have_many_cases():
    """A tester was told "there is no story" for these two. Real stories come first, and there are several."""
    for topic in ("hijab_interview", "job_other_city"):
        kinds = [e["kind"] for e in PLAYBOOK if e["topic"] == topic]
        assert kinds.count("story") >= 4 and kinds.count("theme") >= 4, topic


def test_sample_contacts_cannot_reach_anyone():
    """No Indian mobile number starts with 0, so a greeting sent to one of these goes nowhere."""
    assert {c["role"] for c in CONTACTS} == {"advisor", "alumna"}
    for contact in CONTACTS:
        assert re.fullmatch(r"910\d{9}", contact["whatsapp"]) and contact["linkedin"].startswith("baaji-demo-sample-"), contact["id"]


def test_every_topic_has_two_or_three_contacts():
    for topic in TOPICS:
        roles = [c["role"] for c in CONTACTS if topic in c["topics"]]
        assert len(roles) in (2, 3) and set(roles) == {"advisor", "alumna"}, topic
    assert all(set(c["topics"]) <= set(TOPICS) for c in CONTACTS)
    assert {c["role"] for c in CONTACTS[:2]} == {"advisor", "alumna"}   # shown when the chat has no topic yet
    assert len({c["whatsapp"] for c in CONTACTS}) == len({c["linkedin"] for c in CONTACTS}) == len(CONTACTS)
