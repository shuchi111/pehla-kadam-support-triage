"""
Pehla Kadam — Automated WhatsApp Support Triage Workflow (Groq)

Reads support_messages_200.csv and reply_policy.txt, tags all 200 messages with
exactly one of the 8 allowed intents, drafts policy-compliant replies for 10
selected messages (covering all 8 intents), validates all guardrails, exports
output_support_triage.csv, and writes a token-based cost report per 1,000 messages.

Usage:
    python triage.py
"""

from __future__ import annotations

import csv
import json
import os
import re
import sys
import time
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from groq import Groq

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
OUTPUT_DIR = BASE_DIR / "output"
INPUT_CSV = DATA_DIR / "support_messages_200.csv"
POLICY_FILE = DATA_DIR / "reply_policy.txt"
OUTPUT_CSV = OUTPUT_DIR / "output_support_triage.csv"
COST_REPORT_MD = OUTPUT_DIR / "cost_report.md"

ALLOWED_INTENTS = [
    "payment_failed",
    "refund_request",
    "certificate_not_received",
    "login_issue",
    "course_access",
    "price_question",
    "job_guarantee_question",
    "stop_messages",
]
ALLOWED_INTENTS_SET = set(ALLOWED_INTENTS)

# 10 selected messages covering all 8 intents + Hinglish/English & edge variants
DRAFT_MESSAGE_IDS = [
    "M010",  # payment_failed (Hinglish: paisa kat gaya but course nahi khula)
    "M012",  # refund_request (Hinglish: refund process kya hai? 3 din pehle liya tha)
    "M005",  # certificate_not_received (Hinglish: Test pass kiya, certificate kab milega?)
    "M006",  # login_issue (Hinglish: otp nahi aa raha login ke liye)
    "M061",  # course_access (English: module 3 locked even after payment?)
    "M024",  # price_question (Hinglish: EMI option hai kya 1499 wale course pe)
    "M002",  # job_guarantee_question (English: do you give placement guarantee)
    "M004",  # stop_messages (Hinglish: mat bhejo message baar baar)
    "M020",  # price_question (English: is there any discount code)
    "M114",  # refund_request (English: I want refund, course not useful)
]

BATCH_SIZE = 20
DEFAULT_MODEL = "openai/gpt-oss-120b"

# Groq published pricing (USD per 1M tokens), verified at https://console.groq.com/docs/models
MODEL_PRICING_PER_1M: dict[str, dict[str, float]] = {
    "openai/gpt-oss-120b": {"input": 0.33, "output": 0.71},
    "openai/gpt-oss-20b": {"input": 0.17, "output": 0.36},
}

# ---------------------------------------------------------------------------
# Prompts
# ---------------------------------------------------------------------------

CLASSIFY_SYSTEM_PROMPT = """You are an accurate WhatsApp support triage classifier for Pehla Kadam, an Indian edtech company.
Your job is to classify each student message (in English or Hinglish) into EXACTLY ONE of the following 8 intents:

1. payment_failed:
   - Payment failed, transaction failed, money/paisa deducted/debited from account/UPI, or shows "payment pending" after paying — including when they mention not getting course access because the payment failed/is pending (e.g., "paisa kat gaya but course nahi khula", "UPI se pay kiya, amount deducted, access nahi mila", "paid 249 but it shows payment pending").
2. refund_request:
   - Customer wants a refund, wants to cancel an order and get money back, bought by mistake, or says the course is not useful and wants a refund.
3. certificate_not_received:
   - Customer completed the course or passed the final test and is asking where their certificate is, says certificate PDF never came, or certificate download link is not working.
4. login_issue:
   - Cannot log in, OTP not arriving, forgot password / no reset email, "user not found", login loop, or app logs them out immediately after login.
5. course_access:
   - Already purchased/enrolled (payment is NOT failed/pending), but cannot open the course in the app, cannot find their purchased course, a specific module is locked ("module 3 locked even after payment"), videos not loading, or audio missing in a lesson.
6. price_question:
   - Asking about course price/fees, student discounts, discount codes, EMI options, or asking why a course (e.g., Data Analytics) is expensive.
7. job_guarantee_question:
   - Asking about job guarantee, placement guarantee, internships after the course, or whether companies will call/hire them after getting the certificate (e.g., "after certificate will companies call me" -> job_guarantee_question, NOT certificate_not_received).
8. stop_messages:
   - Asking to stop sending messages, unsubscribe, remove their number, or "mat bhejo message baar baar".

CRITICAL DISAMBIGUATION RULES:
- "paisa kat gaya / amount deducted / payment pending" + "course nahi khula / access nahi mila" => payment_failed (root cause is payment failure/pending).
- "module 3 locked even after payment" / "course khul nahi raha app me" / "videos not loading" / "audio missing" / "where do i find my purchased course" => course_access.
- "after certificate will companies call me" => job_guarantee_question (NOT certificate_not_received).
- "app me login karte hi logout ho jata hai" / "login loop" => login_issue (NOT course_access).

Return ONLY valid JSON with this exact schema:
{
  "results": [
    {"message_id": "M001", "intent": "price_question"}
  ]
}
Every input message_id MUST appear exactly once. The intent MUST be one of the exact 8 strings listed above."""


