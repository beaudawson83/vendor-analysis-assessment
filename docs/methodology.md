# Methodology

This note documents the approach used to enrich and rationalize the 386-vendor
spend file at `input/vendors_raw.csv`, and the QA gates that make the output
trustworthy for an acquisition-diligence reviewer.

## 1. Approach

The pipeline is intentionally simple and reproducible:

1. **Source.** `input/source.xlsx` is the seller's 12-month spend extract.
   It was exported once to `input/vendors_raw.csv` (vendor name, blank
   department, USD cost, blank description, blank suggestion) and is treated
   as immutable from that point onward.
2. **Enrich.** `scripts/enrich_vendors.py` reads the raw CSV in order and
   merges in a per-row enrichment record `(Department, Description,
   Suggestion, Confidence)`. The script then derives the `Recurring` flag
   from a small `NON_RECURRING_VENDORS` set and writes
   `output/vendors_enriched.csv` (7 columns, 386 rows).
3. **Report.** On every run the script prints row count, spend by department,
   count and dollar value by suggestion, the list of `Recurring=N` rows, and
   every `Confidence=LOW` row — these are the QA artifacts a reviewer scans
   first.

Vendor enrichment is keyed by **row index**, not by vendor-name string. The
raw CSV contains 11 mojibake-mangled vendor names (e.g. `Garaå¾A Firule`,
`Catering Iviä‡ D.O.O.`), and matching on those strings is brittle across
editors and encodings. Since the spec required preserving vendor order
anyway, index-based merging removes that fragility entirely.

## 2. Classification rules

### Department (one of 12)

| Department | What it covers |
|---|---|
| Engineering | Developer tooling (IDEs, npm), cloud infra, monitoring, IT hardware, MSPs |
| SaaS | Cross-functional SaaS licenses (Salesforce, Slack, M365, Adobe, HubSpot, Atlassian-adjacent) |
| Sales | Sales-specific tools (LinkedIn Sales Nav, Cognism, Lusha, Outreach, 6sense) |
| Marketing | Agencies, PR, swag, ad platforms, design-asset subscriptions |
| Product | Product-management / design tools (Aha!, Figma, IxDF) |
| Finance | FP&A and accounting software, banks, statutory tax authorities |
| Legal | Law firms, notaries, IP firms, DPA/ICO registration |
| M&A | Investment banks, VDRs, transaction-specific advisors |
| Professional Services | Audit / tax / accounting firms, generic consultancies, IT services |
| Facilities | Real estate, coworking, utilities, security, routine office catering & supplies |
| G&A | HR, benefits, insurance, recruiting, T&E, telecom, shipping, entity admin, event spend |
| Support | (Reserved — no vendors in this dataset matched) |

Two judgment calls worth flagging:

- **Routine office catering = Facilities; one-off events / team dinners =
  G&A.** This split matters because "consolidate catering" is a real Facilities
  play, while restaurant / hotel spend is just terminate-able event cost.
- **Sales tools vs. SaaS.** Anything sales-team-only (LinkedIn, Cognism, Lusha,
  6sense, Outreach) is classified Sales so the Sales line in the spend report
  reflects sales-team budget, not just headcount + Salesforce.

### Suggestion (one of 3)

- **Consolidate.** Vendor is one of several serving the same function — multiple
  audit firms, multiple coworking providers, multiple sales-intelligence tools.
  The description names the cluster.
- **Terminate.** One-off event / restaurant / hotel; or a function the $1B
  parent already provides post-acquisition; or a transaction-only deal vendor;
  or sub-scale redundant tooling.
- **Optimize.** Retained but cost is reducible — renegotiate, rightsize seats,
  drop a tier.

### Confidence (HIGH / MED / LOW)

- **HIGH** = well-known vendor with clear function from the name alone.
- **MED** = function inferable from name + jurisdiction with low ambiguity.
- **LOW** = obscure entity (typically a Croatian D.O.O. / J.D.O.O. or an
  individual payee) where the function had to be inferred from the legal-form
  suffix and rough name pattern. **LOW rows must not be acted on without
  confirming with the seller.**

### Identified consolidation clusters

