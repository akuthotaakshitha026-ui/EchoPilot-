import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import aiohttp
from hindsight_client_api.exceptions import ApiException, UnauthorizedException

import db
import hindsight_service


class HindsightErrorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.database_path = Path(self.temporary_directory.name) / "test.sqlite3"
        db.init_db(self.database_path)

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def run_with_client_error(
        self,
        method_name: str,
        error: Exception,
        operation,
    ) -> tuple[hindsight_service.HindsightServiceError, Mock]:
        client = Mock()
        getattr(client, method_name).side_effect = error
        with (
            patch.dict(
                os.environ,
                {
                    "HINDSIGHT_API_KEY": "test-key-not-for-display",
                    "HINDSIGHT_BASE_URL": "https://unit-test.invalid",
                },
            ),
            patch.object(hindsight_service, "Hindsight", return_value=client),
        ):
            with self.assertRaises(
                hindsight_service.HindsightServiceError
            ) as raised:
                operation()
        client.close.assert_called_once()
        return raised.exception, client

    def test_openapi_authentication_error_is_sanitized(self) -> None:
        error, _ = self.run_with_client_error(
            "recall",
            UnauthorizedException(status=401, reason="credential=test-secret"),
            lambda: hindsight_service.recall_memories("bank-a", "query"),
        )

        message = hindsight_service.user_facing_error_message(error)
        self.assertIn("authentication failed", message)
        self.assertIn("HINDSIGHT_API_KEY", message)
        self.assertNotIn("test-secret", message)
        self.assertNotIn("test-key-not-for-display", message)

    def test_connection_failure_is_friendly_and_does_not_leak_details(self) -> None:
        error, _ = self.run_with_client_error(
            "retain",
            aiohttp.ClientConnectionError(
                "https://private.example/?api_key=connection-secret"
            ),
            lambda: hindsight_service.retain_memory(
                "bank-a", "memory", "context"
            ),
        )

        message = hindsight_service.user_facing_error_message(error)
        self.assertIn("could not connect", message)
        self.assertNotIn("connection-secret", message)
        self.assertNotIn("private.example", message)

    def test_retain_timeout_is_not_retried_and_warns_of_ambiguous_success(self) -> None:
        error, client = self.run_with_client_error(
            "retain",
            aiohttp.ServerTimeoutError("request detail with timeout-secret"),
            lambda: hindsight_service.retain_memory(
                "bank-a", "memory", "context"
            ),
        )

        message = hindsight_service.user_facing_error_message(error)
        self.assertEqual(client.retain.call_count, 1)
        self.assertIn("may already have stored", message)
        self.assertIn("did not retry", message)
        self.assertIn("Memory Center", message)
        self.assertNotIn("timeout-secret", message)

    def test_capacity_errors_are_reported_without_response_details(self) -> None:
        for status in (429, 503):
            with self.subTest(status=status):
                error, _ = self.run_with_client_error(
                    "reflect",
                    ApiException(status=status, reason="private capacity detail"),
                    lambda: hindsight_service.reflect_on_memories(
                        "bank-a", "query", "context"
                    ),
                )

                message = hindsight_service.user_facing_error_message(error)
                self.assertIn("at capacity", message)
                self.assertNotIn("private capacity detail", message)

    def test_aiohttp_bank_creation_auth_failure_is_friendly(self) -> None:
        error, _ = self.run_with_client_error(
            "create_bank",
            aiohttp.ClientResponseError(
                None,
                (),
                status=403,
                message="authorization detail with bank-secret",
            ),
            lambda: hindsight_service.create_client_bank(
                "bank-new", "New Client", "Brand background"
            ),
        )

        message = hindsight_service.user_facing_error_message(error)
        self.assertIn("authentication failed", message)
        self.assertNotIn("bank-secret", message)

    def test_failed_hindsight_calls_leave_existing_client_and_campaign_data(self) -> None:
        db.add_client(
            client_id="existing-client",
            bank_id="existing-bank",
            name="Existing Client",
            industry="Retail",
            description="Existing profile",
            brand_voice="Warm",
            target_audience="Local customers",
            marketing_goals="Increase awareness",
            database_path=self.database_path,
        )
        db.add_campaign(
            client_id="existing-client",
            name="Existing campaign",
            channel="Instagram",
            objective="Increase reach",
            content_summary="Short videos",
            performance_observations="Saved frequently",
            campaign_date="2026-06-01",
            database_path=self.database_path,
        )
        clients_before = db.list_clients(self.database_path)
        campaigns_before = db.list_campaigns(
            "existing-client", self.database_path
        )

        self.run_with_client_error(
            "create_bank",
            aiohttp.ClientResponseError(None, (), status=401, message="secret"),
            lambda: hindsight_service.create_client_bank(
                "bank-new", "New Client", "Brand background"
            ),
        )
        self.run_with_client_error(
            "retain",
            aiohttp.ServerTimeoutError("secret"),
            lambda: hindsight_service.retain_memory(
                "existing-bank", "memory", "context"
            ),
        )

        self.assertEqual(db.list_clients(self.database_path), clients_before)
        self.assertEqual(
            db.list_campaigns("existing-client", self.database_path),
            campaigns_before,
        )
        self.assertEqual(campaigns_before[0]["memory_synced"], 0)


if __name__ == "__main__":
    unittest.main()
