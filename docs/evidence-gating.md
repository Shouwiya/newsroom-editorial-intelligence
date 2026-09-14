# Phase 3A — harder retrieval and experimental abstention

## Outcome

Implemented and evaluated, **not a reliable answer-sufficiency detector yet**. Raw retrieval
works well on the harder authored synthetic questions, but a single similarity threshold
rejects too many valid questions. No generation, agents, UI, cloud deployment, schema change,
or live database mutation was added. Do not move directly to generation on the strength of
the precision number below.

## Benchmark and isolation

`apps/api/evaluation/retrieval-hard-v1.json` contains 80 individually written questions:
40 answerable and 40 unanswerable. These were authored separately from the transcript
generator, before measuring phase-3 scores. They cover paraphrases, related-story vocabulary,
specific channels, corrections, inaccessible final figures in early coverage, missing outcomes,
suppliers, costs, schedules and operational details. They are **not** an independently collected
human evaluation: the same development process had access to the fictional scenarios.

The existing reference manifest maps story/channel identities to transcript IDs and hashes.
The new benchmark supplies the new questions, answers, and required evidence-segment numbers.
Neither annotation file enters passage embedding/index creation. Search receives only a question.
Relevance requires the annotated video/transcript **and** required segment(s), including the
requested channel where specified. Merely retrieving a related story is not counted correct.

Split fixed before measurement:

- Validation: stories 0,2,4,6,8,10,12,14,16,18 (40 questions, 20 positive/20 negative).
- Test: stories 1,3,5,7,9,11,13,15,17,19 (40 questions, 20 positive/20 negative).
- All five channel versions of a story stay together. Question strings are unique.
- All source transcripts remain in the search index, as they must for retrieval; **question
  labels/scores**, not searchable source documents, are held out from threshold calibration.
- This is one small story split. Wording/category balance is not identical across splits;
  validation includes early-channel missing-final-figure cases absent from this test split.
  Do not infer population accuracy or claim the system is generally safe from these results.

## Frozen threshold selection

`calibrate` searches **validation questions only**. It enumerates midpoint thresholds between
adjacent observed validation scores, plus accept-all/reject-all boundaries. Predeclared objective:
maximize balanced accuracy `(sensitivity + specificity) / 2`; ties use higher precision, then
higher threshold. No test score enters this selection.

Selected threshold: **0.7847883403301239**, between validation scores 0.7841706275939941
and 0.7854060530662537. Accept if top-1 cosine is greater than or equal to that threshold.

The policy is saved before `test` runs. The test command consumes the frozen policy and never
calls threshold selection. Calibration records the model identity, source snapshot, organization,
validation story IDs and validation-case hash. Runtime rejects mismatched policies and inherits
the existing stale-index checks. Abstention returns `insufficient_evidence` with an **empty evidence
array**; passing returns `evidence_candidates`, not an assertion of factual sufficiency.

## Measured results (September 14, 2026)

Same pinned local BGE-small model and 200-chunk FAISS index; no re-embedding or model fine-tuning.
Recall@k is source-hit rate on answerable questions before gating, not recall over all documents.

| Metric | Validation | Held-out test |
| --- | ---: | ---: |
| Recall@1 | 20/20 (100%) | 19/20 (95%) |
| Recall@3 | 20/20 (100%) | 20/20 (100%) |
| Recall@5 | 20/20 (100%) | 20/20 (100%) |
| Answerability precision | 8/11 (72.7%) | 4/4 (100%) |
| Answerability recall | 8/20 (40%) | 4/20 (20%) |
| Specificity | 17/20 (85%) | 20/20 (100%) |
| Balanced accuracy | 62.5% | 60% |
| F1 | 51.6% | 33.3% |
| Abstention rate | 29/40 (72.5%) | 36/40 (90%) |

Test confusion counts: TP=4, FP=0, FN=16, TN=20. Only four test questions pass. End-to-end
relevant-evidence recall after gating is therefore **20%**, despite 100% raw Recall@5.
The apparent 100% detection precision has a denominator of **four**; it is not a strong résumé claim.

Top-1 cosine distributions (complete sorted scores and quartiles are saved in JSON):

| Split / class | Minimum | Median | Maximum |
| --- | ---: | ---: | ---: |
| Validation / answerable | 0.6826 | 0.7661 | 0.8045 |
| Validation / unanswerable | 0.6854 | 0.7609 | 0.8237 |
| Test / answerable | 0.6111 | 0.7380 | 0.8142 |
| Test / unanswerable | 0.6396 | 0.7250 | 0.7791 |

