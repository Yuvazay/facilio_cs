"""Stage 2: public research on the customer. 3 to 4 sourced facts, or research_missing.

Privacy: queries use only the public customer name and public topics. Brief text
never leaves this machine through search.
"""

from __future__ import annotations

import datetime as dt
import html
import json
import logging
import re
import time
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlparse

import requests

from .config import Settings
from .llm import ModelError, complete_json
from .schemas import Research, ResearchFact
from .skill import voice
from .textutil import numbers, slugify

log = logging.getLogger(__name__)

QUERIES = (
    "{c} company overview revenue",
    "{c} facilities management segment",
    "{c} countries employees",
    "{c} technology AI facilities",
)
PRESS_DOMAINS = ("businesswire.com", "prnewswire.com", "globenewswire.com", "reuters.com",
                 "ft.com", "bloomberg.com", "wsj.com", "facilitiesnet.com", "fmlink.com")
KEYWORDS = ("revenue", "employees", "people", "countries", "facilities", "segment",
            "property", "workplace", "headquarter", "artificial intelligence", " ai ")
MAX_FACTS = 4
MAX_CANDIDATES = 8  # kept in research.json; the story uses the first 4 clean ones
MIN_FACTS = 3
URL_RE = re.compile(r"https?://[^\s)>\]]+")
DATE_RE = re.compile(
    r"\b(\d{4}-\d{2}-\d{2}|\d{1,2} [A-Z][a-z]+ \d{4}|[A-Z][a-z]+ \d{1,2}, \d{4}|[A-Z][a-z]+ \d{4})\b"
)


@dataclass
class Snippet:
    url: str
    title: str
    text: str
    date: str = ""
    query: str = ""


class SearchUnavailable(RuntimeError):
    pass


# ---------- providers ----------

def search_ddgs(query: str, s: Settings) -> list[Snippet]:
    from ddgs import DDGS

    for attempt in range(2):
        try:
            rows = DDGS().text(query, max_results=6) or []
            return [Snippet(r.get("href", ""), r.get("title", ""), r.get("body", ""), "", query)
                    for r in rows if r.get("href")]
        except Exception as e:  # ddgs raises its own rate-limit types
            if attempt == 0:
                log.warning("ddgs failed (%s). Retrying once.", e)
                time.sleep(3)
            else:
                raise SearchUnavailable(f"ddgs: {e}") from e
    return []


def search_tavily(query: str, s: Settings) -> list[Snippet]:
    if not s.tavily_api_key:
        raise SearchUnavailable("tavily: no TAVILY_API_KEY")
    from tavily import TavilyClient

    try:
        res = TavilyClient(api_key=s.tavily_api_key).search(query=query, max_results=6)
    except Exception as e:
        raise SearchUnavailable(f"tavily: {e}") from e
    return [Snippet(r.get("url", ""), r.get("title", ""), r.get("content", ""),
                    (r.get("published_date") or "")[:10], query)
            for r in res.get("results", []) if r.get("url")]


class _TextParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag: str, attrs: list) -> None:
        if tag in ("script", "style", "nav", "footer", "header", "noscript"):
            self._skip += 1
        elif tag in ("p", "li", "h1", "h2", "h3", "div", "br", "td"):
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in ("script", "style", "nav", "footer", "header", "noscript") and self._skip:
            self._skip -= 1

    def handle_data(self, data: str) -> None:
        if not self._skip:
            self.parts.append(data)


def fetch_pages(urls: list[str], customer: str, s: Settings) -> list[Snippet]:
    out: list[Snippet] = []
    name = customer.lower()
    for url in urls:
        try:
            r = requests.get(url, headers={"User-Agent": s.user_agent}, timeout=20)
            r.raise_for_status()
            if "charset" not in r.headers.get("content-type", "").lower():
                r.encoding = r.apparent_encoding or "utf-8"
        except requests.RequestException as e:
            log.warning("fetch failed for %s: %s", url, e)
            continue
        p = _TextParser()
        p.feed(r.text)
        title = re.search(r"<title>(.*?)</title>", r.text, re.S | re.I)
        paras = [re.sub(r"\s+", " ", html.unescape(t)).strip() for t in "".join(p.parts).split("\n")]
        keep = [t for t in paras if 12 <= len(t.split()) <= 90
                and (name in t.lower() or any(k in f" {t.lower()} " for k in KEYWORDS))]
        for t in keep[:8]:
            out.append(Snippet(url, title.group(1).strip() if title else url, t, "", "fetch"))
    return out


def read_pasted(path: Path) -> list[ResearchFact]:
    """Notes file: one fact per line, each with its source URL. Lines without a URL are dropped."""
    facts = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = re.sub(r"^\s*(?:[-*+]|\d+[.)])\s+", "", raw).strip()
        m = URL_RE.search(line)
        if not m:
            continue
        url = m.group(0).rstrip(".,;")
        rest = (line[: m.start()] + line[m.end():]).strip()
        d = DATE_RE.search(rest)
        date = d.group(1) if d else "undated"
        fact = re.sub(r"\(?\s*(?:source|src)\s*:?\s*\)?", "", rest, flags=re.I)
        if d:
            fact = fact.replace(d.group(1), "")
        fact = re.sub(r"[\s,;|\-–—()]+$", "", fact).strip()
        if fact:
            facts.append(ResearchFact(fact=fact, source_url=url, source_date=date, query="pasted"))
    return facts


