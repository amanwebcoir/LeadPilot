# LeadPilot In-house SaaS

A modular, single-company LeadPilot workspace focused on concurrent Google Maps lead scraping, enrichment, website audits, and personalized outreach drafts.

## Features
- Dashboard and campaign management
- **Google Maps-only lead scraping** (via Serper Maps API with pagination, ratings, reviews, phone, address, website, and automatic deduplication)
- **Concurrent multi-campaign runner** (run up to 4 Google Maps campaigns simultaneously with live progress polling)
- Lead database with search, rating display, status updates, campaign filters, and CSV export
- Lead enrichment (website email & phone extraction)
- Lead intelligence: website audit (SEO/CTA/viewport/HTTPS/alt checks) and Groq AI summary
- Personalized outreach drafts and campaign-wise CSV export
- Settings and live connection status

## Run on Windows PowerShell
```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
# Add SERPER_API_KEY and GROQ_API_KEY to .env
uvicorn app:app --reload
```
Open http://127.0.0.1:8000

> Note: After editing `.env`, restart the `uvicorn` process so the new values take effect.

## Environment
`SERPER_API_KEY`, `GROQ_API_KEY`, `GROQ_MODEL` (default `openai/gpt-oss-20b`), `DATABASE_URL`, `COMPANY_NAME`.

This is an in-house single-tenant app. It prepares outreach drafts and exports them; it does not send email.
