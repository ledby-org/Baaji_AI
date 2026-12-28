"""Speech recognition benchmark on the LedBy voice notes. Runs locally; results.json holds scores, not transcripts.

    python evals/run_asr.py                                     # every model
    python evals/run_asr.py --models whisper-large-v3-turbo

Models that are not named keep their earlier scores in results.json.
"""
import argparse
import gc
import json
import platform
import re
import subprocess
import sys
import time
import unicodedata
from difflib import SequenceMatcher
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from baaji.speech import ASR, make_asr  # noqa: E402

DATA = ROOT.parent / "pragati_ai_baaji_docs" / "personal_q_interview_questions"
OUT = ROOT / "evals" / "results" / "asr"
MODELS = {
    "whisper-large-v3": {"provider": "whisper", "model": "openai/whisper-large-v3"},
    "whisper-large-v3-turbo": {"provider": "whisper", "model": "openai/whisper-large-v3-turbo"},
    "indicconformer": {"provider": "indicconformer", "model": "ai4bharat/indic-conformer-600m-multilingual"},
}
UNITS = ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen "
         "sixteen seventeen eighteen nineteen").split()
TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()
NUMBERS = {w: n for n, w in enumerate(UNITS)} | {w: 10 * n for n, w in enumerate(TENS, 2)}
FILLERS = set("uh um uhm umm erm er ah hm hmm mm mmm mhm अ अं उम्म हम्म".split())


# ---------------------------------------------------------------- text normalisation

def read_reference(path: Path) -> str:
    """Drop the `00:00:01,000 --> 00:00:02,000 [Speaker 0]` lines."""
    return " ".join(line.strip() for line in path.read_text().splitlines() if "-->" not in line)


def normalise(text: str, drop_fillers: bool) -> list[str]:
    text = unicodedata.normalize("NFKC", text).lower()
    text = re.sub(r"(?<=\d),(?=\d{3})", "", text)  # 1,500 -> 1500
    text = re.sub(r"['’]", "", text)  # don't -> dont
    # other punctuation becomes a space; letters, digits and vowel signs (category M, vital in Hindi) stay
    text = "".join(c if unicodedata.category(c)[0] in "LMN" else " " for c in text)
    text = re.sub(rf"\b({'|'.join(TENS)}) ({'|'.join(UNITS[1:10])})\b",  # twenty five -> 25
                  lambda m: str(NUMBERS[m[1]] + NUMBERS[m[2]]), text)
    words = [str(NUMBERS.get(w, w)) for w in text.split()]  # five -> 5; "fifteen hundred" is left alone
    return [w for w in words if not (drop_fillers and w in FILLERS)]


# ---------------------------------------------------------------- same word, different script

CONSONANTS = dict(zip("कखगघङचछजझञटठडढणतथदधनपफबभमयरलवशषसहंँ", "kkggnccjjnttddnttddnpfbbmyrlvsssh" "nn"))


def is_latin(word: str) -> bool:
    return word.isascii()


def sound(word: str) -> str:
    """Rough consonant skeleton shared by Roman and Devanagari spellings: 'shaadi' and 'शादी' -> 'sd'."""
    if is_latin(word):
        for old, new in (("ph", "f"), ("c(?=[eiy])", "s"), ("ch", "C"), ("ck?", "k"), ("C", "c"),
                         ("q", "k"), ("x", "ks"), ("w", "v"), ("z", "j")):
            word = re.sub(old, new, word)
    else:
        word = "".join(CONSONANTS.get(c, "") for c in word)
    word = re.sub(r"(?<=.)[hy]|[aeiou]", "", word)
    return re.sub(r"(.)\1+", r"\1", word)


def script_mismatch(ref: str, hyp: str) -> bool:
    """Likely the same word in another script. Approximate: consonants only, 70% similar."""
    if is_latin(ref) == is_latin(hyp) or ref.isdigit() or hyp.isdigit():
        return False
    a, b = sound(ref), sound(hyp)
    return a == b or SequenceMatcher(None, a, b).ratio() >= 0.7


# ---------------------------------------------------------------- scoring

