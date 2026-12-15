# Writing Playbook: Papers the Maritime-C Way

This file goes with `RESEARCH_PLAYBOOK.md`. That file covers the runs. This one covers how a paper is planned, written, checked, revised and shipped. It is based on how the Maritime-C paper went from pre-registration to a 6-page conference version and a 13-page journal version, built from one LaTeX source.

How to use it:
- When you start writing, attach this file in Claude chat and say "write it the Maritime-C way".
- Keep it in the repo as `docs/WRITING_PLAYBOOK.md`.
- Section 17 has the prompts you give Claude chat for each writing step.

---

## 1. Who does what in writing

| Who | Does | Never does |
|---|---|---|
| Claude chat | Outline, all prose, interpretation, structure, cutting to the page limit, revision plans, emails, response letters. Builds the PDFs and the Overleaf zip. | Types a number. Cites a paper it has not checked. |
| Claude Code (ZBOX or Mac) | Generates `numbers.tex`, `tables/*.tex`, figures and `RESULTS_MACROS.md` from the result files. Writes the experiment summaries (`<EXP>_summary.md`). | Writes paper prose. |
| Anara (MCP, used by Claude chat) | Literature search, reading full texts, checking every reference against publisher records. | |
| You | Choose the scope, venue, title and claims you can defend. Check the final PDF. Send it to supervisors. | |

The rule behind this split: prose is interpretation, so it lives in Claude chat. Numbers are data, so they come only from scripts.

---

## 2. The paper lifecycle

| Step | When | Output |
|---|---|---|
| 1 Outline | Right after the main pre-registration | Title, research questions, contribution list, section plan, list of tables and figures. Every claim slot is tied to a planned number. |
| 2 Skeleton | Before results exist | All sections drafted in LaTeX. Every unknown number is a `\todo{}` macro or an undefined macro, so the draft compiles and shows the gaps in red. |
| 3 Fill | When the paper bundle arrives | Macros replace the todos. Text is rewritten to match what the data actually says, not what was hoped. |
| 4 Self-check | After filling | The claims audit (section 6.3), the reference check with Anara, the build checks. Zero TODO markers. |
| 5 External review | Before the supervisor sees it | Two or more independent reviews pasted in (other models or people), then a revision plan ranked by cost and value. |
| 6 Two versions | Once the content is stable | Conference version that fits its page limit, journal version with the full detail, both from one source. |
| 7 Supervisor draft | | Short email plus PDF. Ask for critical feedback. |
| 8 Extensions | After the review gaps are known | Follow-up experiments written into the journal version only. |
| 9 Venue and submission | After supervisor feedback | Template switch if needed, final checks, submission. |
| 10 Reviews and rebuttal | After decision | Response letter, revision, camera-ready version. |

---

## 3. Source structure

```
paper/
  main_conference.tex      # \newif\ifjournal \journalfalse, \documentclass[conference]{IEEEtran}
  main_journal.tex         # \journaltrue, \documentclass[journal]{IEEEtran}, author with \thanks
  preamble.tex             # packages, \todo, \input{numbers}, \input{numbers_ext}, \graphicspath
  numbers.tex              # GENERATED main-study macros
  numbers_ext.tex          # GENERATED follow-up macros
  RESULTS_MACROS.md        # every macro: value, source file, definition
  RESULTS_MACROS_EXT.md
  sections/
    frontmatter.tex        # abstract (separate conference and journal versions) + keywords
    intro.tex  related.tex  method.tex  setup.tex  results.tex
    followup.tex           # journal only, \input inside results.tex
    conclusion.tex  acknowledgment.tex
  tables/*.tex             # GENERATED, tabular only, booktabs, no float
  figures/*.pdf            # GENERATED, vector
  scripts/gen_ext.py       # regenerates numbers_ext.tex, tables and figures from ext_data/
  ext_data/                # copies of the summary .md and .csv files the macros come from
  refs.bib
```

Rules:
- The float (`table`, `figure`), caption and label live in the section file. The generated file holds only the `tabular` or the PDF. So a caption change never needs a rerun, and a rerun never breaks a caption.
- `preamble.tex` defines `\todo{}` in red. An unknown value is always a visible marker, never a guess.
- Sections are inputs, so the conference and journal versions cannot drift apart.

---

## 4. Section recipes

