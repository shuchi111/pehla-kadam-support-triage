# Beep Hiring Task — Implementation Plan (`plan.md`)

**Task:** Automate first-pass WhatsApp support triage for *Pehla Kadam* (fictional edtech)  
**Input Files:** `support_messages_200.csv` (200 Hinglish/English messages), `reply_policy.txt` (8 intents + 7 reply rules)  
**Deadline:** Thu 10 Dec 2026, 11:59 pm IST  
**Target Build Time:** 60–90 minutes (prioritize classification accuracy, reproducibility, and honest documentation over over-engineering)

---

## 1. Deliverables Checklist

1. **Rerun-able Workflow (Python script + exact prompts):**
   - Reads `support_messages_200.csv` and `reply_policy.txt`.
   - Classifies all 200 messages into **exactly one** of the 8 allowed intents using an LLM API with structured output.
   - Drafts policy-compliant replies for **10 selected messages** (covering all 8 intents + 2 extra edge/language variants).
   - Logs exact token usage (input/output tokens) for accurate cost calculation.
2. **Output Spreadsheet (CSV → Google Sheet):**
   - Exact columns: `message_id`, `intent`, `draft_reply`.
   - All 200 rows populated with `message_id` and `intent`.
   - `draft_reply` populated **only** for the 10 chosen messages (blank for the other 190).
   - Publicly viewable Google Sheet link for submission.
3. **Cost Analysis per 1,000 Messages:**
   - Exact math derived from observed token usage across the 200-message run, scaled to 1,000 messages.
   - Breakdown for: (a) intent tagging only, and (b) intent tagging + reply drafting for all 1,000 messages.
4. **Submission Notes (for Youform):**
   - Exact system & user prompts used.
   - Honest log of what broke, edge cases caught, what was thrown away, and known limitations.

---

## 2. Dataset Analysis & Edge Cases (`support_messages_200.csv`)

A full inspection of the 200 messages reveals Hinglish/English messages with noisy prefixes (`Pls reply`, `Urgent!!`, `Hello sir,`, `Bhai`) and suffixes (`asap`, `thanks`, `!!`, `?`). Several **high-risk boundary cases** must be explicitly disambiguated in the classification prompt so accuracy is as close to 100% as possible:

| Boundary / Edge Case | Example Messages in Dataset | Correct Intent | Why It's Tricky |
| :--- | :--- | :--- | :--- |
| **Payment debited + no access** | `"paisa kat gaya but course nahi khula"` (M010, M152, M160), `"UPI se pay kiya, amount deducted, access nahi mila"` (M080, M137, M174), `"I paid 249 but it shows payment pending"` (M085, M117, M195) | `payment_failed` | Mentions "course nahi khula" / "access nahi mila", which can trick a naive classifier into `course_access`. Root cause is a failed/pending payment with money deducted. |
| **Locked module / playback issue after valid purchase** | `"module 3 locked even after payment?"` (M061, M089, M091, M113, M147, M177), `"course khul nahi raha app me"` (M095, M150), `"videos are not loading"` (M042), `"audio missing in lesson 4"` (M144, M189), `"where do i find my purchased course"` (M031, M190) | `course_access` | Mentions "payment" in "locked even after payment", but payment succeeded — this is an in-course access/content issue. |
| **Certificate keyword in a job question** | `"after certificate will companies call me"` (M022, M050, M115, M123, M200) | `job_guarantee_question` | Contains the word "certificate", which trips keyword/naive models into `certificate_not_received`. The user is asking about placements/hiring. |
| **Login loop / auto-logout** | `"app me login karte hi logout ho jata hai"` (M019, M188), `"Login loop on my phone, please fix"` (M052, M073, M090, M100) | `login_issue` | App-level auth bug; must not be confused with `course_access`. |
| **Price complaints, EMI, discounts** | `"Data Analytics course itna mehenga kyun hai?"` (M021, M087), `"EMI option hai kya 1499 wale course pe"` (M024, M062), `"student discount milega?"` (M003) | `price_question` | Complaints about cost or EMI/discount questions all map to `price_question`. |
| **Accidental purchase / order cancel** | `"Please cancel my order and return my money"` (M016), `"bought by mistake yesterday, need refund"` (M097), `"I want refund, course not useful"` (M114) | `refund_request` | Distinct from `payment_failed` (here payment succeeded, user wants money back). |
| **Hinglish opt-out** | `"mat bhejo message baar baar"` (M004, M007), `"remove my number"` (M058), `"STOP"` (M028) | `stop_messages` | Must recognize Hinglish opt-out phrasing, not just literal `"STOP"`. |

---

## 3. Workflow Architecture

### Why Python Script (over n8n/Make)?
- Fast to build, deterministic validation, easy to inspect/rerun by reviewers, exact token accounting from API responses, and easy to modify live during the shortlist call.
- Uses a cheap, fast, high-accuracy model (e.g., `gpt-4o-mini` or `gemini-2.5-flash` or `claude-3-5-haiku` — configurable via `.env`).

### Pipeline Steps
1. **Load & Validate Input:**
   - Read `support_messages_200.csv` (assert 200 rows, unique `message_id`, non-empty `message`).
   - Read `reply_policy.txt`.
