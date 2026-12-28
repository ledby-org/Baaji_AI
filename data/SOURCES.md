# Where the Playbook comes from

Every entry in `playbook.yaml` names its source file. All 38 are **waiting for a LedBy facilitator**: no one at LedBy has checked them yet, and the chat says so on every story.

| Kind | Entries | What it is |
|---|---|---|
| Story | 17 | One woman's account, paraphrased. Nine are from the interviews in `personal_q_interview_questions/`, one from the Irum caselet, one from the *Career over Marriage* case study, six from end-of-programme reflections. Samreen appears in two of them, at two different moments. |
| Theme | 14 | The same experience told by at least five women in LedBy's interview sheet. Counts and paraphrase only. Each row was read before it was counted, and one woman can count in more than one theme. |
| Technique | 7 | A way to handle the talk. LedBy has no story with a known ending for these, and Baaji says that out loud. |

## Names in the stories

Each story opens with a name so she knows who it is about: Ayesha, Mehreen, Sadaf, Hiba, Amina, Farah, Rubina, Samreen, Shifa, Bushra, Tarannum, Arfa, Mubeena, Nazneen and Rukhsar. **All of them are made up**, and Baaji says "name changed" when she uses one. None is the real name of the woman in that story. They were checked against the interview transcripts and the case documents. They were not checked against the lists of interviewed women and participants, where common names are bound to appear. Zoya is different: her story is a teaching case that may mix several women, so Baaji says "we'll call her Zoya".

Baaji calls six women LedBy graduates or participants (Amina, Tarannum, Arfa, Mubeena, Nazneen, Rukhsar), because their stories come from programme reflections. For the others she says the woman "shared her story with LedBy". If the others are alumnae too, add it to the first sentence of their entries.

The advisors and alumnae in `contacts.yaml` (Lubna Qadri, Shaista Kirmani, Sameena Jafri, Nausheen Rizvi, Afreen Mirza, Humaira Baig, Raheela Usmani) are **invented too**, with their jobs, numbers and LinkedIn addresses. Their full names appear in none of LedBy's documents.

## Hijab in an interview, and a job in another city

These two topics have nine entries each. What the sources do not say is said openly in the chat:

- **No source has a woman telling, step by step, how she convinced her family about a job in another city.** Tarannum moved for a job but does not say what her family thought. Mubeena and the women in one theme went to study. Hiba's story is about leaving the house for work, not about moving.
- **Nazneen and Rukhsar** wear a headscarf and got the job. They do not describe what was said in the interview.
- Two recorded interviews on exactly these moments would improve the prototype more than anything written here.

## What was read and how it was used

| Document | Used for |
|---|---|
| `personal_q_interview_questions/*.txt` | 9 stories. Voice notes 3 and 4 are one story in two parts. |
| `Irum LedBy Caselet.docx` | 1 story (a partial yes) |
| `Career over Marriage Case study.docx` | 1 story. It is a teaching case and may be a composite, so it is marked that way. |
| `Deliverables-Grid view.xlsx` | 14 themes and the Index counts. Row numbers are in `theme_coding.yaml` so staff can check the coding. |
| `EOPR/*.xlsx` | 6 stories, and the "still unsure" numbers in the Index |
| `ledby_hiring_bias_research.pdf` | The callback rates in the Index (10.3% and 20.8%) |
| `Baaji_PragatiAI_Fixed.docx`, `Pragati AI for Impact_Seed Application Final.docx` | The coaching flow, the rubric, the safety targets, and three techniques |
| `Negotiation Resources/` (Negotiation Genius, Be SURE, the workbook, the prep template) | General principles only, in our own words |

## What was left out, and why

- **Maryam Hassan, Priya Iman, The New Initiative, The New Recruit.** Harvard Kennedy School teaching cases. Their copyright notice does not allow storing them in a retrieval system. Maryam's case is also about a landlord, and Priya's has no ending.
- **The stories in `Baaji Demo.html`** (Nazia, Farheen, Iqra) and its salary figures. They are illustrations, so they would be invented evidence here.
- **`LedBy_InfoDeck.pdf`, `LedBy_H1_FY2026-27.pdf`, `ledby_Empowering Female Muslim Leaders.pdf`.** Background on LedBy, with no conversation and outcome to learn from.

## Before anyone outside LedBy uses this

1. **Consent.** The seed application says the 2,286 interviews may be used only as de-identified themes until the consent check is done. To switch themes off, remove `theme` from `playbook.include_kinds` in `config.yaml`. Two topics rest only on themes (working after marriage, questions about religion). They will then disappear from the chat until LedBy adds a story.
2. **The women behind the 17 stories** should see their paraphrase and agree to it. The six from programme reflections wrote for LedBy's feedback form, not for a chat. The Patna teacher's story is the easiest to recognise.
3. **Hindi, Urdu and Hinglish** were written by an AI model. A native speaker should read all four versions of each entry.

## Helplines, checked 25 December 2026

| Number | For | Source |
|---|---|---|
| 112, 181 | Emergency, Women Helpline | [Press Information Bureau](https://www.pib.gov.in/PressReleasePage.aspx?PRID=2049765&reg=48&lang=2) |
| 14490 | National Commission for Women, 24x7 | [Kashmir Observer](https://kashmirobserver.net/2025/11/24/ncw-launches-24x7-short-code-helpline-14490-for-women-in-distress/), [OrissaPost](https://www.orissapost.com/ncw-launches-24x7-short-code-helpline-14490-for-women-in-distress/). News reports only; not seen on the Commission's own site. |
| 14416 | Tele-MANAS counselling, 24x7 | [Vikaspedia](https://health.vikaspedia.in/viewcontent/health/mental-health/tele-manas?lgn=en&bhashini=true&lgn=brx) |
| 15100 | Free legal aid | [NALSA](https://nalsa.gov.in/womens-assistance/). Opening hours not confirmed. |
| SHe-Box | Workplace sexual harassment complaints | [Press Information Bureau](https://www.pib.gov.in/PressReleasePage.aspx?PRID=2049765&reg=48&lang=2) |

Nobody has called these numbers. Someone at LedBy should, before a real user sees them.