### 4.1 Title
- A plain statement of what the paper does, not a question. Lesson: "Do synthetic corruptions predict real failures?" became "Robustness of USV Obstacle Segmentation to Synthetic and Real Marine Image Degradation".
- Name the domain (USV), the task (obstacle segmentation) and the angle (synthetic vs real). Avoid "towards", "novel", "a new".

### 4.2 Abstract
- Order:
  1. Context (one sentence).
  2. Gap (one sentence).
  3. What we did (two or three sentences, with counts as macros).
  4. Main result with numbers.
  5. The surprising or negative result.
  6. One practical consequence.
- Journal: at most 250 words (IEEE). Conference: shorter.
- Write a separate abstract for each version with `\ifjournal ... \else ... \fi` when the journal has more results. Lesson: the conference abstract plus journal sentences reached 291 words; a rewritten journal abstract came in at 247.
- Count with `pdftotext -l 1 main_journal.pdf - | awk '/^Abstract/,/^Index Terms/' | wc -w`.

### 4.3 Introduction
1. The problem in the real world (2 or 3 sentences, with citations).
2. What current benchmarks measure and what they miss.
3. Closest prior work, stated fairly, and the exact gap ("as far as we know").
4. Research questions as a list. At most 3 or 4.
5. Contributions as a list. Each one is concrete and checkable. The journal version can add one more sentence per item.
6. Roadmap paragraph (journal only).

### 4.4 Related work
- One paragraph per strand. Each one ends with how this paper differs.
- Journal: a comparison table of prior work against our features. If a cell is based only on an abstract, mark it with an asterisk and say so in the caption.
- Cite fairly. Lesson: Wang et al. was first described wrongly; the journal extension added 10 USV-specific corruptions, and the text had to say exactly that.

### 4.5 Method
- Each component: what it models, the physical basis with a citation, the parameters, the severity mapping.
- Formulas must be checked against the source. Lesson: the Cox-Munk slope variance was first written incorrectly; the sum of the crosswind and upwind components is the right quantity.
- All parameters go in one table, so the work can be reproduced without code.
- State what was frozen and when.

### 4.6 Experimental setup
- Models (journal: a full table with params, GFLOPs and clean metrics), training recipe, data splits and exclusions, metrics with exact definitions, statistics (bootstrap type, B, seed, CI type), and the pre-registration statement.
- Report differences between model groups as confounds here, before the results show them.

### 4.7 Results
- One subsection per research question, plus "why X fails" style subsections for the main surprise.
- Each paragraph:
  1. The answer in one sentence.
  2. The numbers with intervals.
  3. What it means.
  4. What it does not show.
- Put negative and mixed results in the same place and at the same length as positive ones.
- Checks that were not planned are labelled post hoc in the text and in the caption.
- End with Limitations as a subsection (it does not count as a numbered section).

### 4.8 Follow-up experiments (journal)
- One subsection "Follow-up experiments" inside Results, with run-in sub-subsections. This keeps the 6-section limit.
- Open with how they were pre-registered and what is post hoc.
- Each part: question, design, the pre-registered verdict, then any post-hoc check, then the meaning.

### 4.9 Conclusion
- Restate the main answer in the paper's own careful wording.
- One paragraph on what the follow-ups changed (journal).
- One or two recommendations for the field.
- A short future work list that does not promise what is already done.

### 4.10 Acknowledgment
- AI disclosure: Claude drafted the text and code, Anara found and checked the literature, and the author verified everything.
- No TODO markers anywhere, including here.

---

## 5. Sentence and style rules

- ASD-STE100 register:
  - one idea per sentence, active voice, simple tenses;
  - most sentences of 20 words or fewer;
  - define a term once and use the same word every time (do not switch between "robustness", "resilience" and "stability").
- No em-dashes or en-dashes in prose. Write ranges as "from 0.59 to 0.88". Check with `grep -n -- '--\|—\|–' sections/*.tex`. In tables, write "n/a" instead of "--".
- No bold in the body text. No ORCID. The affiliation starts with "School of Engineering,".
- At most 6 numbered sections. Add subsections, not sections.
- Numbers with intervals: `\rhoDark{} (\rhoDarkLo{} to \rhoDarkHi{})`. Put the symbol outside the macro: `$\rho$ = \rhoDark{}`, because a macro that holds `$-$` breaks inside math mode.
- Signed changes: write "changed by $-$0.20", never "fell by $-$0.20".
- Words to avoid unless they are literally true:
  - "significant" (use it only for a test with a stated rule);
  - "novel", "first" (use "as far as we know");
  - "prove", "demonstrate" (use "show", "suggest");
  - "robust" as praise;
  - filler such as "notably", "furthermore", "crucial", "leverage", "delve", "in order to".
