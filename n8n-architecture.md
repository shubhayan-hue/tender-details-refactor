# Tender Scraper + Zoho CRM - n8n Architecture

## Overview

This document outlines the architecture for migrating the tender scraping and Zoho CRM sync workflow to n8n Cloud with GitHub Actions.

---

## High-Level Architecture

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                         FULLY MANAGED / SERVERLESS                          │
│                    No VPS needed - Pay only for what you use                │
└─────────────────────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────────────────────┐
│                                                                             │
│   ┌─────────────┐         ┌─────────────────┐         ┌─────────────┐      │
│   │  n8n Cloud  │────────▶│  GitHub Actions │────────▶│   MySQL     │      │
│   │  (Hosted)   │ Trigger │  (Runs Script)  │  Write  │  (GCP)      │      │
│   │             │◀────────│                 │         │             │      │
│   │             │ Webhook │                 │         │             │      │
│   └──────┬──────┘         └─────────────────┘         └──────┬──────┘      │
│          │                                                   │             │
│          │                                                   │             │
│          │ Native Nodes                                      │ Read        │
│          ▼                                                   │             │
│   ┌─────────────┐                                           │             │
│   │  Zoho CRM   │◀──────────────────────────────────────────┘             │
│   │  Slack      │                                                         │
│   │  Gmail      │                                                         │
│   └─────────────┘                                                         │
│                                                                             │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## Component Responsibilities

| Layer | What It Does | Why Here |
|-------|--------------|----------|
| **n8n Cloud** | Scheduling, orchestration, CRM sync, notifications | Visual workflow, easy to modify, native integrations |
| **GitHub Actions** | Runs Python scraper on schedule/trigger | Free compute, version controlled, no server to manage |
| **Python Script** | Scrapes tenderdetail.com, parses HTML, handles login sessions | Complex parsing, session cookies, retry logic |
| **MySQL (GCP)** | Central data store | Shared between Python (write) and n8n (read) |

---

## Step-by-Step Flow

```
     n8n Cloud                    GitHub                      MySQL
         │                           │                           │
         │  1. Schedule triggers     │                           │
         │     (Daily 6 AM)          │                           │
         │                           │                           │
         │  2. HTTP Request ────────▶│                           │
         │     (Trigger workflow)    │                           │
         │                           │                           │
         │                           │  3. GitHub Actions        │
         │                           │     spins up runner       │
         │                           │                           │
         │                           │  4. Runs scraper.py ─────▶│
         │                           │                           │
         │                           │                           │  5. INSERT
         │                           │                           │     tenders
         │                           │                           │
         │                           │  6. Script completes      │
         │                           │     (exit code + summary) │
         │                           │                           │
         │  7. Webhook callback ◀────│                           │
         │     {status: success,     │                           │
         │      new_tenders: 47}     │                           │
         │                           │                           │
         │  8. n8n continues:        │                           │
         │     - Query MySQL ────────────────────────────────────▶
         │     - Sync to Zoho        │                           │
         │     - Send Slack          │                           │
         │                           │                           │
         ▼                           ▼                           ▼
```

---

## GitHub Repository Structure

```
tender-scraper/
├── .github/
│   └── workflows/
│       └── scrape.yml          # GitHub Actions workflow
│
├── scraper/
│   ├── __init__.py
│   ├── main.py                 # Main scraping logic
│   ├── parser.py               # HTML parsing (BeautifulSoup)
│   └── database.py             # MySQL operations
│
├── requirements.txt
├── .env.example
└── README.md
```

---

## GitHub Actions Workflow

```yaml
# .github/workflows/scrape.yml

name: Tender Scraper

on:
  # Triggered by n8n via HTTP
  repository_dispatch:
    types: [run-scraper]

  # Or manual trigger
  workflow_dispatch:

jobs:
  scrape:
    runs-on: ubuntu-latest

    steps:
      - uses: actions/checkout@v4

      - name: Setup Python
        uses: actions/setup-python@v5
        with:
          python-version: '3.11'

      - name: Install dependencies
        run: pip install -r requirements.txt

      - name: Run Scraper
        env:
          DB_HOST: ${{ secrets.DB_HOST }}
          DB_USER: ${{ secrets.DB_USER }}
          DB_PASS: ${{ secrets.DB_PASS }}
          TENDER_USERNAME: ${{ secrets.TENDER_USERNAME }}
          TENDER_PASSWORD: ${{ secrets.TENDER_PASSWORD }}
        run: python scraper/main.py

      - name: Notify n8n
        if: always()
        run: |
          curl -X POST "${{ secrets.N8N_WEBHOOK_URL }}" \
            -H "Content-Type: application/json" \
            -d '{"status": "${{ job.status }}", "run_id": "${{ github.run_id }}"}'
```

---

## n8n Cloud Workflow

```
┌──────────────┐     ┌──────────────┐     ┌──────────────┐
│   Schedule   │────▶│ HTTP Request │────▶│    Wait      │
│   Trigger    │     │ (Trigger GH) │     │  (Webhook)   │
│   Daily 6AM  │     │              │     │              │
└──────────────┘     └──────────────┘     └──────┬───────┘
                                                 │
                     ┌───────────────────────────┘
                     ▼
              ┌──────────────┐     ┌──────────────┐     ┌──────────────┐
              │    MySQL     │────▶│   Loop Over  │────▶│  Zoho CRM    │
              │  Get Winners │     │   Winners    │     │ Create/Update│
              └──────────────┘     └──────────────┘     └──────┬───────┘
                                                               │
                     ┌─────────────────────────────────────────┘
                     ▼
              ┌──────────────┐     ┌──────────────┐
              │    Slack     │────▶│    Gmail     │
              │   Summary    │     │   Report     │
              └──────────────┘     └──────────────┘
```

