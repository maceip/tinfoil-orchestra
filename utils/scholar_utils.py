# Copyright 2026 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     https://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

import warnings
import os
import requests
import time
from typing import List, Dict, Union, Optional
from thefuzz import fuzz  # type: ignore
import datetime

from dotenv import load_dotenv  # type: ignore
import threading

_s2_lock = threading.Lock()
_s2_last = [0.0]


def _s2_throttle():
    """Keep Semantic Scholar calls under its 1 request per second limit.

    The limit is cumulative across endpoints, so bursts get rejected. Override with
    S2_MIN_INTERVAL (seconds).
    """
    interval = float(os.environ.get("S2_MIN_INTERVAL", "1.05"))
    with _s2_lock:
        wait = _s2_last[0] + interval - time.time()
        if wait > 0:
            time.sleep(wait)
        _s2_last[0] = time.time()

cur_dir = os.path.dirname(os.path.realpath(__file__))
load_dotenv(os.path.join(cur_dir, "../.env"))

# TINFOIL_S2_API_KEY is this project's variable. SEMANTIC_SCHOLAR_API_KEY is the
# upstream name and still works.
S2_ENV_VARS = ("TINFOIL_S2_API_KEY", "SEMANTIC_SCHOLAR_API_KEY")


def get_s2_api_key():
    """Return the Semantic Scholar key, read per call so a late export still works."""
    for name in S2_ENV_VARS:
        value = os.environ.get(name)
        if value:
            return value
    return None


S2_API_KEY = get_s2_api_key()
print("Using S2 API Key: %s" % ("set" if S2_API_KEY else "not set"))


# --- SEMANTIC SCHOLAR UTILS ---


def _is_date_valid(p_date, p_year, cutoff_str):
    if not cutoff_str:
        return True
    try:
        c_year, c_month = map(int, cutoff_str.split("-"))
        cutoff_dt = datetime.datetime(c_year, c_month, 1)
        if p_date:
            try:
                p_dt = datetime.datetime.strptime(p_date, "%Y-%m-%d")
                return p_dt < cutoff_dt
            except ValueError:
                pass
        if p_year:
            if p_year < c_year:
                return True
            if p_year == c_year and c_month > 1:
                return True
            return False
        return True
    except Exception:
        return True


def _openalex_abstract(inverted):
    """Rebuild an abstract from OpenAlex's inverted index."""
    if not inverted:
        return ""
    try:
        positions = {}
        for word, indexes in inverted.items():
            for i in indexes:
                positions[i] = word
        return " ".join(positions[i] for i in sorted(positions))
    except Exception:
        return ""


def openalex_title_search(
    title_query: str, year_hint: int = None, cutoff_date: str = None
) -> Optional[Dict]:
    """Fallback verifier for when Semantic Scholar is unavailable or rate-limited.

    OpenAlex needs no API key. The returned dict matches the Semantic Scholar shape
    the literature agent expects.
    """
    try:
        params = {"search": title_query, "per-page": 3}
        mailto = os.environ.get("OPENALEX_MAILTO")
        if mailto:
            params["mailto"] = mailto
        rsp = None
        attempts = max(1, int(os.environ.get("OPENALEX_MAX_ATTEMPTS", "3")))
        for attempt in range(attempts):
            rsp = requests.get(
                "https://api.openalex.org/works", params=params, timeout=10
            )
            if rsp.status_code != 429:
                break
            if attempt + 1 < attempts:
                time.sleep(2 * (attempt + 1))
        if rsp is None or rsp.status_code != 200:
            return None
        results = rsp.json().get("results", [])
        best_match = None
        highest_ratio = 0
        for r in results:
            title = r.get("title") or r.get("display_name")
            if not title:
                continue
            if not _is_date_valid(
                r.get("publication_date"), r.get("publication_year"), cutoff_date
            ):
                continue
            ratio = fuzz.ratio(title_query.lower(), title.lower())
            if year_hint and r.get("publication_year") == year_hint:
                ratio += 10
            if ratio > highest_ratio:
                highest_ratio = ratio
                best_match = r
        if highest_ratio <= 70 or best_match is None:
            return None

        source = (best_match.get("primary_location") or {}).get("source") or {}
        biblio = best_match.get("biblio") or {}
        pages = None
        if biblio.get("first_page"):
            pages = biblio["first_page"]
            if biblio.get("last_page"):
                pages = pages + "-" + biblio["last_page"]
        authors = []
        for a in best_match.get("authorships") or []:
            name = ((a.get("author") or {}).get("display_name") or "").strip()
            if name:
                authors.append({"name": name})

        return {
            "title": best_match.get("title") or best_match.get("display_name"),
            "authors": authors,
            "venue": source.get("display_name") or "arXiv",
            "year": best_match.get("publication_year"),
            "abstract": _openalex_abstract(best_match.get("abstract_inverted_index")),
            "citationCount": best_match.get("cited_by_count") or 0,
            "journal": {
                "name": source.get("display_name"),
                "volume": biblio.get("volume"),
                "pages": pages,
            },
            "publicationDate": best_match.get("publication_date"),
        }
    except Exception as e:
        print(f"      ⚠️ OpenAlex Error for '{title_query}': {e}")
        return None