def align(ref, hyp, same=lambda r, h: r == h) -> dict:
    """Levenshtein alignment -> substitutions, deletions, insertions and the matched pairs."""
    rows = [[(j, "I") for j in range(len(hyp) + 1)]]
    for i, r in enumerate(ref, 1):
        row = [(i, "D")]
        for j, h in enumerate(hyp, 1):
            match = same(r, h)
            row.append(min((rows[i - 1][j - 1][0] + (not match), "=" if match else "S"),
                           (rows[i - 1][j][0] + 1, "D"), (row[j - 1][0] + 1, "I"), key=lambda cell: cell[0]))
        rows.append(row)
    counts, pairs, i, j = {"S": 0, "D": 0, "I": 0}, [], len(ref), len(hyp)
    while i or j:
        op = "I" if i == 0 else "D" if j == 0 else rows[i][j][1]
        if op == "=":
            pairs.append((ref[i - 1], hyp[j - 1]))
        else:
            counts[op] += 1
        i, j = i - (op != "I"), j - (op != "D")
    return {**counts, "pairs": pairs}


def edit_distance(a: str, b: str) -> int:
    """Same distance as `align`, without the pairs: the character grids are too big to keep."""
    b, steps = np.array(list(b)), np.arange(len(b) + 1)
    row = steps
    for i, char in enumerate(a, 1):
        best = np.concatenate(([i], np.minimum(row[:-1] + (b != char), row[1:] + 1)))
        row = np.minimum.accumulate(best - steps) + steps
    return int(row[-1])


def score(reference: str, hypothesis: str) -> dict:
    """Raw error counts, so clips can be pooled."""
    result = {}
    for name, drop in (("with_fillers", False), ("no_fillers", True)):
        ref, hyp = normalise(reference, drop), normalise(hypothesis, drop)
        strict = align(ref, hyp)
        loose = align(ref, hyp, lambda r, h: r == h or script_mismatch(r, h))
        ref_text, hyp_text = " ".join(ref), " ".join(hyp)
        result[name] = {
            "ref_words": len(ref), "S": strict["S"], "D": strict["D"], "I": strict["I"],
            "script_mismatches": sum(r != h for r, h in loose["pairs"]),
            "errors_ignoring_script": loose["S"] + loose["D"] + loose["I"],
            "ref_chars": len(ref_text), "char_errors": edit_distance(ref_text, hyp_text)}
    return result


def rates(counts: dict) -> dict:
    return {"wer": round((counts["S"] + counts["D"] + counts["I"]) / counts["ref_words"], 4),
            "wer_ignoring_script": round(counts["errors_ignoring_script"] / counts["ref_words"], 4),
            "cer": round(counts["char_errors"] / counts["ref_chars"], 4), **counts}


def summarise(clips: list[dict]) -> dict:
    """Pooled over clips: total errors / total reference words, so long clips weigh more."""
    pooled = {k: rates({f: sum(c[k][f] for c in clips) for f in clips[0][k] if f not in RATE_FIELDS})
              for k in ("with_fillers", "no_fillers")}
    audio, spent = sum(c["audio_s"] for c in clips), sum(c["process_s"] for c in clips)
    return {**pooled, "audio_s": round(audio, 1), "process_s": round(spent, 1), "rtf": round(spent / audio, 3)}


RATE_FIELDS = {"wer", "wer_ignoring_script", "cer"}


# ---------------------------------------------------------------- run

def clip_files(data: Path) -> list[Path]:
    """Clip 1 has no number in its file name; the others start with 2 to 5."""
    number = lambda p: int(p.name[0]) if p.name[0].isdigit() else 1  # noqa: E731
    return sorted((p for p in data.glob("*.opus") if Path(f"{p}.txt").exists()), key=number)


def blocked(repo: str) -> str | None:
    """Why the weights cannot be fetched, or None. Cached models need no network."""
    from huggingface_hub import auth_check, try_to_load_from_cache
    from huggingface_hub.errors import GatedRepoError
    if isinstance(try_to_load_from_cache(repo, "config.json"), str):
        return None
    try:
        auth_check(repo)
    except GatedRepoError:
        return (f"gated on Hugging Face. Sign in at https://huggingface.co/{repo}, accept the conditions, "
                "then run `hf auth login` with a read token from that account.")
    return None


def first_seconds(clip: Path, seconds: int) -> bytes:
    return subprocess.run(["ffmpeg", "-v", "error", "-i", clip, "-t", str(seconds), "-f", "wav", "-"],
                          capture_output=True, check=True).stdout


