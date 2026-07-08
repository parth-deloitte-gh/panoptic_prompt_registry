"""[S9] Cloud IAM Credentials API Wrapper.

Provides short-lived, least-privilege credential brokering
for agent-to-service authentication.
"""

import os
import logging
from typing import Any
from datetime import timedelta

logger = logging.getLogger(__name__)


class IAMBroker:
    """Brokers short-lived IAM credentials for agent service calls."""

    DEFAULT_LIFETIME = timedelta(hours=1)

    def __init__(self, project_id: str | None = None):
        self.project_id = project_id or os.environ.get("GCP_PROJECT_ID")
        self._client = None

    @property
    def client(self):
        """Lazy-initialize IAM Credentials client."""
        if self._client is None:
            from google.cloud import iam_credentials_v1
            self._client = iam_credentials_v1.IAMCredentialsClient()
        return self._client

    def generate_access_token(
        self,
        service_account: str,
        scopes: list[str],
        lifetime: timedelta | None = None,
    ) -> dict[str, Any]:
        """Generate a short-lived access token for a service account."""
        sa_name = f"projects/-/serviceAccounts/{service_account}"
        lifetime_seconds = int((lifetime or self.DEFAULT_LIFETIME).total_seconds())

        try:
            response = self.client.generate_access_token(
                request={
                    "name": sa_name,
                    "scope": scopes,
                    "lifetime": {"seconds": lifetime_seconds},
                }
            )
            return {
                "access_token": response.access_token,
                "expire_time": response.expire_time.isoformat(),
            }
        except Exception as e:
            logger.error("Failed to generate access token: %s", e)
            raise

    def generate_id_token(
        self,
        service_account: str,
        audience: str,
    ) -> str:
        """Generate an ID token for service-to-service auth."""
        sa_name = f"projects/-/serviceAccounts/{service_account}"

        try:
            response = self.client.generate_id_token(
                request={
                    "name": sa_name,
                    "audience": audience,
                    "include_email": True,
                }
            )
            return response.token
        except Exception as e:
            logger.error("Failed to generate ID token: %s", e)
            raise

    def sign_blob(self, service_account: str, payload: bytes) -> dict[str, Any]:
        """Sign a blob using a service account's key."""
        sa_name = f"projects/-/serviceAccounts/{service_account}"

        try:
            response = self.client.sign_blob(
                request={"name": sa_name, "payload": payload}
            )
            return {
                "signed_blob": response.signed_blob,
                "key_id": response.key_id,
            }
        except Exception as e:
            logger.error("Failed to sign blob: %s", e)
            raise
