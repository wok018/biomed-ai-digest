#!/usr/bin/env python3

import arxiv
import smtplib
import sys
import os
import json
import yaml
import urllib.request
import urllib.parse
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime, timedelta, timezone
from pathlib import Path

# load .env if present
_env_path = Path(__file__).parent / ".env"
if _env_path.exists():
    for _line in _env_path.read_text().splitlines():
        _line = _line.strip()
        if _line and not _line.startswith("#") and "=" in _line:
            _k, _v = _line.split("=", 1)
            os.environ.setdefault(_k.strip(), _v.strip())

sys.path.insert(0, os.path.dirname(__file__))
import config

MAX_PER_TOPIC = 4
LOOKBACK_DAYS = 7
SOURCES_FILE = Path(__file__).parent / "sources.yaml"
NCBI_BASE = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"


@dataclass
class Paper:
    title: str
    authors: list
    published: datetime
    summary: str
    url: str


def load_sources() -> list:
    with open(SOURCES_FILE) as f:
        return yaml.safe_load(f)["sources"]


def fetch_arxiv(query: str) -> list:
    client = arxiv.Client()
    search = arxiv.Search(
        query=query,
        max_results=MAX_PER_TOPIC * 5,
        sort_by=arxiv.SortCriterion.SubmittedDate,
        sort_order=arxiv.SortOrder.Descending,
    )
    cutoff = datetime.now(timezone.utc) - timedelta(days=LOOKBACK_DAYS)
    results = []
    for p in client.results(search):
        if p.published >= cutoff:
            results.append(Paper(
                title=p.title,
                authors=[a.name for a in p.authors],
                published=p.published,
                summary=p.summary.replace("\n", " "),
                url=p.entry_id,
            ))
        if len(results) >= MAX_PER_TOPIC:
            break
    return results


def fetch_pubmed(query: str) -> list:
    params = urllib.parse.urlencode({
        "db": "pubmed",
        "term": query,
        "retmax": MAX_PER_TOPIC,
        "sort": "pub date",
        "retmode": "json",
        "datetype": "pdat",
        "reldate": LOOKBACK_DAYS,
    })
    try:
        with urllib.request.urlopen(f"{NCBI_BASE}/esearch.fcgi?{params}", timeout=15) as r:
            data = json.loads(r.read())
    except Exception as e:
        print(f"  [pubmed] search failed: {e}")
        return []

    pmids = data.get("esearchresult", {}).get("idlist", [])
    if not pmids:
        return []

    fetch_params = urllib.parse.urlencode({
        "db": "pubmed",
        "id": ",".join(pmids),
        "retmode": "xml",
        "rettype": "abstract",
    })
    try:
        with urllib.request.urlopen(f"{NCBI_BASE}/efetch.fcgi?{fetch_params}", timeout=15) as r:
            xml_data = r.read()
    except Exception as e:
        print(f"  [pubmed] fetch failed: {e}")
        return []

    papers = []
    try:
        root = ET.fromstring(xml_data)
        for article in root.findall(".//PubmedArticle"):
            try:
                pmid = article.findtext(".//PMID")
                title = article.findtext(".//ArticleTitle") or ""
                abstract = article.findtext(".//AbstractText") or ""

                authors = []
                for author in article.findall(".//Author"):
                    last = author.findtext("LastName") or ""
                    fore = author.findtext("ForeName") or ""
                    if last:
                        authors.append(f"{fore} {last}".strip())

                pub_date_el = article.find(".//PubDate")
                year = pub_date_el.findtext("Year") if pub_date_el is not None else None
                month = (pub_date_el.findtext("Month") or "Jan") if pub_date_el is not None else "Jan"
                day = (pub_date_el.findtext("Day") or "1") if pub_date_el is not None else "1"
                if not year:
                    medline = (pub_date_el.findtext("MedlineDate") or "") if pub_date_el is not None else ""
                    year = medline[:4] if medline else str(datetime.now().year)
                    month, day = "Jan", "1"

                for fmt in ("%Y %b %d", "%Y %b", "%Y"):
                    try:
                        pub_date = datetime.strptime(f"{year} {month} {day}"[:len(fmt.replace('%Y','0000').replace('%b','Jan').replace('%d','01'))], fmt).replace(tzinfo=timezone.utc)
                        break
                    except ValueError:
                        continue
                else:
                    pub_date = datetime.now(timezone.utc)

                papers.append(Paper(
                    title=title,
                    authors=authors,
                    published=pub_date,
                    summary=abstract,
                    url=f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
                ))
            except Exception:
                continue
    except ET.ParseError as e:
        print(f"  [pubmed] XML parse failed: {e}")

    return papers


