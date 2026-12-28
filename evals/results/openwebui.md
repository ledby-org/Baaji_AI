# Does Open WebUI work for Baaji?

**Partly. It works as a plain text and voice chat on top of Baaji. It is the wrong face for the demo.** So the prototype has its own small web page, and an adapter that lets Open WebUI connect as a second door.

| What the demo needs | Open WebUI | Our page |
|---|---|---|
| Text chat, history | Yes | Yes |
| Voice in and out through our own Whisper and voice | Yes, it accepts any OpenAI-style speech address ([docs](https://docs.openwebui.com/reference/env-configuration/)) | Yes |
| Three separate consents before the first message | No | Yes |
| Buttons (Practise, Another story, How did it go?) | No. The adapter turns them into numbered choices she types | Yes |
| Readiness meter, script card, helpline card | Only as plain text and bullets | Yes |
| "Delete my data" that also clears check-ins and shared stories | No. It deletes only its own copy of the chat | Yes |
| Check-in after 48 hours | No | Yes, with a button that skips the wait |
| LedBy's name and colours | Allowed up to 50 people in 30 days. Beyond that it needs an enterprise licence or written permission ([licence](https://docs.openwebui.com/license/)) | Yes |

One more gap: Open WebUI sends only the text on the screen to be read aloud. macOS has no Urdu voice, so Urdu replies are silent there, and Roman Hindi is mispronounced. Our page avoids this by reading the Hindi version of the same line.

## What was tested, and what was not

`tests/test_openwebui.py` sends the requests Open WebUI makes: the model list, streaming chat with the full history each time, its own title requests, and audio both ways. All pass.

**Open WebUI itself was not run here.** Docker is not working on this Mac (the `docker` command points to podman, which is not installed), and the Python route needs a second Python environment, which the working notes for this Mac rule out. To try it:

```bash
python -m baaji        # in one terminal
OPENAI_API_BASE_URL=http://127.0.0.1:8000/v1 OPENAI_API_KEY=local \
AUDIO_STT_ENGINE=openai AUDIO_STT_OPENAI_API_BASE_URL=http://127.0.0.1:8000/v1 AUDIO_STT_OPENAI_API_KEY=local AUDIO_STT_MODEL=whisper \
AUDIO_TTS_ENGINE=openai AUDIO_TTS_OPENAI_API_BASE_URL=http://127.0.0.1:8000/v1 AUDIO_TTS_OPENAI_API_KEY=local AUDIO_TTS_MODEL=say AUDIO_TTS_VOICE=Lekha \
DATA_DIR=~/.open-webui uvx --python 3.12 open-webui@latest serve      # in another; opens on port 8080
```