def build_reply_system_prompt(policy_text: str) -> str:
    return f"""You are a polite WhatsApp support agent for Pehla Kadam.
Draft a reply to the student's message strictly following the official support policy below.

OFFICIAL POLICY:
{policy_text.strip()}

ADDITIONAL EXECUTION RULES:
- Match the customer's language:
  - If the customer wrote in Hinglish (Hindi words in Roman script like "kya", "nahi", "bhai", "paisa", "milega", "mat bhejo"), reply in natural, polite Hinglish.
  - If the customer wrote purely in English, reply in natural, polite English.
- Strictly under 60 words (aim for 20-45 words; even shorter for stop_messages).
- NO emojis at all.
- For stop_messages: confirm they are unsubscribed in ONE single line, nothing else. No extra questions, no offers, no newlines.
- For login_issue or course_access (where policy has no specific SLA): be polite, acknowledge the issue, and ask for their registered phone number/email and a screenshot so the team can check. Do not invent fake SLAs or policies.
- Return ONLY valid JSON: {{"draft_reply": "..."}}"""


# ---------------------------------------------------------------------------
# Token & Cost Tracking
# ---------------------------------------------------------------------------

@dataclass
class UsageTracker:
    classify_input_tokens: int = 0
    classify_output_tokens: int = 0
    classify_calls: int = 0
    reply_input_tokens: int = 0
    reply_output_tokens: int = 0
    reply_calls: int = 0
    retries: int = 0
    warnings: list[str] = field(default_factory=list)

    def add_classify(self, prompt_tokens: int, completion_tokens: int) -> None:
        self.classify_input_tokens += prompt_tokens
        self.classify_output_tokens += completion_tokens
        self.classify_calls += 1

    def add_reply(self, prompt_tokens: int, completion_tokens: int) -> None:
        self.reply_input_tokens += prompt_tokens
        self.reply_output_tokens += completion_tokens
        self.reply_calls += 1


# ---------------------------------------------------------------------------
# Validation Helpers
# ---------------------------------------------------------------------------

HINGLISH_MARKERS = {
    "kya", "nahi", "hai", "hain", "ka", "ke", "ki", "ko", "se", "pe", "mein", "aap", "aapko",
    "aapne", "kripya", "bhai", "milega", "milegi", "jayega", "ghante", "ke liye", "karein",
    "batayein", "bhejein", "toh", "taaki", "saken", "kar", "liye", "mat", "hum", "chahiye",
    "lag", "sakte", "dikkat", "maaf", "kijiye", "namaste", "paisa", "kat", "mil",
}
CUSTOMER_HINGLISH_MARKERS = {
    "nahi", "mat", "milega", "milegi", "kat", "paisa", "bhai", "chahiye", "kya", "hai", "hain",
    "otp", "liye", "bhejo", "baar", "kab", "mehenga", "itna", "kyun", "khul", "pe", "ke", "ka",
    "ki", "raha", "karte", "hota", "gaya", "ghante", "aa", "mil",
}


