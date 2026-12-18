# DOI Source Trace

A dependency-free Python 3.10+ CLI for checking whether a scholarly search result actually refers to the paper you asked for.

## Usage

```sh
python doi_trace.py 10.3390/ma19184027
```

Registry-only mode looks up the DOI in Crossref, falling back to DataCite when Crossref returns 404. It shows the canonical DOI link, registry title, publisher, year, source URL (when present), and record type. This checks registry metadata, not the full text or scientific claims.

To add a SproutsData search, set the `SPROUTS_API_KEY` environment variable using your local secret manager, then run:

```sh
python doi_trace.py 10.3390/ma19184027 --sprouts --max-usd 0.02
```

The CLI calls `POST /v1/credits/quote` first and stops if the returned quote exceeds the selected budget. It then calls `POST /v1/search` in fast academic-report mode for up to five results. It compares explicit DOI fields and DOI links, and does not turn title similarity into a verified DOI. It never sends the API key to Crossref or DataCite. The reported charge is the provider's actual metering field, not the quote.

## Real example

A live test on 2026-12-18 located the TiC/316L paper in Crossref and recovered its MDPI source URL. SproutsData returned five related articles with different DOIs. The tool correctly reported no verified SproutsData match in that search, rather than returning any as the requested paper. The quoted and reported charge were both $0.005. This is a single test, not a general measurement of provider coverage or a claim that the record is absent from the entire index.

## Tests

```sh
python -m unittest -v
```

The tests are offline; no API key or credits are needed.

## References

- [Crossref REST API](https://www.crossref.org/documentation/retrieve-metadata/rest-api/)
- [DataCite API](https://support.datacite.org/docs/api)
- [SproutsData Search](https://dashboard.sproutsdata.ai/docs/guides/search)
- [SproutsData quote and billing](https://dashboard.sproutsdata.ai/docs/guides/billing)