| Cluster | Members |
|---|---|
| Audit / tax / advisory | BDO, RSM (UK), Grant Thornton, PwC, Crowe Horwath Croatia, Eurofast, plus ~10 boutiques |
| Coworking / serviced offices | TOG, Zagrebtower, Innovent, Weking, GPT Space, WeWork SG, Common Desk, Work Easy Space, plus brokers JLL & CBRE |
| Health & life insurance | Aetna, Bupa (UK + AU), Cigna SG, Care Health IN, ICICI Lombard, ICICI Prudential, Allianz AU x2, Mercer, Shoff Darby, Jensten broker |
| Telecoms | Telefonica x2, Hrvatski Telekom, Telemach, T-Mobile, BT, Vodafone AU, Starhub, Zettanet, NSN, Inet |
| Recruiters | Mason Frank, TechNet IT, Cedar, Integrated Personnel, Info Edge (Naukri), HR Solution Intl x2 |
| Sales intelligence | LinkedIn, Cognism, Lusha, 6sense, Outreach |
| Monitoring / observability | Papertrail, SolarWinds, UptimeRobot |
| Apple devices | UK, IE, AU, Americas billing entities |
| Shipping | DHL x2, FedEx, Parcelforce, Post Office, Gophr |
| Entity / registered agents | Intertrust SG, Acclime x2, Capitol Services |
| Croatian occupational health | Dr. Ina Kardos, Dr. Helena Blažić, Dr. Novački, P.P., Andrija Štampar Institute |
| Croatian student-centre labour | Studentski Centar Zagreb / Split / Karlovac |
| Catering / food delivery | Lunch Nutrition, Catering Muring, Catering Ivić, City Pantry, Wolt, Uber Eats |

### Recurring flag

`Recurring=N` is reserved for clearly one-time transaction costs that must be
excluded from any savings calculation. The current `N` set is:

- Houlihan Lokey Advisors, LLC — sell-side M&A bank
- SS&C Intralinks, Inc — VDR for the deal itself
- RSM UK Corporate Finance LLP — M&A advisory arm specifically

`4i Advisory Services` was initially considered for `Recurring=N` but kept as
`Recurring=Y`: a sister entity (`4i Management Consulting Pvt Ltd`, row 71)
also appears, implying an ongoing India-based advisory relationship rather
than a one-off transaction engagement. Its description flags this for
verification.

## 3. Prompts used

The work was driven from the Claude Code CLI through a small sequence of
intentional prompts. Each prompt produced a self-contained artifact a reviewer
can audit independently:

1. **Bulk enrichment.** "For every row in `input/vendors_raw.csv`, fill
   `Department`, `Description`, `Suggestion` from a fixed allow-list. Preserve
   row order and cost values exactly. Add a `Confidence` column for QA. Write
   `scripts/enrich_vendors.py` and emit `output/vendors_enriched.csv`. Print
   row count, spend by department, count by suggestion, and all LOW-confidence
   rows."
2. **High-spend LOW-confidence callouts.** "The dataset's vendor names are
   modified, so the high-spend LOW rows can't be web-verified. For Cloudcrossing
   BVBA, Weking D.O.O., and Harmonic Group Limited, append a `verify with
   seller` note. Reclassify Cloudcrossing to Engineering / Optimize and append
   `unconfirmed (modified name); verify scope with seller.`"
3. **Recurring flag.** "Add a `Recurring` (Y/N) column. `N` for one-time
   transaction costs (Houlihan Lokey, SS&C Intralinks, RSM UK Corporate
   Finance, 4i Advisory). Re-print Recurring=N total and Recurring=Y baseline."
4. **Refinement.** "Remove 4i Advisory from `NON_RECURRING_VENDORS` — the
   sister 4i entity implies an ongoing relationship. Append `verify if
   engagement is transaction-related` to its description."
5. **Handoff.** "Create `README.md`, `docs/methodology.md`, and
   `output/top3_opportunities.md`. Commit."

## 4. QA checks

Every check below runs automatically inside `scripts/enrich_vendors.py`; the
reviewer does not have to re-derive them.

1. **Cost integrity.** Cost values are read and written as strings to preserve
   the full precision of the seller's raw export. The output total reconciles
   to **$7,887,360.40**, matching the raw file.
2. **Schema validation.** Department, Suggestion, and Confidence values are
   asserted against `ALLOWED_DEPARTMENTS`, `ALLOWED_SUGGESTIONS`, and
   `ALLOWED_CONFIDENCE`. The script exits non-zero on any violation.
3. **Row-count gate.** Enrichment must have exactly `len(input rows)` entries
   or the script aborts before writing output. This prevents silent
   off-by-one drift if either side is edited.
4. **No blanks.** Every row carries a non-empty Department, Description,
   Suggestion, Confidence, and Recurring value.
5. **Top-50 manual review.** The top 50 vendors by cost — collectively ~89% of
   spend — were reviewed individually. Misclassification risk on the long tail
   is bounded by the small individual cost of those rows.
6. **High-spend LOW flagged.** The three LOW-confidence rows above $50K
   (Cloudcrossing $209K, Weking $144K, Harmonic Group $65K) have explicit
   "verify with seller" language in their descriptions so a reviewer cannot
   miss them.
7. **Non-recurring isolation.** The `Recurring=N` set is printed on every run.
   Recurring-savings math should use the `$7,692,854.89` baseline, not the
   `$7,887,360.40` total.
