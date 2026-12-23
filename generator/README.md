# Generator (runs on your computer)

`extract.py` reads scanned papers with `claude -p` and sends the questions back to the app for review.
It needs Python 3 and the `claude` command signed in to your account. No packages to install.

## One-time setup
1. Make a long random text and put it in both files:
   - `backend/.env`:   `GENERATOR_API_KEY=...`
   - `generator/.env`: `GENERATOR_API_KEY=...` (copy `generator/.env.example`)
2. Restart the backend.

## Each time
1. In the app (admin, Papers tab), click **Extract questions with AI** on a scanned paper.
2. Run `python generator/extract.py` (or `--watch` to keep it running).
3. In the app, click **Review** on that paper, fix anything wrong, then **Approve**.

Each paper uses about two `claude -p` calls. The page images are deleted from your computer when it finishes.
Nothing the AI writes reaches a child until you approve it.


# Daily papers: `daily.py`

`daily.py` writes each learner's paper for the day with `claude -p` and publishes it. Nothing is typed by hand.

## One-time setup
1. The key setup above is shared with `extract.py`: same `GENERATOR_API_KEY` in both `.env` files.
2. In the app (admin) open **daily**, switch a section on for each learner, and set the question count and minutes.
   Sections, topics and the number of options come from `generator/exams/*.yaml` (five options for Selective).

## From the app (no command needed)
In **daily → Generate a paper now**: pick the section, question count and minutes, tick the learners and press **Generate**.
Each learner gets their own fresh paper and it is assigned to them straight away. The backend starts `daily.py` itself,
so you do not type anything; the status table updates until it says "Ready and assigned".
This only works when the backend runs on the same computer as `claude`. If the screen says the generator was not started,
run `python generator/daily.py` yourself. Set `GENERATOR_AUTORUN=false` in `backend/.env` to turn the automatic start off.
The script's messages are written to `backend/generator-run.log`.

## Each day
```
python generator/daily.py            # make every paper due today
python generator/daily.py --plan     # just show what would be made
python generator/daily.py --watch    # keep running, check every 10 minutes
```
A paper is made once per learner, section and day. If you pull it, no second one is made that day.
To run it automatically every morning, create a Windows Task Scheduler task that runs
`python generator\daily.py` from the project folder (the computer must be on and signed in to `claude`).

## What it checks for every question
1. **Format:** exactly the right number of options, one valid answer letter, an explanation, no "all of the above", no reference to a picture it cannot show.
2. **Second solve:** a separate `claude -p` call sees only the question and options. If it disagrees with the writer, the question is rejected.
3. **Similarity:** the app compares each new question with what that learner was given in the last 30 days and with the rest of the paper. Too similar (over 0.6), or the same question with only numbers or names changed, is rejected.
4. **Retries:** rejected questions are rewritten, up to 2 more rounds. If any question is still missing, **no paper is published** and the admin inbox says why.
5. The app checks everything again before publishing. Options are shuffled (numeric options go in ascending order), and the questions climb from easier to harder.

The model is never told who the paper is for. Text-only questions for now: diagrams come later.
A paper costs roughly 3 to 5 `claude -p` calls.
