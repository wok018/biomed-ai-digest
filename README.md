# Paper Digest

A daily email digest of recent arXiv papers. Sources and topics are fully configurable via `sources.yaml` — add any arXiv query or RSS feed without touching the code.

## What it does

- Fetches papers from all sources defined in `sources.yaml`
- Deduplicates across all sources
- Sends a formatted HTML email digest

## Setup

### 1. Install dependencies

```bash
pip install -r requirements.txt
```

### 2. Configure environment variables

```bash
cp .env.example .env
```

Edit `.env`:

| Variable | Description |
|----------|-------------|
| `DIGEST_SENDER_EMAIL` | Gmail address used to send the digest |
| `DIGEST_SENDER_PASSWORD` | Gmail [App Password](https://myaccount.google.com/apppasswords) (not your regular password) |
| `DIGEST_RECEIVER_EMAIL` | Address to receive the digest |

> Gmail requires an App Password. Enable 2FA, then generate one at [myaccount.google.com/apppasswords](https://myaccount.google.com/apppasswords).

### 3. Configure sources

```bash
cp sources.example.yaml sources.yaml
```

Edit `sources.yaml` to add or remove sources. Two source types are supported:

#### `arxiv` — search arXiv by query

```yaml
- name: "Your Topic Name"
  type: arxiv
  query: "your search query here"
```

#### `rss` — extract arXiv links from any RSS feed

Works with Twitter/X accounts (via RSSHub), bioRxiv, PubMed, or any RSS feed that links to arXiv papers.

```yaml
- name: "From @SomeAccount"
  type: rss
  url: "https://rsshub.app/twitter/user/SomeAccount"
```

```yaml
- name: "bioRxiv Bioinformatics"
  type: rss
  url: "https://connect.biorxiv.org/biorxiv_xml.php?subject=bioinformatics"
```

### 4. Run

```bash
python daily_papers.py
```

## Automate with cron

To run every morning at 8am:

```bash
crontab -e
```

```
0 8 * * * cd /path/to/paper_digest && python daily_papers.py >> logs/digest.log 2>&1
```