- Hedges that are honest, not vague: "in our evaluation", "on the available real subsets", "with three models, this comparison is descriptive".
- One spelling standard per paper (British or American). Check it once before submission.

---

## 6. Claims discipline

### 6.1 The claim ladder
| Evidence | Words to use |
|---|---|
| Pre-registered rule met | "supported", "the hypothesis holds by its rule" |
| Rule met on the mean but not per model | "supported by its rule; per model, the result is weaker" |
| Interval includes zero | "we find no reliable difference", never "no difference" |
| Inside seed noise | "within seed noise" |
| Post-hoc check | "in a post-hoc check" + label in the caption |
| n too small | "descriptive only" |

### 6.2 Report the uncomfortable parts
- Confounds that you cannot separate get a sentence of their own ("we cannot separate the effect of the architecture from the effect of the augmentation").
- If a later check weakens an earlier result, say so where the earlier result appears (Maritime-C: the scene-matched check removed the only RQ3 interval above zero; the RQ3 text now points to it).
- Do not rewrite a negative result as a contribution unless the reasoning really holds, and then say both.

### 6.3 Claims audit (before every send-out)
For each sentence that states a result:
1. Which macro or table cell holds the number?
2. Which summary file and commit does that macro come from?
3. Does the sentence say more than the number shows (direction, size, generality)?
4. Is the label right (main, follow-up, post hoc, descriptive)?

Lessons from Maritime-C, all found by this audit:
- the low-light ranking (SegFormer-B1 above eWaSR);
- the RQ2 roll blur result (WaSR-T is more robust there);
- the Wang et al. corruption count;
- the Cox-Munk formula;
- the seed-noise sentence overstated for glitter;
- "best embedded candidate" changed when RSOS-Net arrived.

---

## 7. Numbers in the text

- Every number in prose, tables and captions is a macro from `numbers.tex` or `numbers_ext.tex`. That includes counts such as "14 models" (`\nModels{}`).
- Macro names are readable: `\eFourBDRrealGlitterMean`, not table coordinates such as `\eFourBTCRBCD`.
- Formats:
  - Q, CE, mCE and percentages to 1 decimal;
  - ρ, τ, R and differences to 2 decimals;
  - counts as integers;
  - negatives as `$-$`;
  - signed differences with `+`.
- Round half up from the printed summary value, with Python `Decimal`. Lesson: float formatting turned 41.55 into 41.5, while the summary said 41.55.
- `RESULTS_MACROS.md` lists every macro with its value and source, so a reviewer question ("where does 0.19 come from?") takes one lookup.
- If a number is missing from the bundle, it stays out of the paper or stays a `\todo{}`. Lesson: the E2a latency summary was missing, so the latency table waited instead of being typed from a chat report.

---

## 8. Tables and figures

- **Tables:**
  - booktabs (`\toprule`, `\midrule`, `\bottomrule`), no vertical lines, `@{}` at the edges;
  - wide tables use `table*` with `\resizebox{\textwidth}{!}{...}`, narrow ones `\resizebox{\columnwidth}{!}{...}` only when needed;
  - check that the log has 0 overfull boxes.
- **Figures:**
  - generated vector PDF, serif font at 7 to 8 pt, sized for `\columnwidth` (3.4 in) or `\textwidth`;
  - labels in paper names ("SegFormer-B1"), never code names ("segformer_b1_s0");
  - colour-blind safe colours, and never colour alone to carry meaning.
- **Captions** are self-contained: what is shown, units, how to read it, what the markers mean, what the label is (follow-up, post hoc). The reader should not need the text to read the figure.
- **Example images** must show the condition clearly. Lesson: the harbour close-up hid the haze; an open-sea image replaced it.
- **Check every rendered figure** by looking at it (pdftoppm to PNG) before it goes in. Lesson: a y-axis label was clipped.

---

## 9. Two versions from one source

