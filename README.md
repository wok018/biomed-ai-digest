# biomed-ai-digest

A daily email digest of recent papers in AI and biomedical research. Sources and topics are fully configurable via `sources.yaml` — no code changes needed to add or remove topics.

## What it does

- Fetches papers from PubMed, arXiv, bioRxiv, and medRxiv
- Deduplicates across all sources
- Scores each paper for relevance using Claude AI, filtering out low-relevance results
- Generates a one-sentence AI summary per paper
- Sends a formatted HTML email digest with relevance scores and AI summaries

## Setup

### 1. Configure environment variables

```bash
cp .env.example .env
```

Edit `.env`:

| Variable | Description |
|----------|-------------|
| `DIGEST_SENDER_EMAIL` | Gmail address used to send the digest |
| `DIGEST_SENDER_PASSWORD` | Gmail [App Password](https://myaccount.google.com/apppasswords) (not your regular password) |
| `DIGEST_RECEIVER_EMAIL` | Address to receive the digest |
| `ANTHROPIC_API_KEY` | Anthropic API key for relevance scoring and AI summaries (get one at [console.anthropic.com](https://console.anthropic.com)) |

> Gmail requires an App Password. Enable 2FA, then generate one at [myaccount.google.com/apppasswords](https://myaccount.google.com/apppasswords).

> If `ANTHROPIC_API_KEY` is not set, the digest will still run but without relevance filtering or AI summaries.

### 2. Configure sources

```bash
cp sources.example.yaml sources.yaml
```

Edit `sources.yaml` to add or remove sources. Four source types are supported:

#### `pubmed` — search PubMed by keyword query

```yaml
- name: "Your Topic (PubMed)"
  type: pubmed
  query: "your keyword AND (machine learning OR deep learning)"
  description: "Describe what you're looking for — used by Claude to judge relevance"
```

#### `arxiv` — search arXiv using field-specific prefixes

Use `ti:` for title and `abs:` for abstract to avoid irrelevant results.

```yaml
- name: "Your Topic (arXiv)"
  type: arxiv
  query: >
    (ti:"your keyword" OR abs:"your keyword")
    AND (abs:"deep learning" OR abs:"machine learning")
  description: "Describe what you're looking for — used by Claude to judge relevance"
```

#### `biorxiv` / `medrxiv` — browse by category with optional keyword filter

```yaml
- name: "Your Topic (bioRxiv)"
  type: biorxiv
  category: bioinformatics   # e.g. bioinformatics, biochemistry, genomics
  keywords: ["machine learning", "deep learning"]
  description: "Describe what you're looking for — used by Claude to judge relevance"

- name: "Your Topic (medRxiv)"
  type: medrxiv
  category: nephrology        # e.g. nephrology, oncology, cardiology
  keywords: ["prediction", "AI"]
  description: "Describe what you're looking for — used by Claude to judge relevance"
```

The `description` field is passed to Claude as context for relevance scoring. The more specific it is, the more accurate the filtering. Papers scoring below 6/10 are excluded from the digest.

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Run

```bash
python daily_papers.py
```

## Automate with cron

```bash
crontab -e
```

```
30 9 * * * /path/to/conda/envs/paper_digest/bin/python /path/to/biomed-ai-digest/daily_papers.py >> /path/to/biomed-ai-digest/logs/digest.log 2>&1
```
