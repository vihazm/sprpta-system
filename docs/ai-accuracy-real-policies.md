# AI accuracy on the 10 real policy PDFs

Measured with `python -m app.scripts.evaluate_policies <pdf folder>` (from `backend`, needs Ollama). No database is used:
the PDFs are split with the upload splitter (720 clauses), embedded with bge-m3, and ranked as `policy_rag.find_clauses`
does (threshold 0.55, top 3). `gemma3:12b` then writes the suggestion with `policy_rag.write_suggestion`.

Test set: 37 complaints written by hand (English and Sinhala): 32 that a clause answers and 5 that no clause answers.
A clause counts as right when it comes from an accepted document and contains the expected wording (checked by wording, not
by clause number, because the splitter numbers table rows differently from the gazette).

## Result (first run, 2026-12-04)

| Measure | Result |
|---|---|
| Right clause ranked first | 9 / 32 (28%) |
| Right clause in the top 3 (retrieval recall) | 20 / 32 (63%) |
| Model cited a right clause | 18 / 32 (56%) |
| Model cited only other clauses | 12 / 32 |
| Model cited nothing | 2 / 32 |
| Unrelated complaints: no clause cited (correct) | 5 / 5 |
| Unrelated complaints that still passed the 0.55 threshold | 5 / 5 |

In all 12 retrieval misses a right clause exists in the index (rank 4 to 137 of 720), so the splitter did not lose them.

## What goes wrong

1. **Short generic table rows act as magnets.** "Non-availability of the log sheet in the bus." (doc 10) is in the top 3 for
   almost every bus complaint, even an umbrella. The threshold 0.55 cannot separate relevant from unrelated (all 5 unrelated
   complaints passed), so only the model's own refusal prevents false citations.
2. **Long merged clauses score low.** The clause that answers "the conductor charged more than the fare" (doc 10, 6.6) is merged
   with its neighbours and ranks 106th. Same for the ticket rule (rank 16) and bribes (rank 137).
3. **The wrong document is cited.** Complaints about buses were answered with three-wheeler rows (uniform, loud noise, alcohol).
4. **Model cites the best of a bad top 3.** In 4 cases it cited a plausible but wrong clause (running without a permit for an
   unauthorised stop; the fare-table clause for a missing destination board).
5. Two timetable complaints (11, 12) were cited to "Failure to make the departure of the trips on due time", which is
   arguably right but is counted wrong by the strict wording check.

## Honest reading

The AI never cited a clause for an unrelated complaint (0/5), which is the safe direction. For real complaints it cites a
right clause about half the time, so an officer must always check the cited text. Ideas to try next: tag each clause with its
document title in the embedded text, hybrid keyword search, retrieve a larger top-k and let the model choose, and finer
splitting of merged clauses.

## After the improvements (same 37 complaints, same day)

Three changes: the document name is put in front of each clause when it is embedded (`embedding_text` in the admin
route), the closest 20 clauses are re-ordered by shared wording (`policy_rag.rerank`), and the prompt names the document
of each clause.

| Measure | Before | Document name only | All three |
|---|---|---|---|
| Right clause ranked first | 9 / 32 | 20 / 32 | 19 / 32 |
| Right clause in the top 3 | 20 / 32 | 23 / 32 | 24 / 32 |
| Model cited a right clause | 18 / 32 (56%) | 22 / 32 (69%) | 24 / 32 (75%) |
| Model cited only other clauses | 12 / 32 | 7 / 32 | 4 / 32 |
| Unrelated complaints passing the 0.55 threshold | 5 / 5 | 2 / 5 | 2 / 5 |
| Unrelated complaints with a clause cited | 0 / 5 | 0 / 5 | 0 / 5 |

Re-ranking alone (no document name) also reached 24 / 32 cited, but 5 / 5 unrelated complaints still passed the
threshold and 6 wrong clauses were cited, so the two changes are kept together.

Policy versions indexed before this change must be indexed again (new draft, review, Index, Activate), because their stored
vectors were made without the document name. The stored clause text is not changed.

