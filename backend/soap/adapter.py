"""SOAP 1.1 adapter for the Starr Health sandbox core system.

The sandbox contract is documented at the service root. Writes are exposed
through an explicit API action; automated ingestion never submits a decision.
"""
from __future__ import annotations

import asyncio
import hashlib
import os
import uuid
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx

SOAP_NS = "http://schemas.xmlsoap.org/soap/envelope/"
CORE_NS = "http://starrhealth.example/core/v1"
NS = {"soap": SOAP_NS, "core": CORE_NS}
ET.register_namespace("soap", SOAP_NS)
ET.register_namespace("core", CORE_NS)


class CoreSOAPError(RuntimeError):
    def __init__(self, message: str, fault_code: str | None = None):
        super().__init__(message)
        self.fault_code = fault_code


class CoreAdapter:
    """Async SOAP adapter with session refresh, transient retries and idempotency."""

    def __init__(self) -> None:
        base = os.getenv("CORE_SOAP_URL", "https://d1zpa9eaxy19y4.cloudfront.net").rstrip("/")
        self.url = base if base.endswith("/core") else base + "/core"
        self.username = os.getenv("CORE_USERNAME", "sandbox")
        self.password = os.getenv("CORE_PASSWORD", "")
        self.session_token: str | None = None
        self.expires_at = datetime.min.replace(tzinfo=timezone.utc)
        self.calls_in_session = 0
        self._lock = asyncio.Lock()

    @staticmethod
    def _soap_xml(operation: str, fields: dict[str, Any]) -> bytes:
        envelope = ET.Element(f"{{{SOAP_NS}}}Envelope")
        body = ET.SubElement(envelope, f"{{{SOAP_NS}}}Body")
        op = ET.SubElement(body, f"{{{CORE_NS}}}{operation}")
        for key, value in fields.items():
            node = ET.SubElement(op, f"{{{CORE_NS}}}{key}")
            node.text = "" if value is None else str(value)
        return ET.tostring(envelope, encoding="utf-8", xml_declaration=True)

    async def _post(self, operation: str, fields: dict[str, Any]) -> dict[str, Any]:
        xml = self._soap_xml(operation, fields)
        action = f'"{CORE_NS}/{operation}"'
        async with httpx.AsyncClient(timeout=httpx.Timeout(30.0, connect=10.0)) as client:
            response = await client.post(
                self.url,
                content=xml,
                headers={"Content-Type": "text/xml; charset=utf-8", "SOAPAction": action},
            )
        try:
            root = ET.fromstring(response.content)
        except ET.ParseError as exc:
            raise CoreSOAPError("SOAP service returned invalid XML") from exc

        fault = root.find(".//soap:Fault", NS)
        if fault is not None:
            code = fault.findtext("faultcode") or fault.findtext("soap:Code/soap:Value", namespaces=NS)
            message = fault.findtext("faultstring") or fault.findtext("soap:Reason/soap:Text", namespaces=NS) or "SOAP fault"
            raise CoreSOAPError(message, code)
        response.raise_for_status()

        result: dict[str, Any] = {}
        for node in root.iter():
            if node is root or len(list(node)):
                continue
            tag = node.tag.rsplit("}", 1)[-1]
            if tag not in {"Envelope", "Body"}:
                result[tag] = node.text or ""
        return result

    async def login(self) -> None:
        async with self._lock:
            data = await self._post("Login", {"Username": self.username, "Password": self.password})
            token = data.get("SessionToken")
            if not token:
                raise CoreSOAPError("Login response did not include SessionToken")
            self.session_token = str(token)
            # Sandbox expires after 5 minutes or 25 calls; refresh conservatively.
            self.expires_at = datetime.now(timezone.utc) + timedelta(minutes=4)
            self.calls_in_session = 0

    async def _ensure_session(self) -> None:
        if (
            not self.session_token
            or datetime.now(timezone.utc) >= self.expires_at
            or self.calls_in_session >= 24
        ):
            await self.login()

    async def call(self, operation: str, fields: dict[str, Any], *, retry_session: bool = True) -> dict[str, Any]:
        await self._ensure_session()
        payload = {"SessionToken": self.session_token, **fields}
        for attempt in range(4):
            try:
                result = await self._post(operation, payload)
                self.calls_in_session += 1
                return result
            except CoreSOAPError as exc:
                code = (exc.fault_code or "").upper()
                message = str(exc).upper()
                if retry_session and ("SESSION_EXPIRED" in code or "SESSION_EXPIRED" in message):
                    self.session_token = None
                    await self._ensure_session()
                    payload["SessionToken"] = self.session_token
                    continue
                if "SYSTEM_BUSY" in code or "SYSTEM_BUSY" in message:
                    if attempt < 3:
                        await asyncio.sleep(2 ** attempt)
                        continue
                raise
            except (httpx.TimeoutException, httpx.TransportError):
                if attempt == 3:
                    raise
                await asyncio.sleep(2 ** attempt)
        raise CoreSOAPError(f"SOAP operation {operation} failed after retries")

    async def get_policy(self, policy_number: str) -> dict[str, Any]:
        return await self.call("GetPolicy", {"PolicyNumber": policy_number})

    async def submit_decision(
        self, claim_id: str, decision: str, payable_amount: float, remarks: str = "",
        request_id: str | None = None,
    ) -> dict[str, Any]:
        decision_map = {"approve": "APPROVE", "partial": "PARTIAL", "reject": "REJECT", "query": "QUERY"}
        normalized = decision_map.get(decision.lower())
        if not normalized:
            raise ValueError("Decision must be approve, partial, reject or query")
        # Stable RequestId prevents duplicate submissions if the caller retries.
        stable_id = request_id or str(uuid.uuid5(uuid.NAMESPACE_URL, f"starr:{claim_id}:{normalized}:{float(payable_amount):.2f}"))
        return await self.call("SubmitClaimDecision", {
            "ClaimId": claim_id,
            "Decision": normalized,
            "PayableAmount": f"{float(payable_amount):.2f}",
            "Remarks": remarks,
            "RequestId": stable_id,
        })

    async def get_claim_status(self, claim_id: str) -> dict[str, Any]:
        return await self.call("GetClaimStatus", {"ClaimId": claim_id})
