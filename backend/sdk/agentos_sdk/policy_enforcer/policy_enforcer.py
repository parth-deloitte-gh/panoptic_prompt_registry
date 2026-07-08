"""[S4] Cloud DLP & Model Armor Wrapper.

Enforces data loss prevention policies and model armor guardrails
on agent inputs and outputs.
"""

import os
import logging
from typing import Any, Sequence

logger = logging.getLogger(__name__)

DEFAULT_INFO_TYPES = [
    "PERSON_NAME",
    "EMAIL_ADDRESS",
    "PHONE_NUMBER",
    "CREDIT_CARD_NUMBER",
    "US_SOCIAL_SECURITY_NUMBER",
    "STREET_ADDRESS",
]


class PolicyEnforcer:
    """Enforces DLP redaction and Model Armor guardrails."""

    def __init__(
        self,
        project_id: str | None = None,
        location: str = "us-central1",
        info_types: Sequence[str] | None = None,
    ):
        self.project_id = project_id or os.environ.get("GCP_PROJECT_ID")
        self.location = location
        self.info_types = list(info_types or DEFAULT_INFO_TYPES)
        self._dlp_client = None
        self._armor_client = None

    @property
    def dlp_client(self):
        """Lazy-initialize Cloud DLP client."""
        if self._dlp_client is None:
            from google.cloud import dlp_v2
            self._dlp_client = dlp_v2.DlpServiceClient()
        return self._dlp_client

    def redact_pii(self, text: str) -> str:
        """Redact PII from text using Cloud DLP."""
        if not text:
            return text

        parent = f"projects/{self.project_id}/locations/{self.location}"
        inspect_config = {
            "info_types": [{"name": t} for t in self.info_types],
            "min_likelihood": "LIKELY",
        }
        deidentify_config = {
            "info_type_transformations": {
                "transformations": [
                    {
                        "primitive_transformation": {
                            "replace_config": {
                                "new_value": {"string_value": "[REDACTED]"}
                            }
                        }
                    }
                ]
            }
        }

        try:
            response = self.dlp_client.deidentify_content(
                request={
                    "parent": parent,
                    "deidentify_config": deidentify_config,
                    "inspect_config": inspect_config,
                    "item": {"value": text},
                }
            )
            return response.item.value
        except Exception as e:
            logger.error("DLP redaction failed: %s", e)
            return "[REDACTION_FAILED - CONTENT BLOCKED]"

    def check_model_armor(self, prompt: str) -> dict[str, Any]:
        """Evaluate prompt against Model Armor policies.

        Returns a verdict dict with 'allowed' bool and 'violations' list.
        """
        # TODO: Integrate Model Armor API when GA
        logger.info("Model Armor check for prompt (len=%d)", len(prompt))
        return {"allowed": True, "violations": []}

    def enforce(self, text: str, direction: str = "input") -> str:
        """Full enforcement pipeline: DLP + Model Armor."""
        # Step 1: Model Armor check
        verdict = self.check_model_armor(text)
        if not verdict["allowed"]:
            raise PolicyViolationError(
                f"Model Armor blocked {direction}: {verdict['violations']}"
            )

        # Step 2: PII redaction
        return self.redact_pii(text)


class PolicyViolationError(Exception):
    """Raised when content violates enforcement policies."""
    pass
