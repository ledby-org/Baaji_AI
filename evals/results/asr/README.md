# Speech recognition test

**The app uses `whisper-large-v3` since 26 December 2026.** It differs least from the reference transcripts (3.3% against 4.4%) and is much better on mixed Hindi and English when nobody tells it the language (9.2% against 42.5% on clip 2). The price is 3.9 GB of GPU memory instead of 2.2 GB, and about a second more per voice note.

**On a smaller or slower machine, use `whisper-large-v3-turbo`** (`speech.asr.model` in `config.yaml`) and pass it the language she chose. It is then about as accurate.

**Do not report these figures as accuracy.** The reference transcripts were almost certainly made by another speech recognition system, so the word error rate (WER) here measures how far two systems disagree. The test says little about Hindi and nothing about Urdu.

## Results

Five WhatsApp voice notes, 12.8 minutes, 1,744 words. Language detected automatically, fillers removed. Overall figures pool all words, so long clips count for more.

| Model | WER | WER with fillers | Character error rate | Substituted / deleted / inserted | Processing time ÷ audio time | GPU memory |
|---|---|---|---|---|---|---|
| whisper-large-v3 | 3.3% | 5.0% | 1.9% | 27 / 30 / 1 | 0.24 | 3.9 GB |
| whisper-large-v3-turbo | 4.4% | 5.9% | 3.4% | 33 / 42 / 2 | 0.17 | 2.2 GB |
| IndicConformer | not run | | | | | |

| Clip | Length | Words | Content | large-v3 WER | turbo WER |
|---|---|---|---|---|---|
| 1 | 225 s | 463 | English | 0.6% | 0.4% |
| 2 | 32 s | 87 | Hindi and English mixed | 9.2% | **42.5%** (13.8% when told Hindi) |
| 3 | 159 s | 274 | English | 0.7% | 1.8% |
| 4 | 45 s | 80 | English | 1.3% | 0.0% |
| 5 | 309 s | 840 | English with a few Hindi phrases | 5.2% | 3.9% |

If clip 2 is scored with turbo told Hindi, as the app would do for a Hinglish user, turbo's overall WER is 3.0%.

**Time to transcribe a reply**, language given, median of 5 runs:

| Length of reply | 5 s | 10 s | 20 s | 30 s |
|---|---|---|---|---|
| whisper-large-v3-turbo | 1.4 s | 1.5 s | 1.6 s | 1.8 s |
| whisper-large-v3 | 2.0 s | 2.2 s | 2.9 s | 3.7 s |

This is with the graphics chip otherwise idle. In earlier runs, with the coach model generating at the same time, turbo took 2.9 to 4.3 s and large-v3 2.9 to 5.6 s. Either way, transcription fits inside the 12 s target for a voice reply; the coach model decides the rest.

The other timings above were taken while the coach model was using the same GPU on and off, so treat them as rough.

## What goes wrong with mixed Hindi and English

| Clip and setting | large-v3 WER | turbo WER | What happens |
|---|---|---|---|
| 2, automatic | 9.2% | 42.5% | large-v3 picks Hindi; turbo picks English |
| 2, told English | 48.3% | 42.5% | Hindi is translated, dropped or misspelled in Roman letters |
| 2, told Hindi | 9.2% | 13.8% | Both languages kept, each in its own script |
| 5, automatic or told English | 5.2% | 3.9% | About half of its roughly 30 Hindi words are lost (counted by hand, turbo) |
| 5, told Hindi | 61.8% | 56.2% | Mostly English speech is mangled, and slowly |

- A low overall WER hides this: only about 65 of the 1,744 words are Hindi.
- A Hindi word written in Roman letters, or the reverse, is a script mismatch and not a misheard word. It counts as an error in every WER above. A rough consonant match finds 11 such words for turbo on clip 2; without them its WER there is 29.9%, so most of that failure is real. `results.json` has both figures for every clip.
- In clip 2, large-v3 makes 8 errors and 4 of them are only a missing dot (चीज for चीज़).

## Why the references are not ground truth

- They have millisecond timestamps and `[Speaker 0]` tags on recordings of one person, as automatic tools produce.
- They misspell LedBy as "Lydby"; turbo wrote "Ledby".
- Hindi is in Devanagari in clip 2 and in Roman letters in clip 5.
- large-v3 agrees with them on more than 99% of words in clips 1 and 3, which is unusually close. The systems may share mistakes, which would make these figures too low.

To get a real accuracy figure, someone needs to correct the five transcripts by ear; then run the script again.

## What the test does not cover

- **Speakers:** probably two women, judging by content and pitch. This is unconfirmed.
- **Languages:** no Urdu, no clip that is fully Hindi, no strong regional accents.
- **Conditions:** no noisy rooms or poor phones.
- **Settings:** decoding was chosen by comparing three options with large-v3 on these same clips (3.3%, 7.1%, 7.6%). The winner is OpenAI's standard long-audio method, but the scores are slightly favourable for that reason.

The 15% target therefore remains untested. A statement the evidence supports: "In a first local test on 12.8 minutes of voice notes, mostly Indian English, Whisper large-v3-turbo differed from existing machine transcripts on 4.4% of words. Accuracy against human transcripts, and on Hindi and Urdu, is still to be measured."

## IndicConformer: not run

`ai4bharat/indic-conformer-600m-multilingual` is gated on Hugging Face and this machine has no login. Copies uploaded by third parties were not used.

1. Sign in, open <https://huggingface.co/ai4bharat/indic-conformer-600m-multilingual> and accept the conditions.
2. Run `hf auth login` with a read token from that account.
3. Read the repository's Python code, since the model runs it, then add a small class to `ASR` in `baaji/speech.py`.

It covers 22 Indian languages including Hindi and Urdu, but not English, so these clips would not be a fair test. Its own page now recommends a successor, `bodhan-ai/indic-transcribe-core`, which lists English too. That is also gated and has its own licence to check.

## Method

Before scoring, both texts go through the same steps:

1. Remove timestamps and speaker tags.
2. Unify Unicode forms and lower the case.
3. Join thousands (1,500 to 1500), drop apostrophes, and turn other punctuation and hyphens into spaces. Hindi vowel signs are kept.
4. Write number words up to 99 as digits.
5. For the main figures, remove fillers: uh, um, erm, ah, hm, mm, mhm and similar, plus Hindi अ, अं, उम्म, हम्म.

Contractions ("I am" and "I'm"), spelling variants, half-spoken words and the dot in चीज़ are left alone and count as errors.

## Behaviour to know about

- **Blank audio** returns empty text (digital silence of 3 and 45 s, and noise at -60 dB).
- **Loud steady noise** with nobody speaking can make turbo invent a few words, such as "Thank you." Show her the transcript before it is sent. large-v3 has an optional setting (`no_speech: 0.1`) that stopped this in 16 of 16 noise samples, but it also dropped a one-word "हाँ".
- **Urdu setting:** tried once, on clip 2 with large-v3 and read by eye. It garbled the English words. Test it with real Urdu speech before relying on it.

## Run it

```
python evals/run_asr.py                                   # both Whisper models, plus the IndicConformer access check
python evals/run_asr.py --models whisper-large-v3-turbo
python evals/run_asr.py --latency-only                    # re-time short replies only
```

`results.json` holds scores only. `--save-text DIR` also writes the transcripts; these are private stories, so keep that folder out of anything shared.
