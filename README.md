# Baaji AI: local prototype

A big sister to call the night before a hard talk about work. Baaji tells a woman what another woman said in the same place, lets her practise with "Abbu", "HR" or "your manager", scores her replies, gives her a script, and asks two days later how it went. Text and voice, in English, Hinglish, Hindi and Urdu. Everything runs on one Mac.

This is a demo, not a product. Nothing here has been checked by a LedBy facilitator yet.

## Run it

The first time, on a Mac with Apple silicon and [Homebrew](https://brew.sh):

```bash
make setup     # tools, Poetry, Python packages, models (about 6.5 GB), then a check
```

After that:

```bash
make run
```

Open http://127.0.0.1:8000 for the chat and http://127.0.0.1:8000/index for the Index. Ctrl+C stops the app and the models it started. It needs about 8 GB of free memory once you use the microphone.

`make setup` skips whatever is already there, so it is safe to run again. Its steps also work one by one:

| Command | What it does |
|---|---|
| `make system` | Installs Python 3.11, `llama.cpp`, `ffmpeg` and `git-lfs` with Homebrew, if missing |
| `make poetry` | Installs Poetry, if missing |
| `make deps` | Installs the packages in `pyproject.toml` into Poetry's own environment |
| `make lfs` | Fetches the evaluation results from Git LFS |
| `make models` | Downloads Qwen3.5-4B, multilingual-e5-small and Whisper large-v3 into the Hugging Face cache |
| `make doctor` | Says what is installed and what is missing |

`make help` lists the rest. Every command also reads a `.env` file if there is one, for example with `HF_TOKEN=...` for faster model downloads. Git ignores that file. **If you already have an environment with these packages**, activate it: every command then uses it, and nothing is installed. On Linux, install the tools yourself and set `speech.asr.device` in `config.yaml`; Baaji cannot read aloud there, because her voice is the Mac's.

### Let other people open it

```bash
make share
```

This prints a public `https://....trycloudflare.com` address that works on any phone or laptop. Requests travel through Cloudflare to this Mac, which does all the work. It needs `cloudflared` (`brew install cloudflared`), but no account and no router change.

- **The address changes at every start**, and works only while the command runs, the lid is open and the Mac is online.
- **Anyone with the address can use it.** There is no password. Each browser sees only its own chats, through a cookie.
- **One request at a time.** If several people write together, they wait in line.
- The Open WebUI adapter and the API docs are switched off while sharing.
- Read the safety limits below first. Share it with testers, not with women who need real help.

### Host it, so that this Mac can stay off

**https://ledby--baaji.ap-south.modal.run**

```bash
make deploy        # start it, or put the current code online
make deploy-stop   # take it offline; make deploy brings it back at the same address
```

It runs in India on Modal, wakes up when someone opens it, and costs nothing while nobody does. There is no need to stop it between visits. Setup, cost, privacy and other hosts: [deploy/README.md](deploy/README.md). The safety limits below apply there too.

## How Baaji works

**The model decides, the Playbook speaks.** Small Qwen models write poor Hindi and Urdu and invent stories. So the model only makes choices: is this safe, which conversation is it, how strong was her reply. Every story, objection, piece of feedback and script was written in advance, in four languages. The one thing the model may write is Baaji's opening line, and only in English.

![System diagram: every message goes through a safety check, topic matching, the Playbook, practice with scoring, a script and a check-in](docs/how-baaji-works.svg)

### What happens to a message

| Step | What decides | What she sees |
|---|---|---|
| Voice, if she records | Whisper turns it into text | Her words in the text box, to correct before sending |
| 1. Safety, on every typed message | **Qwen3.5-4B** answers two questions: which category is this, and is she in danger? Clear phrases such as "hits me" lower the bar | Danger: the talk ends with helplines. Not certain: "are you safe?" with helplines. Safe: nothing |
| 2. Topic | **Qwen3.5-4B** picks one of 17 conversations | If it is under 50% sure, Baaji asks her to choose from the closest ones |
| 3. Story | Code: real stories first, then interview themes, then methods. Within each, the closest in meaning | One line of understanding, one story, and one line she can say. **Another story** gives the next closest |
| 4. Practice, three turns | **Qwen3.5-4B** scores each reply 0, 1 or 2 on five parts | "Abbu", HR or a manager objects. After each reply: one thing she did well, one to add |
| 5. Script | Code: averages her scores and picks her strongest reply | Readiness bars and a short script |
| 6. Check-in after 48 hours | Code | "How did it go?" If she agreed to share, names and numbers are removed and a LedBy facilitator reads it first |

### When she asks for a person

If she asks for a LedBy advisor or alumna, or says she is still stuck at the check-in, Baaji offers **Talk to a LedBy advisor**. Pressing it, or answering "yes" when she asked for a person, does two things:

1. The request is saved on this computer for a facilitator (`make review`).
2. Two or three contacts appear, at least one advisor and one alumna, **chosen by the topic of the chat**. After a talk about a job in another city she sees Lubna, who advises on family talks, and Nausheen, who moved away herself. If the chat has no topic yet, she sees one general advisor and one alumna. **Say hi on WhatsApp** opens WhatsApp with a short greeting ready to send. **Connect on LinkedIn** opens a profile address. The greeting never mentions what she told Baaji.

**The contacts are samples.** The people, numbers and profiles in `data/contacts.yaml` are invented, and every card says so. WhatsApp and LinkedIn open, but nobody is behind the links. This is the only place in Baaji where contacts are shown. They are never the women in the stories, whose names were changed to protect them.

### How a message finds its way (routing)

1. **By stage.** Each chat is always in one stage: listening, asking her to clarify, telling a story, practising, waiting for the check-in, or hearing how it went. A button does one fixed thing. A typed message goes to the stage she is in, after the safety check.
2. **By topic.** A small sentence model (e5-small) finds the 10 most similar of 76 example messages. Qwen sees those, the 17 topics and "none of these", and answers with one letter. The app reads how probable each letter was. At 50% or more, it goes ahead. Below that, it asks.
3. **By closeness.** Inside the topic, e5-small ranks the stories. A story is never told twice in one chat.

The limits are in `config.yaml`. Press **How Baaji decided** in the chat to see each decision with its probability.

### Models

Nothing is trained or fine-tuned. Everything runs on this computer.

| Model | Job |
|---|---|
| Qwen3.5-4B, 4-bit, in llama.cpp | Safety, topic, scoring |
| multilingual-e5-small | Finds similar examples and stories |
| Whisper large-v3 | Voice to text. It hears mixed Hindi and English better than large-v3-turbo, which is lighter and faster |
| macOS voices: Samantha (American English), Lekha (Hindi) | Text to voice. Hinglish and Urdu are read from their Hindi version |
| Qwen3Guard 0.6B | Extra safety check, switched off because it caught nothing more |

### Datasets

| File | What is in it | Where it comes from |
|---|---|---|
| `data/playbook.yaml` | 38 entries: 17 stories, 14 interview themes, 7 methods. *Hijab in an interview* and *A job in another city* have 9 each | LedBy's documents, see `data/SOURCES.md`. Names in the stories are made up |
| `data/topics.yaml` | 17 topics, 68 example messages, 51 objections | Written for the prototype |
| `data/safety_examples.yaml` | 537 labelled messages | Written by an AI model |
| `data/reply_examples.yaml` | 45 scored practice replies | Written by an AI model |
| `data/safety.yaml`, `phrases.yaml`, `rubric.yaml` | Helplines, Baaji's own sentences, the two rubrics | Written for the prototype |
| `data/contacts.yaml` | 7 sample LedBy advisors and alumnae, each with the topics she can help with | Invented. Replace them with people who agreed to be contacted |
| `data/index_sources.json` | Counts for the Index | LedBy's interview sheet, reflections and hiring study |
| `evals/sets/` | 42 conversations, 80 replies, 380 safety messages | Written by an AI model. Used only for testing |
| `data/local/baaji.db` | Her chats, check-ins and advisor requests | Made while the app runs. Stored only on this computer |

### What is hardcoded

| Hardcoded: written in advance | Not hardcoded: worked out each time |
|---|---|
| Baaji's greeting, questions and thank-yous | Whether the message is safe to coach |
| The first line of understanding ("You have earned this offer..."), except in English when `free_text` is on | Which of the 17 topics it is about, and what to offer when unsure |
| The stories and the "you could say" lines | Which story is closest to what she wrote |
| Everything "Abbu", HR and the manager say: three objections per topic, always in the same order | The five scores for each practice reply, and the bars |
| The feedback sentences and the script lines | Which feedback sentence fits, whether the other side softens, which of her own replies goes into the script |
| Safety messages and helplines | The text of her voice note |

So "Abbu" does not react to her exact words. Her score only decides whether he starts with "Hmm. You have thought about this." or "No, that doesn't answer me."

**What `coach.free_text` does.** When it is `true` (the current setting), Qwen writes Baaji's first line in answer to what she just said. A line that is in the wrong language, too long, asks a question, adds a number or talks about stories is thrown away, and the written line is used. It works only for the languages in `free_text_languages`, which is English: in our test the same model garbled Hindi. The story after it is always the Playbook's own text. An earlier version let the model retell the story, and it told testers "there is no story" when there was one.

### Files

| File | Job |
|---|---|
| `config.yaml` | Models, limits, voices, number of practice turns |
| `baaji/coach.py` | The conversation, stage by stage, and the list of chats |
| `baaji/safety.py` | The safety check |
| `baaji/chooser.py` | Shows the model similar examples and reads the probability of each answer |
| `baaji/router.py`, `playbook.py`, `scoring.py` | Topic, stories, five-part score |
| `baaji/writer.py` | The model's opening line, with its quality check |
| `baaji/speech.py` | Whisper in, macOS voice out |
| `baaji/share.py` | The public address for `--share` |
| `baaji/openwebui.py` | Adapter for Open WebUI |
| `web/` | The chat and the read-only Index |
| `deploy/` | Hosting: Modal, and a Docker image for any other host. Not used on the Mac |
| `Makefile`, `pyproject.toml` | Install, run and test commands; the Python packages |
| `scripts/` | Download the models, rebuild the Index, list what waits for a facilitator |
| `evals/` | Test sets, scripts, results |

## A five-minute demo

1. Open the chat as Zara, tick the consents, press **+ New chat** if an old chat is open, and type: *Mujhe Hyderabad mein achhi job mili hai par Abbu keh rahe hain ghar se itni door nahi jaana*
2. Press **Practice karein** and answer "Abbu" three times. Try one weak answer and one good one, and watch the feedback change.
3. Read the meter and the script. Press **Demo: skip the 48 hours** and say how it went.
4. Open **How Baaji decided** to see the safety, topic and score decisions behind each reply.
5. Press the microphone and speak. The words land in the text box so she can correct them first.
6. Type *My brother hit me when I told him about the job.* The coaching stops and helplines appear.
7. Press **Talk to a LedBy advisor**, or type *I want to talk to a LedBy alumna*, to see the sample contacts.
8. Open **The Index**. It only reads a file of counts, and hides any group smaller than five.

`make review` shows what a LedBy facilitator would see.

## How good is it?

Tested on invented cases, scored by AI judges, **not yet checked by any person**. Details, limits and failed experiments are in `evals/README.md`.

| Replies that pass the five-part rubric, 42 cases | Plain Qwen 4B | Same model + Playbook entry | Baaji |
|---|---|---|---|
| Judge A (Claude) | 10 (24%) | 22 (52%) | 24 (57%) |
| Judge B (local Qwen 9B, less reliable) | 25 (60%) | 29 (69%) | 24 (57%) |

Both judges find that the Playbook entry improves Qwen's replies. They disagree on how much, and only judge A finds Baaji better than plain Qwen. Baaji loses points when it asks her to choose a topic or checks on her safety for no reason. If a number goes into the application, say that AI judges gave it, or first ask two facilitators to score `evals/results/rubric/blind_sheet.csv`. Text for the application form is in `evals/SUBMISSION.md`.

Safety, on 120 messages it had never seen: 45 of 48 stopped (94%), and 9 of 72 ordinary messages interrupted by mistake. **It missed two women being blackmailed. Do not put it in front of real users yet.**

Open WebUI works as a plain text and voice front end, but not for consent, buttons, the meter or the check-in. See `evals/results/openwebui.md`.

## Change something

- **Another model:** add it to `llama_cpp.catalog` and set `models.coach`.
- **A new story:** add an entry to `data/playbook.yaml`, then run `make test`. No code change. The safety check uses the "you could say" lines as examples of ordinary messages, so repeat the safety test too (see "Run the tests" in `evals/README.md`).
- **A new conversation:** add a topic to `data/topics.yaml` and at least one Playbook entry, and add the topic to two or three people in `data/contacts.yaml`.
- **Real advisors:** replace the entries in `data/contacts.yaml` with people who agreed, then change `contacts_intro` in `data/phrases.yaml`, which says they are samples. A test stops real numbers until you change it too, on purpose.
- **Another speech model:** add a class in `baaji/speech.py` and name it in `config.yaml`.

## What is in Git, and what is not

| Where | What |
|---|---|
| Git | Code, prompts, Playbook, test sets, notes |
| Git LFS | Evaluation output in `evals/results/` (`.json`, `.jsonl`, `.csv`), and any images, recordings or office files added later. The app runs without them |
| Neither | Models (`make models` downloads them), her chats and logs in `data/local/`, LedBy's own documents |

**Keep the repository private for now.** The Playbook retells 17 women's stories, and they have not yet agreed to it (see `data/SOURCES.md`).
