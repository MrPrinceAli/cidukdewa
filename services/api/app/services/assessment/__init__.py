"""Authorized, non-destructive web-assessment module.

The module is deliberately smaller than a general-purpose pentest framework:

* :mod:`scope` is a fail-closed authorization gate. No request leaves the process
  unless the exact host is covered by an active engagement with an authorization
  reference and a validity window.
* :mod:`probes` performs GET-only, SSRF-checked, redirect-scope-limited requests.
* :mod:`checks` contains detection checks. None of them writes data, submits
  credentials, uploads files, executes commands, or extracts content.
* :mod:`engine` orchestrates, rate-limits, and records every request.
* :mod:`report` produces the technical report.

Defacement, persistence, credential attacks, and RCE execution are intentionally
absent. Findings that would need them are reported as indicators and remain
manual work under the engagement's rules of engagement.
"""