---

## Triggering GitHub Actions from n8n

### n8n HTTP Request Node Configuration

| Setting | Value |
|---------|-------|
| Method | POST |
| URL | `https://api.github.com/repos/YOUR_USERNAME/tender-scraper/dispatches` |
| Authentication | Header Auth |
| Header Name | Authorization |
| Header Value | `Bearer {{ $credentials.github_token }}` |

### Request Body

```json
{
  "event_type": "run-scraper",
  "client_payload": {
    "triggered_by": "n8n",
    "date": "{{ $now.format('YYYY-MM-DD') }}"
  }
}
```

### Additional Header

```
Accept: application/vnd.github+json
```

---

## Secrets Configuration

### GitHub Secrets (Settings > Secrets > Actions)

| Secret Name | Description |
|-------------|-------------|
| `DB_HOST` | MySQL host (34.131.94.253) |
| `DB_USER` | Database username |
| `DB_PASS` | Database password |
| `DB_NAME` | Database name (test_tenders) |
| `TENDER_USERNAME` | tenderdetail.com login |
| `TENDER_PASSWORD` | tenderdetail.com password |
| `N8N_WEBHOOK_URL` | n8n webhook URL for callback |

### n8n Credentials

| Credential | Type |
|------------|------|
| GitHub Token | Header Auth (Personal Access Token) |
| MySQL | MySQL connection |
| Zoho CRM | OAuth2 |
| Slack | Webhook URL |
| Gmail | OAuth2 or SMTP |

---

## Cost Estimation

| Component | Free Tier | Paid | Your Usage |
|-----------|-----------|------|------------|
| **n8n Cloud** | 2,500 executions/mo | From $20/mo | ~$20/mo |
| **GitHub Actions** | 2,000 mins/mo (private) | $0.008/min | Free |
| **MySQL (GCP)** | - | Existing | Already paid |

**Estimated Total: ~$20/month**

---

## Workflow Phases

### Phase 1: Scraping (GitHub Actions)

- Triggered by n8n at scheduled time
- Logs into tenderdetail.com
- Scrapes tender results with filters:
  - Contract value >= 3 Crore
  - Target agencies from database
- Parses HTML and extracts:
  - Tender details (BRR, authority, value, dates)
  - Participants and awarded bidders
  - Documents
- Inserts new tenders into MySQL
- Stops after 20 consecutive existing tenders
- Sends webhook callback to n8n

### Phase 2: Zoho Sync (n8n Native)

- Queries MySQL for winners (last 6 days)
- For each winner:
  - Generate clean name and match key
  - Search/Create Account in Zoho
  - Search/Create Tender record
  - Search/Create Task
- Round-robin SDR assignment
- Track sync statistics

### Phase 3: Notifications (n8n Native)

- Slack: Summary message with stats
- Email: Detailed report with new tenders table

---

## Pros & Cons

| Aspect | Pros | Cons |
|--------|------|------|
| **Maintenance** | Zero server management | - |
| **Reliability** | GitHub Actions is very stable | Cold start ~30s |
| **Version Control** | Script changes tracked in Git | - |
| **Secrets** | GitHub Secrets for credentials | Must manage in 2 places |
| **Debugging** | GitHub Actions logs are detailed | Slightly harder than local |
| **Timeout** | 6 hours max per job | Should be plenty |
| **Cost** | Predictable, low | n8n Cloud subscription required |

---

## What Lives Where

```
┌────────────────────────────────────────────────────────────┐
│                    WHAT LIVES WHERE                        │
├────────────────────────────────────────────────────────────┤
│                                                            │
│   GitHub Repository                                        │
│   ├── Python scraper code                                  │
│   ├── GitHub Actions workflow                              │
│   └── Secrets (DB credentials, n8n webhook URL)            │
│                                                            │
│   n8n Cloud                                                │
│   ├── Scheduling                                           │
│   ├── Trigger GitHub Actions                               │
│   ├── Zoho CRM sync (native nodes)                         │
│   ├── Slack notifications                                  │
│   └── Email reports                                        │
│                                                            │
│   Google Cloud (existing)                                  │
│   └── MySQL database                                       │
│                                                            │
└────────────────────────────────────────────────────────────┘
```

---

## Alternative Hosting Options

If n8n Cloud + GitHub doesn't fit your needs:

### Option 1: Same Server as n8n (Simplest)
- Single VPS running n8n + Python
- n8n triggers script via "Execute Command" node
- Cost: $10-20/mo for VPS

### Option 2: Docker Sidecar
- Docker Compose with n8n + scraper containers
- n8n calls scraper via internal HTTP
- More isolated, easier updates

### Option 3: Cloud Functions (Serverless)
- GCP Cloud Functions or AWS Lambda
- Pay per execution
- May hit timeout limits for long scrapes

---

## Next Steps

1. Create GitHub repository with scraper code
2. Set up GitHub Secrets
3. Create GitHub Actions workflow
4. Set up n8n Cloud account
5. Build n8n workflow with:
   - Schedule trigger
   - HTTP Request to trigger GitHub
   - Webhook wait node
   - MySQL query node
   - Zoho CRM nodes
   - Notification nodes
6. Test end-to-end flow