Still not good enough: 4 of 32 complaints get no citation and 4 get a different clause, and the test set is small (32), so
one complaint is about 3 points. Compare `python -m app.scripts.evaluate_policies <folder> --no-title --no-rerank`
(the old behaviour) with the default run before trusting any further change.

## After the splitter change and the upload of the 7 policies in use (2026-12-04)

Measured on the 7 documents that are active in the database (2 Statute 1996, 3 offences 2024, 4 fees 2023, 6 three-wheelers,
8 rules 2007, 9 driver and conductor regulations, 10 regulations 1998; 593 clauses). The splitter now separates a numbered list
that was run into one line (6.1, 6.2, ...) and drops blank form fields.

| Measure | Result |
|---|---|
| Right clause ranked first | 17 / 32 |
| Right clause in the top 3 | 24 / 32 |
| Model cited a right clause | 24 / 32 (75%) |
| Model cited only other clauses | 5 / 32 |
| Model cited nothing | 3 / 32 |
| Unrelated complaints with a clause cited | 0 / 5 |

Same 75% as before the splitter change, so on this small test set the splitter change did not show. Giving the model the top 6
clauses instead of 3 did not help: the right clause was in the list for 25 / 32, but the model cited a right one in only
22 / 32 (7 cited only other clauses). `CLAUSE_LIMIT` stays 3.

Remaining misses: the fare-overcharge complaint (the right clause, 1998 regulations 6.6, is ranked low), bribes, loud radio,
an unauthorised stop, a surcharge question, and three where the right clause is not in the top 3 (a Sinhala footboard
complaint, the pregnant-woman seat, a dirty bus). Next ideas: a stronger chat model, more complaints in the test set (32 is
small: one complaint is about 3 points), and checking by hand whether complaints marked wrong were actually answered well.

## Threshold, other trials, reasons and the fee fix (2026-12-04)

All on the same 37 complaints and the 7 active documents.

| Trial | Cited a right clause | Unrelated complaints with a clause | Decision |
|---|---|---|---|
| Similarity threshold 0.55 (before) | 24 / 32 | 0 / 5 | |
| Threshold 0.50 | 25 / 32 | 1 / 5 | |
| **Threshold 0.45** | **27 / 32 (84%)** | 1 / 5 | **Adopted** (`AI_MIN_SIMILARITY`): the model decides whether a clause applies |
| Query rewriting (complaint and its rewrite) | 26 / 32 at top 3 | 4 / 5 | Rejected: the model invented regulation numbers |
| One-line summary of each clause, embedded | 23 / 32 at top 3 (24 without) | | Rejected: 55 minutes to write 593 summaries and no gain |
| Sinhala legacy-font conversion | | | Not useful: that font is only the gazette header (about 4% of the text) |
| Re-reading the scans with OCR | 26 / 32 | 2 / 5 | Not adopted: the text is cleaner but the retrieval is worse |
| A reason for each cited clause ("Why it applies") | 26 / 32 | 1 / 5 | Kept: the one complaint that changed was a model time-out, run alone it cited the right clause |

A suggestion with reasons takes 20-28 seconds on the RTX 4050 (6 GB), so `AI_TIMEOUT_SECONDS` is now 60.

**Fines were missing from the index.** The splitter dropped every line that appeared on half of the pages, and a fee table
repeats "1000.00" and "above offence for the first time" on many pages, so clauses such as offence 24 (smoking: Rs. 1,000,
3,000 and 5,000) had no amounts. Only lines at the top or bottom of a page count as running headers now. After uploading the
corrected offences document, retrieval recall (no model) is 26 / 32 instead of 27 / 32: the clauses are longer, so one
complaint moved out of the top 3. Then tried: leaving the amounts and the wording every fee row repeats ("Administrative Service Fee which may be levied at the
breach of the", "above offence for the first time", "i.", "ii.") out of the text that is embedded; the stored clause keeps them
(`embedding_text`). Retrieval without the model: right clause first 22 / 32 (was 21), in the top 3 still 26 / 32. The offence
8 and the cracked-bell offence moved by one place each way, which on 32 complaints is noise, so the change stays because it
makes the offence rows rank higher (smoking offence 24: similarity 0.56 to 0.63). The live clauses were re-embedded. Model
accuracy was not measured again after this change.
