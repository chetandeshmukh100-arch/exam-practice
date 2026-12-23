# Prompt templates for `claude -p`

- `generate.md`: asks for brand-new questions for a list of slots (topic and difficulty each).
- `blind.md`: the independent second solve. It sees only the question and options, never the intended answer.

Placeholders look like `<<name>>` and are filled in by `generator/daily.py`. Edit the wording freely;
keep the JSON reply format, because the script checks it.