def fetch_biorxiv(server: str, category: str = None, keywords: list = None) -> list:
    end_date = datetime.now().strftime("%Y-%m-%d")
    start_date = (datetime.now() - timedelta(days=LOOKBACK_DAYS)).strftime("%Y-%m-%d")
    url = f"https://api.biorxiv.org/details/{server}/{start_date}/{end_date}/0/json"

    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=15) as r:
            data = json.loads(r.read())
    except Exception as e:
        print(f"  [{server}] fetch failed: {e}")
        return []

    papers = []
    for item in data.get("collection", []):
        if category and item.get("category", "").lower() != category.lower():
            continue
        if keywords:
            text = (item.get("title", "") + " " + item.get("abstract", "")).lower()
            if not any(kw.lower() in text for kw in keywords):
                continue

        try:
            pub_date = datetime.strptime(item["date"], "%Y-%m-%d").replace(tzinfo=timezone.utc)
        except Exception:
            pub_date = datetime.now(timezone.utc)

        doi = item.get("doi", "")
        authors = [a.strip() for a in item.get("authors", "").split(";")]

        papers.append(Paper(
            title=item.get("title", ""),
            authors=authors,
            published=pub_date,
            summary=item.get("abstract", ""),
            url=f"https://www.{server}.org/content/{doi}" if doi else f"https://www.{server}.org",
        ))

        if len(papers) >= MAX_PER_TOPIC:
            break

    return papers


def build_html(papers_by_topic: dict) -> str:
    today = datetime.now().strftime("%B %d, %Y")
    total = sum(len(p) for p in papers_by_topic.values())

    html = f"""<html>
<body style="font-family: Arial, sans-serif; max-width: 820px; margin: 0 auto; padding: 24px; color: #2c3e50;">
<h1 style="border-bottom: 3px solid #2980b9; padding-bottom: 12px; font-size: 1.6em;">
    Daily Paper Digest &mdash; {today}
</h1>
<p style="color: #7f8c8d; margin-top: -8px;">{total} papers | from the past {LOOKBACK_DAYS} days</p>
"""

    for topic, papers in papers_by_topic.items():
        if not papers:
            html += f"""
<h2 style="color: #2980b9; margin-top: 32px; font-size: 1.2em;">{topic}</h2>
<p style="color: #95a5a6; font-style: italic;">No new papers in the past {LOOKBACK_DAYS} days</p>
"""
            continue

        html += f"""
<h2 style="color: #2980b9; margin-top: 32px; font-size: 1.2em;">
    {topic} <span style="font-size: 0.8em; color: #7f8c8d;">({len(papers)} papers)</span>
</h2>
"""
        for paper in papers:
            displayed = paper.authors[:4]
            authors_str = ", ".join(displayed)
            if len(paper.authors) > 4:
                authors_str += " et al."
            date_str = paper.published.strftime("%Y-%m-%d")
            summary = paper.summary.replace("\n", " ")[:350]

            html += f"""
<div style="background:#f8f9fa; border-left:4px solid #2980b9; padding:16px; margin:12px 0; border-radius:4px;">
    <h3 style="margin:0 0 6px 0; font-size:1em;">
        <a href="{paper.url}" style="color:#2c3e50; text-decoration:none;">{paper.title}</a>
    </h3>
    <p style="color:#7f8c8d; font-size:0.85em; margin:4px 0;">{authors_str} &middot; {date_str}</p>
    <p style="margin:10px 0 8px 0; font-size:0.93em; line-height:1.5; color:#34495e;">{summary}...</p>
    <a href="{paper.url}" style="color:#2980b9; font-size:0.88em;">Read &rarr;</a>
</div>
"""

    html += "</body></html>"
    return html


def send_email(papers_by_topic: dict):
    total = sum(len(p) for p in papers_by_topic.values())

    msg = MIMEMultipart("alternative")
    msg["Subject"] = f"[Daily Papers] {datetime.now().strftime('%Y-%m-%d')} — {total} papers"
    msg["From"] = config.SENDER_EMAIL
    msg["To"] = config.RECEIVER_EMAIL

    msg.attach(MIMEText(build_html(papers_by_topic), "html"))

    with smtplib.SMTP(config.SMTP_SERVER, config.SMTP_PORT) as server:
        server.starttls()
        server.login(config.SENDER_EMAIL, config.SENDER_PASSWORD)
        server.sendmail(config.SENDER_EMAIL, config.RECEIVER_EMAIL, msg.as_string())

    print(f"[{datetime.now()}] Email sent — {total} papers")


def main():
    print(f"[{datetime.now()}] Starting paper search")
    sources = load_sources()
    seen_urls: set = set()
    papers_by_topic: dict = {}

    for source in sources:
        name = source["name"]
        stype = source["type"]

        if stype == "arxiv":
            papers = fetch_arxiv(source["query"])
        elif stype == "pubmed":
            papers = fetch_pubmed(source["query"])
        elif stype in ("biorxiv", "medrxiv"):
            papers = fetch_biorxiv(
                server=stype,
                category=source.get("category"),
                keywords=source.get("keywords"),
            )
        else:
            print(f"  [{name}] unknown type '{stype}', skipping")
            continue

        unique = [p for p in papers if p.url not in seen_urls]
        seen_urls.update(p.url for p in unique)
        papers_by_topic[name] = unique
        print(f"  {name}: {len(unique)} papers")

    send_email(papers_by_topic)


if __name__ == "__main__":
    main()