2. **Stage 1 — Intent Classification (Batched):**
   - Process messages in batches of 20 (10 API calls total for 200 messages) to minimize prompt-token overhead while keeping output accuracy high.
   - Use **Structured JSON Output** (`{ "results": [{ "message_id": "M001", "intent": "price_question" }, ...] }`) with strict enum validation against the 8 allowed intents.
   - Include explicit disambiguation rules in the system prompt for the boundary cases in Section 2.
   - **Validation & Retry:** Verify every `message_id` in the batch is returned once and every `intent` is in the exact 8-item set. Retry any failed/malformed batch up to 2 times (falling back to single-row classification if needed).
   - **Audit Pass:** Print intent distribution counts and spot-check all boundary-case messages manually to verify accuracy.
3. **Stage 2 — Draft Replies (10 Selected Messages):**
   - Select 10 messages covering **all 8 intents** (1 per intent + 2 extra to showcase Hinglish/English adaptation and policy nuances like EMI/discount or locked module):
     1. `payment_failed` (Hinglish, e.g., M010 or M080)
     2. `refund_request` (Hinglish, e.g., M012 — mentions "3 din pehle liya tha")
     3. `certificate_not_received` (Hinglish, e.g., M005)
     4. `login_issue` (Hinglish, e.g., M006 — OTP issue)
     5. `course_access` (English, e.g., M061 — module 3 locked)
     6. `price_question` (Hinglish, e.g., M024 — EMI on 1499 course)
     7. `job_guarantee_question` (English, e.g., M002 or M022)
     8. `stop_messages` (Hinglish, e.g., M004 — `"mat bhejo message baar baar"`)
     9. `price_question` (English, e.g., M020 — discount code)
     10. `refund_request` (English, e.g., M114 — `"course not useful"`)
   - **Automated Policy Guardrails (Post-Check Script):**
     - Word count `< 60` words for every draft.
     - Zero emojis (regex check for Unicode emoji ranges).
     - `stop_messages` reply is **strictly one line** (no `\n`, no extra sentences/upsells).
     - Language match: Hinglish customer → Hinglish reply; English customer → English reply.
     - Policy fact checks:
       - `payment_failed`: mentions 5–7 working days, asks for UPI transaction ID, does not promise instant refund.
       - `refund_request`: mentions 7 days + under 30% watched + course switch option.
       - `certificate_not_received`: mentions 24 hours after passing final test (and 48 hours for name corrections if relevant).
       - `job_guarantee_question`: no job/placement/internship promise; states skills, certificate, practice.
       - `price_question`: accurate Rs 249 / Rs 1,499 / no discount codes / no EMI.
       - `login_issue` & `course_access` (no explicit numbered rule in policy): polite, under 60 words, asks for registered phone/email/screenshot without inventing fake SLAs.
4. **Stage 3 — Export & Cost Report:**
   - Write `output_support_triage.csv` with exact columns: `message_id,intent,draft_reply`.
   - Verify row count = 200, non-empty `draft_reply` count = 10, zero invalid intents.
   - Write `cost_report.md` (or print to stdout) with exact token counts and per-1,000-message cost math.

---

## 4. Edge Cases & Failure Modes to Handle

- **CSV formatting:** Messages contain commas and quotes (e.g., `"Hi, OTP nahi aa raha..."`) — always use Python's `csv` module (`quoting=csv.QUOTE_MINIMAL`) so Google Sheets imports cleanly.
- **Model hallucinating new intents:** Prevented via strict JSON schema enum + Python assertion against the 8-intent allowlist.
- **Batch drift / dropped IDs:** Prevented by checking `set(returned_ids) == set(batch_ids)` after every batch.
- **Noisy/ambiguous messages in real production (honest limitations to note):**
  - Multi-intent messages (e.g., "payment failed and I also want a refund") — current schema forces 1 intent; production would need priority rules or multi-label tagging.
  - Messages in Devanagari script or regional languages — current dataset is Romanized Hinglish + English.
  - `login_issue` and `course_access` lack specific SLA/troubleshooting rules in `reply_policy.txt`, so replies stay conservative and request account details.

---

## 5. Planned File Structure

```
beepevent/
├── support_messages_200.csv   # Given input
├── reply_policy.txt           # Given policy
├── plan.md                    # This plan
├── triage.py                  # Main reproducible workflow script
├── requirements.txt           # Minimal dependencies (e.g., openai/google-genai, python-dotenv)
├── output_support_triage.csv  # Final CSV ready to upload to Google Sheets
└── README.md                  # How to rerun, prompts used, cost math, what broke/limits
```

---

## 6. Execution Order

1. Confirm which LLM provider/API key is available locally (OpenAI, Gemini, Anthropic, etc.).
2. Implement `triage.py` with batched classification, validation, 10-message reply drafting, policy guardrails, and token/cost logging.
3. Run `triage.py` on `support_messages_200.csv`, inspect intent distribution + audit tricky messages, and refine prompts if any misclassifications appear.
4. Upload `output_support_triage.csv` to Google Sheets, set sharing to "Anyone with the link can view", and verify formatting.
5. Prepare final Youform submission answers (cost per 1,000 messages, prompts, public links, what broke/thrown away).
