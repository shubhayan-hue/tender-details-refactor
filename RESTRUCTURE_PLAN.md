# Tender Sync System - Restructuring Plan

---

## FINAL DECISION SUMMARY

| Component | Choice | Cost |
|-----------|--------|------|
| **Orchestration** | n8n Cloud ($20 plan) | $20/mo |
| **Python Hosting** | Google Cloud Run | ~$10-15/mo |
| **Secrets** | GCP Secret Manager | ~$0.50/mo |
| **Code Repository** | GitHub (company repo) | Free |
| **Database** | Cloud SQL (existing) | Already paying |
| **Total** | | **~$30-40/mo** |

### Architecture
```
n8n Cloud  →  HTTP Request  →  Cloud Run (Python)  →  MySQL + Zoho CRM
```

### Key Business Rules
- **L1 Winners:** Value > 3 Cr and < 500 Cr
- **Participants:** Value > 10 Cr and < 500 Cr
- **Exclude:** IOCL, GAIL, PWD (from `excluded_beneficiaries` table)
- **Exclude:** Tenders with >= 2 winners
- **Contract Date:** If NULL, set to current date

### SDR Assignment (Account-First)
1. **Existing SDR wins** - If account has SDR assigned, use that SDR (preserves relationship)
2. **Value-based for new accounts:**
   - \> 10 Cr → Kanika (SDR) / Mayank (BDR)
   - 3-10 Cr → Preeti (SDR) / Vinay (BDR)

### Auto-Populated Fields
- `tender_participants.clean_name` - Normalized name (UPPER, expanded abbreviations)
- `tender_participants.key` - Deduplication key (lowercase, no spaces, no legal suffixes)

---

## Hosting & Secrets Management (Organization-Owned)

### The Problem with Local Setup

| Risk | Impact |
|------|--------|
| Employee leaves | Scripts on their laptop are gone |
| Laptop crashes | Everything lost |
| No documentation | New person can't take over |
| Secrets scattered | Credentials in random places |

### The Solution: Cloud-First, Organization-Owned

Everything should be:
- **In the cloud** - Not on anyone's personal machine
- **Version controlled** - Code in GitHub (company repo)
- **Secrets centralized** - In GCP Secret Manager (not in .env files)
- **Documented** - Anyone can take over

---

### Recommended Architecture

```
┌─────────────────────────────────────────────────────────────────────────┐
│                    ORGANIZATION-OWNED INFRASTRUCTURE                     │
│                    (Not on anyone's personal machine)                    │
└─────────────────────────────────────────────────────────────────────────┘

┌─────────────────┐    ┌─────────────────┐    ┌─────────────────────────┐
│   GitHub Repo   │    │  GCP Secret     │    │   n8n Cloud             │
│   (Company)     │    │  Manager        │    │   OR                    │
│                 │    │                 │    │   n8n on GCP VM         │
│ • Code          │    │ • DB_PASS       │    │                         │
│ • Documentation │    │ • ZOHO_TOKEN    │    │ • Workflows             │
│ • Version       │    │ • API_KEYS      │    │ • Schedules             │
│   history       │    │                 │    │ • Triggers              │
└────────┬────────┘    └────────┬────────┘    └───────────┬─────────────┘
         │                      │                         │
         │                      │                         │
         ▼                      ▼                         │
┌─────────────────────────────────────────────────┐      │
│           Google Cloud Run                       │      │
│           (Serverless Python)                    │◀─────┘
│                                                  │   HTTP call
│   • Auto-scales (0 to N instances)              │
│   • No server management                         │
│   • Pulls code from GitHub                       │
│   • Reads secrets from Secret Manager           │
│   • Pay only when running                        │
└─────────────────────────────────────────────────┘
         │
         │ connects to
         ▼
┌─────────────────────┐      ┌─────────────────────┐
│   Cloud SQL         │      │     Zoho CRM        │
│   (MySQL)           │      │     (API)           │
│   Already have this │      │                     │
└─────────────────────┘      └─────────────────────┘
```

---

### Component Details

#### 1. GitHub Repository (Company-Owned)

**What goes here:**
- All Python code
- Documentation (like this plan)
- Dockerfile for deployment
- README with setup instructions

**Who can access:**
- Add team members as collaborators
- When someone leaves, remove their access
- Code stays with the company

```
github.com/axitrust/tender-sync/  ← Company GitHub org
├── tender_sync/                   ← Python package
├── scripts/                       ← CLI scripts
├── Dockerfile                     ← For Cloud Run
├── requirements.txt               ← Dependencies
└── README.md                      ← Setup guide
```

#### 2. GCP Secret Manager (Centralized Secrets)

**All credentials stored here:**

| Secret Name | Description |
|-------------|-------------|
| `tender-sync-db-host` | MySQL host IP |
| `tender-sync-db-user` | MySQL username |
| `tender-sync-db-pass` | MySQL password |
| `tender-sync-zoho-client-id` | Zoho OAuth client ID |
| `tender-sync-zoho-client-secret` | Zoho OAuth secret |
| `tender-sync-zoho-refresh-token` | Zoho refresh token |
| `tender-sync-scraper-user` | TenderDetail username |
| `tender-sync-scraper-pass` | TenderDetail password |
| `tender-sync-slack-webhook` | Slack notification URL |

