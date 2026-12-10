# Cost & Run Report — Pehla Kadam Support Triage

- **Provider / Model:** Groq (`openai/gpt-oss-120b`)
- **Pricing Used:** $0.150 / 1M input tokens, $0.600 / 1M output tokens
- **Batch Size (Classification):** 20 messages/call (10 calls for 200 messages)
- **Retries Needed:** 3

## 1. Observed Token Usage (This Run)

| Stage | Volume | API Calls | Input Tokens | Output Tokens | Actual Cost (USD) |
| :--- | ---: | ---: | ---: | ---: | ---: |
| Intent Tagging | 200 msgs | 10 | 11,965 | 4,356 | $0.004408 |
| Reply Drafting | 10 msgs | 12 | 7,582 | 1,171 | $0.001840 |
| **Total Run** | **200 + 10** | **22** | **19,547** | **5,527** | **$0.006248** |

## 2. Cost per 1,000 Messages (How It Was Worked Out)

- **Tagging average per message:** `59.8` input tokens, `21.8` output tokens
- **Drafting average per message:** `758.2` input tokens, `117.1` output tokens

| Scenario (per 1,000 messages) | Input Tokens | Output Tokens | Estimated Cost (USD) | Approx Cost (INR @ Rs 85/$) |
| :--- | ---: | ---: | ---: | ---: |
| **Tagging only (1,000 intents)** | 59,825 | 21,780 | **$0.0220** | Rs 1.87 |
| **Reply drafting only (1,000 replies)** | 758,200 | 117,100 | **$0.1840** | Rs 15.64 |
| **Full automation (1,000 tags + 1,000 replies)** | 818,025 | 138,880 | **$0.2060** | **Rs 17.51** |

## 3. Intent Distribution (200 Messages)

| Intent | Count |
| :--- | ---: |
| `payment_failed` | 19 |
| `refund_request` | 26 |
| `certificate_not_received` | 24 |
| `login_issue` | 25 |
| `course_access` | 16 |
| `price_question` | 34 |
| `job_guarantee_question` | 23 |
| `stop_messages` | 33 |
| **Total** | **200** |

## 4. Drafted Replies (10 Selected Messages)

- **M010** (`payment_failed`, 29 words)
  - *Customer:* sir paisa kat gaya but course nahi khula asap
  - *Draft:* Sir, payment debited hone par auto‑reversal within 5‑7 working days hota hai, instant refund nahi milta. Kripya apna UPI transaction ID share karein, taki hum aage check kar saken.
- **M012** (`refund_request`, 38 words)
  - *Customer:* Bhai refund process kya hai? 3 din pehle liya tha ?
  - *Draft:* Bhai, agar aapne course ka 30% se kam dekha hai to 7 din ke andar full refund mil jayega. Kripya batayein aapne kitna content dekha hai aur purchase ka receipt share karein, taki hum aage process kar saken.
- **M005** (`certificate_not_received`, 30 words)
  - *Customer:* Urgent!! Test pass kiya, certificate kab milega? thanks
  - *Draft:* Congrats on passing the test! Certificate aapko 24 ghante ke andar mil jayega. Agar name correction chahiye toh 48 ghante lag sakte hain. Any other help needed, let us know.
- **M006** (`login_issue`, 30 words)
  - *Customer:* hello sir, otp nahi aa raha login ke liye asap
  - *Draft:* Namaste, OTP na aane ki dikkat ke liye maaf kijiye. Kripya apna registered phone number ya email aur OTP error ka screenshot bhejenge, taaki hamari team turant check kar sake.
- **M061** (`course_access`, 29 words)
  - *Customer:* Hello sir, module 3 locked even after payment? thanks
  - *Draft:* Hello, we’re sorry module 3 is locked. Please share your registered phone number or email and a screenshot of the issue so we can investigate and restore access promptly.
- **M024** (`price_question`, 19 words)
  - *Customer:* Hi, EMI option hai kya 1499 wale course pe asap
  - *Draft:* Hi, Data Analytics Pro ka price Rs 1499 hai, lekin EMI option ya discount codes abhi available nahi hain.
- **M002** (`job_guarantee_question`, 28 words)
  - *Customer:* Please help. do you give placement guarantee asap
  - *Draft:* We don’t provide any placement guarantee. Our courses focus on building relevant skills, offering a certificate and ample practice to help you pursue job opportunities on your own.
- **M004** (`stop_messages`, 6 words)
  - *Customer:* Please help. mat bhejo message baar baar
  - *Draft:* You have been unsubscribed from messages.
- **M020** (`price_question`, 28 words)
  - *Customer:* Urgent!! is there any discount code
  - *Draft:* Our courses are priced at Rs 249 each and the Data Analytics Pro at Rs 1,499. Currently we do not have any discount codes or EMI options available.
- **M114** (`refund_request`, 47 words)
  - *Customer:* Please help. I want refund, course not useful thanks
  - *Draft:* We can process a full refund within 7 days if you have watched less than 30% of the course. Please let us know how much of the course you have completed, and we’ll guide you further. If you prefer, we can also switch you to another course.

## 5. Warnings

- Reply for M010 had remaining warnings: ['payment_failed reply must mention 5-7 working days auto-reversal.']
