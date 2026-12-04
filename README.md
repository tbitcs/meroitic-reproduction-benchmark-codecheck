# Spec 097 Meroitic reproduction benchmark — CODECHECK package

This repository is the self-contained workflow package for the
computational results of:

> Tristen Kyle Pierson, *Reproducing a Computational Meroitic Study,
> Then Testing Its Corpus: A Reproduction Benchmark and Decipherment
> Campaign with Registered Verdicts.*
> https://doi.org/10.5281/zenodo.24450095

It contains the benchmark's frozen analysis pipeline, the licensed
inputs it runs on, and a single runner that regenerates the two
in-scope result files declared in `codecheck.yml`. A codechecker
needs nothing outside this repository.

## How to run

```sh
python3 run_codecheck.py
```

That is the whole workflow. It writes, under `outputs/`:

- `stage-4-2-vocabulary-results.json` — the Stage 4.2 vocabulary
  tests (see "Scope" for exactly which legs of Stage 4.2 this is).
- `stage-4-4-results.json` — the Stage 4.4 held-out scores.
- `stage43-candidates.json` — an intermediate (the Stage 4.3
  candidate list that Stage 4.4 scores), kept for inspection; it is
  not a manifest output.

Expected values, from the paper: the R1 (Northern East Sudanic)
vocabulary test gives S = 4 of 12 concepts, permutation
p = 0.032596740325967405; the R2 (Afroasiatic) test gives S = 1 of
12, p = 0.824017598240176 (10,000 permutations, seed 20261120 in
both). In the Stage 4.4 results, the candidate *soreyi* is the one
PARTIALLY SUPPORTED row (10 held-out occurrences, all funerary);
*asoreyi* (2), *xolkete* (1), *xolkte* (1) and *wisi* (0) are
UNSUPPORTED; the anchor *ato* occurs 11 times across the held-out
strata in the anchor controls.

## Environment

CPython 3.12, standard library only. There are no third-party
dependencies; `requirements.txt` records this. The pipeline's
permutation tests use a fixed seed, so the outputs are deterministic
and should match the values above exactly.

## Contents

- `pipeline-v2.py` — the benchmark's frozen Stage 4 pipeline. The
  frozen original has SHA-256
  `74b831da221f0708b2c5a9f7e9f1a7772175fe2097783f101d33588769e1642e`.
  The copy in this package differs from the frozen original in
  exactly four lines: the header block that pointed at the original
  workstation's absolute paths now resolves the package's own
  layout (`data/kovetsky`, `data/asjp`, `outputs`). No computation
  differs. `diff` against the frozen original shows only those
  lines.
- `run_codecheck.py` — the runner. It imports the pipeline as a
  module (the method the programme's own comparison drivers used)
  and calls its functions; it reimplements no scoring.
- `data/kovetsky/` — the inscription corpus and apparatus the
  pipeline reads, from the Kovetsky Meroitic corpus repository at
  commit `145af0836c071e7c9796d37d4b36add00d347c8a`:
  `data/inscriptions.jsonl` (652 inscriptions), `data/gold_lexicon.json`,
  `data/gold_morphology.json`, and `data/nes/meroitic_wiktionary.tsv`.
- `data/asjp/forms.csv` — the comparator wordlists, an extract of
  the ASJP CLDF forms table holding exactly the rows for the 13
  registered comparator languages (870 rows). The pipeline filters
  this table by language ID in any case, so the extract changes no
  computation; the full table is the ASJP database release.
- `codecheck.yml` — the CODECHECK manifest.

## Data licences

- Kovetsky corpus data (`data/kovetsky/`): CC BY 4.0 (data) / MIT
  (code), per the source repository; its licence file is included
  at `data/kovetsky/KOVETSKY-LICENSE`.
- ASJP wordlists (`data/asjp/forms.csv`): CC BY 4.0 (ASJP / CLDF).
- The Meroitic Wiktionary extract inside the Kovetsky data:
  CC BY-SA, as marked in the source data.
- This package's own code: MIT (see `LICENSE`).

## Scope — what is in this package, and what is not

In scope, and reproduced by the runner:

- The Stage 4.2 **vocabulary tests** (claim group R-C in the
  paper's terms): the two family tests above, run entirely on the
  licensed inputs in this repository.
- The Stage 4.4 **held-out scores** (claim group R-D), with the
  Stage 4.3 candidate generation they score, run entirely on the
  Kovetsky inscription corpus in this repository.

Out of scope, deliberately:

- The Stage 4.2 **phonotactic leg**. Its word basis includes
  example phrases drawn from a third-party corpus (Otten &
  Anastasopoulos) for which no redistribution licence is held, so
  neither that corpus nor any output depending on it is included.
  The same exclusion covers the paper's claim groups R-A and R-B
  and the phrase-side legs of R-C, which depend on that corpus.
  The exclusion is stated here so a checker is never asked to
  acquire an unlicensed corpus: everything this package's workflow
  needs is inside it, under the licences above.
- Any judgement about what the results mean. This package supports
  comparing regenerated outputs against the paper's reported
  outputs, nothing more.
