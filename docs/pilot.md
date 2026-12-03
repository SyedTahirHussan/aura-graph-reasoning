# A document lookup pilot for a utility

A document controller needs to identify the revision that applied to a single asset on a given date. The deliverable is a cited lookup for human review. The system reads documents and has no connection to plant controls.

## Run the example locally

From the repository root with the core dependency installed:

```sh
python -m pip install networkx==3.2.1
python demo.py --offline "What was the rated discharge pressure of P-101 as of 2023-04-30?"
python demo.py --offline "What was the rated discharge pressure of P-101 as of 2023-05-01?"
python -m aura.evaluate
python -m aura.evaluate --json > acceptance-results.json
```

The first answer cites `SPEC-P101-v1` (5.5 bar). The second cites `SPEC-P101-v2` (6.0 bar). The sample data describe a fictional site. They are suitable for testing retrieval, not for decisions about equipment. The evaluation and `--offline` CLI use the deterministic renderer even if external model credentials exist.

## What the acceptance check measures

The 12 hand-authored regression cases in [pilot_cases.json](../aura/pilot_cases.json) draw on the eight synthetic documents. Seven require both the expected answer text and the exact source ID. Five require withholding a value or asking for clarification and returning no citation. The report includes the question, expected outcome, observed answer and sources for each case. A failing case produces exit status 1. An invalid case file produces exit status 2.

This small development set covers a revision boundary, asset identifiers, specific field selection and missing evidence. It measures behavior on these examples. It gives no estimate of performance on unseen customer documents. Date queries use one ISO date in the form `as of YYYY-MM-DD` and apply to specification or inspection lookups. Questions and field extraction currently use English.

## Transfer the workflow to a second team

1. Ask a document owner which lookup costs time and what would justify a pilot. Agree on an owner for incorrect answers and an explicit point to stop.
2. Select approved read-only documents in an agreed environment. Record asset IDs, revision IDs, effective dates and who may read each record. Resolve missing or overlapping revision dates with the owner. The demo includes no per-user access control.
3. Adapt the sample corpus in `aura/data/corpus.py` and map document fields in `aura/ingest.py`. Keep client data out of the public repository. A subject expert should independently label a fresh, held-out set before tuning.
4. Copy the case file and replace the questions. Set `expected` to `{"text":"…","source":"…"}` for a supported answer, or `null` when the tool should withhold. Run `python -m aura.evaluate --cases path/to/cases.json --json`.
5. Compare with the team's usual manual lookup on the same questions. Measure correct answer plus correct revision, appropriate withholding, and median reviewer time. Define thresholds with the client before testing. Review wrong-revision answers individually before deciding whether to continue.

Keep the corpus mapping, versioned code, case file, report and a short training example together. For a KISSKI-hosted pilot, first confirm data permissions and where processing may take place. A hosted language service would be an optional integration after the client approves it.
