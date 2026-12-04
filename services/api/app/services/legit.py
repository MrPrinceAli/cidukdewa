"""Domains that must never be reported: licensed lenders and official brands.

The pinjol and phishing hunters look for names that *imitate* these; the real ones
are excluded here so a legal lender or a bank's own site never reaches the queue.
The OJK list is a starting set of well-known licensed fintech lenders; extend it
with OJK_LEGAL_DOMAINS (comma separated) from the current list on ojk.go.id.
"""
from __future__ import annotations

import os

from .domains import registrable

# Licensed P2P lenders / paylater (OJK). Not exhaustive: extend through OJK_LEGAL_DOMAINS.
OJK_LEGAL = {
    "kredivo.com", "kredivo.co.id", "akulaku.com", "easycash.id", "adakami.id", "rupiahcepat.co.id",
    "julo.co.id", "danamas.co.id", "modalku.co.id", "amartha.com", "koinworks.com", "asetku.co.id",
    "indodana.id", "indodana.com", "tunaiku.com", "maucash.id", "kreditpintar.com", "finmas.co.id",
    "investree.id", "danarupiah.id", "pinjamyuk.co.id", "uangme.id", "kredifazz.id", "samir.co.id",
    "atome.id", "spaylater.co.id", "homecredit.co.id", "kta.kilat.id", "danakini.co.id", "cairin.id",
    "pohondana.id", "akseleran.co.id", "batumbu.id", "alami.co.id", "danacita.co.id", "crowdo.com",
}

# Official domains of banks, e-wallets and agencies that phishing imitates.
OFFICIAL = {
    "bca.co.id", "klikbca.com", "bri.co.id", "bankmandiri.co.id", "livin.id", "bni.co.id",
    "bankbsi.co.id", "btn.co.id", "cimbniaga.co.id", "permatabank.com", "danamon.co.id",
    "jenius.com", "seabank.co.id", "jago.com", "bankjago.com", "blu.id", "ocbc.id", "maybank.co.id",
    "dana.id", "ovo.id", "gojek.com", "gopay.co.id", "shopee.co.id", "shopeepay.co.id",
    "linkaja.id", "tokopedia.com", "bukalapak.com", "pajak.go.id", "bpjs-kesehatan.go.id",
    "bpjsketenagakerjaan.go.id", "posindonesia.co.id", "jne.co.id", "jntexpress.id", "pln.co.id",
    "telkomsel.com", "indihome.co.id", "kominfo.go.id", "komdigi.go.id", "ojk.go.id", "bi.go.id",
}


# Licensed investment / crypto platforms (OJK, Bappebti), pharmacies and health portals, job portals.
LICENSED = {
    "indodax.com", "tokocrypto.com", "pintu.co.id", "reku.id", "triv.co.id", "nanovest.io", "pluang.com",
    "ajaib.co.id", "bibit.id", "stockbit.com", "bareksa.com", "tanamduit.com", "mifx.com", "didimax.co.id",
    "idx.co.id", "ksei.co.id", "bappebti.go.id", "halodoc.com", "alodokter.com", "klikdokter.com",
    "k24klik.com", "apotek-k24.com", "kimiafarma.co.id", "guardianindonesia.co.id", "goapotik.com",
    "sehatq.com", "pom.go.id", "kemkes.go.id", "jobstreet.co.id", "glints.com", "kalibrr.com", "kalibrr.id",
    "linkedin.com", "kemnaker.go.id", "loker.id", "dealls.com", "topkarir.com", "indeed.com",
    "kitalulus.com", "jobs.id", "karir.com",
}


def _extra(name: str) -> set[str]:
    return {d.strip().lower() for d in os.getenv(name, "").split(",") if d.strip()}


def is_legit(host: str) -> bool:
    """True for a licensed lender or an official brand domain (or a subdomain of one)."""
    reg = registrable(host or "")
    return reg in OJK_LEGAL or reg in OFFICIAL or reg in LICENSED or reg in _extra("OJK_LEGAL_DOMAINS") or reg in _extra(
        "OFFICIAL_DOMAINS")
