"""Data minimization before persistence. Reports contain counts, never matched values."""
from __future__ import annotations

import re
from bisect import bisect_left
from dataclasses import dataclass, field
from itertools import accumulate
from types import MappingProxyType
from typing import Literal, Mapping

from pydantic import BaseModel, ConfigDict, field_validator

Kind = Literal["cpf", "telefone", "cartao", "email-pessoal"]
KINDS = ("cpf", "telefone", "cartao", "email-pessoal")
PERSONAL_DOMAINS = frozenset({
    "gmail.com", "googlemail.com", "hotmail.com", "hotmail.com.br", "outlook.com",
    "outlook.com.br", "live.com", "msn.com", "yahoo.com", "yahoo.com.br", "icloud.com",
    "me.com", "uol.com.br", "bol.com.br", "terra.com.br",
})


class SanitizerPolicy(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    enabled_kinds: frozenset[Kind] = frozenset(KINDS)
    extra_personal_domains: frozenset[str] = frozenset()
    allowlisted_emails: frozenset[str] = frozenset()
    allowlisted_domains: frozenset[str] = frozenset()
    # raw/ always crosses the typed boundary, even when all kinds are disabled.
    other_path_prefixes: tuple[str, ...] = ()

    @field_validator("extra_personal_domains", "allowlisted_emails", "allowlisted_domains")
    @classmethod
    def normalize(cls, values: frozenset[str]) -> frozenset[str]:
        return frozenset(v.strip().lower() for v in values if v.strip())

    @field_validator("other_path_prefixes")
    @classmethod
    def paths(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        if any(not p or "\\" in p or p.startswith("/") or
               any(part in ("", ".", "..") for part in p.rstrip("/").split("/")) for p in values):
            raise ValueError("Use relative directory prefixes, e.g. wiki/.")
        return tuple(p.rstrip("/") + "/" for p in values)

    def applies_to(self, path: str) -> bool:
        return path.startswith(("raw/", *self.other_path_prefixes))


_SEAL = object()


@dataclass(frozen=True, init=False)
class Sanitized:
    """Only sanitize() constructs this immutable capability; repr never exposes content."""

    text: str = field(repr=False)
    counts: Mapping[str, int]

    def __init__(self, text: str, counts: Mapping[str, int], *, _seal: object = None):
        if _seal is not _SEAL:
            raise TypeError("Use sanitize() to construct Sanitized.")
        object.__setattr__(self, "text", text)
        object.__setattr__(self, "counts", MappingProxyType(dict(counts)))


_CPF = re.compile(r"(?<![\w])(?:[0-9]{3}\.[0-9]{3}\.[0-9]{3}-[0-9]{2}|[0-9]{11})(?![\w])")
_CNPJ = re.compile(r"(?<![\w])(?:[0-9]{2}\.[0-9]{3}\.[0-9]{3}/[0-9]{4}-[0-9]{2}|[0-9]{14})(?![\w])")
_CARD = re.compile(r"(?<![\w])(?<![0-9][ -])(?:[0-9][ -]?){12,18}[0-9](?![\w]|[ -][0-9])")
_PHONE = re.compile(
    r"(?<![\w])(?:\+?55[ .-]?)?(?:\([1-9][0-9]\)|[1-9][0-9])[ .-]?"
    r"(?:9[0-9]{4}|[2-9][0-9]{3})[ .-]?[0-9]{4}(?![\w])")
_EMAIL = re.compile(r"(?<![\w.!#$%&'*+/=?^`{|}~@-])[a-z0-9.!#$%&'*+/=?^_`{|}~-]+@"
                    r"[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?\.[a-z]{2,}(?![\w@-])", re.I)
# Slack message timestamps (ts, thread_ts and the permalinks built from them): 10-digit Unix seconds,
# a dot and 6 digits. The seconds look like a phone number (17 + 9xxxx xxxx) but are not one.
_SLACK_TS = re.compile(r"(?<![\w.])[0-9]{10}\.[0-9]{6}(?![0-9])")
_DDDS = set("11 12 13 14 15 16 17 18 19 21 22 24 27 28 31 32 33 34 35 37 38 "
            "41 42 43 44 45 46 47 48 49 51 53 54 55 61 62 63 64 65 66 67 68 69 "
            "71 73 74 75 77 79 81 82 83 84 85 86 87 88 89 91 92 93 94 95 96 97 98 99".split())


def _digits(value: str) -> str:
    return re.sub(r"[^0-9]", "", value)


def _cpf(value: str) -> bool:
    if len(set(value)) == 1:
        return False
    for n in (9, 10):
        digit = (sum(int(value[i]) * (n + 1 - i) for i in range(n)) * 10) % 11
        if int(value[n]) != digit % 10:
            return False
    return True


def _cnpj(value: str) -> bool:
    if len(set(value)) == 1:
        return False
    for n, weights in ((12, (5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2)),
                       (13, (6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2))):
        rest = sum(int(d) * w for d, w in zip(value[:n], weights)) % 11
        if int(value[n]) != (0 if rest < 2 else 11 - rest):
            return False
    return True


def _luhn(value: str) -> bool:
    digits = [int(d) for d in value]
    return len(set(value)) > 1 and sum(
        (d * 2 - 9 if d >= 5 else d * 2) if i % 2 else d
        for i, d in enumerate(reversed(digits))) % 10 == 0


def sanitize(text: str, policy: SanitizerPolicy | None = None) -> Sanitized:
    policy = policy or SanitizerPolicy()
    counts = dict.fromkeys(KINDS, 0)
    # Preserve CNPJ and entire email spans: numeric local parts are not phone/CPF fields.
    protected = [m.span() for m in _CNPJ.finditer(text)
                 if "/" in m[0] or _cnpj(_digits(m[0]))]
    protected += [m.span() for m in _SLACK_TS.finditer(text)]
    replacements: list[tuple[int, int, str]] = []
    for m in _EMAIL.finditer(text):
        protected.append(m.span())
        email = m[0].lower()
        domain = email.rsplit("@", 1)[1]
        if ("email-pessoal" in policy.enabled_kinds and
                domain in PERSONAL_DOMAINS | policy.extra_personal_domains and
                email not in policy.allowlisted_emails and domain not in policy.allowlisted_domains):
            replacements.append((*m.span(), "email-pessoal"))

    for kind, pattern, valid in (("cpf", _CPF, _cpf), ("cartao", _CARD, _luhn),
                                 ("telefone", _PHONE, None)):
        if kind not in policy.enabled_kinds:
            continue
        # Each regex yields non-overlapping spans. Freeze the previous stages' intervals
        # for binary search rather than scanning every earlier match for every candidate.
        intervals = sorted(protected)
        starts = [a for a, _ in intervals]
        ends = list(accumulate((b for _, b in intervals), max))
        for m in pattern.finditer(text):
            start, end = m.span()
            index = bisect_left(starts, end)
            if index and ends[index - 1] > start:
                continue
            digits = _digits(m[0])
            if kind == "telefone":
                domestic = digits[2:] if len(digits) in (12, 13) and digits.startswith("55") else digits
                accepted = domestic[:2] in _DDDS
            else:
                accepted = valid(digits)
            if accepted:
                protected.append((start, end))
                replacements.append((start, end, kind))

    parts, offset = [], 0
    for start, end, kind in sorted(replacements):
        parts.extend((text[offset:start], f"[{kind}]"))
        counts[kind] += 1
        offset = end
    parts.append(text[offset:])
    return Sanitized("".join(parts), counts, _seal=_SEAL)