def _arxiv_search(title_query: str, year_hint: int = None, cutoff_date: str = None) -> Optional[Dict]:
    """Verify a title against the arXiv API (no key, abstracts always present)."""
    try:
        import xml.etree.ElementTree as ET

        rsp = requests.get(
            "http://export.arxiv.org/api/query",
            params={"search_query": 'all:"%s"' % title_query, "start": 0, "max_results": 3},
            timeout=10,
        )
        if rsp.status_code != 200:
            return None
        root = ET.fromstring(rsp.text)
        ns = {"a": "http://www.w3.org/2005/Atom"}
        best_match = None
        highest_ratio = 0
        for entry in root.findall("a:entry", ns):
            title = " ".join((entry.findtext("a:title", default="", namespaces=ns) or "").split())
            if not title:
                continue
            published = entry.findtext("a:published", default="", namespaces=ns) or ""
            year = int(published[:4]) if published[:4].isdigit() else None
            if not _is_date_valid(published[:10] or None, year, cutoff_date):
                continue
            ratio = fuzz.ratio(title_query.lower(), title.lower())
            if year_hint and year == year_hint:
                ratio += 10
            if ratio > highest_ratio:
                highest_ratio = ratio
                best_match = (entry, title, year, published)
        if highest_ratio <= 70 or best_match is None:
            return None
        entry, title, year, published = best_match
        authors = []
        for author in entry.findall("a:author", ns):
            name = (author.findtext("a:name", default="", namespaces=ns) or "").strip()
            if name:
                authors.append({"name": name})
        journal_ref = (entry.findtext("{http://arxiv.org/schemas/atom}journal_ref", default="") or "").strip()
        return {
            "title": title,
            "authors": authors,
            "venue": journal_ref or "arXiv",
            "year": year,
            "abstract": " ".join((entry.findtext("a:summary", default="", namespaces=ns) or "").split()),
            "citationCount": 0,
            "journal": {"name": journal_ref or None, "volume": None, "pages": None},
            "publicationDate": published[:10] or None,
        }
    except Exception as exc:
        print(f"      ⚠️ arXiv Error for '{title_query}': {exc}")
        return None


