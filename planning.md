# Provenance Guard Planning Specification

This document details the system design, detection signals, confidence scoring, transparency labels, appeals workflow, edge cases, system architecture, and milestone implementation plan for **Provenance Guard**.

---

## 1. Detection Signals

We employ an **Ensemble Detection** approach combining three distinct signals that analyze text from semantic and structural dimensions:

1. **Signal 1: LLM semantic coherence (Groq API - `llama-3.3-70b-versatile`)**
   - **What it measures**: Evaluates the linguistic, semantic, and stylistic coherence of the text. It looks for typical AI artifacts like transitional phrases ("Furthermore," "In conclusion," "It is important to note"), highly uniform syntactic progression, and predictable word pairings.
   - **Output**: A float score between `0.0` (clearly human-written) and `1.0` (clearly AI-generated).
   - **Blind Spot**: Extremely formal, academic, or non-native English writing by humans can be flagged as AI because it resembles the formal structure LLMs default to.

2. **Signal 2: Vocabulary Diversity (Type-Token Ratio - TTR)**
   - **What it measures**: The ratio of unique words (types) to the total number of words (tokens).
   - **Calculation**: $\text{TTR} = \frac{\text{Unique Words}}{\text{Total Words}}$. This is normalized dynamically by text length.
   - **Why it differs**: LLM-generated text tends to select from a narrower, highly probable vocabulary, producing lower lexical diversity. Humans naturally use a broader vocabulary, resulting in a higher TTR.
   - **Output**: Normalized score from `0.0` (high diversity, likely human) to `1.0` (low diversity, likely AI).
   - **Blind Spot**: Very short texts naturally have high TTR values, and repetitive human poems or chants can have abnormally low TTR values.

3. **Signal 3: Sentence Length Variance**
   - **What it measures**: The standard deviation of the length of all sentences in the text (measured in word count).
   - **Why it differs**: AI models generate sentences of relatively uniform length to maintain readability. Humans write with highly variable sentence lengths, mixing short punchy sentences with long, compound, or run-on sentences.
   - **Output**: Normalized score from `0.0` (high variance, likely human) to `1.0` (very low variance, likely AI).
   - **Blind Spot**: Structured human writing (like procedural manuals, recipes, or listicles) may have low sentence length variance.

### Ensemble Fusion and Weighting

The individual signals are combined into a single confidence score using a weighted average:
$$\text{Combined Score} = 0.6 \times \text{Score}_{\text{LLM}} + 0.2 \times \text{Score}_{\text{TTR}} + 0.2 \times \text{Score}_{\text{Variance}}$$

---

## 2. Uncertainty Representation

The combined score ranges from `0.0` (strictly human) to `1.0` (strictly AI). To protect original human creators, we implement an asymmetric threshold system:

* **Likely Human-written** (`Score < 0.35`): Represents high-confidence human authorship.
* **Uncertain / Inconclusive** (`0.35 <= Score <= 0.75`): Captures borderline texts, formal human writing, heavily edited AI output, or situations where signals disagree. This prevents false accusations.
* **Likely AI-generated** (`Score > 0.75`): Represents high-confidence AI generation, where multiple signals strongly indicate automated patterns.

---

## 3. Transparency Label Design

Verbatim text for the three label variants that will be shown to the platform's audience:

| Verdict | Threshold Range | Verbatim Label Text |
| :--- | :--- | :--- |
| **High-Confidence Human** | `[0.00, 0.35)` | `"This content shows strong characteristics of being human-written. The style exhibits the natural variation and vocabulary depth typical of original human authorship."` |
| **Uncertain** | `[0.35, 0.75]` | `"Our analysis of this content was inconclusive. It contains a mix of stylistic patterns that prevent a definitive classification. Reader discretion is advised."` |
| **High-Confidence AI** | `(0.75, 1.00]` | `"This content shows strong characteristics of being AI-generated. Our analysis detected highly uniform patterns typical of automated writing assistants."` |

---

## 4. Appeals Workflow

1. **Who can appeal**: Any creator whose content has been submitted and classified can appeal the classification using the returned `content_id`.
2. **What they provide**:
   - `content_id`: The unique UUID of the classified text.
   - `creator_reasoning`: A required text statement detailing why they believe the classification is incorrect (e.g. personal style, non-native English speaker, academic tone).
3. **System Behavior**:
   - Updates the SQLite database record for the given `content_id` setting `status = 'under_review'`.
   - Records the `creator_reasoning` and the `appeal_timestamp` in the database.
   - Logs the appeal action alongside the original decision in the structured audit log.
4. **Human Reviewer Queue (Dashboard View)**:
   - Exposes a filterable section on the `/dashboard` labeled **"Appeals Under Review"**.
   - Displays: Content ID, Creator ID, Original Combined Score, AI Label, Appeal Reasoning, Submission Time, and Action Buttons (Approve Appeal / Reject Appeal).

---

## 5. Anticipated Edge Cases

1. **Repetitive Poetry or Lyrics**: A human-authored poem or song lyric with repetitive refrains and a simple vocabulary. This would trigger a low TTR (low vocabulary diversity) and low sentence length variance, potentially marking it as AI-generated or Uncertain despite being human.
2. **Highly Edited AI Output**: Text that was initially generated by an LLM but then heavily polished, re-written, or re-arranged by a human. The Groq LLM signal might still detect AI patterns, but the stylometric heuristics (high sentence length variance and TTR) will indicate human styling, pushing the combined result into the "Uncertain" category.

