"""Jev (TypeSafe AI "System One" model) client adapter.

IMPORTANT - UNVERIFIED INTERFACE. As of 2026-11-28 this repo could not
reach console.typesafe.ai from the build environment, and public docs
are third-party (Vercel AI Gateway lists the model as `typesafe-ai/jev`;
a glossary entry mentions a `systemone` route and `jev-latest`). The HTTP
request/response shape below is an ASSUMPTION isolated in `_to_request`
and `_from_response`. Verify against the official docs before going live
and fix only those two functions.

Contract with the rest of the system: `decide(snapshot, spec) -> Decision`
and it NEVER raises - on any error/timeout it returns FAIL_CLOSED, which
the policy maps to "no trade".
"""
from __future__ import annotations

import os
import time
from typing import Callable, Dict, Optional, Protocol

from .schema import FAIL_CLOSED, Decision, SchemaError, parse_decision
from .state_engine import to_prompt


class DecisionModel(Protocol):
    def decide(self, snapshot: dict, spec: dict) -> Decision: ...


class JevHTTPClient:
    def __init__(self, base_url: Optional[str] = None,
                 api_key: Optional[str] = None,
                 model: str = "jev-latest", timeout_s: float = 0.5,
                 session=None):
        self.base_url = base_url or os.environ.get("JEV_BASE_URL", "")
        self.api_key = api_key or os.environ.get("JEV_API_KEY", "")
        self.model = model
        self.timeout_s = timeout_s
        if session is None:
            import requests
            session = requests.Session()
        self.session = session

    # --- assumption boundary -------------------------------------------
    def _to_request(self, snapshot: dict, spec: dict) -> dict:
        return {
            "model": self.model,
            "input": to_prompt(snapshot),
            "instructions": spec.get("instructions", ""),
            "fields": spec["fields"],
        }

    @staticmethod
    def _from_response(body: dict) -> Dict:
        # Normalize to {field: {"value": v, "p": prob}}
        out = body.get("outputs", body)
        return {k: {"value": v["value"], "p": v.get("probability", v.get("p"))}
                for k, v in out.items()}
    # -------------------------------------------------------------------

    def decide(self, snapshot: dict, spec: dict) -> Decision:
        if not self.base_url or not self.api_key:
            return FAIL_CLOSED
        t0 = time.perf_counter()
        try:
            r = self.session.post(
                self.base_url, json=self._to_request(snapshot, spec),
                headers={"Authorization": f"Bearer {self.api_key}"},
                timeout=self.timeout_s)
            r.raise_for_status()
            raw = self._from_response(r.json())
            return parse_decision(raw, spec.get("version", "?"),
                                  (time.perf_counter() - t0) * 1e3)
        except (SchemaError, Exception):  # noqa: BLE001 - fail closed on anything
            return FAIL_CLOSED


class ScriptedModel:
    """Deterministic stand-in for tests, backtests and paper runs."""

    def __init__(self, fn: Callable[[dict], Dict]):
        self.fn = fn

    def decide(self, snapshot: dict, spec: dict) -> Decision:
        try:
            return parse_decision(self.fn(snapshot), spec.get("version", "?"))
        except Exception:  # noqa: BLE001
            return FAIL_CLOSED