- `\ifjournal ... \fi` for journal-only content. `\ifjournal ... \else ... \fi` when the versions need different wording (abstract, limitations, future work).
- Journal-only by default: roadmap, comparison table, full models table, extra figures, secondary tables, the sensitivity table, the follow-up experiments, the longer limitations.
- Cutting the conference version to its page limit, in this order:
  1. configuration prose;
  2. secondary figures;
  3. secondary tables;
  4. related-work detail;
  5. contribution detail;
  6. results text, last.

  Figures go before citations.
- After any journal edit, prove the conference version did not change:
  `diff <(pdftotext old_conference.pdf -) <(pdftotext main_conference.pdf -)`.
- The bibliography is shared. Journal-only citations appear only in the journal output, because unused entries are not printed.

---

## 10. References with Anara

1. Search with Anara for each strand of related work. Read the full text where possible, not just the abstract.
2. For every entry, check against the publisher record:
   - authors in order;
   - title;
   - venue;
   - volume, issue, pages;
   - year;
   - DOI.

   Lessons: several page ranges and volumes were wrong in the first draft (WaSR-T pages, RSOS-Net volume and year, the Bintan USV authors).
3. Flag preprints and check whether a peer-reviewed version exists. Remove predatory or non-indexed venues.
4. Key scheme: `authorYEARword` (`zust2022wasrt`). One entry per work.
5. Cite only what you have read. If a claim relies on an abstract only, say so in the text or caption.
6. Classic sources get their original reference (Koschmieder 1924, Middleton 1952) next to the modern one.
7. Run the check again after every revision that adds citations. New entries (for example DINOv2, DPT) are "not yet checked" until Anara confirms them.

---

## 11. Review loop

### 11.1 Self-review checklist
- [ ] Each research question has a direct answer sentence in Results and in the Conclusion
- [ ] Every contribution in the intro is delivered in the body
- [ ] Claims audit done (6.3)
- [ ] Limitations list every known confound, the sample sizes and the seed count
- [ ] No TODO markers, 0 overfull boxes, 0 undefined references, no dashes
- [ ] Abstract word count and page count within the limits

### 11.2 External reviews
- Get at least two independent reviews before the supervisor sees the paper. Use different models or people, and ask them to act as hostile reviewers for the target venue.
- Paste them into Claude chat. Claude chat merges them into a revision plan (Project doc `claude/<project>-revision-plan.md`) with:
  - what both reviews agree on;
  - each item ranked by cost (writing only / analysis only / GPU hours) and value;
  - the minimum publishable revision;
  - open decisions for you (code release, venue).
- Do the cheap, high-value items first: claim softening, missing confounds, analysis-only checks. Then plan GPU phases for the rest.

---

## 12. Venue choice

- Decide after supervisor feedback. Keep both versions ready so the choice costs only a template switch.
- Compare:
  - quartile (check the current SJR or JCR, it changes);
  - typical time from submission to decision;
  - page limit and over-length fees;
  - open access cost;
  - whether a conference paper can be extended into the journal.
- Maritime-C shortlist for reference:
  - fast: RA-L (6 to 8 pages, fast review, IROS option);
  - journals: IEEE JOE, Ocean Engineering, Expert Systems with Applications, EAAI, T-ITS;
  - conferences: IROS 2027, OCEANS 2027 as a fallback.
- Check the venue's AI disclosure policy and its rules on prior preprints before you submit.

---

## 13. Supervisor email

Rules: title + name ("Dr. Kiyan"); short, plain text, no bold; ask for critical feedback, not approval; end with a low-friction next step.

```
Subject: Draft for feedback: <short title>

Dear Dr. <Name>,

I attach a draft of <paper> (<N> pages, <conference/journal> format).
It studies <one sentence>. The main result is <one sentence, with the honest caveat>.

I would value your critical view on two points:
1. <the claim you are least sure of>
2. <a scope or venue question>

If it helps, I can walk you through it in 15 minutes this week.

Kind regards,
Ayman Mohammed
```

---

## 14. Response to reviewers

- Make a table per reviewer: comment (quoted), response, change made, and where it is (section, page, line).
- Agree where they are right and say what changed. Where you disagree, give evidence (a number, a check, a citation), not opinion.
- Never add a new claim in a response that is not also in the paper.
- New analyses for the rebuttal follow the same rules: pre-register if possible, otherwise label post hoc.
- Mark changes in the revised PDF if the venue asks (`latexdiff old.tex new.tex > diff.tex`).

---

## 15. Build and ship