# ---------- extraction ----------

def rank_url(url: str, customer: str) -> int:
    host = urlparse(url).netloc.lower()
    if slugify(customer).replace("-", "") in host.replace("-", "").replace(".", ""):
        return 0
    if any(host.endswith(d) for d in PRESS_DOMAINS):
        return 1
    return 2


def extract_prompt(snippets: list[Snippet], customer: str) -> str:
    rows = "\n".join(
        json.dumps({"id": f"s{i + 1}", "url": sn.url, "title": sn.title, "text": sn.text},
                   ensure_ascii=False)
        for i, sn in enumerate(snippets)
    )
    return f"""TASK: EXTRACT RESEARCH

From the public search snippets below, pick up to {MAX_FACTS} facts about {customer} that a
facilities director would care about:
- who they are: revenue, headcount, countries (latest full year)
- how they run facilities: business unit or segment, geographies, local teams
- their own tech or AI products for facilities

Rules:
- Use only what a snippet says. Copy every number exactly as the snippet writes it.
- One fact per snippet id. Each fact is one short sentence, 20 words or fewer.
- Prefer snippets from {customer}'s own site, then press releases, then trade press.
- Never use your own knowledge. If no snippet states a fact, return fewer facts.

Snippets:
{rows}

Return JSON only: {{"facts": [{{"snippet": "s1", "fact": "..."}}]}}
"""


def extract_facts(snippets: list[Snippet], customer: str, s: Settings) -> list[ResearchFact]:
    snippets = sorted(snippets, key=lambda sn: rank_url(sn.url, customer))[:24]
    data = complete_json(extract_prompt(snippets, customer), s)
    today = dt.date.today().isoformat()
    v = voice()
    out: list[ResearchFact] = []
    for item in data.get("facts", []) if isinstance(data, dict) else []:
        try:
            sn = snippets[int(str(item.get("snippet", "")).lstrip("s")) - 1]
        except (ValueError, IndexError):
            continue
        fact = str(item.get("fact", "")).strip()
        if not fact or not numbers(fact) <= numbers(sn.text + " " + sn.title):
            log.info("Dropped research fact with numbers not in its snippet: %s", fact)
            continue
        low = fact.lower()
        if any(re.search(rf"(?<![\w-]){re.escape(w)}(?![\w-])", low) for w in v.banned_words):
            log.info("Dropped research fact with a banned word: %s", fact)
            continue
        out.append(ResearchFact(fact=fact, source_url=sn.url,
                                source_date=sn.date or f"accessed {today}", query=sn.query))
    return out


# ---------- stage ----------

def provider_chain(s: Settings, urls: list[str]) -> list[str]:
    """Search providers to try, in order. Pages the user listed are fetched separately, first."""
    if s.search_provider in ("pasted", "fetch"):
        return []
    return ["ddgs", "tavily"] if s.search_provider == "ddgs" else ["tavily", "ddgs"]


def _extract(snippets: list[Snippet], customer: str, s: Settings) -> list[ResearchFact]:
    if not snippets:
        return []
    try:
        return extract_facts(snippets, customer, s)
    except ModelError as e:
        log.warning("Research extraction failed: %s", e)
        return []


def run(customer: str, s: Settings, notes: Path | None = None,
        urls: list[str] | None = None) -> Research:
    urls = list(urls or s.research_urls)
    facts: list[ResearchFact] = []
    tried: list[str] = []
    if notes and notes.exists():
        facts += read_pasted(notes)
        tried.append("pasted")

    # Pages the user listed are always read: they chose them on purpose.
    if urls:
        tried.append("fetch")
        facts += _extract(fetch_pages(urls, customer, s), customer, s)

    # Web search only fills a gap.
    if len(facts) < MIN_FACTS:
        for prov in provider_chain(s, urls):
            tried.append(prov)
            search = search_ddgs if prov == "ddgs" else search_tavily
            snippets: list[Snippet] = []
            try:
                for q in QUERIES:
                    snippets += search(q.format(c=customer), s)
            except SearchUnavailable as e:
                log.warning("%s", e)
                continue
            facts += _extract(snippets, customer, s)
            if len(facts) >= MIN_FACTS:
                break

    seen: set[str] = set()
    unique = []
    # Pasted notes first, in the order the user wrote them. Searched facts after, best source first.
    def order(f: ResearchFact) -> tuple[int, int]:
        return (0, 0) if f.query == "pasted" else (1, rank_url(f.source_url, customer))

    for f in sorted(facts, key=order):
        key = f.fact.lower()
        if key not in seen:
            seen.add(key)
            unique.append(f)
    unique = unique[:MAX_CANDIDATES]
    return Research(facts=unique, research_missing=len(unique) < MIN_FACTS, providers_tried=tried)