The distributions overlap heavily. The score often measures topic resemblance rather than
whether the requested fact is present. Threshold-only gating is conservative but insufficient.

## Actual examples

1. **Correct retrieval, accepted (test):** Maple Quay relocation paperwork question → lease
   verification, score **0.7978**. The correct source segment is included.
2. **Wrong retrieval (test):** Public Forum's Brindle school totals question → top-1 returns
   segments 6–9, **0.6450**, missing the totals. The right video was found but the wrong chunk.
   Rank 2 contains segment 2 and the actual 40-versus-28 figures, hence Recall@3 succeeds.
3. **Correct abstention (test):** Larkhaven vehicle manufacturer question, **0.6396**; no manufacturer
   is named in the corpus, so the empty-evidence decision is appropriate.
4. **False abstention (test):** Larkhaven's pre-service checks question, **0.7353**. The top chunk
   really contains “charging inspections,” but the gate rejects it.
5. **Failure to abstain (validation, explicitly not held-out):** Mereford money already paid out,
   **0.8063**. The passage discusses household allocations, not any amount disbursed, but it passes.
   There were **zero** false acceptances on this particular held-out test set; the test JSON uses
   `null` for that example rather than inventing a failure. Three occurred on validation.

## Run it (PowerShell, repository root)

Use the existing `venv/retrieval` environment and cached model from phase 2:

```powershell
$env:HF_HUB_OFFLINE = '1'
$corpusOrg = & venv/retrieval/Scripts/python.exe -c "import sqlite3; c=sqlite3.connect('file:artifacts/synthetic-transcript-corpus-v1/synthetic-transcripts.sqlite3?mode=ro',uri=True); print(c.execute('select id from organizations').fetchone()[0]); c.close()"
$scopeArgs = @('--database','artifacts/synthetic-transcript-corpus-v1/synthetic-transcripts.sqlite3','--organization-id',$corpusOrg,'--index','data/synthetic-retrieval-v1')
$refs = 'artifacts/synthetic-transcript-corpus-v1/reference-manifest.json'

# Use NEW filenames for reruns; existing artifacts are never overwritten.
venv/retrieval/Scripts/python.exe -m app.evaluate_evidence_gate calibrate @scopeArgs --references $refs --output artifacts/synthetic-transcript-corpus-v1/my-policy.json
venv/retrieval/Scripts/python.exe -m app.evaluate_evidence_gate test @scopeArgs --references $refs --policy artifacts/synthetic-transcript-corpus-v1/my-policy.json --output artifacts/synthetic-transcript-corpus-v1/my-test.json

# Ordinary gated search does not receive annotations.
venv/retrieval/Scripts/python.exe -m app.evaluate_evidence_gate search @scopeArgs --policy artifacts/synthetic-transcript-corpus-v1/evidence-gate-policy-v1.json --question 'Which manufacturer supplied the vehicles for the Larkhaven experiment?' --output artifacts/synthetic-transcript-corpus-v1/my-query.json
```

Measured artifacts: `evidence-gate-policy-v1.json` (frozen calibration and validation results),
`evidence-gate-test-v1.json` (held-out results and examples), in
`artifacts/synthetic-transcript-corpus-v1/`.

Do not tune against the now-observed test questions and continue calling them held out. Future
changes need a fresh test set or properly nested evaluation. No extra mechanism was added after
looking at this test result to make its numbers look better.

## Verification

- Six new tests cover threshold derivation/boundaries, validation-only calibration, class/score
  validation, tenant/model/snapshot rejection, empty evidence on abstention, wrong-channel
  relevance, and the complete 80-question story split. Existing isolation/cache tests still run.
- Full backend suite: **309 passed**, one upstream Starlette/AnyIO deprecation warning.
- API-wide formatting, Ruff lint and mypy (87 source files): passed.
- Actual offline BGE calibration, frozen-policy held-out evaluation and gated CLI search: run.
  The manufacturer query returned `insufficient_evidence` and an empty evidence array, saved in
  `artifacts/synthetic-transcript-corpus-v1/evidence-gate-search-v1.json`.
- Canonical verifier: invoked, but blocked at existing npm production audit failures for
  Next.js (critical) and sharp (high). Not bypassed or represented as passing.
- No live DB writes, source-corpus edits, index rebuild, frontend changes, commits or pushes.