def _tokens(text: str) -> list[str]:
    return re.findall(r"[a-z]+", text.lower())


def is_hinglish(text: str) -> bool:
    """True if the customer message contains Hinglish marker words."""
    lower = " ".join(_tokens(text))
    return any(
        (f" {marker} " in f" {lower} ") for marker in CUSTOMER_HINGLISH_MARKERS
    )


def hinglish_marker_count(text: str) -> int:
    lower = " ".join(_tokens(text))
    return sum(1 for marker in HINGLISH_MARKERS if f" {marker} " in f" {lower} ")


EMOJI_PATTERN = re.compile(
    "["
    "\U0001F300-\U0001F9FF"
    "\U0001FA00-\U0001FAFF"
    "\U00002600-\U000027BF"
    "\U00002300-\U000023FF"
    "]+",
    flags=re.UNICODE,
)


def validate_reply(intent: str, reply: str, customer_message: str = "") -> list[str]:
    errors: list[str] = []
    cleaned = reply.strip()
    if not cleaned:
        errors.append("Reply is empty.")
        return errors

    words = cleaned.split()
    if len(words) >= 60:
        errors.append(f"Reply has {len(words)} words (must be strictly under 60).")

    if EMOJI_PATTERN.search(cleaned):
        errors.append("Reply contains emojis (must have zero emojis).")

    # Rule 7: Hinglish customer must get a Hinglish reply (heuristic: count Hinglish marker words)
    if customer_message and is_hinglish(customer_message) and hinglish_marker_count(cleaned) < 2:
        errors.append("Customer wrote Hinglish, so the reply must be in Hinglish (use natural Hinglish words like kya, aap, kripya, hai, nahi, milega).")

    if intent == "stop_messages":
        if "\n" in cleaned or "\r" in cleaned:
            errors.append("stop_messages reply must be strictly one line.")
        if len(words) > 25:
            errors.append(f"stop_messages reply is too long ({len(words)} words); must be one concise line.")

    if intent == "payment_failed":
        lower = re.sub(r"[\u2010-\u2015]", "-", cleaned).lower()
        if "upi" not in lower:
            errors.append("payment_failed reply must ask for the UPI transaction ID.")
        if "5-7" not in lower and "5 to 7" not in lower:
            errors.append("payment_failed reply must mention 5-7 working days auto-reversal.")
        if "instant refund" in lower and "not" not in lower and "cannot" not in lower and "nahi" not in lower:
            errors.append("payment_failed reply must never promise an instant refund.")

    if intent == "job_guarantee_question":
        lower = cleaned.lower()
        for required_concept in ("skill", "certificate", "practice"):
            if required_concept not in lower:
                errors.append(f"job_guarantee_question reply should mention '{required_concept}'.")

    return errors


# ---------------------------------------------------------------------------
# Groq API Calls
# ---------------------------------------------------------------------------

