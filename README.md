# Insaf · إنصاف

CV screening in Arabic and English. It checks every CV against the conditions of the job and shows the line that proves each one. **The name, age, gender and nationality stay hidden until somebody decides to interview the person.**

![Applicants against the conditions of the job](docs/screenshots/01-matrix.jpg)

| The proof is one click away | Hidden text cannot cheat it |
|---|---|
| ![One applicant](docs/screenshots/02-proof.jpg) | ![Hidden text](docs/screenshots/03-hidden.jpg) |

## What it does

- **Reads** many PDF, Word and text CVs at once, in Arabic, English or both, also with two columns.
- **Compares** each CV with the conditions you wrote: met, needs confirming, or not mentioned, with the lines it relied on.
- **Counts years of experience from the dates.** Jobs held at the same time count once. When a CV claims eight years and its dates hold two, it says so.
- **Suggests interview questions** for whatever is unclear.
- **Rejects nobody.** Every move needs a named employee, and a refusal needs a written reason tied to the job.
- **Refuses personal conditions** such as age, gender, nationality or marital status.

## How often is it right?

20 made-up CVs for three jobs, with answers written before the model read them, and not used while building. Model: `gemini-3.1-flash-lite`, graded by code.

| | Result |
|---|---|
| Correct judgements | 117 of 120 |
| Said "met" when it was not | 0 of 62 |
| Length of experience | 19 of 20 |
| CVs where a name, phone or email reached the model | 0 of 20 |
| Median time per CV | 5.1 seconds |

The three mistakes were all too strict. It did not count three years in a call centre as customer service, it asked to confirm the English of a guide who spoke it daily, and it called sixteen months of a required three years too little where I expected "needs confirming".

This is a small set of clean, invented files. Measure on your own CVs before relying on it.

## How it works

1. `files.py` rebuilds Arabic reading order from the position of each letter, because text copied out of PDFs often comes reversed. It compares the text with the drawn page to find words that are white, tiny or covered.
2. `privacy.py` removes personal details. A test gives two different people the same CV and checks that the model receives exactly the same text.
3. The model answers once per CV. `read.py` then looks for every quote in the CV. A "met" without a real quote does not count.
4. Code, not the model, adds up the months.

**What still shows:** the city, university, graduation year, and Arabic grammar, which often gives away gender (محاسب or محاسبة). It lowers bias but does not remove it.

## Run it

```bash
python -m venv .venv
.venv/Scripts/activate        # Linux and macOS: source .venv/bin/activate
pip install -r requirements.txt
uvicorn insaf.server:app --port 8100
```

Open http://localhost:8100. The demo works without a key. To read new CVs, copy `.env.example` to `.env` and add a free Gemini key.

For real use set `INSAF_DEMO=0` and give each employee a key in `INSAF_USERS`. Without keys, anyone who can open the page can see it. The text of each CV, without the personal details, goes to the Gemini API. Google may use what is sent on the free plan to improve its products, so use a paid key for real applicants and check the privacy law of your country.

Scanned CVs that are only a picture are refused with a clear message.

## Tests

```bash
pip install -r requirements-dev.txt
pytest                        # offline
python scripts/evaluate.py    # needs a key
```

MIT licence. The people, companies and CVs here are fictional.
