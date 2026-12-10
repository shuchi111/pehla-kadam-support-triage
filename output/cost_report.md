# Cost & Run Report — Pehla Kadam Support Triage

- **Provider / Model:** Groq (`openai/gpt-oss-120b`)
- **Pricing Used:** $0.330 / 1M input tokens, $0.710 / 1M output tokens
- **Batch Size (Classification):** 20 messages/call (10 calls for 200 messages)
- **Retries Needed:** 1

## 1. Observed Token Usage (This Run)

| Stage | Volume | API Calls | Input Tokens | Output Tokens | Actual Cost (USD) |
| :--- | ---: | ---: | ---: | ---: | ---: |
| Intent Tagging | 200 msgs | 10 | 11,965 | 4,340 | $0.007030 |
| Reply Drafting | 10 msgs | 11 | 6,765 | 1,095 | $0.003010 |
| **Total Run** | **200 + 10** | **21** | **18,730** | **5,435** | **$0.010040** |

## 2. Cost per 1,000 Messages (How It Was Worked Out)

- **Tagging average per message:** `59.8` input tokens, `21.7` output tokens
- **Drafting average per message:** `676.5` input tokens, `109.5` output tokens

| Scenario (per 1,000 messages) | Input Tokens | Output Tokens | Estimated Cost (USD) | Approx Cost (INR @ Rs 85/$) |
| :--- | ---: | ---: | ---: | ---: |
| **Tagging only (1,000 intents)** | 59,825 | 21,700 | **$0.0351** | Rs 2.99 |
| **Reply drafting only (1,000 replies)** | 676,500 | 109,500 | **$0.3010** | Rs 25.58 |
| **Full automation (1,000 tags + 1,000 replies)** | 736,325 | 131,200 | **$0.3361** | **Rs 28.57** |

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

- **M010** (`payment_failed`, 25 words)
  - *Customer:* sir paisa kat gaya but course nahi khula asap
  - *Draft:* Sir, payment debited hone par auto-reversal 5‑7 working days mein hota hai. Kripya apna UPI transaction ID share karein, taki hum aage check kar saken.
- **M012** (`refund_request`, 41 words)
  - *Customer:* Bhai refund process kya hai? 3 din pehle liya tha ?
  - *Draft:* Bhai, 7 din ke andar aur course ka 30% se kam dekhne par full refund milta hai. Agar aapne zyada dekha hai to refund nahi, lekin aap dusra course switch kar sakte hain. Aapka purchase ID aur watch percentage share karenge?
- **M005** (`certificate_not_received`, 27 words)
  - *Customer:* Urgent!! Test pass kiya, certificate kab milega? thanks
  - *Draft:* Congrats! Certificate aapko test pass karne ke 24 ghante ke andar mil jayega. Agar name correction chahiye to 48 ghante lagenge. Kisi bhi issue ke liye batayein.
- **M006** (`login_issue`, 23 words)
  - *Customer:* hello sir, otp nahi aa raha login ke liye asap
  - *Draft:* Namaste, OTP issue ke liye kripya apna registered phone number ya email aur screenshot share karein, taki hamari team check kar sake. Dhanyavaad.
- **M061** (`course_access`, 30 words)
  - *Customer:* Hello sir, module 3 locked even after payment? thanks
  - *Draft:* Hi, sorry to hear module 3 is locked. Please share your registered phone number or email and a screenshot of the issue so we can investigate and restore access promptly.
- **M024** (`price_question`, 29 words)
  - *Customer:* Hi, EMI option hai kya 1499 wale course pe asap
  - *Draft:* Hi, Data Analytics Pro ka price Rs 1,499 hai aur EMI ka option available nahi hai. Aap direct payment kar sakte hain. Agar koi aur query ho to batayein.
- **M002** (`job_guarantee_question`, 28 words)
  - *Customer:* Please help. do you give placement guarantee asap
  - *Draft:* We don’t provide any placement guarantee. Our courses focus on building relevant skills, offering a certificate and ample practice to help you pursue job opportunities on your own.
- **M004** (`stop_messages`, 8 words)
  - *Customer:* Please help. mat bhejo message baar baar
  - *Draft:* Aapke messages ab band kar diye gaye hain.
- **M020** (`price_question`, 29 words)
  - *Customer:* Urgent!! is there any discount code
  - *Draft:* Our courses are priced at Rs 249 each and the Data Analytics Pro at Rs 1,499. We don’t have any discount codes or EMI options available at the moment.
- **M114** (`refund_request`, 42 words)
  - *Customer:* Please help. I want refund, course not useful thanks
  - *Draft:* We can process a full refund within 7 days if you have watched less than 30% of the course. Could you let us know how much of the course you have completed? If over 30%, we can offer a course switch instead.
