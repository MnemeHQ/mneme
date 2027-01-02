"""Time-boxed owner exceptions applied to ``mneme check`` results.

ADR-035-IE-879 (owner-approved 2026-12-20, expires 2027-02-28): a WARN from
the legacy ``"no X"`` constraint path whose forbidden phrase has two or more
significant terms is reported as an *advisory* instead of a violation, so it
no longer blocks in strict mode. See
``docs/plans/2026-12-20-adr-035-interim-exception-879.md``.

This is a consequence change only, applied after ``check_prompt`` has run.
It changes nothing about what matches: ``check_prompt`` and its other callers
(benchmark, protection reports) are untouched and still return the WARN.

The exception switches itself off at runtime once the expiry date has passed
(UTC), so installed versions resume legacy blocking without a release.
``MNEME_INTERIM_879=off`` restores legacy blocking earlier, per environment.
"""
from __future__ import annotations

import dataclasses
import os
import re
from datetime import date, datetime, timezone
from typing import Callable, Mapping, Optional

from mneme.enforcer import EnforcementResult, Severity, Violation, _rule_terms

INTERIM_879_ID = "ADR-035-IE-879"
# Last day (UTC) on which the exception applies. From 2027-03-01 UTC the
# legacy blocking default returns automatically.
INTERIM_879_EXPIRES = date(2027, 2, 28)
OPT_OUT_ENV_VAR = "MNEME_INTERIM_879"
_OPT_OUT_VALUES = frozenset({"off", "0", "false", "no", "disabled"})

# The same "no X" extraction the enforcer's constraint loop uses.
_NO_X = re.compile(r"^no\s+(.+)$", re.IGNORECASE)


def _utc_today() -> date:
    return datetime.now(timezone.utc).date()


def interim_879_active(
    *,
    today: Optional[date] = None,
    environ: Optional[Mapping[str, str]] = None,
    clock: Optional[Callable[[], date]] = None,
) -> bool:
    """True while the exception applies: not opted out and not expired.

    ``today`` or ``clock`` inject the date for tests; by default the current
    UTC date is read at call time.
    """
    env = os.environ if environ is None else environ
    if env.get(OPT_OUT_ENV_VAR, "").strip().lower() in _OPT_OUT_VALUES:
        return False
    if today is not None:
        current = today
    else:
        current = (clock or _utc_today)()
    return current <= INTERIM_879_EXPIRES


def is_multi_term_no_constraint(text: str) -> bool:
    """True for a ``"no X"`` constraint with two or more significant terms."""
    m = _NO_X.match((text or "").strip())
    if not m:
        return False
    return len(_rule_terms(m.group(1).strip(), min_len=3)) >= 2


def is_multi_term_constraint(v: Violation) -> bool:
    """The exception's predicate: a multi-term ``"no X"`` constraint WARN."""
    if v.kind != "constraint" or v.severity != Severity.WARN:
        return False
    return is_multi_term_no_constraint(v.rule)


def _derive_verdict(violations: list[Violation]) -> Severity:
    # Mirrors check_prompt's aggregate derivation exactly.
    if any(v.severity == Severity.FAIL for v in violations):
        return Severity.FAIL
    if violations:
        return Severity.WARN
    return Severity.PASS


def apply_interim_879(
    result: EnforcementResult,
    *,
    today: Optional[date] = None,
    environ: Optional[Mapping[str, str]] = None,
) -> tuple[EnforcementResult, list[Violation]]:
    """Split covered matches out of ``result`` as advisories.

    Returns ``(result, [])`` unchanged when the exception is inactive or
    nothing is covered. Otherwise returns a copy whose violations exclude the
    covered matches and whose verdict is re-derived from the rest, plus the
    covered matches. Applicability, completeness and subject are untouched,
    and the verdict can only stay the same or fall from WARN to PASS.
    """
    if not interim_879_active(today=today, environ=environ):
        return result, []
    advisories = [v for v in result.violations if is_multi_term_constraint(v)]
    if not advisories:
        return result, []
    remaining = [v for v in result.violations if not is_multi_term_constraint(v)]
    return (
        dataclasses.replace(
            result, verdict=_derive_verdict(remaining), violations=remaining
        ),
        advisories,
    )


def advisory_note(v: Violation) -> str:
    """The human/stderr text that states what the advisory is (ASCII only)."""
    return (
        f"ADVISORY under interim exception {INTERIM_879_ID} "
        f"(expires {INTERIM_879_EXPIRES.isoformat()}): \"no X\" constraint "
        f"'{v.rule}' matched '{v.trigger}'; downgraded from WARN, not blocking. "
        "This is a reported match, not a pass."
    )
