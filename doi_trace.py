"""Trace a DOI through public registries and optionally SproutsData."""
import argparse
from decimal import Decimal, InvalidOperation
import json
import os
import re
import sys
import unicodedata
from urllib.error import HTTPError
from urllib.parse import quote, unquote, urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler

SPROUTS = "https://api.sproutsdata.ai"
DOI_RE = re.compile(r"10\.\d{4,9}/[^\s<>\x00-\x1f\x7f]+", re.I)

def clean_doi(value):
    value = re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", "", value.strip(), flags=re.I)
    value = unquote(value).casefold()
    if not DOI_RE.fullmatch(value) or len(value) > 500:
        raise ValueError("Expected a DOI like 10.3390/ma19184027.")
    return value

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None  # Never forward an API key to another host.

def request(url, body=None, key=None):
    headers = {"Accept":"application/json","User-Agent":"DOI-Source-Trace/0.1"}
    if key:
        if urlsplit(url).netloc != "api.sproutsdata.ai":
            raise ValueError("Unexpected API host")
        headers["X-API-Key"] = key
    if body is not None:
        headers["Content-Type"] = "application/json"
    req = Request(url, data=None if body is None else json.dumps(body).encode(), headers=headers)
    try:
        with build_opener(NoRedirect()).open(req, timeout=20) as res:
            raw=res.read(2_000_001)
        if len(raw)>2_000_000:
            raise RuntimeError("Response exceeded size limit")
        return json.loads(raw)
    except HTTPError as err:
        raise RuntimeError(f"{urlsplit(url).hostname}: HTTP {err.code}") from None

def title_key(s):
    return "".join(c for c in unicodedata.normalize("NFKC", s).casefold() if c.isalnum())

def registry(doi, fetch=request):
    encoded=quote(doi, safe="/")
    for name, host in [("Crossref", "https://api.crossref.org/works/"), ("DataCite", "https://api.datacite.org/dois/")]:
        try:
            data=fetch(host+encoded)
        except RuntimeError as err:
            if str(err).endswith("HTTP 404"):
                continue
            raise
        if name=="Crossref":
            m=data["message"]
            times=m.get("published",{}).get("date-parts",[[]])[0]
            return {"registry":name,"doi":clean_doi(m["DOI"]),"title":(m.get("title") or [""])[0],
                    "year":times[0] if times else None,"publisher":m.get("publisher"),
                    "kind":m.get("type"),"source_url":m.get("resource",{}).get("primary",{}).get("URL")}
        m=data["data"]["attributes"]
        return {"registry":name,"doi":clean_doi(m["doi"]),"title":(m.get("titles") or [{}])[0].get("title"),
                "year":m.get("publicationYear"),"publisher":m.get("publisher"),"kind":m.get("types",{}).get("resourceTypeGeneral"),
                "source_url":m.get("url")}
    return None

def classify(row, doi, source):
    direct=[]
    for k in ("doi","id","url","doi_url","source_url"):
        try:
            direct.append(clean_doi(str(row.get(k) or "")))
        except ValueError:
            pass
    if doi in direct and all(v == doi for v in direct):
        return "exact_doi"
    if direct:
        return "different_or_conflicting_doi"
    title=str(row.get("title") or row.get("name") or "")
    if source and title_key(title) and title_key(title)==title_key(source.get("title") or ""):
        return "title_only_unverified"
    return "candidate_only"

def money(value):
    try:
        number=Decimal(str(value))
    except InvalidOperation:
        raise ValueError("Quote is missing a valid USD amount") from None
    if not number.is_finite() or number<0:
        raise ValueError("Quote is missing a valid USD amount")
    return number

def trace(doi, key=None, max_usd=Decimal("0.02"), fetch=request):
    source=registry(doi, fetch)
    if source and source["doi"]!=doi:
        raise RuntimeError("Registry returned a different DOI")
    out={"doi":doi,"canonical_doi_url":"https://doi.org/"+quote(doi,safe="/"),
         "registry_record":source,"sproutsdata":{"status":"not_requested"}}
    if not key:
        return out
    q=fetch(SPROUTS+"/v1/credits/quote",{"operation":"search","rows":5},key)
    # A live quote is required before calling the metered endpoint.
    amount=money(q.get("usd"))
    if amount>max_usd or q.get("covered") is False:
        raise RuntimeError(f"SproutsData lookup not run (quoted USD {amount}; cap USD {max_usd})")
    query=f"Find this exact academic publication by DOI: {doi}."
    if source and source.get("title"):
        query += " Publication title: " + source["title"][:500]
    data=fetch(SPROUTS+"/v1/search",{"query":query,"category":"academic_report","mode":"fast","limit":5},key)
    rows=data.get("results")
    if not isinstance(rows,list):
        raise RuntimeError("Unexpected SproutsData response: results are missing")
    candidates=[]
    for row in rows:
        if not isinstance(row,dict):
            continue
        candidates.append({k:row.get(k) for k in ("id","doi","title","url") if k in row} |
                          {"match":classify(row,doi,source)})
    m=data.get("meta") or {}
    out["sproutsdata"]={"status":"verified_exact_doi" if any(c["match"]=="exact_doi" for c in candidates)
                        else "no_verified_match","request_id":m.get("request_id"),
                        "quoted_usd":str(amount),"charged_usd":m.get("charged_usd"),"candidates":candidates}
    return out

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("doi")
    p.add_argument("--sprouts",action="store_true",help="opt in to one SproutsData search using a live cost quote")
    p.add_argument("--max-usd",type=money,default=Decimal("0.02"))
    a=p.parse_args()
    key=os.environ.get("SPROUTS_API_KEY") if a.sprouts else None
    if a.sprouts and not key:
        p.error("Set SPROUTS_API_KEY in your environment.")
    try:
        print(json.dumps(trace(clean_doi(a.doi),key,a.max_usd),ensure_ascii=False,indent=2))
    except (ValueError, RuntimeError, OSError, KeyError) as err:
        print(f"DOI trace failed: {err}",file=sys.stderr)
        return 1
    return 0

if __name__=="__main__":
    sys.exit(main())
