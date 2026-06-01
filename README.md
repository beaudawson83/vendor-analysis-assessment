# Vendor Spend Analysis — Acquisition Due Diligence

A reproducible vendor-rationalization analysis of an acquired company's 386 vendors, built with the Claude Code CLI.

## Key findings

- **386 vendors, $7,887,360 total 12-month spend**, with material concentration:
  the top 10 vendors are ~64% of spend and the top 50 are ~89%, so diligence and
  savings work focuses there.
- **~$1.18M / yr in recurring savings identified** across three plays:
  - **Salesforce CRM rationalization — ~$625K/yr.** Renegotiate the $3.1M
    Salesforce contract under the $1B parent's volume leverage, rightsize seats
    post-headcount-rationalization, and drop overlapping CRM/sales-data tools
    (HubSpot, Yoxel).
  - **Office and coworking consolidation — ~$350K/yr.** Ten+ workspace
    vendors across UK, Croatia, India, Singapore, US, and AU (TOG, Zagrebtower,
    Innovent, Weking, GPT Space, WeWork, Common Desk, Work Easy Space, JLL,
    CBRE). Consolidate to fewer primary sites; exit redundant flex contracts.
  - **Audit, advisory, and legal consolidation — ~$200K/yr.** Five+ audit /
    accounting firms (BDO, Grant Thornton, PwC, Crowe, Eurofast, plus ~10
    smaller boutiques) and ~15 jurisdiction-by-jurisdiction law firms.
    Consolidate to one global audit firm and one panel of regional counsel,
    coordinated by the parent's GC.
- **~$195K one-time deal costs flagged non-recurring** (`Recurring=N`) and
  excluded from any recurring-savings math: Houlihan Lokey, SS&C Intralinks
  (M&A VDR), and RSM UK Corporate Finance.

## Repository structure

```
.
├── README.md                       This file
├── input/
│   ├── source.xlsx                 Original spend export from the seller
│   └── vendors_raw.csv             CSV extract used by the enrichment script
├── scripts/
│   └── enrich_vendors.py           Reads input/vendors_raw.csv, writes output/vendors_enriched.csv
├── output/
│   ├── vendors_enriched.csv        Final enriched dataset (7 columns, 386 rows)
│   └── top3_opportunities.md       Three prioritized savings plays
└── docs/
    └── methodology.md              Approach, classification rules, prompts, and QA checks
```

## How to run

```bash
pip3 install pandas openpyxl          # optional: for reading source.xlsx
python3 scripts/enrich_vendors.py     # regenerates output/vendors_enriched.csv
```

The enrichment script itself uses only the Python standard library; `pandas` /
`openpyxl` are only needed if a reviewer wants to open the original
`input/source.xlsx` programmatically.

The script prints, at the end of every run: row count, spend by department,
count by suggestion, non-recurring totals, and the list of LOW-confidence rows.

## Quality checks

- **Cost integrity.** Cost values in `output/vendors_enriched.csv` are
  byte-identical to `input/vendors_raw.csv` (string passthrough — no float
  rounding). Total reconciles to **$7,887,360.40**.
- **Schema validation.** Every row's `Department` is validated against the
  12 allowed values (Engineering, Facilities, G&A, Legal, M&A, Marketing,
  SaaS, Product, Professional Services, Sales, Support, Finance) and every
  `Suggestion` against the 3 allowed values (Terminate / Consolidate /
  Optimize). Assertions raise immediately on any violation.
- **No blanks.** Every row has a non-empty Department, Description,
  Suggestion, Confidence, and Recurring flag.
- **Manual review of the top 50.** The top 50 vendors by spend (which cover
  ~89% of the $7.89M) were reviewed individually; misclassification risk on the
  remaining long tail is bounded by their small individual cost.
- **Low-confidence flagging.** 68 rows are marked `Confidence=LOW` (mostly
  Croatian D.O.O. / J.D.O.O. entities and individual-payee rows with
  uninformative names). The three high-spend LOW rows (Cloudcrossing BVBA at
  $209K, Weking D.O.O. at $144K, Harmonic Group Limited at $65K) have
  descriptions appended with **"verify with seller"** so they cannot quietly
  slip into savings calculations without confirmation.

## Tools

- **Claude Code CLI** (Anthropic) — used for iterative analysis, classification,
  script generation, and documentation.
- **Python 3 / pandas / openpyxl** — data extract and (optional) xlsx handling.
- **Git / GitHub** — version control and handoff.
