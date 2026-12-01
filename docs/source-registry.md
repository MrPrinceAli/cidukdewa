# Source Registry

CidukDewa collects candidates from permitted public sources only. Every source
declares its coverage, limitations, and (where known) terms URL. Stored provenance
links each candidate to the source and retrieval time.

## Source categories

| Source | Use | Important limitation |
|---|---|---|
| Official regulator warnings (e.g. OJK) | Check financial-service legal status / official warnings | A warning list is not a universal illegality oracle; verify freshness and exact entity match |
| Aduan Konten public guidance | Reporting requirements and official channel info | Do not automate submission; no assumed public API |
| URLhaus | Malware-related URL indicators | Malware scope only; not a gambling database, not a legal verdict |
| OpenPhish | Phishing indicators | Phishing scope only; respect feed terms/license |
| urlscan.io | Public scan enrichment | Respect API limits and scan visibility; do not submit sensitive URLs |
| Manual CSV / analyst import | Flexible candidate collection | Preserve who imported it and from where |

## Adapter interface

```python
class SourceAdapter:
    name: str
    coverage: str

    async def fetch(self, cursor=None) -> list[dict]:
        """Return normalized source records with provenance."""
```

Adapters must be disableable if terms, quota, availability, or access change.
Retrieved-at timestamps are stored so stale data is visible.

## Rules

- Do not scrape in violation of terms, robots policies, or access restrictions.
- Do not bypass authentication or platform controls.
- Never treat a malware/phishing feed as proof of gambling or another offense.
- Preserve source coverage and limitation metadata with every record.
