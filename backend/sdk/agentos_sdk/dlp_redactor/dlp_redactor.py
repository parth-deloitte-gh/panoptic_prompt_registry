"""Cloud DLP PII screening client for AgentOS."""

import os
import logging
from typing import Sequence

logger = logging.getLogger(__name__)

# Default info types to redact
DEFAULT_INFO_TYPES = [
    "PERSON_NAME",
    "EMAIL_ADDRESS",
    "PHONE_NUMBER",
    "CREDIT_CARD_NUMBER",
    "US_SOCIAL_SECURITY_NUMBER",
    "STREET_ADDRESS",
]


class DLPRedactor:
    """Client wrapper for Google Cloud DLP PII redaction."""

    def __init__(
        self,
        project_id: str | None = None,
        info_types: Sequence[str] | None = None,
    ):
        self.project_id = project_id or os.environ.get("GCP_PROJECT_ID")
        self.info_types = list(info_types or DEFAULT_INFO_TYPES)
        self._client = None

    @property
    def client(self):
        """Lazy-initialize DLP client."""
        if self._client is None:
            from google.cloud import dlp_v2
            self._client = dlp_v2.DlpServiceClient()
        return self._client

    def redact(self, text: str) -> str:
        """Redact PII from text using Cloud DLP."""
        if not text:
            return text

        parent = f"projects/{self.project_id}"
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
        item = {"value": text}

        try:
            response = self.client.deidentify_content(
                request={
                    "parent": parent,
                    "deidentify_config": deidentify_config,
                    "inspect_config": inspect_config,
                    "item": item,
                }
            )
            return response.item.value
        except Exception as e:
            logger.error("DLP redaction failed: %s", e)
            # Fail-closed: return redacted placeholder on error
            return "[REDACTION_FAILED - CONTENT BLOCKED]"
