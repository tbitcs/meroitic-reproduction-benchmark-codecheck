#!/usr/bin/env python3
"""CODECHECK runner for the Spec 097 Meroitic reproduction benchmark.

Reproduces the two in-scope output files declared in codecheck.yml:

  outputs/stage-4-2-vocabulary-results.json
      The Stage 4.2 vocabulary legs only (R1 Northern East Sudanic
      attested, R2 Afroasiatic): the frozen pipeline's own gloss_score
      and perm_p functions, executed unchanged. The Stage 4.2
      phonotactic leg is NOT reproduced here: its word basis includes
      example phrases from a corpus the authors do not hold a licence
      to redistribute, so that leg is out of scope for this package
      (see README, "Scope").

  outputs/stage-4-4-results.json
      The Stage 4.4 held-out scores, produced by the frozen pipeline's
      own stage43() candidate generation followed by stage44(),
      unchanged. (stage44 writes stage44-results.json; this runner
      renames it to the manifest name.)

The frozen pipeline (pipeline-v2.py, SHA-256 of the frozen original
74b831da221f0708b2c5a9f7e9f1a7772175fe2097783f101d33588769e1642e) is
imported as a module with its mode dispatch neutralised, the same
method the programme's own OD-16 comparison driver used. No scoring
code is reimplemented in this runner.

Requires: Python 3.12, standard library only.
Run:  python3 run_codecheck.py
"""
import sys, os, json, importlib.util

HERE = os.path.dirname(os.path.abspath(__file__))

sys.argv = ["pipeline-v2.py", "import-only"]
spec = importlib.util.spec_from_file_location(
    "pipeline_v2", os.path.join(HERE, "pipeline-v2.py"))
P = importlib.util.module_from_spec(spec)
spec.loader.exec_module(P)

os.makedirs(P.OUT, exist_ok=True)

# ---- Stage 4.2 vocabulary legs (the frozen stage42() function's own
# ---- vocabulary blocks, verbatim expressions) ----
vocab = P.build_vocab()
nes = P.asjp_forms(P.NES_LANGS)
aa = P.asjp_forms(P.AA_LANGS)
S1, per1, _ = P.gloss_score(vocab, nes)
p1 = P.perm_p(vocab, nes, S1)
S2, per2, _ = P.gloss_score(vocab, aa)
p2 = P.perm_p(vocab, aa, S2)
vocab_out = {
    "vocab_R1_attested": {
        "S": S1, "of_concepts": 12, "p": p1,
        "per_concept": {str(k): v for k, v in per1.items()},
        "pass": bool(p1 < 0.01 and S1 >= 5)},
    "vocab_R2_afroasiatic": {
        "S": S2, "of_concepts": 12, "p": p2,
        "per_concept": {str(k): v for k, v in per2.items()},
        "pass": bool(p2 < 0.01 and S2 >= 5)},
}
with open(os.path.join(P.OUT, "stage-4-2-vocabulary-results.json"), "w", encoding="utf-8") as fh:
    json.dump(vocab_out, fh, indent=1)
print("stage-4-2-vocabulary-results.json written:",
      "R1 S =", S1, "p =", p1, "| R2 S =", S2, "p =", p2)

# ---- Stage 4.3 candidate generation + Stage 4.4 held-out scoring ----
P.stage43()
P.stage44()
os.replace(os.path.join(P.OUT, "stage44-results.json"),
           os.path.join(P.OUT, "stage-4-4-results.json"))
print("stage-4-4-results.json written")
