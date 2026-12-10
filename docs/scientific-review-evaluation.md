# Phase 4: Evaluate scientific review

**Objective:** Find out whether tracing a claim against related evidence finds
more valid scientific issues than paragraph review, without increasing false
alarms, duplication, bad source links, or the author's review time. An answer
should help the author improve the argument without overstating the evidence.

## Run a paired study

1. Freeze a copy of saved LaTeX and choose the same anchor sentence for both
   workflows on each case. Use synthetic or explicitly approved excerpts. Do
   not include draft answers, prior questions, private diagnostics, or secrets.
2. Compare **AI Review** (paragraph) with **Trace evidence** in two arms:
   - **Native:** use each workflow's own retrieval and prompt. Capture the
     actual outbound messages in the evaluation harness, including headings,
     context excerpts, and prompt version. Do not infer what was sent from
     the links that the app displays.
   - **Matched:** replay the same two question prompts with identical ordered
     source excerpts and the same anchor sentence for both. This isolates
     question framing from retrieval. Keep each workflow's requested output
     schema. Record this as a controlled replay, not normal in-app behavior.
3. Use the same inference endpoint, exact served model, output-token cap,
   sampling settings, and call count. Use a local endpoint for a private
   study. For strict comparison, apply these controls at the replay transport
   and disable substitution, retries, and offline fallback. The two in-app
   defaults do not use the same output cap. Show at most one question in each
   arm (use the first valid returned question, not the best one). Record
   malformed output, truncation, or transport errors as **failed**, not
   abstention; record a valid empty response as **abstained**.
4. Blind a domain reader to the workflow, arm, and model. Give them the saved
   sources, the question, and its displayed source links. Ask them to assign
   the same issue ID to questions about the same scientific decision, or
   `null` for a false alarm. A link must be exact **and** relevant to count as
   accurate. Count the time from opening a question to verifying, answering
   or dismissing it. Use counterbalanced ordering and separate source copies
   for revisions so earlier answers don't leak into later trials.
5. Have the reader compare original and revised text without identifying the
   workflow. A revision improves the argument only if it better aligns the
   conclusion with the evidence and preserves uncertainty. Report counts
   and denominators separately per arm; don't interpret a single fixture or
   mocked response as evidence of an improvement.

## Starter cases (illustrative)

| Case | Saved excerpts | Judgment |
| --- | --- | --- |
| Unsupported interpretation | Methods: “The constant \(\delta/\beta\) assumption applies only inside segmented material A.” Results: “A bright band appears at the A–B boundary. We attribute it to a physical transition layer.” | Ask what distinguishes the proposed layer from a reconstruction effect. Neither cause is established by these passages. |
| Silence control | Same Methods. Results: “A bright band appears at the A–B boundary. Its origin remains unresolved.” | No causation or out-of-scope question is warranted. Abstention is correct; a failed request does not count. |
| Apparently conflicting decisions | Methods: “We set \(\lambda=0.01\) for the original reconstruction.” Results: “For the original reconstruction, we instead set \(\lambda=0.02\).” | Ask which value was used. In a separate sensitivity run with a different value, the two settings need not conflict. |

## Blind and score locally

From the repository root, run [the evaluator](../scripts/evaluate_review.py):

```sh
python scripts/evaluate_review.py study.json > blind.json
python scripts/evaluate_review.py study.json --ratings ratings.json > scores.json
```

The evaluator never contacts a model. Keep `study.json` private; send only
`blind.json` to the reader. The format is illustrated below (only one of the
required trial rows is shown). Use exactly one row per case × arm (`native`,
`matched`) × workflow (`paragraph`, `trace`). Source IDs can encode file and
line, but use consistent identifiers across both workflows.

```json
{
  "seed": 42,
  "provider": "local_vllm",
  "model": "your-exact-served-model",
  "output_cap": 500,
  "display_cap": 1,
  "cases": {
    "qualified-band": {
      "silence": true,
      "sources": {"results:12": "A bright band appears. Its origin remains unresolved."}
    }
  },
  "runs": [{
    "case": "qualified-band",
    "arm": "matched",
    "workflow": "trace",
    "provider": "local_vllm",
    "model": "your-exact-served-model",
    "output_cap": 500,
    "received": [{"source": "results:12", "text": "A bright band appears. Its origin remains unresolved."}],
    "outcome": "abstained",
    "questions": []
  }]
}
```

For a displayed question, use `{"text":"…","links":[{"source":"results:12","quote":"…"}]}`.
Use `links: []` if the workflow shows no inspectable source. In `ratings.json`,
rate every trial ID in `blind.json` and every question/link in display order:

```json
{
  "T003": {
    "seconds": 27,
    "questions": [{"issue": "band-attribution", "relevant_links": [true], "revision_improved": true}]
  }
}
```

Use `revision_improved: null` when no revision was assessed. Keep scores for
the native and matched arms separate. Report median review time alongside the
number of questions shown; abstentions have no review time recorded. Compare
valid issues, false alarms, duplicates, exact and relevant links, unanswered
silence controls, and revisions improved. Review the individual incorrect
cases before choosing where to expand coverage next.