**Benefits:**
- Secrets never in code
- Access controlled by IAM roles
- Audit log of who accessed what
- Easy to rotate credentials
- Survives employee turnover

**Python reads secrets:**
```python
from google.cloud import secretmanager

def get_secret(secret_id):
    client = secretmanager.SecretManagerServiceClient()
    name = f"projects/axitrust-project/secrets/{secret_id}/versions/latest"
    response = client.access_secret_version(request={"name": name})
    return response.payload.data.decode("UTF-8")

# Usage
db_password = get_secret("tender-sync-db-pass")
zoho_token = get_secret("tender-sync-zoho-refresh-token")
```

#### 3. Google Cloud Run (Serverless Python)

**What it does:**
- Runs your Python scripts as HTTP endpoints
- Automatically scales (0 instances when idle = low cost)
- Pulls latest code from GitHub on deploy
- Has access to Secret Manager

**How it works:**
```
n8n Workflow
    │
    │ HTTP POST https://tender-sync-xxxx.run.app/sync-winners
    │ Headers: Authorization: Bearer <service-account-token>
    │ Body: {"lookback_days": 10}
    │
    ▼
Google Cloud Run
    │
    │ 1. Container starts
    │ 2. Reads secrets from Secret Manager
    │ 3. Runs sync_winners.py
    │ 4. Returns JSON result
    │
    ▼
n8n receives JSON response
```

---

### How to Deploy to Cloud Run (Step-by-Step)

#### Prerequisites (One-Time Setup)

1. **Google Cloud Account** - You already have this (your Cloud SQL is on GCP)
2. **GitHub Repository** - Create a company repo for the code
3. **gcloud CLI** - Install on your computer (or use Cloud Shell)

```bash
# Install gcloud CLI (macOS)
brew install google-cloud-sdk

# Login to your GCP account
gcloud auth login

# Set your project
gcloud config set project YOUR_PROJECT_ID
```

---

#### Step 1: Prepare Your Code

Your repository should look like this:

```
tender-sync/
├── tender_sync/           # Python package (we'll create this)
│   ├── __init__.py
│   ├── core/
│   └── sync/
│
├── scripts/
│   └── api_server.py      # HTTP API wrapper
│
├── requirements.txt       # Python dependencies
├── Dockerfile             # For Cloud Run
└── README.md
```

**`requirements.txt`:**
```
flask==3.0.0
gunicorn==21.2.0
mysql-connector-python==8.2.0
requests==2.31.0
google-cloud-secret-manager==2.16.0
python-dotenv==1.0.0
```

**`Dockerfile`:**
```dockerfile
FROM python:3.11-slim

WORKDIR /app

# Install dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY . .

# Run the API server
CMD exec gunicorn --bind :$PORT --workers 1 --threads 8 scripts.api_server:app
```

**`scripts/api_server.py`** (HTTP wrapper for your scripts):
```python
from flask import Flask, request, jsonify
import os

# Import your sync modules
from tender_sync.sync.winner_sync import WinnerSyncService
from tender_sync.sync.participant_sync import ParticipantSyncService
from tender_sync.scraper.tender_detail import TenderScraper

app = Flask(__name__)

@app.route('/health', methods=['GET'])
def health():
    """Health check endpoint"""
    return jsonify({"status": "healthy"})

@app.route('/scrape', methods=['POST'])
def scrape():
    """Scrape tenders from TenderDetail.com"""
    data = request.json or {}
    max_rows = data.get('max_rows', 5000)

    scraper = TenderScraper()
    result = scraper.run(max_rows=max_rows)

    return jsonify(result)

@app.route('/sync-winners', methods=['POST'])
def sync_winners():
    """Sync L1 winners to Zoho CRM"""
    data = request.json or {}
    lookback_days = data.get('lookback_days', 10)
    dry_run = data.get('dry_run', False)

    service = WinnerSyncService()
    result = service.run(lookback_days=lookback_days, dry_run=dry_run)

    return jsonify(result)

@app.route('/sync-participants', methods=['POST'])
def sync_participants():
    """Sync participants to Zoho CRM"""
    data = request.json or {}
    lookback_days = data.get('lookback_days', 10)
    dry_run = data.get('dry_run', False)

    service = ParticipantSyncService()
    result = service.run(lookback_days=lookback_days, dry_run=dry_run)

    return jsonify(result)

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 8080))
    app.run(host='0.0.0.0', port=port, debug=True)
```

---

#### Step 2: Deploy to Cloud Run

**Option A: Deploy from Command Line (Recommended for first time)**

```bash
# Navigate to your project folder
cd /path/to/tender-sync

# Build and deploy to Cloud Run
gcloud run deploy tender-sync \
    --source . \
    --region asia-south1 \
    --allow-unauthenticated \
    --set-env-vars="GCP_PROJECT=YOUR_PROJECT_ID"
```