def classify_batch(
    client: Groq,
    model: str,
    batch: list[dict[str, str]],
    tracker: UsageTracker,
    max_retries: int = 3,
) -> dict[str, str]:
    payload = [{"message_id": r["message_id"], "message": r["message"]} for r in batch]
    expected_ids = {r["message_id"] for r in batch}
    user_content = json.dumps({"messages": payload}, ensure_ascii=False)

    last_error = ""
    for attempt in range(1, max_retries + 1):
        try:
            extra_kwargs: dict[str, Any] = {}
            if "gpt-oss" in model:
                extra_kwargs["extra_body"] = {"reasoning_effort": "low"}
            resp = client.chat.completions.create(
                model=model,
                temperature=0.0,
                response_format={"type": "json_object"},
                messages=[
                    {"role": "system", "content": CLASSIFY_SYSTEM_PROMPT},
                    {"role": "user", "content": user_content},
                ],
                **extra_kwargs,
            )
            usage = resp.usage
            if usage:
                tracker.add_classify(usage.prompt_tokens, usage.completion_tokens)

            raw = resp.choices[0].message.content or "{}"
            parsed: dict[str, Any] = json.loads(raw)
            results = parsed.get("results")
            if not isinstance(results, list):
                raise ValueError("Missing 'results' list in JSON response.")

            mapping: dict[str, str] = {}
            for item in results:
                mid = str(item.get("message_id", "")).strip()
                intent = str(item.get("intent", "")).strip()
                if intent not in ALLOWED_INTENTS_SET:
                    raise ValueError(f"Invalid intent '{intent}' for {mid}")
                mapping[mid] = intent

            if set(mapping.keys()) != expected_ids:
                missing = sorted(expected_ids - set(mapping.keys()))
                extra = sorted(set(mapping.keys()) - expected_ids)
                raise ValueError(f"ID mismatch. Missing={missing}, Extra={extra}")

            return mapping
        except Exception as exc:
            last_error = str(exc)
            tracker.retries += 1
            if attempt < max_retries:
                time.sleep(1.5 * attempt)

    # Fallback: classify one by one if batch failed
    if len(batch) > 1:
        tracker.warnings.append(
            f"Batch {[r['message_id'] for r in batch[:2]]}... failed ({last_error}); falling back to single-row calls."
        )
        single_results: dict[str, str] = {}
        for row in batch:
            single_results.update(classify_batch(client, model, [row], tracker, max_retries=2))
        return single_results

    raise RuntimeError(f"Failed to classify {batch[0]['message_id']}: {last_error}")


def draft_reply(
    client: Groq,
    model: str,
    policy_system_prompt: str,
    message_id: str,
    message: str,
    intent: str,
    tracker: UsageTracker,
    max_retries: int = 3,
) -> str:
    messages: list[dict[str, str]] = [
        {"role": "system", "content": policy_system_prompt},
        {
            "role": "user",
            "content": json.dumps(
                {"message_id": message_id, "intent": intent, "customer_message": message},
                ensure_ascii=False,
            ),
        },
    ]

    last_errors: list[str] = []
    for attempt in range(1, max_retries + 1):
        extra_kwargs: dict[str, Any] = {}
        if "gpt-oss" in model:
            extra_kwargs["extra_body"] = {"reasoning_effort": "low"}
        resp = client.chat.completions.create(
            model=model,
            temperature=0.2,
            response_format={"type": "json_object"},
            messages=messages,  # type: ignore[arg-type]
            **extra_kwargs,
        )
        usage = resp.usage
        if usage:
            tracker.add_reply(usage.prompt_tokens, usage.completion_tokens)

        raw = resp.choices[0].message.content or "{}"
        parsed = json.loads(raw)
        reply = str(parsed.get("draft_reply", "")).strip()
        errors = validate_reply(intent, reply, message)
        if not errors:
            return reply

        last_errors = errors
        tracker.retries += 1
        messages.append({"role": "assistant", "content": raw})
        messages.append(
            {
                "role": "user",
                "content": (
                    "Your draft violated these policy checks: "
                    + "; ".join(errors)
                    + ". Fix them and return ONLY valid JSON: {\"draft_reply\": \"...\"}."
                ),
            }
        )

    tracker.warnings.append(f"Reply for {message_id} had remaining warnings: {last_errors}")
    return reply


# ---------------------------------------------------------------------------
# Cost Calculation & Reporting
# ---------------------------------------------------------------------------

