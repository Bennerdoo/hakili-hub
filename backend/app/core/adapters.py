from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import uuid


@dataclass(frozen=True)
class LSKLookupResult:
    admission_no: str
    found: bool
    name: str | None
    firm_name: str | None
    practising_status: str
    recommended_track: str
    simulated: bool = True
    disclaimer: str = "Simulated LSK Roll Lookup — not connected to live LSK API."

    def to_dict(self) -> dict:
        return asdict(self)


class LSKAdapter:
    def lookup(self, admission_no: str | None, name: str | None = None) -> LSKLookupResult:
        raise NotImplementedError


class MockLSKAdapter(LSKAdapter):
    _MOCK_ROLL = {
        "P.105/8821/14": ("James Kamau", "Kamau & Co. Advocates", "active"),
        "P.105/4102/11": ("Grace Wanjiku", "Wanjiku & Associates", "active"),
        "P.105/9910/19": ("Peter Otieno", "Otieno Legal LLP", "inactive"),
    }

    def lookup(self, admission_no: str | None, name: str | None = None) -> LSKLookupResult:
        key = (admission_no or "").strip().upper()
        if key in self._MOCK_ROLL:
            adv_name, firm, status = self._MOCK_ROLL[key]
            return LSKLookupResult(
                admission_no=key,
                found=True,
                name=adv_name,
                firm_name=firm,
                practising_status=status,
                recommended_track="standard_advocate_complaint",
            )
        return LSKLookupResult(
            admission_no=key or "UNKNOWN",
            found=False,
            name=name,
            firm_name=None,
            practising_status="not_on_roll",
            recommended_track="unlicensed_practice_track",
        )


class NotifyAdapter:
    def send_neutral_update(self, channel: str, recipient: str, reference_no: str) -> dict:
        raise NotImplementedError


class MockNotifyAdapter(NotifyAdapter):
    def send_neutral_update(self, channel: str, recipient: str, reference_no: str) -> dict:
        # Neutral notification: contains no sensitive case facts or allegations.
        return {
            "simulated": True,
            "channel": channel,
            "recipient_masked": f"***{recipient[-4:]}" if recipient else "***",
            "message": f"Hakili-hub update: Matter {reference_no} status has been updated. Check the portal with your reference number.",
            "receipt_id": f"SIM-MSG-{uuid.uuid4().hex[:8].upper()}",
            "sent_at": datetime.now(timezone.utc).isoformat(),
        }


class ADTAdapter:
    def submit_referral(self, reference_no: str, bundle_sha256: str) -> dict:
        raise NotImplementedError


class MockADTAdapter(ADTAdapter):
    def submit_referral(self, reference_no: str, bundle_sha256: str) -> dict:
        return {
            "simulated": True,
            "target": "Advocates Disciplinary Tribunal (Simulated)",
            "docket_ref": f"ADT-SIM-{reference_no}",
            "bundle_sha256": bundle_sha256,
            "submitted_at": datetime.now(timezone.utc).isoformat(),
            "disclaimer": "Simulated ADT submission — no live tribunal transmission occurred.",
        }


class IdentityAdapter:
    def verify_citizen(self, national_id: str) -> dict:
        raise NotImplementedError


class MockIdentityAdapter(IdentityAdapter):
    def verify_citizen(self, national_id: str) -> dict:
        return {
            "simulated": True,
            "provider": "eCitizen (Simulated)",
            "verified": bool(national_id and len(national_id.strip()) >= 6),
            "disclaimer": "Simulated eCitizen check — synthetic data only.",
        }


lsk_adapter = MockLSKAdapter()
notify_adapter = MockNotifyAdapter()
adt_adapter = MockADTAdapter()
identity_adapter = MockIdentityAdapter()