- Build: `pdflatex`, `bibtex`, `pdflatex`, `pdflatex` for each version.
- Checks:
  - `grep -c TODO` on the pdftotext output = 0;
  - log: 0 overfull, 0 undefined;
  - page count;
  - abstract word count;
  - dash grep;
  - conference diff if it should not change.
- Test-compile the Overleaf zip in an empty folder before sending it.
- Deliverables each round: the PDF(s), the Overleaf zip (sources, generated numbers, tables, figures, `ext_data/`, generator scripts), and the updated results summary in the Claude Project.
- Use file names with the version: `<Project>_conference_final.pdf`, `<Project>_journal_v2_extensions.pdf`, `<Project>_overleaf_v2.zip`.

---

## 16. Writing and the run phases together

- Write the skeleton while the main runs go. Do not wait for results to write the method and setup.
- When the paper bundle lands, fill in the text the same day. The summary files are fresh, and any gaps can still be asked for in the next prompt.
- A follow-up phase report from the ZBOX becomes journal text within one session. Copy the summaries into `ext_data/`, regenerate the macros, write the sub-subsection.
- Keep a short "paper state" block at the end of the Project results summary: version, page count, what changed, what is missing.

---

## 17. Prompts for Claude chat (writing)

**Outline**
```
Using the pre-registration in notes/decisions.md (attached), draft the paper outline the Maritime-C way:
title (statement, not a question), 3 RQs, contributions, section plan within 6 sections, every table and figure,
and for each result sentence the macro it will need. IEEEtran, <venue>.
```

**Skeleton**
```
Write the full LaTeX skeleton from the outline: one source, main_conference.tex and main_journal.tex with \ifjournal,
sections as inputs, \todo{} for every unknown number. STE100 style, no dashes, no bold. Compile and send the PDF.
```

**Fill from bundle**
```
Here is the paper bundle zip. Replace every \todo with the generated macros, rewrite each result paragraph to match
what the data says (answer first, numbers with CIs, meaning, limits), run the claims audit, build both versions,
and list any sentence whose claim changed.
```

**Cut to page limit**
```
The conference version must fit <N> pages plus references. Cut in the playbook order (section 9) using \ifjournal
only; do not delete content from the journal version. Report what moved to journal-only.
```

**References**
```
Use Anara to verify every entry in refs.bib against the publisher record (authors, title, venue, volume, pages, year, DOI).
Flag preprints, remove predatory venues, fix entries, and list each change.
```

**Revise from reviews**
```
Here are <N> external reviews. Merge them into a revision plan ranked by cost and value, mark the minimum publishable
revision, apply all writing-only items now, and give the Claude Code prompts for the analysis and GPU items.
```

**Fold in follow-ups (journal)**
```
Here is the extension bundle. Write the follow-ups into the journal version only: one "Follow-up experiments" subsection
inside Results, generated macros and tables (readable macro names, half-up rounding), separate journal abstract
of 250 words or fewer, updated limitations and conclusion. Prove the conference text is unchanged.
```

**Supervisor email**
```
Draft the email to Dr. <Name> for this draft, using the playbook template: short, plain, ask for critical feedback on
<two points>, end with a low-friction next step.
```

**Rebuttal**
```
Here are the reviews and the decision letter. Build the response table per reviewer, list the changes to make,
apply the writing changes, and give Claude Code prompts for any new analysis (pre-registered or labelled post hoc).
```

---

## 18. Lessons from writing Maritime-C

1. Title as a statement, not a question.
2. Remove anything you will not deliver (the code release promise was removed from every section and the contribution list).
3. Soften the main claim to the evidence ("in our evaluation, on the available real subsets") in the abstract, the contributions and the conclusion together, so they cannot disagree.
4. A primary metric fixed in advance cannot be demoted later. Add a decomposition instead.
5. The macro-in-math-mode bug: `$\rho$ = \macro{}`, not `$\rho = \macro$`.
6. Auto-generated table macros were unreadable and badly rounded. Write a small generator that reads the summary tables and names macros clearly.
7. The 6-section limit: follow-ups went in as a subsection of Results.
8. The journal abstract overflowed (291 words). Write it separately.
9. A new result (RSOS-Net) changed an older sentence ("best embedded candidate"). After each extension, search the whole paper for claims it touches.
10. A check run after the main analysis (scene matching) removed the only "significant" correlation. Put that next to the original result, not only in the follow-up section.
11. The conference text stayed identical while the journal grew: diff it every time.
12. Every reference check found errors. Never skip it.
