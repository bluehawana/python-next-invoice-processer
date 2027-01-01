# Work Diary — Invoice Processing System

## 2026-07-15 — Major Reconciliation Overhaul

### What was broken
- **OCR was fake**: `ocr_module.py` returned hardcoded April 2026 dummy data regardless of what image was uploaded.
- **Reconciliation was fake**: Only matched by filename keyword (wolt/uber/foodora), never compared actual amounts.
- **Stripe PDFs failed**: Playwright browser not installed, so all 18 Stripe payouts had no PDFs.
- **Email date range too narrow**: Only searched from the 1st of the target month, missing invoices for work done in the previous month but paid later (e.g. Foodora Apr 23–30 invoice arriving May 1).
- **Wolt month filter too strict**: Used only the start date of the payout period filename — rejected `2026-04-16__2026-05-01.pdf` for May even though it ends in May.
- **Uber week filter wrong**: Only kept emails where period END month = target month, dropping weeks that span month boundaries (e.g. 4/27–5/10).
- **Stripe sort order wrong**: Payouts returned newest-first from API, printed in wrong order vs handwritten notes.
- **Frontend hardcoded port 8000**: Local dev was hitting another server (oMLX AI server) on 8000.

### What was fixed

#### `backend/ocr_module.py` — Complete rewrite
- **Real PDF amount extraction**: Regex patterns for each partner's PDF format:
  - Foodora: `Vi betalar ut till er (1) + (2) 17,501.19 SEK`
  - Uber: `Total Betalning 1.363.30 kr` (dot-as-thousands format)
  - Wolt: `Belopp utbetalning  2 046,41` (Swedish space+comma format)
  - Stripe: `1,234.56kr SEK` (dot-decimal format)
- **Real reconciliation**: Each handwritten amount is matched to the closest PDF amount within tolerance (50 SEK). Shows exact diff per match.
- **Vision API ready**: Supports OpenAI GPT-4o (`OPENAI_API_KEY`) and Z.AI GLM-4V (`ZAI_API_KEY`) for real handwriting recognition when key is available.

#### `backend/email_module.py`
- **Wider search window**: Now searches from 2 weeks BEFORE target month start, catching delayed invoices.
- **Wolt**: Accept payout reports where EITHER start OR end date is in target month.
- **Uber**: Keep emails where EITHER start OR end month matches target (catches cross-month weeks like 4/27–5/10 for May).

#### `backend/stripe_module.py`
- **Sort payouts by arrival date ascending** (earliest first = matches handwritten note order, starting with 630.90 on Jun 1).
- Added `arrival_ts` field for reliable sorting.

#### `backend/main.py`
- Added `/upload-handwritten-manual` endpoint: POST JSON with partner amounts when OCR isn't available.
  ```json
  {"records": {"Foodora": [17501.19], "Uber": [1363.3], "Wolt": [883.76], "Stripe": [767.81]}}
  ```

#### `frontend/app/page.tsx`
- Fixed local API URL from hardcoded `localhost:8000` → `localhost:8003` (8000 was taken by another service).
- Reconciliation table now shows **actual matched amounts** with diffs:
  - `1363.30 kr → 1363.30 kr (Δ0.00)` ✅
  - `883.76 kr → no invoice found` ❌
- Status badge changed from "Reconciled/Linked" to "Matched/No Match".

#### `backend/monthly_sync.py` — New file
- Script to run on the 10th of each month.
- Calls the API to fetch previous month's invoices, waits for sync, prints summary.
- Saves results to `logs/sync_YYYY-MM.json`.

#### Cron job (macOS)
```
0 8 10 * * cd /backend && python monthly_sync.py >> logs/cron.log 2>&1
```
Auto-runs on 10th of each month at 08:00.

#### `backend/com.bluehawana.invoice-backend.plist` — New file
macOS LaunchAgent service — keeps backend running permanently, auto-restarts on crash, starts on login.
```bash
cp com.bluehawana.invoice-backend.plist ~/Library/LaunchAgents/
launchctl load ~/Library/LaunchAgents/com.bluehawana.invoice-backend.plist
```

### May 2026 Results
| Partner | Matched | Total |
|---------|---------|-------|
| ✅ Stripe | 18/18 | 25,072.92 kr |
| ✅ Foodora | 4/4 | 76,385.57 kr |
| ✅ Wolt | 1/2 | 883.76 kr matched (1451.08 missing — not in email) |
| ⚠️ Uber | 2/4 | 1363.30 + 1121.90 matched (1718.6 + 1099.8 not in Gmail) |