def _crossref_search(title_query: str, year_hint: int = None, cutoff_date: str = None) -> Optional[Dict]:
    """Verify a title against Crossref (no key, authoritative DOI metadata)."""
    try:
        import re as _re

        rsp = requests.get(
            "https://api.crossref.org/works",
            params={"query.bibliographic": title_query, "rows": 3},
            timeout=10,
        )
        if rsp.status_code != 200:
            return None
        items = (rsp.json().get("message") or {}).get("items") or []
        best_match = None
        highest_ratio = 0
        for item in items:
            titles = item.get("title") or []
            title = " ".join((titles[0] if titles else "").split())
            if not title:
                continue
            parts = ((item.get("issued") or {}).get("date-parts") or [[None]])[0]
            year = parts[0] if parts else None
            date_str = None
            if parts and len(parts) >= 3 and all(parts[:3]):
                date_str = "%04d-%02d-%02d" % tuple(parts[:3])
            if not _is_date_valid(date_str, year, cutoff_date):
                continue
            ratio = fuzz.ratio(title_query.lower(), title.lower())
            if year_hint and year == year_hint:
                ratio += 10
            if ratio > highest_ratio:
                highest_ratio = ratio
                best_match = (item, title, year, date_str)
        if highest_ratio <= 70 or best_match is None:
            return None
        item, title, year, date_str = best_match
        authors = []
        for a in item.get("author") or []:
            name = " ".join(x for x in [a.get("given"), a.get("family")] if x).strip()
            if name:
                authors.append({"name": name})
        container = (item.get("container-title") or [None])[0]
        abstract = item.get("abstract") or ""
        abstract = _re.sub(r"<[^>]+>", " ", abstract)
        abstract = " ".join(abstract.split())
        return {
            "title": title,
            "authors": authors,
            "venue": container or "arXiv",
            "year": year,
            "abstract": abstract,
            "citationCount": item.get("is-referenced-by-count") or 0,
            "journal": {
                "name": container,
                "volume": item.get("volume"),
                "pages": item.get("page"),
            },
            "publicationDate": date_str,
        }
    except Exception as exc:
        print(f"      ⚠️ Crossref Error for '{title_query}': {exc}")
        return None


def s2_title_search(
    title_query: str, year_hint: int = None, cutoff_date: str = None
) -> Optional[Dict]:
    """Verify a paper title through a cascade of independent sources.

    Order: Semantic Scholar, OpenAlex, arXiv, Crossref. The first source that returns
    a title match above the fuzzy threshold wins. S2_MAX_ATTEMPTS controls how many
    times a Semantic Scholar 429 is retried (default 4). Set OPENALEX_FALLBACK=0 to
    disable the fallback sources entirely.
    """
    api_key = get_s2_api_key()
    headers = {"X-API-KEY": api_key} if api_key else {}
    s2_match = None
    try:
        rsp = None
        attempts = max(1, int(os.environ.get("S2_MAX_ATTEMPTS", "4")))
        for attempt in range(attempts):
            _s2_throttle()
            rsp = requests.get(
                "https://api.semanticscholar.org/graph/v1/paper/search",
                headers=headers,
                params={
                    "query": title_query,
                    "limit": 3,
                    "fields": "title,authors,venue,year,abstract,citationCount,journal,publicationDate",
                },
                timeout=5,
            )
            if rsp.status_code != 429:
                break
            if attempt + 1 < attempts:
                time.sleep(3 * (attempt + 1))
        if rsp is not None and rsp.status_code == 200:
            results = rsp.json().get("data", [])
            best_match = None
            highest_ratio = 0
            for r in results:
                if not r.get("title"):
                    continue
                if not _is_date_valid(
                    r.get("publicationDate"), r.get("year"), cutoff_date
                ):
                    continue
                ratio = fuzz.ratio(title_query.lower(), r["title"].lower())
                if year_hint and r.get("year") == year_hint:
                    ratio += 10
                if ratio > highest_ratio:
                    highest_ratio = ratio
                    best_match = r
            if highest_ratio > 70:
                s2_match = best_match
                if s2_match.get("abstract"):
                    return s2_match
    except Exception as e:
        print(f"      ⚠️ S2 Error for '{title_query}': {e}")

    if os.environ.get("OPENALEX_FALLBACK", "1").lower() in ("0", "false", "no"):
        return s2_match

    # Semantic Scholar frequently returns a record with no abstract, and the
    # literature agent drops those. Keep looking for a record that has one.
    for source in (openalex_title_search, _arxiv_search, _crossref_search):
        result = source(title_query, year_hint, cutoff_date)
        if result and result.get("abstract"):
            return result
    return s2_match