---

## 6. Stretch Features (Planned)

We are pursuing two of the optional stretch features. This section is recorded here before implementation, per the project guidance.

1. **Ensemble Detection (3+ signals)**: Rather than the minimum of two signals, we combine **three** distinct signals (Groq LLM semantic, Type-Token Ratio, and Sentence Length Variance) using the documented weighted-average voting scheme defined in Section 1 (`0.6 / 0.2 / 0.2`, dynamically re-weighted to `0.8 / 0.2` when sentence variance is undefined). The weighting and thresholds are the documented fusion approach this stretch feature requires.
2. **Analytics Dashboard**: A `/dashboard` view rendering aggregated detection metrics from SQLite — total submissions, attribution breakdown (detection patterns), appeal rate, and **average confidence** as the additional metric of our choosing — plus a live Appeals Review Queue where a moderator can Approve/Reject `under_review` submissions (updating status to `resolved_approved` / `resolved_rejected`).

The final implemented behavior of both features is documented in the README under "Stretch Features Implemented."

---

## Architecture

```
                       SUBMISSION FLOW
                       
  +------------------+         POST /submit        +------------------+
  |  Content Creator | --------------------------> |    app.py API    |
  +------------------+                             +------------------+
                                                            |
                                                            v (Rate Limit Checked)
                                                   +------------------+
                                                   |    pipeline.py   |
                                                   +------------------+
                                                     /      |       \
                                                    /       |        \
                             +--------------------+         |         +-------------------+
                             | Signal 1: Groq LLM |  +--------------+ | Signal 3: Sentence|
                             |      (Semantic)    |  | Signal 2: TTR| |  Length Variance  |
                             +--------------------+  | (Vocabulary) | +-------------------+
                                    \                +--------------+         /
                                     \                      |                /
                                      v                     v               v
                                   +------------------------------------------+
                                   | Ensemble Fusion & Threshold Calibrator   |
                                   +------------------------------------------+
                                                        |
                                                        v (Combined Score & Label)
                                   +------------------------------------------+
                                   |     database.py (Write to SQLite DB)     |
                                   +------------------------------------------+
                                                        |
  +------------------+         JSON Response            |
  |  Content Creator | <--------------------------------+
  +------------------+

                       
                       APPEAL FLOW
                       
  +------------------+         POST /appeal        +------------------+
  |  Content Creator | --------------------------> |    app.py API    |
  +------------------+                             +------------------+
                                                            |
                                                            v (Rate Limit Checked)
                                                   +------------------+
                                                   |    database.py   |
                                                   | (Update Status)  |
                                                   +------------------+
                                                            |
  +------------------+         JSON Response            |
  |  Content Creator | <--------------------------------+
  +------------------+
```

### System Flow Description
A piece of text-based content is submitted to `POST /submit` with a `creator_id`. The endpoint checks rate limits using Flask-Limiter. It then runs three separate pipeline signals: semantic LLM classification, vocabulary diversity (TTR), and sentence length variance. These are combined using a weighted average. The combined score, label text, and original submission details are stored in SQLite as a classified audit log, and the JSON result is returned to the user. A creator can appeal the classification using `POST /appeal`, which updates the status of the database entry to `'under_review'` and logs their justification.

---

## AI Tool Plan

### Milestone 3: Submission Endpoint & First Signal
* **Spec Sections Provided**: Section 1 (Signal 1 description), Section 5 (Edge cases), Architecture.
* **AI Tool Prompt**: Generate the Flask application skeleton in `app.py` with `POST /submit`, a basic structured logging setup using Python's SQLite database client, and implement the first detection signal (`Groq API` call in `pipeline.py`).
* **Verification**: Perform a local `curl` submission to verify that the route returns a generated UUID (`content_id`), classification placeholder, and stores a record in the database.

### Milestone 4: Second/Third Signals & Confidence Scoring
* **Spec Sections Provided**: Section 1 (Signals 2 & 3 descriptions), Section 2 (Uncertainty representation), Architecture.
* **AI Tool Prompt**: Implement the two python heuristics (`sentence_length_variance` and `type_token_ratio`) in `pipeline.py` and implement the ensemble weighted combination logic matching the thresholds. Update the SQLite schema and DB save code to log individual and combined scores.
* **Verification**: Submit the 4 course-recommended benchmark texts (AI-generated, informal human, academic human, edited AI) and print/assert that the resulting scores distinguish them meaningfully.

### Milestone 5: Production Layer
* **Spec Sections Provided**: Section 3 (Label text), Section 4 (Appeals workflow), Architecture.
* **AI Tool Prompt**: Implement the exact verbatim label mapping, implement the `POST /appeal` endpoint updating status to `'under_review'` and logging reasoning, configure `Flask-Limiter` with rate limits of `10/min` on submit and `5/min` on appeal, and generate the dynamic metrics aggregation query.
* **Verification**: Verify that rate-limiting blocks rapid requests with HTTP `429`, verify all three labels are returned on different score ranges, and verify that the `/dashboard` UI displays all data.