Missing Uber weeks (5/4–5/10 and 5/11–5/17) were never sent by Uber to Gmail.
Manually created PDFs from Uber Merchant portal data.

### June 2026 — In Progress
- Stripe: 17 payouts found, 630.90 confirmed as Jun 1 first payout ✅
- Foodora: 3 invoices in email (22686.20, 16250.99, 8825.21)
- Uber: 3 emails found (1256.45, 951.20, 1289.60)
- Missing: 9667.82 Foodora, 228.8 and 667.55 Uber — not matching any email amounts

### VPS Deployment Notes
- VPS runs backend on port 8000 via systemd `invoice-backend.service`
- After push: `ssh racknerd` then `cd /home/harvad/invoice-processor && bash deployment/deploy_backend.sh`
- Or manually: `sudo systemctl restart invoice-backend`

---

## 2027-01-01 — Second Stripe account, stricter Stripe matching

**TL;DR:** the web shop moved from Wix to own hosting in mid-December 2026, and the new site pays out through a new Stripe account. The backend can now read both accounts.

### What was done
- `STRIPE_API_KEY_2` (optional): payouts of both accounts are listed together, sorted by date. Each payout report is built with the key of the account that owns the payout. If one account fails, the other still works.
- Stripe amounts must match within 0.50 SEK (was 5 SEK). Misreadings of a single digit are still corrected.
- Payouts already on the previous month's sheet are not matched again.
- `.gitignore` now covers every `.env*` file and `*.tar.gz`.

### Why
- With only the old account, the December sheet had payouts that could not be found, and two of them were matched to November payouts instead. Those would have been printed as December.

### Checked
- October (21/21) and November (19/19) match as before. December matches 10/16 with the old account only, and 16/16 with the missing payouts simulated.

### Not verified
- The real second account: its key is not on the server yet.

### Next steps
- Add a restricted, read-only `STRIPE_API_KEY_2` to `backend/.env` on the VPS, deploy, and print December.

### Later the same day: merged, deployed, December complete
- PR #2 is merged and deployed (`1c5924a` on the Mac, GitHub and the VPS). The restricted, read-only `STRIPE_API_KEY_2` is set on the VPS, and the real second account works.
- December matches every partner payout on the sheet: Stripe 16/16, Foodora 4/4, Uber 4/4, Wolt 2/2, Ework 1/1.
- The VPS `backend/.env` is now readable only by its owner.

### Problems found (no code changed yet)
- **Printing:** the December print from Chrome came out with pages of wrong codes and was stopped by hand. The Mac sent one job with one copy (30 pages, two-sided), and the PDF renders cleanly. The printer misreading the AirPrint data is the likely cause, but that is not proven.
- **Stripe report dates are one day early:** they use the VPS's local time (US Eastern).
- **Almost empty pages:** two Stripe reports spill only their footer onto a second page.
- **Uber payout summaries** are correct but hard to read: long lists of amounts separated from their labels.
- **`setup_month.sh`** reported a 502 after the deploy because it checks the API before the backend has finished starting. The API was healthy shortly after.

### Next steps
- Restart the printer, then test one page from Preview before printing in small batches.
- Fix the Stripe dates and page overflow, tidy the Uber summaries, and make `setup_month.sh` wait for the API.
- Check one payout in the old Stripe account that is not on the December sheet.
- Add the Swish, Jula and Länsförsäkringar receipts by hand; the system does not collect them.

### Evening: print settings (black and white, one-sided)
- **Cause of colour and two-sided:** the MacBook's default for the Brother printer was colour, two-sided. The bad December job was sent that way: 30 pages at 600 dpi.
- **MacBook setting (not in git):** the printer now defaults to black and white, one-sided, for this user. It was set with `lpoptions`, because the `lpadmin` defaults did not hold. The Mac mini needs the same setting.
- **Code:** the merged PDF now asks the print dialog for one-sided (`backend/main.py`), and `backend/print_module.py` passes one-sided and monochrome to `lp`. A PDF cannot ask for black and white, so colour stays a setting on each computer.
- **Tested:** the merge function on the 30-page December PDF keeps all 30 pages and carries the one-sided setting.
- **Not verified:** the garbled text. The printer did not answer on the network, so no test page was printed. The likely cause is still the printer misreading the AirPrint data, not the PDFs. Black and white sends less data but is not a proven cure.

### Next steps
- Power-cycle the printer, print page 1 only, then 2-5, then the rest. If page 1 is still garbled, try a different driver instead of AirPrint.
- In Chrome's print window choose black and white once; one profile has colour saved.
- After the merge, bring the VPS to the same commit and restart `invoice-backend`.