This command:
1. Builds a Docker image from your code
2. Pushes it to Google Container Registry
3. Deploys it to Cloud Run
4. Gives you a URL like `https://tender-sync-xxxx-xx.a.run.app`

**Option B: Auto-Deploy from GitHub (Recommended for ongoing)**

1. Go to [Cloud Console](https://console.cloud.google.com/run)
2. Click "Create Service"
3. Choose "Continuously deploy from a repository"
4. Connect your GitHub repo
5. Select branch: `main`
6. Every `git push` to main will auto-deploy!

```
┌──────────────┐     git push     ┌──────────────┐     auto-deploy     ┌──────────────┐
│   Your       │ ───────────────▶ │   GitHub     │ ─────────────────▶ │  Cloud Run   │
│   Computer   │                  │   Repo       │                     │  (Live!)     │
└──────────────┘                  └──────────────┘                     └──────────────┘
```

---

#### Step 3: Connect Secret Manager

Your Python code needs access to secrets. Grant permission:

```bash
# Get your Cloud Run service account email
gcloud run services describe tender-sync --region asia-south1 --format='value(spec.template.spec.serviceAccountName)'

# Grant Secret Manager access
gcloud secrets add-iam-policy-binding tender-sync-db-pass \
    --member="serviceAccount:YOUR_SERVICE_ACCOUNT@YOUR_PROJECT.iam.gserviceaccount.com" \
    --role="roles/secretmanager.secretAccessor"

# Repeat for each secret...
```

Or use the Cloud Console UI:
1. Go to Secret Manager
2. Click on a secret
3. Permissions tab → Add Member
4. Add your Cloud Run service account with "Secret Manager Secret Accessor" role

---

#### Step 4: Test Your Deployment

```bash
# Get your Cloud Run URL
gcloud run services describe tender-sync --region asia-south1 --format='value(status.url)'
# Output: https://tender-sync-xxxx-xx.a.run.app

# Test health endpoint
curl https://tender-sync-xxxx-xx.a.run.app/health
# Output: {"status": "healthy"}

# Test sync (dry run)
curl -X POST https://tender-sync-xxxx-xx.a.run.app/sync-winners \
    -H "Content-Type: application/json" \
    -d '{"lookback_days": 10, "dry_run": true}'
```

---

#### Step 5: Connect n8n Cloud

In your n8n workflow, add an **HTTP Request** node:

```
┌─────────────────────────────────────────────────────────┐
│                 n8n HTTP Request Node                   │
├─────────────────────────────────────────────────────────┤
│                                                         │
│  Method: POST                                           │
│                                                         │
│  URL: https://tender-sync-xxxx-xx.a.run.app/sync-winners│
│                                                         │
│  Headers:                                               │
│    Content-Type: application/json                      │
│                                                         │
│  Body:                                                  │
│  {                                                      │
│    "lookback_days": 10,                                │
│    "dry_run": false                                    │
│  }                                                      │
│                                                         │
└─────────────────────────────────────────────────────────┘
```

---

#### Deployment Summary

| Step | What | Command/Action |
|------|------|----------------|
| 1 | Prepare code | Create Dockerfile, requirements.txt, api_server.py |
| 2 | Deploy | `gcloud run deploy tender-sync --source .` |
| 3 | Secrets | Grant Cloud Run access to Secret Manager |
| 4 | Test | `curl https://your-url.run.app/health` |
| 5 | Connect n8n | Add HTTP Request node with your URL |

**Total deployment time: ~30 minutes** (first time)
**Updates: ~2 minutes** (just `git push`)

#### 4. n8n (Workflow Orchestration)

**Option A: n8n Cloud** (Recommended)
- Hosted by n8n team
- No server to manage
- $20-50/month

**Option B: n8n on GCP VM**
- Self-hosted on your GCP project
- More control
- ~$25/month for small VM

**Workflow calls Cloud Run:**
```
┌─────────────────────────────────────────────────────────┐
│                 n8n HTTP Request Node                   │
├─────────────────────────────────────────────────────────┤
│                                                         │
│  Method: POST                                           │
│  URL: https://tender-sync-xxxx.run.app/sync-winners    │
│                                                         │
│  Headers:                                               │
│    Authorization: Bearer {{ $credentials.gcp_token }}  │
│                                                         │
│  Body:                                                  │
│    {                                                    │
│      "lookback_days": 10,                              │
│      "dry_run": false                                  │
│    }                                                    │
│                                                         │
└─────────────────────────────────────────────────────────┘
```

---

### Ownership Transfer Process

When an employee leaves or ownership changes:

| Component | Transfer Action |
|-----------|-----------------|
| **GitHub Repo** | Add new owner as admin, remove old owner |
| **GCP Project** | Add new owner to IAM, remove old owner |
| **Secret Manager** | New owner already has access via IAM |
| **Cloud Run** | No change needed (uses service account) |
| **n8n Cloud** | Transfer workspace ownership |
| **Database** | Already on Cloud SQL (org-owned) |
| **Zoho** | Update OAuth app owner in Zoho console |

**Time to transfer: ~30 minutes** (just IAM changes)

---

### Cost Estimate

| Service | Monthly Cost |
|---------|--------------|
| Cloud Run | ~$5-15 (pay per use) |
| Secret Manager | ~$0.50 (10 secrets) |
| n8n Cloud | $20 (your existing plan) |
| Cloud SQL | Already paying |
| GitHub | Free (public) or $4/user (private) |
| **Total** | **~$30-40/month** |

---

### n8n Execution Usage (Your $20 Plan)

**Your Plan:** 2,500 executions/month

**How n8n Counts:**
- 1 execution = 1 complete workflow run
- All nodes in a workflow = still 1 execution

**Your Daily Usage:**

| Workflow | Frequency | Executions |
|----------|-----------|------------|
| Scrape Tenders | 1x/day | 1 |
| Sync Winners | 1x/day | 1 |
| Sync Participants | 1x/day | 1 |
| Health Check (optional) | 3x/day | 3 |
| **Daily Total** | | **3-6** |

**Monthly Calculation:**
```
Conservative: 3 workflows × 30 days = 90 executions
With retries: 6 workflows × 30 days = 180 executions
Worst case:   10 workflows × 30 days = 300 executions
```

**Verdict:**
| Scenario | Executions | % of Limit | Status |
|----------|------------|------------|--------|
| Normal | 90 | 3.6% | ✅ Plenty of room |
| With retries | 180 | 7.2% | ✅ Still fine |
| Heavy usage | 300 | 12% | ✅ No problem |
| **Limit** | **2,500** | **100%** | - |

**Your $20 n8n Cloud plan is MORE than sufficient!**

You could run ~8x more workflows and still be under the limit.

---

---

## Detailed Comparison: Cloud Run vs Single VM

### Option A: Cloud Run + n8n Cloud

```
┌────────────────┐     ┌────────────────┐     ┌────────────────┐
│  n8n Cloud     │────▶│ Google Cloud   │────▶│  Cloud SQL     │
│  (Managed)     │     │ Run (Python)   │     │  (MySQL)       │
└────────────────┘     └────────────────┘     └────────────────┘
     $20-50/mo              $5-15/mo            Already have
```

**Pros:**
| Benefit | Details |
|---------|---------|
| No server management | Google manages Cloud Run, n8n manages n8n Cloud |
| Auto-scaling | 0 instances when idle (saves money), scales up when busy |
| Always latest | Deploy new code with `git push`, auto-deploys |
| High availability | Google's SLA, multiple regions |
| Security | HTTPS by default, IAM authentication |

**Cons:**
| Drawback | Details |
|----------|---------|
| Learning curve | Need to understand Cloud Run, Dockerfile, service accounts |
| Cold starts | First request after idle takes 2-5 seconds |
| Debugging harder | Logs in Cloud Console, not on your terminal |
| Two systems | n8n Cloud + GCP (two dashboards to manage) |

**Best for:**
- Teams that want zero maintenance
- Variable workloads (scripts run a few times a day)
- Long-term scalability

---

### Option B: Single GCP VM

```
┌─────────────────────────────────────────────────┐
│              GCP VM (e2-small)                  │
│                                                 │
│   ┌─────────┐         ┌──────────────────┐    │
│   │  n8n    │────────▶│  Python Scripts  │    │
│   │         │         │  /opt/tender-sync│    │
│   └─────────┘         └──────────────────┘    │
│                                                 │
│   Cost: ~$15/month                             │
└─────────────────────────────────────────────────┘
         │
         ▼
┌────────────────┐
│  Cloud SQL     │
│  (MySQL)       │
└────────────────┘
```

**Pros:**
| Benefit | Details |
|---------|---------|
| Simple to understand | One VM, everything in one place |
| Easy debugging | SSH in, check logs, run scripts manually |
| Instant execution | No cold starts, scripts run immediately |
| Single dashboard | Everything in GCP Console |
| Familiar | Like any Linux server |

**Cons:**
| Drawback | Details |
|----------|---------|
| Manual updates | Need to `git pull` to update code |
| Server maintenance | OS updates, security patches, disk space |
| Fixed cost | Paying even when idle |
| Single point of failure | If VM goes down, everything stops |

**Best for:**
- Teams that prefer traditional server management
- Predictable workloads (scheduled scripts)
- Simpler setup, faster to get started

---

### Side-by-Side Comparison

| Aspect | Cloud Run + n8n Cloud | Single GCP VM |
|--------|----------------------|---------------|
| **Monthly Cost** | $30-70 | $40 (fixed) |
| **Setup Time** | 4-6 hours | 2-3 hours |
| **Maintenance** | Near zero | Weekly (updates, backups) |
| **Scaling** | Automatic | Manual (resize VM) |
| **Debugging** | Cloud Console logs | SSH + terminal |
| **Deploy Updates** | `git push` auto-deploys | SSH + `git pull` |
| **Cold Starts** | 2-5 sec first request | None |
| **Learning Curve** | Medium (Docker, Cloud Run) | Low (Linux basics) |
| **Reliability** | 99.95% SLA | Depends on your config |
| **Best For** | "Set and forget" | "Hands-on control" |

---

### My Recommendation

**Start with Single GCP VM**, then migrate to Cloud Run later if needed.

**Why:**
1. Faster to set up (2-3 hours vs 4-6 hours)
2. Easier to debug during initial development
3. Same code works in both (just add Dockerfile for Cloud Run later)
4. Lower learning curve
5. You can migrate to Cloud Run anytime

**Migration Path:**
```
Week 1-4: Single GCP VM (development & testing)
    │
    │  Code stabilizes, workflows are tested
    ▼
Month 2+: Optionally migrate to Cloud Run
    │
    │  Add Dockerfile, deploy to Cloud Run
    │  Keep VM as backup/staging
    ▼
Long-term: Cloud Run (production), VM (staging/backup)
```

---

### Alternative: Simpler Setup (If Cloud Run Feels Complex)

If Cloud Run seems too complex, here's a simpler alternative:

```
┌─────────────────────────────────────────────────────────┐
│              GCP Compute Engine VM                       │
│              (Organization-owned)                        │
│                                                          │
│  ┌──────────┐                    ┌────────────────────┐ │
│  │   n8n    │ ──Execute Command──▶ Python Scripts    │ │
│  │          │                    │ /opt/tender-sync/  │ │
│  └──────────┘                    └────────────────────┘ │
│                                                          │
│  Secrets: Read from GCP Secret Manager                  │
│  Code: Git pull from GitHub                             │
│                                                          │
└─────────────────────────────────────────────────────────┘
```

**Setup:**
1. Create GCP VM (e2-small, ~$15/month)
2. Install n8n + Python on the VM
3. Clone GitHub repo to `/opt/tender-sync/`
4. Configure Python to read from Secret Manager
5. n8n uses "Execute Command" to run scripts

**Same benefits:**
- Organization-owned (GCP account)
- Code in GitHub
- Secrets in Secret Manager
- Easy ownership transfer

---

## Why Are We Doing This?

### Current Problems

1. **One Giant File** - The main script has 1,574 lines doing three different jobs:
   - Scraping tenders from TenderDetail.com
   - Syncing winners (L1) to Zoho CRM
   - Syncing participants to Zoho CRM

2. **Copy-Pasted Code** - The same functions appear in 5+ files:
   - `clean_name()` - copied 5 times
   - Database connection setup - copied 11 times
   - Zoho API calls - copied 20+ times

3. **Hardcoded Rules** - Business rules are buried in code:
   - Excluded companies (IOCL, GAIL, PWD)
   - Value thresholds (3 Cr, 10 Cr, 500 Cr)
   - SDR/BDR assignments

4. **Hard to Automate** - Can't easily run individual parts from n8n

### What We Want

- **Modular scripts** - Each script does one job
- **Shared code** - Write once, use everywhere
- **Configurable rules** - Change business logic without editing code
- **n8n friendly** - Scripts return JSON and proper exit codes

---

## The New System Flow

```
┌─────────────────────────────────────────────────────────────────────┐
│                         n8n Orchestration                           │
└─────────────────────────────────────────────────────────────────────┘
                                  │
         ┌────────────────────────┼────────────────────────┐
         │                        │                        │
         ▼                        ▼                        ▼
   ┌───────────┐           ┌───────────┐           ┌───────────┐
   │  6:00 AM  │           │  7:00 AM  │           │  8:00 AM  │
   │  Scrape   │           │  Sync L1  │           │   Sync    │
   │  Tenders  │           │  Winners  │           │Participants│
   └───────────┘           └───────────┘           └───────────┘
         │                        │                        │
         ▼                        ▼                        ▼
   ┌───────────┐           ┌───────────┐           ┌───────────┐
   │  MySQL    │──────────▶│  Filter   │           │  Filter   │
   │ Database  │           │  & Sync   │           │  & Sync   │
   └───────────┘           └───────────┘           └───────────┘
                                  │                        │
                                  ▼                        ▼
                           ┌─────────────────────────────────┐
                           │          Zoho CRM               │
                           │  (Accounts → Tenders → Tasks)   │
                           └─────────────────────────────────┘
```

---

## Step-by-Step Implementation

### Step 0: Auto-Populate clean_name and key Columns

**Why?** The `tender_participants` table has `clean_name` and `key` columns that need to be calculated automatically after scraping.

**The Logic (from your Google Sheets formulas):**

**clean_name** = Normalized company name (uppercase, expanded abbreviations)
```
M/S ABC PVT LTD → ABC PRIVATE LIMITED
```

**key** = Matching key for deduplication (lowercase, no spaces, legal suffixes removed)
```
M/S ABC PRIVATE LIMITED → abcprivatelimited → abc
```

**How to Implement:**

**Option A: Calculate in Python During Scraping (Recommended)**

The scraper already has these functions. We just need to store the results:

```python
# In tender_sync/core/text_utils.py

def clean_name(name: str) -> str:
    """
    Normalizes company name for display.
    Equivalent to your Google Sheets CLEAN_NAME formula.
    """
    if not name:
        return ""

    s = name
    patterns = [
        (r'(?i)\bM[\/\.\- ]*S\b', ''),      # Remove M/S
        (r'(?i),', ''),                       # Remove commas
        (r'(?i)\s*\.\s*', ' '),              # Dots to spaces
        (r'(?i)\bPVT\s*LTD\b', 'Private Limited'),
        (r'(?i)\bPVT\b', 'Private'),
        (r'(?i)\bLTD\b', 'Limited'),
        (r'(?i)\bCO\b', 'Company'),
        (r'(?i)&', 'and'),
        (r'\(', ' '),
        (r'\)', ' '),
        (r'\s+', ' '),
        (r'\s+-\s+', '-'),
    ]

    for pattern, replacement in patterns:
        s = re.sub(pattern, replacement, s)

    return s.strip().upper()


def generate_match_key(name: str) -> str:
    """
    Generates deduplication key.
    Equivalent to your Google Sheets KEY formula.
    """
    if not name:
        return ""

    s = str(name).lower().strip()

    # Remove M/S from start
    s = re.sub(r'^(m/s|m/s\.|m\.s\.|ms|m\.s)\b', '', s).strip()

    # Replace symbols with spaces
    s = re.sub(r'[.,\-&()\/]', ' ', s)
    s = re.sub(r'\s+', ' ', s).strip()

    # Remove legal suffixes from END only
    s = re.sub(r'\b(pvt ltd|private limited|p ltd|pvt|ltd|private)\s*$', '', s).strip()

    # Singularize common suffixes at END
    suffixes = [
        (r'enterprises$', 'enterprise'),
        (r'constructions$', 'construction'),
        (r'developers$', 'developer'),
        (r'infrastructures$', 'infrastructure'),
    ]
    for pattern, rep in suffixes:
        s = re.sub(pattern, rep, s)

    # Remove all spaces and special chars
    return re.sub(r'[^a-zA-Z0-9]', '', s)
```

**In the scraper, populate during insert:**

```python
# In scraper/tender_detail.py - when saving participants

for participant in tender['participants']:
    raw_name = participant['name']
    participant['clean_name'] = clean_name(raw_name)
    participant['key'] = generate_match_key(raw_name)

# Then INSERT with these values
```

**SQL Insert:**
```sql
INSERT INTO tender_participants
    (tender_brr, name, clean_name, key, is_awarded, ...)
VALUES
    (%s, %s, %s, %s, %s, ...)
```

---

**Option B: Use MySQL Trigger (Auto-calculate on INSERT/UPDATE)**

If you prefer the database to calculate automatically:

```sql
DELIMITER //

CREATE TRIGGER populate_participant_keys
BEFORE INSERT ON tender_participants
FOR EACH ROW
BEGIN
    -- Clean name: Basic normalization (MySQL has limited regex)
    SET NEW.clean_name = UPPER(TRIM(
        REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(
            NEW.name,
            'M/S ', ''),
            'PVT LTD', 'PRIVATE LIMITED'),
            'PVT', 'PRIVATE'),
            'LTD', 'LIMITED'),
            '&', 'AND')
    ));

    -- Key: Lowercase, remove spaces (simplified - Python is better for complex regex)
    SET NEW.key = LOWER(REPLACE(REPLACE(REPLACE(
        NEW.clean_name,
        'PRIVATE LIMITED', ''),
        'PRIVATE', ''),
        ' ', '')
    );
END //

DELIMITER ;
```

**Note:** MySQL triggers have limited regex support. Python calculation is more accurate.

---

**Recommended Approach:**

1. **Calculate in Python** (more accurate, matches your Google Sheets exactly)
2. **Store in database** (for querying and Zoho sync)
3. **Backfill existing data** with a one-time script

**Backfill Script for Existing Data:**
```sql
-- After adding the columns, run this to populate existing rows

UPDATE tender_participants tp
SET
    clean_name = (SELECT clean_name_calculation),
    key = (SELECT key_calculation)
WHERE clean_name IS NULL OR key IS NULL;
```

Or in Python:
```python
# One-time backfill script
def backfill_participant_keys():
    """Populate clean_name and key for all existing participants."""

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    # Get all participants without keys
    cursor.execute("""
        SELECT id, name FROM tender_participants
        WHERE clean_name IS NULL OR `key` IS NULL
    """)

    participants = cursor.fetchall()
    print(f"Backfilling {len(participants)} participants...")

    for p in participants:
        clean = clean_name(p['name'])
        key = generate_match_key(p['name'])

        cursor.execute("""
            UPDATE tender_participants
            SET clean_name = %s, `key` = %s
            WHERE id = %s
        """, (clean, key, p['id']))

    conn.commit()
    print("Backfill complete!")
```

---

### Step 1: Create Database Tables for Configuration

**Why?** Move business rules from code to database so they can be changed without deploying new code.

**What to do:**

1. Create `excluded_beneficiaries` table:
   ```sql
   CREATE TABLE excluded_beneficiaries (
       id INT AUTO_INCREMENT PRIMARY KEY,
       name VARCHAR(255) NOT NULL,
       reason VARCHAR(255),
       active BOOLEAN DEFAULT TRUE
   );

   -- Add the companies to exclude
   INSERT INTO excluded_beneficiaries (name, reason) VALUES
       ('Indian Oil Corporation Limited', 'IOCL - excluded per business rules'),
       ('Public Works Department', 'PWD - excluded per business rules'),
       ('Gas Authority Of India Limited', 'GAIL - excluded per business rules');
   ```

2. Create `sync_config` table:
   ```sql
   CREATE TABLE sync_config (
       config_key VARCHAR(50) PRIMARY KEY,
       config_value TEXT NOT NULL,
       description VARCHAR(255)
   );

   -- Add business rules
   INSERT INTO sync_config VALUES
       ('VALUE_MIN_L1', '30000000', 'Minimum value for L1 sync: 3 Crores'),
       ('VALUE_MIN_PARTICIPANT', '100000000', 'Minimum value for participant sync: 10 Crores'),
       ('VALUE_MAX', '5000000000', 'Maximum value: 500 Crores'),
       ('MAX_WINNERS_EXCLUDE', '2', 'Skip tenders with 2+ winners');
   ```

---

### Step 2: Create Shared Code Library

**Why?** Stop copying the same code into every file.

**What to do:**

Create a `tender_sync/` folder with shared modules:

```
tender_sync/
├── core/
│   ├── config.py      ← Load settings from .env and database
│   ├── database.py    ← Database connection (write once!)
│   └── text_utils.py  ← clean_name(), generate_match_key()
│
└── zoho/
    ├── auth.py        ← Get Zoho access token
    └── client.py      ← All Zoho API calls in one place
```

**Example - Before (repeated in 5 files):**
```python
def clean_name(name):
    # 20 lines of regex...
    return cleaned
```

**Example - After (import from one place):**
```python
from tender_sync.core.text_utils import clean_name
```

---

### Step 3: Create Filter Logic

**Why?** Apply your flowchart rules consistently.

**What to do:**

Create `tender_sync/sync/filters.py` that:

1. **Loads excluded beneficiaries from database**
   ```python
   excluded = get_excluded_beneficiaries()  # ['IOCL', 'GAIL', 'PWD']
   ```

2. **Checks winner count**
   ```python
   def should_exclude_by_winners(brr):
       count = count_winners(brr)
       return count >= 2  # Skip if 2 or more winners
   ```

3. **Checks value range**
   ```python
   def is_valid_value(value, sync_type):
       if sync_type == 'L1':
           return 3_00_00_000 < value < 500_00_00_000  # 3Cr - 500Cr
       else:  # Participant
           return 10_00_00_000 < value < 500_00_00_000  # 10Cr - 500Cr
   ```

4. **Handles null contract date**
   ```python
   if contract_date is None:
       contract_date = today()
   ```

---

### Step 4: Create Assignment Logic

**Why?** Route tenders to the right SDR/BDR while preserving existing account relationships.

**Key Rule: Account relationship > Tender value**

If an SDR already owns an account, ALL tasks for that account go to that SDR - regardless of tender value. This preserves the cadence and relationship the SDR has built with the account.

**What to do:**

Create `tender_sync/sync/assignment.py`:

```python
def get_assignment(tender_value, existing_account=None):
    """
    Returns (SDR, BDR) for a tender.

    PRIORITY ORDER:
    1. If account exists with SDR assigned → use existing SDR
    2. Otherwise → use value-based assignment

    Examples:
    - 15 Cr tender, account has Preeti → Preeti (not Kanika!)
    - 15 Cr tender, new account → Kanika (value rule)
    - 5 Cr tender, account has Kanika → Kanika (not Preeti!)
    - 5 Cr tender, new account → Preeti (value rule)
    """

    # RULE 1: Preserve existing account relationship
    if existing_account and existing_account.sdr_assigned:
        return (existing_account.sdr_assigned, existing_account.bdr_assigned)

    # RULE 2: New account or no SDR → use value-based assignment
    if tender_value >= 10_00_00_000:  # > 10 Crores
        return ('Kanika_ID', 'Mayank_ID')
    else:  # 3-10 Crores
        return ('Preeti_ID', 'Vinay_ID')
```

**Flow Diagram:**

```
┌─────────────────────────────────┐
│    New Tender Comes In          │
│    (e.g., 15 Cr for ABC Corp)   │
└───────────────┬─────────────────┘
                │
                ▼
┌─────────────────────────────────┐
│  Search Account in Zoho         │
│  by name/match key              │
└───────────────┬─────────────────┘
                │
        ┌───────┴───────┐
        │               │
        ▼               ▼
   ┌─────────┐    ┌──────────┐
   │ Account │    │   New    │
   │ Exists  │    │ Account  │
   └────┬────┘    └────┬─────┘
        │              │
        ▼              │
┌──────────────┐       │
│ Has SDR      │       │
│ Assigned?    │       │
└──────┬───────┘       │
   ┌───┴───┐           │
   │       │           │
   ▼       ▼           ▼
┌─────┐  ┌─────┐  ┌─────────────┐
│ YES │  │ NO  │  │ Value-Based │
└──┬──┘  └──┬──┘  │ Assignment  │
   │        │     └──────┬──────┘
   │        │            │
   ▼        └────────────┤
┌─────────────┐          │
│ Use         │          │
│ Existing    │          ▼
│ SDR         │   ┌─────────────────┐
│             │   │ >10Cr → Kanika  │
│ (Preeti     │   │ <10Cr → Preeti  │
│ stays       │   └─────────────────┘
│ Preeti!)    │
└─────────────┘
```

**Why This Matters:**

| Scenario | Without This Rule | With This Rule |
|----------|-------------------|----------------|
| Preeti's account gets 15Cr tender | Kanika takes over | Preeti keeps relationship |
| Kanika's account gets 5Cr tender | Preeti takes over | Kanika keeps relationship |
| New 15Cr account | Kanika assigned | Kanika assigned |
| New 5Cr account | Preeti assigned | Preeti assigned |

---

### Step 5: Create CLI Scripts for n8n

**Why?** n8n needs to run Python scripts via shell commands.

**What to do:**

Create three scripts in `scripts/` folder:

#### Script 1: `scrape_tenders.py`
```bash
# n8n runs this at 6 AM
python scripts/scrape_tenders.py --output-format json
```

Output:
```json
{"status": "success", "new_tenders": 45, "errors": 0}
```

#### Script 2: `sync_winners.py`
```bash
# n8n runs this at 7 AM
python scripts/sync_winners.py --lookback-days 10 --output-format json
```

Output:
```json
{
    "status": "success",
    "synced": 85,
    "new_accounts": 12,
    "sdr_distribution": {"Kanika": 45, "Preeti": 40}
}
```

#### Script 3: `sync_participants.py`
```bash
# n8n runs this at 8 AM
python scripts/sync_participants.py --lookback-days 10 --output-format json
```

**Exit Codes** (for n8n error handling):
- `0` = Everything worked
- `1` = Login/auth failed
- `2` = Some records failed
- `3` = Complete failure

---

### Step 6: Set Up n8n Workflows

**Why?** Automate the daily process.

**What to do:**

Create three n8n workflows:

#### Workflow 1: Daily Scrape
```
[Schedule: 6 AM]
    → [Run: scrape_tenders.py]
    → [If new_tenders > 0: Send Slack message]
```

#### Workflow 2: Winner Sync
```
[Schedule: 7 AM]
    → [Run: sync_winners.py]
    → [Parse JSON output]
    → [Send Slack summary with counts]
```

#### Workflow 3: Participant Sync
```
[Schedule: 8 AM]
    → [Run: sync_participants.py]
    → [Parse JSON output]
    → [Send Slack summary]
```

---

### Step 7: Test and Switch Over

**Why?** Make sure new system works before removing the old one.

**What to do:**

1. **Run both systems in parallel for 1 week**
   - Old script continues running
   - New scripts run with `--dry-run` flag
   - Compare outputs

2. **Verify results match**
   - Same tenders synced?
   - Same assignments?
   - Same accounts created?

3. **Switch over**
   - Move old script to `legacy/` folder
   - Update n8n to use new scripts
   - Monitor for issues

---

## Summary: Before vs After

| Aspect | Before | After |
|--------|--------|-------|
| **Files** | 1 giant file (1,574 lines) | Modular package (15+ small files) |
| **Code reuse** | Copy-paste everywhere | Import from shared library |
| **Business rules** | Hardcoded in Python | Stored in database tables |
| **Excluded companies** | Edit code to change | Edit database row |
| **Value thresholds** | Edit code to change | Edit database row |
| **n8n integration** | Difficult | JSON output + exit codes |
| **Testing** | All or nothing | Test individual components |
| **Debugging** | Search through 1,574 lines | Check specific module |

---

## Timeline

| Phase | Tasks | Duration |
|-------|-------|----------|
| 1 | Database tables + shared library | 2-3 days |
| 2 | Zoho client module | 2 days |
| 3 | Filter & assignment logic | 2-3 days |
| 4 | CLI scripts | 1-2 days |
| 5 | Testing + cutover | 2 days |
| **Total** | | **~2 weeks** |

---

## Questions?

If anything is unclear, the key points are:

1. **We're NOT rewriting everything** - We're organizing existing code into modules
2. **Business rules move to database** - Easier to change without developers
3. **n8n calls Python scripts** - Each script does one job and returns JSON
4. **Same data, same flow** - Just better organized
