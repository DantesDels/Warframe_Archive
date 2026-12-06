"""Deterministic FR/EN extraction of scoped factual claims with provenance."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from ..semantic.models import canonical_key, stable_id
from ..semantic.patterns import STOP_ENTITIES
from ..semantic.runtime_helpers import hydrate_doc
from ..UI.runtime.rag_chunks import iter_doc_chunks
from .claim_patterns import (
    CLAIM_PATTERNS,
    GENERIC_SUBJECT_STOPWORDS,
    INFOBOX_KEY_MAP,
    INFOBOX_KV_RE,
    NEGATION_RE,
    SENTENCE_RE,
)
from .models import Claim
from .trust import trust_weight

_MAX_CLAIMS_PER_DOC = 30
_SKIP_DOC_TOKENS = (
    "/eula",
    "privacy-policy",
    "terms-of-service",
    "droptable",
    "package-lock",
    "/i18n/",
    "/quotes",
    "hotfix",
)
_CLAUSE_CUT_RE = re.compile(
    r"\s+(?:and|or|et|ou|which|who|where|when|while|during|after|before|qui|que|où)\b",
    re.IGNORECASE,
)
_MD_LINK_RE = re.compile(r"\[([^\]]+)\]\([^)]+\)")
_MD_DECOR_RE = re.compile(r"[*_`]+")
_LEAD_DET_RE = re.compile(
    r"^(?:given that\s+)?(?:the|le|la|les|un|une|a|an)\s+", re.IGNORECASE
)


def extract_doc_claims(
    doc: dict[str, Any],
    *,
    trust_profile: str = "third_party",
    blob_root: Path | None = None,
) -> list[Claim]:
    """Extract normalized, entity-scoped factual claims from one document."""
    url = str(doc.get("url") or "")
    title = str(doc.get("title") or doc.get("page_title") or "").strip()
    if any(tok in url.lower() or tok in title.lower() for tok in _SKIP_DOC_TOKENS):
        return []
    hyd = hydrate_doc(doc, blob_root)
    doc_id, src_id = str(hyd.get("id") or "doc"), str(hyd.get("sourceId") or "")
    ts, weight = _doc_ts(hyd), trust_weight(trust_profile)
    doc_subj = _doc_subject(title)
    claims: list[Claim] = []
    seen: set[tuple[str, str, str]] = set()
    for idx, (chunk, _sec) in enumerate(iter_doc_chunks(hyd)):
        cid_ref = f"{doc_id}::{idx}"
        for raw in SENTENCE_RE.split(chunk):
            sent = " ".join(_MD_DECOR_RE.sub("", _MD_LINK_RE.sub(r"\1", raw)).split())
            if len(sent) < 8 or "{{" in sent or "|" in sent:
                continue
            for pred, subj, val in _match_sentence(sent, doc_subj):
                skey, vkey = canonical_key(subj), canonical_key(val)
                if _invalid(skey, vkey):
                    continue
                pol = "negate" if NEGATION_RE.search(sent) else "affirm"
                sig = (skey, pred, f"{pol}:{vkey}")
                if sig in seen:
                    continue
                seen.add(sig)
                claims.append(
                    Claim(
                        id=stable_id("clm", src_id or doc_id, cid_ref, *sig),
                        subject=subj, predicate=pred, value=val,
                        normalized_key=f"{skey}|{pred}", polarity=pol,
                        source_id=src_id, document_id=doc_id, chunk_id=cid_ref,
                        url=url, trust_profile=trust_profile, trust_weight=weight,
                        timestamp=ts, valid_from=ts, evidence=sent[:220],
                    )
                )
                if len(claims) >= _MAX_CLAIMS_PER_DOC:
                    return claims
    return claims


def _match_sentence(sent: str, doc_subj: str) -> list[tuple[str, str, str]]:
    out: list[tuple[str, str, str]] = []
    if doc_subj and (kv := INFOBOX_KV_RE.match(sent)):
        if mapped := INFOBOX_KEY_MAP.get(kv.group(1).strip().lower()):
            val = _clean(kv.group(2))
            if mapped != "release_year" or re.fullmatch(r"(?:19|20)\d{2}", val):
                out.append((mapped, doc_subj, val))
    for pred, pat in CLAIM_PATTERNS:
        for m in pat.finditer(sent):
            out.append((pred, _clean(m.group(1)), _clean(m.group(2))))
    return out


def _doc_subject(title: str) -> str:
    tail = title.split(":", 1)[-1] if ":" in title else title
    clean = tail.split("/", 1)[0].strip()
    skey = canonical_key(clean)
    if not skey or skey in GENERIC_SUBJECT_STOPWORDS or skey in STOP_ENTITIES:
        return ""
    return clean


def _clean(raw: str) -> str:
    trimmed = _CLAUSE_CUT_RE.split(raw, maxsplit=1)[0]
    cleaned = " ".join(trimmed.split()).strip(" -:,;()[]\"'.")
    return _LEAD_DET_RE.sub("", cleaned).strip()


def _invalid(skey: str, vkey: str) -> bool:
    if not skey or not vkey or skey == vkey or len(skey) < 3 or len(vkey) < 2:
        return True
    if skey in GENERIC_SUBJECT_STOPWORDS or vkey in GENERIC_SUBJECT_STOPWORDS:
        return True
    return skey in STOP_ENTITIES or vkey in STOP_ENTITIES


def _doc_ts(doc: dict[str, Any]) -> str:
    for key in ("updatedAt", "fetchedAt", "publishedAt", "timestamp"):
        if val := str(doc.get(key) or "").strip():
            return val
    return ""