def reply_latency(cfg: dict, clip: Path, device: str) -> dict:
    """Seconds to transcribe replies of typical length, language given: best and median of 5 runs."""
    asr, result = make_asr({**cfg, "device": device}), {}
    asr.transcribe(first_seconds(clip, 5), "en")  # load and warm up
    for length in (5, 10, 20, 30):
        audio, times = first_seconds(clip, length), []
        for _ in range(5):
            start = time.perf_counter()
            asr.transcribe(audio, "en")
            times.append(round(time.perf_counter() - start, 2))
        result[f"{length}s"] = {"best": min(times), "median": sorted(times)[2]}
    return result


def run_model(cfg: dict, clips: list[Path], forced: list[str], device: str, save_text: Path | None, name: str) -> dict:
    import torch
    torch.manual_seed(0)  # only matters when Whisper retries at a higher temperature
    asr = make_asr({**cfg, "device": device})
    asr.transcribe(clips[0].read_bytes())  # load and warm up outside the timings

    def measure(clip: Path, number: int, language: str | None) -> dict:
        start = time.perf_counter()
        heard = asr.transcribe(clip.read_bytes(), language)
        spent = time.perf_counter() - start
        if save_text:
            save_text.mkdir(parents=True, exist_ok=True)
            (save_text / f"{name}.clip{number}.{language or 'auto'}.txt").write_text(heard.text)
        counts = score(read_reference(Path(f"{clip}.txt")), heard.text)
        return {"clip": number, "language": language or "auto", "detected": heard.language,
                **{k: rates(v) for k, v in counts.items()},
                "audio_s": round(heard.seconds, 1), "process_s": round(spent, 2), "rtf": round(spent / heard.seconds, 3)}

    rows = [measure(clip, n, None) for n, clip in enumerate(clips, 1)]
    result = {"status": "ok", "model": cfg["model"], "overall": summarise(rows),
              "gpu_memory_gb": round(torch.mps.driver_allocated_memory() / 1e9, 1) if device == "mps" else None,
              "clips": rows,
              "forced_language": [measure(clips[n - 1], n, lang) for n in CODE_SWITCHED for lang in forced]}
    del asr
    gc.collect()
    if device == "mps":
        torch.mps.empty_cache()
    return result


CODE_SWITCHED = (2, 5)  # clip 2 mixes Hindi and English throughout; clip 5 is English with a few Hindi phrases


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--models", nargs="+", choices=MODELS, default=list(MODELS))
    parser.add_argument("--data", type=Path, default=DATA, help="folder of *.opus with matching *.opus.txt")
    parser.add_argument("--forced-languages", nargs="*", default=["en", "hi"],
                        help="also run the code-switched clips with the language fixed")
    parser.add_argument("--device", default="mps")
    parser.add_argument("--save-text", type=Path, help="write transcripts here; they are private, keep them out of git")
    parser.add_argument("--latency-only", action="store_true", help="re-time short replies, keep the other scores")
    args = parser.parse_args()

    clips = clip_files(args.data)
    out = OUT / "results.json"
    results = json.loads(out.read_text())["models"] if out.exists() else {}
    for name in args.models:
        cfg = MODELS[name]
        reason = blocked(cfg["model"]) or (None if cfg["provider"] in ASR else
                 "no adapter yet: read the model's remote code, then add a class to ASR in baaji/speech.py")
        if reason:
            results[name] = {"status": "not run", "model": cfg["model"], "reason": reason}
        else:
            if not args.latency_only:
                results[name] = run_model(cfg, clips, args.forced_languages, args.device, args.save_text, name)
            results.setdefault(name, {})["reply_latency_s"] = reply_latency(cfg, clips[0], args.device)
        OUT.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps({
            "reference": "machine-generated transcripts: WER is agreement with another ASR system, not accuracy",
            "machine": f"{platform.platform()}, {args.device}", "models": results}, indent=2, ensure_ascii=False))
        o = results[name].get("overall")
        print(f"{name:24s}", f"WER {o['no_fillers']['wer']:.1%} (with fillers {o['with_fillers']['wer']:.1%})  "
              f"CER {o['no_fillers']['cer']:.1%}  RTF {o['rtf']}" if o else f"not run: {reason}", flush=True)


if __name__ == "__main__":
    main()
