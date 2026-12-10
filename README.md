# Pehla Kadam — Automated WhatsApp Support Triage

First-pass WhatsApp support automation built for the **Beep Hiring Task (Gen AI Tools & Automation)**.

Tags all 200 Hinglish/English student messages into exactly one of the 8 intents in `data/reply_policy.txt`, drafts policy-compliant replies for 10 selected messages (covering all 8 intents), validates policy guardrails automatically, and calculates exact per-1,000-message API cost from observed token usage.

## Repository Structure

```text
.
├── data/
│   ├── support_messages_200.csv   # Input: 200 Hinglish/English support messages
│   └── reply_policy.txt           # Input: 8 allowed intents + 7 reply rules
├── output/
│   ├── output_support_triage.csv  # Output: message_id, intent, draft_reply (10 drafts)
│   └── cost_report.md             # Observed token usage & cost per 1,000 messages
├── triage.py                      # Main reproducible workflow (Groq API)
├── requirements.txt               # Python dependencies
├── .env.example                   # Environment variable template
└── plan.md                        # Initial design & edge-case analysis
```

## How to Rerun

1. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
2. Create a `.env` file from `.env.example` and add your Groq API key:
   ```env
   GROQ_API_KEY=gsk_your_key_here
   ```
   *(Optional: set `GROQ_MODEL=openai/gpt-oss-20b` to test a smaller model. Default is `openai/gpt-oss-120b`.)*
3. Run the workflow:
   ```bash
   python triage.py
   ```
   This regenerates `output/output_support_triage.csv` and `output/cost_report.md`.

## How It Works

1. **Intent Classification (Batched):**
   - Sends messages in batches of 20 (10 API calls for 200 messages) using Groq `openai/gpt-oss-120b` (`temperature=0`, JSON mode, `reasoning_effort="low"`).
   - Includes explicit disambiguation rules for boundary cases (e.g., `"paisa kat gaya but course nahi khula"` → `payment_failed` vs `"module 3 locked even after payment?"` → `course_access`; `"after certificate will companies call me"` → `job_guarantee_question`).
   - Validates that every `message_id` is returned exactly once and every `intent` is in the exact 8-item allowlist, with automatic retry and single-row fallback.
2. **Policy-Checked Reply Drafting (10 Messages):**
   - Covers all 8 intents (`M010`, `M012`, `M005`, `M006`, `M061`, `M024`, `M002`, `M004`) plus 2 extra English/Hinglish variants (`M020`, `M114`).
   - Automated post-checks enforce `< 60` words, zero emojis, single-line `stop_messages` confirmation, Hinglish-to-Hinglish matching, and key policy facts (retrying with feedback if a draft fails a check).

## Cost per 1,000 Messages

Calculated directly from observed token usage (`response.usage`) on Groq's published pricing for `openai/gpt-oss-120b` (`$0.33 / 1M` input tokens, `$0.71 / 1M` output tokens):

| Scenario (per 1,000 messages) | Input Tokens | Output Tokens | Estimated Cost (USD) | Approx Cost (INR @ Rs 85/$) |
| :--- | ---: | ---: | ---: | ---: |
| **Tagging only (1,000 intents)** | 59,825 | 21,700 | **$0.0351** | Rs 2.99 |
| **Reply drafting only (1,000 replies)** | 676,500 | 109,500 | **$0.3010** | Rs 25.58 |
| **Full automation (1,000 tags + 1,000 replies)** | 736,325 | 131,200 | **$0.3361** | **Rs 28.57** |

See `output/cost_report.md` for the full run breakdown and all 10 drafted replies.

## What Broke & Known Limitations

- **Model availability:** `llama-3.3-70b-versatile` returned `404 model_not_found` on this Groq account; switched to `openai/gpt-oss-120b` after querying `client.models.list()`.
- **Reasoning latency & SDK kwargs:** Default reasoning effort made batch calls slow, and passing `reasoning_effort` directly raised a `TypeError` on the installed `groq` SDK; fixed by passing `extra_body={"reasoning_effort": "low"}`.
- **Guardrail edge cases:** Initial runs surfaced two issues — a Unicode non-breaking hyphen (`5‑7`) failing an ASCII `5-7` check, and English replies being generated for Hinglish messages (`M004`, `M005`). Both were fixed in `validate_reply()` and verified on a clean rerun.
- **Honest limitations:**
  - Single-intent schema cannot tag multi-intent messages (production would need priority rules or multi-label tagging).
  - `login_issue` and `course_access` have no explicit SLA in `reply_policy.txt`, so replies conservatively ask for registered contact details and a screenshot.
  - Because ground-truth labels are not provided, accuracy was verified by manually auditing the tricky boundary cases rather than against a labeled test set.
