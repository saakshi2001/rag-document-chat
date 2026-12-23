# Accuracy test

**Result: 46/50 correct (92%, 95% confidence interval 81-97%)** with `qwen2.5:3b` in Ollama, a free model that runs on a laptop. The first version of the app, with the same model and questions, got 42/50 (84%).

With 50 questions the two intervals overlap (the first version's is 71-92%), so read the gain as likely rather than proven. The app also found the right passages for all 40 answerable questions, up from 36.

## Reproduce

```bash
OLLAMA_CONTEXT_LENGTH=8192 ollama serve            # in its own terminal
ollama pull qwen2.5:3b
.venv/bin/python eval/run_eval.py                  # the 50 reported questions, 1-4 minutes on an M4
.venv/bin/python eval/run_eval.py --split dev      # the 20 used while tuning
```

It uploads the documents and asks each question through the app's HTTP routes, using a temporary SQLite database. Answers are saved in `results/`.

## What is tested

- **Documents:** six fictional documents, about 4,400 words, two of them uploaded as PDF. They are invented so the model cannot answer from memory. Two are manuals for sibling products with different values, to provoke mix-ups.
- **Questions:** 20 single facts, 10 near misses, 6 needing several facts or arithmetic, 4 needing two documents, and 10 whose answer is not in the documents, where the app must decline.
- **Scoring:** fixed rules in `scoring.py`, no LLM judge. An answer must contain every required fact and no forbidden one, such as the other product's value. A refusal followed by an answer is wrong.
- **Tuning:** prompts and the number of passages were chosen on 20 separate dev questions. The app was first run on the 50 test questions after those choices were made, and was not tuned on them afterwards.

## Limits

- The questions and documents were written by the same author (Claude), and the documents are short and clean. Expect lower accuracy on long, scanned or table-heavy files.
- Scoring rules changed after seeing answers, and every change was applied to both versions. Before the improved app was tested: honest refusals that mention a nearby figure count as correct, and refuse-then-answer counts as wrong. After it was tested: question 25 became stricter, because the app added a false claim to a correct figure. That lowered the result from 47 to 46.
- The figure is for the SQLite path. On Postgres only retrieval was checked, and it found the evidence for all 40 questions.

## The four misses

| Question | What went wrong |
|---|---|
| 25, HR-220 warranty | Right figure, plus an extension offer that only applies to the HR-340 |
| 28, low-oxygen days in 2022 | Gave the three-year average instead of the 2022 figure |
| 35, net profit increase | Found both figures but got the subtraction wrong |
| 42, holiday at Brightwell Foods | Gave Halvorsen's policy as if it were the customer's |

All four had the right passages, or none existed, so a stronger model is the likeliest way to improve further.