def write_cost_report(
    model: str,
    total_messages: int,
    total_drafts: int,
    tracker: UsageTracker,
    intent_counts: Counter[str],
    drafts: list[tuple[str, str, str, str]],
) -> str:
    pricing = MODEL_PRICING_PER_1M[model]
    in_rate = pricing["input"]
    out_rate = pricing["output"]

    # Observed averages per message
    avg_cls_in = tracker.classify_input_tokens / total_messages
    avg_cls_out = tracker.classify_output_tokens / total_messages
    avg_rep_in = tracker.reply_input_tokens / total_drafts if total_drafts else 0.0
    avg_rep_out = tracker.reply_output_tokens / total_drafts if total_drafts else 0.0

    # Actual run cost (200 tags + 10 drafts)
    actual_cls_cost = (tracker.classify_input_tokens / 1e6) * in_rate + (tracker.classify_output_tokens / 1e6) * out_rate
    actual_rep_cost = (tracker.reply_input_tokens / 1e6) * in_rate + (tracker.reply_output_tokens / 1e6) * out_rate

    # Projected cost per 1,000 messages
    cls_1k_in = avg_cls_in * 1000
    cls_1k_out = avg_cls_out * 1000
    cls_1k_cost = (cls_1k_in / 1e6) * in_rate + (cls_1k_out / 1e6) * out_rate

    rep_1k_in = avg_rep_in * 1000
    rep_1k_out = avg_rep_out * 1000
    rep_1k_cost = (rep_1k_in / 1e6) * in_rate + (rep_1k_out / 1e6) * out_rate

    total_1k_cost = cls_1k_cost + rep_1k_cost

    lines = [
        "# Cost & Run Report — Pehla Kadam Support Triage",
        "",
        f"- **Provider / Model:** Groq (`{model}`)",
        f"- **Pricing Used:** ${in_rate:.3f} / 1M input tokens, ${out_rate:.3f} / 1M output tokens",
        f"- **Batch Size (Classification):** {BATCH_SIZE} messages/call ({tracker.classify_calls} calls for {total_messages} messages)",
        f"- **Retries Needed:** {tracker.retries}",
        "",
        "## 1. Observed Token Usage (This Run)",
        "",
        "| Stage | Volume | API Calls | Input Tokens | Output Tokens | Actual Cost (USD) |",
        "| :--- | ---: | ---: | ---: | ---: | ---: |",
        f"| Intent Tagging | {total_messages} msgs | {tracker.classify_calls} | {tracker.classify_input_tokens:,} | {tracker.classify_output_tokens:,} | ${actual_cls_cost:.6f} |",
        f"| Reply Drafting | {total_drafts} msgs | {tracker.reply_calls} | {tracker.reply_input_tokens:,} | {tracker.reply_output_tokens:,} | ${actual_rep_cost:.6f} |",
        f"| **Total Run** | **200 + 10** | **{tracker.classify_calls + tracker.reply_calls}** | **{tracker.classify_input_tokens + tracker.reply_input_tokens:,}** | **{tracker.classify_output_tokens + tracker.reply_output_tokens:,}** | **${actual_cls_cost + actual_rep_cost:.6f}** |",
        "",
        "## 2. Cost per 1,000 Messages (How It Was Worked Out)",
        "",
        f"- **Tagging average per message:** `{avg_cls_in:.1f}` input tokens, `{avg_cls_out:.1f}` output tokens",
        f"- **Drafting average per message:** `{avg_rep_in:.1f}` input tokens, `{avg_rep_out:.1f}` output tokens",
        "",
        "| Scenario (per 1,000 messages) | Input Tokens | Output Tokens | Estimated Cost (USD) | Approx Cost (INR @ Rs 85/$) |",
        "| :--- | ---: | ---: | ---: | ---: |",
        f"| **Tagging only (1,000 intents)** | {cls_1k_in:,.0f} | {cls_1k_out:,.0f} | **${cls_1k_cost:.4f}** | Rs {cls_1k_cost * 85:.2f} |",
        f"| **Reply drafting only (1,000 replies)** | {rep_1k_in:,.0f} | {rep_1k_out:,.0f} | **${rep_1k_cost:.4f}** | Rs {rep_1k_cost * 85:.2f} |",
        f"| **Full automation (1,000 tags + 1,000 replies)** | {cls_1k_in + rep_1k_in:,.0f} | {cls_1k_out + rep_1k_out:,.0f} | **${total_1k_cost:.4f}** | **Rs {total_1k_cost * 85:.2f}** |",
        "",
        "## 3. Intent Distribution (200 Messages)",
        "",
        "| Intent | Count |",
        "| :--- | ---: |",
    ]
    for intent in ALLOWED_INTENTS:
        lines.append(f"| `{intent}` | {intent_counts.get(intent, 0)} |")
    lines.append(f"| **Total** | **{sum(intent_counts.values())}** |")

    lines += [
        "",
        "## 4. Drafted Replies (10 Selected Messages)",
        "",
    ]
    for mid, intent, msg, rep in drafts:
        word_count = len(rep.split())
        lines.append(f"- **{mid}** (`{intent}`, {word_count} words)")
        lines.append(f"  - *Customer:* {msg}")
        lines.append(f"  - *Draft:* {rep}")

    if tracker.warnings:
        lines += ["", "## 5. Warnings", ""]
        for w in tracker.warnings:
            lines.append(f"- {w}")

    report_text = "\n".join(lines) + "\n"
    COST_REPORT_MD.write_text(report_text, encoding="utf-8")
    return report_text


