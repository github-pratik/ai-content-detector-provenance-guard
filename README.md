# Provenance Guard (`ai-content-detector-provenance-guard`)

Provenance Guard is an enterprise-grade backend API, multi-signal detection pipeline, and analytics dashboard designed for creative sharing platforms to identify AI-generated content, protect human attribution, manage user trust, and handle creator appeals.

---

## 1. System Architecture

The following diagram illustrates the path a text submission takes through Provenance Guard, showing the components it interacts with and the data exchanged:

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
```

### Architecture Narrative
1. **Ingestion & Rate Limiting**: The client posts text and a creator ID to `POST /submit`. The route immediately intercepts the request via `Flask-Limiter` to check rate limit credits.
2. **Signal Extraction**: The raw text is passed to `pipeline.py`, which executes three analysis pipelines:
   - **Signal 1 (LLM/Groq)**: The text is evaluated semantically using `llama-3.3-70b-versatile`.
   - **Signal 2 (TTR)**: The text is tokenized and its vocabulary diversity (Type-Token Ratio) is calculated.
   - **Signal 3 (Sentence Variance)**: The text is split into sentences to measure length standard deviation.
3. **Ensemble Fusion & Calibration**: The three signals are combined using a weighted average. The combined score is mapped to a calibrated verdict and verbatim transparency label based on an asymmetric classification rule.
4. **Audit Logging & Response**: The classification results, individual scores, and metadata are written as a structured record (with status `'classified'`) to the SQLite database `provenance_guard.db`. The JSON response is then returned.

---

## 2. Detection Signals

Provenance Guard utilizes an ensemble of **3 distinct signals** representing different stylistic dimensions:

| Signal Name | What it Measures | Why it Differs | Signal Blind Spot |
| :--- | :--- | :--- | :--- |
| **Signal 1: Groq LLM Semantic Classifier** | Stylistic cohesion, typical AI transitional markers, phrasing patterns, and syntactic predictability. | AI models default to formal, neutral phrasing and uniform syntactic progression. Humans write with more varied emotional and stylistic ranges. | Extremely formal human writing (e.g., academic, technical, or legal documents) or non-native English writing may be flagged as AI-generated due to high structural similarity. |
| **Signal 2: Type-Token Ratio (TTR)** | Vocabulary diversity (ratio of unique words to total words). | LLMs choose words based on highest probability, resulting in a tighter, more repetitive lexicon. Humans select from a much broader vocabulary. | Very short texts (under 40 words) naturally exhibit high vocabulary diversity (often close to 1.0) for both humans and AI, making TTR less reliable on small snippets. |
| **Signal 3: Sentence Length Variance** | The standard deviation of the length of sentences (measured in words) within the text. | AI models generate sentences of relatively uniform length to optimize readability. Humans vary sentence rhythm, mixing very short sentences with complex ones. | Highly structured human writing (e.g., procedural listicles, cooking recipes, or basic instructions) exhibits low variance and can appear AI-like. |

---

## 3. Confidence Scoring with Uncertainty

To protect original human creators, we treat false positives as significantly worse than false negatives. We combine our signals asymmetrically:
$$\text{Combined Score} = 0.6 \times \text{Score}_{\text{LLM}} + 0.2 \times \text{Score}_{\text{TTR}} + 0.2 \times \text{Score}_{\text{Variance}}$$

*If the text is too short to compute sentence variance (e.g., $\le 1$ sentence), the variance signal is ignored and the weights adjust dynamically to $0.8 \times \text{Score}_{\text{LLM}} + 0.2 \times \text{Score}_{\text{TTR}}$.*

### Validation Benchmarks

We validated our scoring using 5 distinct benchmark texts:

1. **Clearly AI-Generated (Long, Uniform Corporate Prose)**:
   - *Scores*: LLM: `0.950` | TTR: `0.854` | Variance: `1.000`
   - *Combined Score*: `0.941`
   - *Classification*: `likely_ai`
2. **AI-Generated (Short)**:
   - *Scores*: LLM: `0.800` | TTR: `0.000` | Variance: `0.224`
   - *Combined Score*: `0.525`
   - *Classification*: `uncertain`
3. **Human-Written (Casual)**:
   - *Scores*: LLM: `0.200` | TTR: `0.000` | Variance: `0.089`
   - *Combined Score*: `0.138`
   - *Classification*: `likely_human`
4. **Formal Human Writing (Academic)**:
   - *Scores*: LLM: `0.720` | TTR: `0.000` | Variance: `0.037`
   - *Combined Score*: `0.439`
   - *Classification*: `uncertain`
5. **Lightly Edited AI Output**:
   - *Scores*: LLM: `0.420` | TTR: `0.000` | Variance: `0.371`
   - *Combined Score*: `0.326`
   - *Classification*: `likely_human`

### Two Example Submissions (High-Confidence vs. Lower-Confidence)

These two real submissions sit at opposite ends of the confidence range, demonstrating that the score produces meaningful variation rather than a constant:

| | **High-Confidence AI** | **High-Confidence Human** |
| :--- | :--- | :--- |
| **Submitted text** | *"Organizations must leverage cutting-edge solutions to drive sustainable growth. Companies should embrace innovative strategies to optimize operational efficiency. Businesses must harness the power of data to deliver exceptional value. ... Organizations must adopt scalable solutions to streamline core processes."* (13 uniform, repetitive corporate sentences) | *"ok so i finally tried that new ramen place downtown and honestly? underwhelming. the broth was fine but they put WAY too much sodium in it ... probably won't go back unless someone drags me there"* |
| **LLM / TTR / Variance** | `0.950` / `0.854` / `1.000` | `0.200` / `0.000` / `0.089` |
| **Combined Score** | **`0.941`** | **`0.138`** |
| **Attribution** | `likely_ai` | `likely_human` |

### Analyzing Score Variation

The system exhibits clear score differentiation between human-written and AI-generated texts:
- **High-Confidence AI** (Score `0.941`): The long corporate paragraph scored very high on Groq (`0.95`), exhibited low vocabulary diversity (TTR `0.854`), and used near-identical sentence lengths (variance score `1.000`). All three signals agree, pushing the combined score well past the `0.75` threshold into a confident `likely_ai` verdict.
- **High-Confidence Human** (Score `0.138`): The casual text scored extremely low on Groq (`0.2`) and had a high sentence length variance (yielding a low AI score of `0.089`). This correctly triggers a human verdict.
- **Uncertain** (Score `0.525`): The short AI text scored high on Groq (`0.8`), but because of its short length, TTR was naturally high (scoring `0.0` for AI deficit) and sentence variance was moderate. This pushed the combined score to `0.525`, safely classifying it as "uncertain" rather than falsely accusing it, communicating the system's stylistic ambiguity.

---

## 4. Transparency Labels

Provenance Guard implements three verbatim label variants. These are displayed directly to readers:

| Classification | Threshold Range | Verbatim Label Text |
| :--- | :--- | :--- |
| **Likely Human-written** | `[0.00, 0.35)` | `"This content shows strong characteristics of being human-written. The style exhibits the natural variation and vocabulary depth typical of original human authorship."` |
| **Uncertain** | `[0.35, 0.75]` | `"Our analysis of this content was inconclusive. It contains a mix of stylistic patterns that prevent a definitive classification. Reader discretion is advised."` |
| **Likely AI-generated** | `(0.75, 1.00]` | `"This content shows strong characteristics of being AI-generated. Our analysis detected highly uniform patterns typical of automated writing assistants."` |

---

## 5. Appeals Workflow

Creators can contest any classification using the unique `content_id` returned during submission.

* **API Endpoint**: `POST /appeal`
* **Request Payload**:
  ```json
  {
    "content_id": "976f67c8-b4a5-4c1b-ba70-971e580de5f5",
    "creator_reasoning": "I wrote this content manually. I am a native speaker and I used formal structure deliberately."
  }
  ```
* **Status Updates**: The database updates the submission status from `'classified'` to `'under_review'`.
* **Logging**: The creator reasoning and timestamp are written to the audit log:
  ```
  ID: 976f67c8 | Status: under_review | Reason: I wrote this content manually. I am a native speaker and I used formal structure deliberately.
  ```
* **Dashboard Review Queue**: Moderation interfaces list all `'under_review'` submissions. Admins can click **Approve** (to reclassify) or **Reject** (to dismiss the appeal).

---

## 6. Audit Log

Every classification decision is persisted as a structured record in the SQLite `submissions` table and is retrievable as JSON via `GET /log`. Each entry captures the timestamp, content ID, creator ID, attribution verdict, the combined confidence score, **all three individual signal scores**, the current status, and — once an appeal is filed — the creator's appeal reasoning.

Below are real entries pulled directly from `GET /log` (the `text` field is omitted here for brevity). The final entry shows an **appealed submission** whose status transitioned to `under_review` with the creator's reasoning logged alongside the original decision:

```json
[
  {
    "content_id": "f315ea91-9964-4cc4-9e36-221599338849",
    "creator_id": "rate-tester",
    "timestamp": "2026-06-24T01:22:59.782159Z",
    "attribution": "uncertain",
    "confidence": 0.72,
    "llm_score": 0.9,
    "ttr_score": 0.0,
    "variance_score": 0.5,
    "status": "classified",
    "appeal_reasoning": null
  },
  {
    "content_id": "5e2b604a-4e1a-4870-91dc-73d6d8fa502c",
    "creator_id": "test-user-99",
    "timestamp": "2026-06-24T01:22:57.952601Z",
    "attribution": "likely_human",
    "confidence": 0.326,
    "llm_score": 0.42,
    "ttr_score": 0.0,
    "variance_score": 0.371,
    "status": "classified",
    "appeal_reasoning": null
  },
  {
    "content_id": "99cd5e69-f3c6-4954-adb7-9aaedaf7f7e3",
    "creator_id": "test-user-99",
    "timestamp": "2026-06-24T01:22:56.985494Z",
    "attribution": "likely_human",
    "confidence": 0.138,
    "llm_score": 0.2,
    "ttr_score": 0.0,
    "variance_score": 0.089,
    "status": "classified",
    "appeal_reasoning": null
  },
  {
    "content_id": "976f67c8-b4a5-4c1b-ba70-971e580de5f5",
    "creator_id": "test-user-99",
    "timestamp": "2026-06-24T01:22:56.680121Z",
    "attribution": "uncertain",
    "confidence": 0.525,
    "llm_score": 0.8,
    "ttr_score": 0.0,
    "variance_score": 0.224,
    "status": "under_review",
    "appeal_reasoning": "I wrote this content manually. I am a native speaker and I used formal structure deliberately."
  }
]
```

**Status lifecycle**: a record is written as `classified` on submission, moves to `under_review` when appealed, and is finalized as `resolved_approved` or `resolved_rejected` once a moderator acts on it from the dashboard.

---

## 7. Rate Limiting Rationale

We configured the following rate limits on our public endpoints:
* **Submission (`POST /submit`)**: `10 per minute; 100 per day`
* **Appeals (`POST /appeal`)**: `5 per minute`

### Rationale
1. **User Behavior**: Human creators posting short stories, poems, or blog posts typically submit content once every few hours. 10 requests per minute allows ample headroom for normal UI navigation, draft autosaves, or editing, while 100 per day provides a generous daily cap for active writers.
2. **Abuse Prevention**: Rate limits prevent bots from executing bulk content classification. It protects the platform from denial-of-service (DoS) attempts and limits Groq API invoice spikes.

### Rate Limiter Behavior Proof (HTTP 429)
Starting from a freshly launched server (clean per-minute quota) and sending 12 rapid requests to `/submit`, the first **10** requests returned `200` and the **11th** was blocked with HTTP Status Code `429`:
```text
Request 01 -> HTTP Status: 200
Request 02 -> HTTP Status: 200
Request 03 -> HTTP Status: 200
Request 04 -> HTTP Status: 200
Request 05 -> HTTP Status: 200
Request 06 -> HTTP Status: 200
Request 07 -> HTTP Status: 200
Request 08 -> HTTP Status: 200
Request 09 -> HTTP Status: 200
Request 10 -> HTTP Status: 200
Request 11 -> HTTP Status: 429
Request 12 -> HTTP Status: 429
```
The JSON body returned on the first blocked (11th) request:
```json
{
  "error": "ratelimit_exceeded",
  "message": "Rate limit exceeded: 10 per 1 minute"
}
```

---

## 8. Stretch Features Implemented

This project completed two of the optional stretch features. Both are implemented end-to-end in the codebase and described below.

### Ensemble Detection (3 Signals)

Classification is performed by a three-signal ensemble in `pipeline.py`, fused with a documented weighted-average approach. Each signal independently scores the text on a `0.0` (human) to `1.0` (AI) scale:

1. **Groq LLM semantic signal** (`get_groq_score`) — Sends the text to Groq's `llama-3.3-70b-versatile` model at `temperature=0.0`, requesting a strict JSON verdict (`score` + `reason`). It assesses semantic patterns, syntactic uniformity, and overall flow. If the API key is missing or the call fails, it degrades gracefully to a neutral `0.5` fallback.
2. **Type-Token Ratio (TTR)** (`calculate_ttr`) — Measures vocabulary diversity. The observed unique/total word ratio is compared against an expected human curve (`0.88 - 0.18 * min(1.0, total_words / 150.0)`, calibrated to Herdan's/Zipf's Law, since diversity naturally falls as length grows). Diversity at or above the expected curve scores `0.0`; a deficit is scaled toward `1.0`.
3. **Sentence Length Variance** (`calculate_sentence_variance`) — Computes the standard deviation of per-sentence word counts. High stylistic variation (std dev ≥ 8.0) scores `0.0`; uniform sentence lengths (std dev ≤ 2.0) score `1.0`, with linear interpolation between.

**Weighting and dynamic re-weighting.** The signals are combined in `run_pipeline` as a weighted average. The default weighting is **0.6 LLM / 0.2 TTR / 0.2 Variance**, giving the semantic LLM signal the majority vote while the two statistical signals act as corroborating evidence. Sentence variance cannot be computed for single-sentence text — in that case `calculate_sentence_variance` returns `None`, and the pipeline **dynamically re-distributes the weights to 0.8 LLM / 0.2 TTR**, preserving a valid normalized combination rather than treating the missing signal as zero. The `details` payload records which signals were used (`used_variance`) and the individual scores.

**Thresholds.** The combined score is mapped to an attribution label using asymmetric thresholds deliberately tuned to avoid false accusations against human authors:

- `< 0.35` → `likely_human`
- `0.35 – 0.75` → `uncertain`
- `> 0.75` → `likely_ai`

### Analytics Dashboard

A visual admin dashboard is served at the `/dashboard` route (`app.py`), which renders `templates/dashboard.html` using aggregated metrics computed by `db_get_metrics()` in `database.py`. Access it in a browser at **http://localhost:5003/dashboard** while the app is running.

**Metrics displayed.** The dashboard surfaces the following, all derived directly from the SQLite `submissions` table:

- **Total Submissions** — total count of classified records (`total_submissions`).
- **Average Confidence** — the mean of all `combined_score` values (`avg_confidence`), serving as a system-wide confidence indicator. *(This is the "one additional metric of our choosing.")*
- **Appeal Rate** — the percentage of submissions that have entered the appeals workflow, computed as appeals (`under_review` plus any `resolved_%` status) divided by total submissions (`appeal_rate`).
- **Detection patterns / attribution breakdown** — a Classification Legend panel showing counts per category: Likely Human (`count_human`, `< 0.35`), Uncertain (`count_uncertain`, `0.35 – 0.75`), and Likely AI (`count_ai`, `> 0.75`), alongside the verbatim transparency labels.
- **Recent Submissions History** — the five most recent submissions with their per-signal scores (LLM / TTR / Variance), combined score, and current label status.

**Live Appeals Review Queue.** The dashboard includes a moderator-facing review queue ("Appeals Under Review") populated from `active_appeals` — every submission whose status is `under_review`. Each row shows the content ID, creator, original score and attribution, and the creator's appeal reasoning, with **Approve** and **Reject** action buttons. Each button submits a form POST to `/appeal/resolve` (`app.py`), which calls `db_resolve_appeal()` and updates the submission's status to **`resolved_approved`** (Approve) or **`resolved_rejected`** (Reject), then redirects back to the dashboard so the queue reflects the change immediately.

---

## 9. Known Limitations

* **Linguistic Repetition in Poetry**: If a human writes a repetitive poem or chant (e.g., repeating a chorus line multiple times), the TTR (vocabulary diversity) drops drastically and sentence length variance will approach zero. This triggers an incorrect AI classification.
* **Short Snippets**: For inputs under 30 words, the stylometric signals (TTR and Sentence Variance) are highly volatile and yield uninformative scores, leaving the classification heavily reliant on the semantic signal.

---

## 10. Spec Reflection

* **How the Spec Guided Us**: The specification emphasized that false positives (labeling human text as AI) are significantly worse than false negatives. This guided us to implement asymmetric thresholds (`0.35` and `0.75`), leaving a wide `0.40` gap of "uncertainty" to protect human writers.
* **Where We Diverged**:
  1. **Port Configuration**: The spec recommends port `5000`. However, macOS binds port `5000` to AirPlay Receiver. We configured the app to default to port `5003` to prevent startup failures.
  2. **Dynamic Heuristics Weighting**: While the spec suggested calculating all signals, calculating sentence variance on a single sentence fails mathematically. We added a dynamic fallback in the fusion engine to redistribute variance weights for short texts.

---

## 11. AI Usage Section

1. **Database Schema & Server Initialization**:
   - *AI Directed*: Write the initial SQLite tables and Flask stub.
   - *Override*: The generated code placed the database file in a global system directory. We modified the path to be relative to the workspace directory (`provenance_guard.db`) and adjusted the rate limiter error handler to format responses as structured JSON rather than standard HTML pages.
2. **Type-Token Ratio Calibration**:
   - *AI Directed*: Compute lexical diversity.
   - *Override*: The AI initially suggested a simple division threshold (e.g., TTR < 0.6 is AI). This was inaccurate because TTR naturally varies by word length (short texts have higher TTR). We rewrote the method to calculate expected human TTR dynamically using a curve based on Zipf's Law and mapped the deficit linearly to ensure calibrated outputs.

---

## 12. How to Run the Project

### Setup
1. Create virtual environment and install dependencies:
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```
2. Configure `.env` in the repository root:
   ```
   GROQ_API_KEY=your_groq_api_key_here
   ```
3. Run the Flask application:
   ```bash
   python app.py
   ```
4. Access the Analytical Dashboard at:
   `http://localhost:5003/dashboard`
5. Run the verification script:
   ```bash
   python test_app.py
   ```
