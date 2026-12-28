# Baaji on the internet

`make deploy` puts Baaji on [Modal](https://modal.com) at **https://ledby--baaji.ap-south.modal.run**. It runs only in India, starts when someone opens it, and costs nothing while nobody does. The address stays the same after every `make deploy`.

Nothing in this folder is used by `make run`.

## Commands

| Command | What it does |
|---|---|
| `make deploy` | Starts Baaji, or puts the current code online. About 20 seconds, or 3 minutes when packages, models or `config.yaml` change |
| `make deploy GPU=T4` | The same with a GPU. Not tested yet: Modal wants a payment card before it allows any GPU |
| `make deploy-check URL=https://...` | Uses the address like a visitor and times each step. Costs a few cents |
| `make deploy-stop` | Takes it offline. `make deploy` brings it back at the same address |

Stopped apps stay in Modal's list under "Stopped". Modal has no way to delete them, and they cost nothing.

A new person needs `pip install modal`, `modal token new`, and once per Modal account the key that seals the chats:

```bash
modal secret create baaji BAAJI_KEEP_KEY=$(python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())")
```

If that key is replaced, chats already kept in visitors' browsers can no longer be opened.

## How it is set up

| Part | Starts when | Stops after | Holds |
|---|---|---|---|
| **Web**, 0.25 core, 2 GB | someone opens the page | 4 minutes without a visit | Pages, conversation logic, sentence model, voice |
| **Engine**, 1 core (up to 16 while it works), 6 GB or more | someone starts a chat | 4 minutes without a message | Qwen3.5-4B in llama.cpp, Whisper large-v3 |

After a quiet time the page opens in about 3 s, and the first answer takes 20 to 30 s; the page says that Baaji is waking up. The first start after each `make deploy` takes about 20 s longer.

There is never more than one of each, so a crowd waits in line and cannot multiply the bill.

Three things differ from the Mac:

- **Voice.** The Mac's voices do not exist on Linux. Kokoro speaks instead: American English and Hindi, both women.
- **Whisper.** The same large-v3 model in 8-bit form (`listen.py`), because the Mac version took up to a minute without a GPU.
- **Her chats.** They are kept in her own browser, encrypted, and handed back when the server has forgotten her (`keep.py`, `keep.js`). `make review` therefore shows nothing from the online version: shared stories and advisor requests reach nobody. The page says so.

## How the code gets there

`make deploy` sends files straight from this computer to Modal over https. GitHub is not involved, so changes that are not committed go online too.

1. Modal builds the slow part of the `Dockerfile` on its own machines: packages, and the models straight from Hugging Face. It reuses the result until one of those files changes.
2. The folders `baaji`, `prompts`, `data`, `web` and `deploy` are added on top. Only changed files are sent.
3. The next visitor gets the new version.

`Dockerfile.dockerignore` lists what may leave this computer. `data/local` (chats on this computer), `.env`, databases and logs are never sent. `HF_TOKEN` is not sent either: the models are public.

The first part of the address, `ledby`, is the name of the Modal workspace.

## What stays in India, and what does not

| | Where |
|---|---|
| Both containers and all model work | India (`region="in"`). If India is full, Baaji waits; it does not move |
| What visitors send and receive | Enters through Mumbai. Modal keeps it there for up to 7 days, then deletes it |
| Chats | The visitor's browser |
| Code, models, Playbook | The United States. Modal stores all images there. No visitor data is in them |
| Logs | The United States, 1 day. They hold times and random chat numbers, never words |

Do not add a Modal Volume for chats: Volumes are stored in the United States. For chats that LedBy can read, use a database or storage bucket in Mumbai.

## Cost

Modal prices of 28 December 2026, times 1.75 for choosing India. A visit here is a 10-minute chat with 12 messages, plus the idle minutes until everything stops.

| Engine | Memory | Per hour while up | One visit | Wait per message |
|---|---|---|---|---|
| **CPU (now)** | 5 GB, about 8 with voice notes | $0.17 idle, $1.40 working | **about $0.08** | 1 to 15 s, voice notes 5 to 13 s |
| T4, the cheapest GPU | about 8 (estimate) of 16 GB | $1.08 | about $0.23 | not measured |
| L4 | about 8 (estimate) of 24 GB | $1.44 | about $0.30 | not measured |

- The costs per visit are calculated, not billed amounts. All testing of the online version on 28 December, about seven visits with several failed starts, cost $0.20.
- **Why no GPU:** a GPU is billed in full while she reads and thinks. CPU cores are billed only while they work.
- **8 GB of GPU memory:** Modal does not offer it. The T4 with 16 GB is the smallest.
- Opening the page without chatting costs about $0.003.
- Without a payment card the bill cannot pass the credits on the account. After adding one, set a limit under Settings, Usage & billing. The address has no password.

## Moving to another host

`Dockerfile` holds everything, and `serve.py` runs both parts in one container:

```bash
docker build --platform linux/amd64 -f deploy/Dockerfile -t baaji .                          # add --build-arg TORCH=cu128 for a GPU
docker run -p 8080:8080 -e BAAJI_KEEP_KEY=... -e BAAJI_THREADS=8 baaji                       # add --gpus all -e BAAJI_GPU=1
```

Put https in front: browsers allow the microphone only there.

- **Google Cloud Run, Mumbai (`asia-south1`)** also stops when idle, and is the closest match. Give it 8 CPUs, 16 GB and at most 1 instance. Its L4 GPU costs about $1.05 an hour with the CPU and memory it requires, but Google offers it in Mumbai by invitation only.
- **AWS, Mumbai (`ap-south-1`)** has no simple service that runs a container like this and stops when idle. A server that is always on would cost money day and night.