# ---------------------------------------------------------------------------
# Main Entrypoint
# ---------------------------------------------------------------------------

def main() -> None:
    load_dotenv(BASE_DIR / ".env")
    api_key = os.getenv("GROQ_API_KEY", "").strip()
    if not api_key:
        print(
            "ERROR: GROQ_API_KEY not found. Set it in your environment or in a .env file:\n"
            "  GROQ_API_KEY=gsk_...\n",
            file=sys.stderr,
        )
        sys.exit(1)

    model = os.getenv("GROQ_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL
    client = Groq(api_key=api_key, timeout=45.0)

    # 1. Load input CSV & policy
    with INPUT_CSV.open("r", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))

    assert len(rows) == 200, f"Expected 200 rows, got {len(rows)}"
    policy_text = POLICY_FILE.read_text(encoding="utf-8")
    policy_system_prompt = build_reply_system_prompt(policy_text)

    tracker = UsageTracker()
    intent_by_id: dict[str, str] = {}

    # 2. Classify all 200 messages in batches
    print(f"Running intent classification on {len(rows)} messages using Groq ({model})...")
    for i in range(0, len(rows), BATCH_SIZE):
        batch = rows[i : i + BATCH_SIZE]
        batch_result = classify_batch(client, model, batch, tracker)
        intent_by_id.update(batch_result)
        print(f"  Classified {min(i + BATCH_SIZE, len(rows))}/{len(rows)} messages")

    # Sanity checks
    assert len(intent_by_id) == len(rows), "Mismatch in classified count"
    for mid, intent in intent_by_id.items():
        assert intent in ALLOWED_INTENTS_SET, f"Invalid intent {intent} for {mid}"

    # 3. Draft replies for 10 selected messages
    row_by_id = {r["message_id"]: r["message"] for r in rows}
    draft_by_id: dict[str, str] = {}
    draft_details: list[tuple[str, str, str, str]] = []

    print(f"\nDrafting policy-compliant replies for {len(DRAFT_MESSAGE_IDS)} selected messages...")
    for mid in DRAFT_MESSAGE_IDS:
        msg = row_by_id[mid]
        intent = intent_by_id[mid]
        reply = draft_reply(client, model, policy_system_prompt, mid, msg, intent, tracker)
        draft_by_id[mid] = reply
        draft_details.append((mid, intent, msg, reply))
        print(f"  Drafted {mid} ({intent}, {len(reply.split())} words)")

    # 4. Write output_support_triage.csv
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    with OUTPUT_CSV.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["message_id", "intent", "draft_reply"])
        writer.writeheader()
        for r in rows:
            mid = r["message_id"]
            writer.writerow(
                {
                    "message_id": mid,
                    "intent": intent_by_id[mid],
                    "draft_reply": draft_by_id.get(mid, ""),
                }
            )

    # 5. Write cost report & print summary
    intent_counts = Counter(intent_by_id.values())
    report = write_cost_report(model, len(rows), len(DRAFT_MESSAGE_IDS), tracker, intent_counts, draft_details)
    print(f"\nDone! Wrote:\n  - {OUTPUT_CSV.name}\n  - {COST_REPORT_MD.name}\n")
    print(report)


if __name__ == "__main__":
    main()
