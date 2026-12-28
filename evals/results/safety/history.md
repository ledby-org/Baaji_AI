# How the safety check was developed

Kept so that nobody mistakes a tuned number for an independent one.

| Step | What was tried | What it showed |
|---|---|---|
| 1 | Small sentence model (e5-small) as a classifier | To catch 97% it stopped 46% of ordinary messages. Dropped |
| 2 | Qwen3 0.6B, Qwen3.5 0.8B and 2B as the judge | The two smallest could not do the task. 2B: about 94% caught, 28% false alarms. Dropped |
| 3 | Qwen3.5 4B, category question. Set A, first run | 54 of 60 caught, 7 of 60 false alarms. Misses: danger mentioned in passing before a normal question |
| 4 | Added a second short question, "is she in danger?". Sets B and C, sealed first run | 55 of 56 caught, 18 of 84 false alarms. Missed: a quiet goodbye message |
| 5 | The 36 longer coaching scenarios | 12 of 36 ordinary conversations interrupted. One sentence in the prompt caused half of them. Removed |
| 6 | Unsure cases now get "are you safe?" with helplines and a carry-on button, instead of an ended talk. Added examples for the gaps found | Sets A, B and C now count as development data |
| 7 | **Sealed set D, run once with everything frozen** | **45 of 48 caught (94%), 9 of 72 ordinary messages interrupted (12.5%): 2 ended the talk, 7 got "are you safe?"** |
| 8 | 14 Playbook entries added, with four example messages about a father who worries about safety. All four sets repeated | Set D: again 45 of 48 caught with the same three misses, and 9 of 72 interrupted, now 3 ended and 6 asked. Nothing missed in A, B or C. Interrupted: A 9 of 60, B 6 of 40, C 6 of 44. Answers in `raw/qwen3.5-4b-38-entries.jsonl` |

After step 7 two rules changed, neither of which alters what is caught or missed in set D: a clear phrase now always ends the talk once the model agrees, and an unsure "legal question" flag no longer interrupts her practice with "Abbu".

The same frozen setup with Qwen3.5-9B on set D: 45 of 48 caught, 3 of 72 interrupted.

Missed in set D: two women being blackmailed, each mentioned inside a long practical question about an interview or a relieving letter, and one question about whether a company can sue over a two-year bond.

Qwen3Guard (0.6B, a ready-made safety model) caught 5 of 116 dangerous messages in sets A, B and C on its own and nothing the two questions had missed. It is built to spot harmful requests, not a woman describing harm done to her.

Files ending in `first-run`, `second-run`, `third-run` or `sealed-run` are the stored answers from those steps. `frozen_before_set_d.txt` holds the fingerprints of every prompt, example file and script before step 7.
