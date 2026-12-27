# Final configuration limitations and risks

This is a development-only audit and proposal. It is not final test-set
evaluation and does not lock the pipeline.

1. Annotation page/box uncertainty limits spatial scoring. Unresolved gold
   occurrences are excluded from page/location FN denominators, so those scores
   are not directly comparable to a fully resolved ground truth.
2. Candidate coverage is not extraction accuracy. A document can have a
   candidate while the candidate is wrong, and a missing annotation does not
   establish field absence.
3. Candidate JSONL alternatives contain same-location duplicates from multiple
   source methods. Selected records are one-per-field, but review exports must
   deduplicate alternatives before use.
4. Identifier OCR remains the largest risk. Short numeric strings, dates, and
   OCR substitutions can satisfy a label geometry rule while being the wrong
   identifier.
5. Purchase-order precision is 0.109 in the proposed development result. It
   should remain review-gated and may require a stricter threshold or document-
   family-specific rules after more genuine review evidence.
6. Heuristic confidence scores are saturated near 1.0 and are not calibrated
   probabilities. No calibration set or significance test was used.
7. Human review evidence contains only eight explicit decisions and was used
   for diagnostics/regression context, never for tuning or inference.
8. No test PDFs, test annotations, test predictions, or final test metrics were
   accessed in this audit.
