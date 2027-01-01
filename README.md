# Invoice processor

Invoice collection and reconciliation built for a restaurant in Gothenburg. Each month the restaurant records its delivery-platform and card payouts by hand on a paper sheet. This system collects the matching invoices and payout reports automatically, reads the handwritten amounts from a photo of the sheet, matches the two, and prints only the invoices that belong to the month.

## Features

- **Stripe payouts** fetched through the Stripe API, with a PDF payout report generated for each payout.
- **Foodora, Wolt and Uber Eats invoices** fetched from the mailbox over IMAP. Uber statements can also be added from a pasted link or uploaded by hand.
- **Handwriting recognition**: a vision model reads the amounts from a photo of the handwritten sheet (JPEG, PNG or HEIC). It uses Z.AI `glm-4.5v` or OpenAI `gpt-4o`, whichever key is configured, with a local Ollama `llava:13b` as an optional fallback. Amounts can also be entered manually.
- **Reconciliation**: payout amounts are extracted from the invoice PDFs and matched against the handwritten amounts per partner, within a small tolerance.
- **Printing**: matched invoices can be printed one by one or merged into a single PDF.
- **SEB bankgiro export upload** (CSV or Excel) for checking against bank transactions.
- **Nightly sync**: the backend downloads and re-matches the current working month (the previous calendar month) every night, so the only monthly manual step is the photo.
- **PIN protection**: every API route except login and status needs a signed session cookie, issued after the correct PIN. Wrong guesses are rate-limited per IP address and site-wide.

## Tech stack

- **Backend:** Python, FastAPI, Uvicorn, Stripe SDK, IMAP, pypdf, fpdf, Pillow / pillow-heif, Playwright, boto3 (optional Cloudflare R2 storage)
- **Frontend:** Next.js 16, React 19, TypeScript, Tailwind CSS 4, built as a static export
- **Hosting:** frontend on Cloudflare Pages (builds on every push to `main`); backend on a Linux VPS as a systemd service
- **CI:** a GitHub Actions workflow that checks the frontend builds

## How it works

```mermaid
flowchart LR
    S[Stripe API] --> B[FastAPI backend]
    E[Mailbox: Foodora, Wolt, Uber Eats] --> B
    P[Photo of handwritten sheet] --> V[Vision model] --> B
    B --> M[Match amounts per partner]
    M --> F[Next.js frontend: review and print]
```

## Running locally

Backend:

```bash
cd backend
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt openai
cp /path/to/your/.env .env      # see variables below
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

Configuration is read from `backend/.env`. Main variables (names only):

- `APP_PIN` (required: the site PIN)
- `STRIPE_API_KEY`, optional `STRIPE_API_KEY_2` (a second Stripe account; payouts of both are combined)
- `EMAIL_HOST`, `EMAIL_USER`, `EMAIL_PASS` (IMAP mailbox with the partner invoices)
- `ZAI_API_KEY` and/or `OPENAI_API_KEY`, optional `OLLAMA_HOST` (vision model)
- Optional: `R2_ENDPOINT_URL`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`, `R2_BUCKET_NAME`, `INVOICE_STORAGE_PATH`, `PRINTER_NAME`

Frontend:

```bash
cd frontend
npm install
npm run dev      # or: npm run build  (static export to frontend/out)
```

The frontend's API base URL is set at the top of `frontend/app/page.tsx`.

## Deployment

`./setup_month.sh` deploys a code change end to end: it refuses to run with uncommitted changes, builds and deploys the frontend to Cloudflare Pages, pushes to GitHub, updates the VPS to the same commit and restarts the backend, then checks that the API refuses requests without a PIN session. Passing a year and month (`./setup_month.sh 2026 11`) also starts an invoice sync for that month. A systemd unit and nginx examples are in `deployment/`.

## Monthly use

1. Open the website and enter the PIN.
2. The target month defaults to the previous calendar month; change it with the month picker if needed.
3. Upload the photo of the handwritten sheet (or enter the amounts manually).
4. Check the reconciliation results. If Uber invoices are missing, add the statement link or run `python3 create_uber_manual.py <year> <month> <amounts...>`.
5. Print the matched invoices, individually or as one merged PDF.

More detail is in [MONTHLY_WORKFLOW.md](./MONTHLY_WORKFLOW.md).

## Status

In use for monthly bookkeeping. Built for one restaurant's partners and handwritten sheet layout, so the parsing and matching rules are specific to that setup. The repository also holds a number of one-off scripts and working notes from development.
