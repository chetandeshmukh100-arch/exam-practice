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
