"""Reference knowledge for finding triage.

The assessment module uses public projects as *documentation references*, not as
executable payload or template sources:

* PayloadsAllTheThings: manual validation reading, linked per indicator so a human
  tester can confirm a finding under the engagement's ROE.
* Nuclei templates: taxonomy for the non-destructive check categories this module
  implements (misconfiguration, exposures, technologies). No nuclei template is
  executed and no request body or fuzzing payload is generated.
* OWASP WSTG: testing vocabulary and remediation context.

Nothing here is fed to an automated exploit loop. The AI triage layer receives the
references for report context only and is instructed not to produce payloads.

Verified repo heads when this mapping was written (2026-12-05):
PayloadsAllTheThings `08ea40e77db3`, nuclei-templates `2f6378612787`.
"""
from __future__ import annotations

PAT = "https://github.com/swisskyrepo/PayloadsAllTheThings/tree/master/"
NUCLEI = "https://github.com/projectdiscovery/nuclei-templates/tree/main/"
OWASP = (
    "https://owasp.org/www-project-web-security-testing-guide/latest/"
    "4-Web_Application_Security_Testing/"
)

# Each reference is {label, url}. Linked from the finding detail and appended to
# the technical report; never executed.
REFERENCES: dict[str, list[dict]] = {
    "headers": [
        {"label": "Nuclei: HTTP misconfiguration templates", "url": f"{NUCLEI}http/misconfiguration"},
        {"label": "OWASP WSTG: configuration & deployment", "url": f"{OWASP}02-Configuration_and_Deployment_Management_Testing/"},
    ],
    "exposure": [
        {"label": "Nuclei: HTTP exposures templates", "url": f"{NUCLEI}http/exposures"},
    ],
    "backup": [
        {"label": "Nuclei: HTTP exposures templates", "url": f"{NUCLEI}http/exposures"},
    ],
    "admin": [
        {"label": "Nuclei: exposed panels", "url": f"{NUCLEI}http/exposed-panels"},
    ],
    "api": [
        {"label": "OWASP WSTG: API testing", "url": f"{OWASP}12-API_Testing/"},
    ],
    "integrity": [
        {"label": "Nuclei: technology detection", "url": f"{NUCLEI}http/technologies"},
    ],
    "wellknown": [
        {"label": "OWASP WSTG: configuration & deployment", "url": f"{OWASP}02-Configuration_and_Deployment_Management_Testing/"},
    ],
    "cors": [
        {"label": "PayloadsAllTheThings: CORS misconfiguration (manual validation)", "url": f"{PAT}CORS%20Misconfiguration"},
    ],
    "reflection": [
        {"label": "PayloadsAllTheThings: XSS injection (manual validation)", "url": f"{PAT}XSS%20Injection"},
    ],
    "sqli": [
        {"label": "PayloadsAllTheThings: SQL injection (manual validation)", "url": f"{PAT}SQL%20Injection"},
    ],
    "ssti": [
        {"label": "PayloadsAllTheThings: server-side template injection (manual validation)", "url": f"{PAT}Server%20Side%20Template%20Injection"},
    ],
    "redirect": [
        {"label": "PayloadsAllTheThings: open redirect (manual validation)", "url": f"{PAT}Open%20Redirect"},
    ],
}


def references_for(check_id: str) -> list[dict]:
    return list(REFERENCES.get(check_id, []))