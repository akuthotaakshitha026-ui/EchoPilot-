import tempfile
import unittest
from pathlib import Path

import db


class DatabaseTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database_path = Path(self.temp_dir.name) / "test.sqlite3"
        db.init_db(self.database_path)

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def add_test_client(self, client_id: str, bank_id: str, name: str) -> None:
        db.add_client(
            client_id=client_id,
            bank_id=bank_id,
            name=name,
            industry="Food",
            description="A local food brand.",
            brand_voice="Warm and direct.",
            target_audience="Local families.",
            marketing_goals="Increase repeat visits.",
            database_path=self.database_path,
        )

    def test_clients_keep_distinct_bank_ids_and_campaign_histories(self) -> None:
        self.add_test_client("client-a", "bank-a", "Northstar Coffee")
        self.add_test_client("client-b", "bank-b", "Harbor Bakery")

        db.add_campaign(
            client_id="client-a",
            name="Roasting stories",
            channel="Instagram",
            objective="Increase reach",
            content_summary="Behind-the-scenes short videos.",
            performance_observations="Saved frequently.",
            campaign_date="2026-06-01",
            database_path=self.database_path,
        )
        campaigns = db.list_campaigns("client-a", self.database_path)

        clients = db.list_clients(self.database_path)
        self.assertEqual(
            {client["id"]: client["bank_id"] for client in clients},
            {"client-a": "bank-a", "client-b": "bank-b"},
        )
        self.assertTrue(
            all(client["profile_memory_synced"] == 0 for client in clients)
        )
        self.assertEqual([campaign["name"] for campaign in campaigns], ["Roasting stories"])
        self.assertEqual(db.list_campaigns("client-b", self.database_path), [])

        db.mark_client_profile_synced("client-a", self.database_path)
        db.mark_campaign_synced(campaigns[0]["id"], self.database_path)
        self.assertEqual(db.get_client("client-a", self.database_path)["profile_memory_synced"], 1)
        self.assertEqual(db.list_campaigns("client-a", self.database_path)[0]["memory_synced"], 1)

    def test_feedback_and_sync_status_are_persisted(self) -> None:
        self.add_test_client("client-a", "bank-a", "Northstar Coffee")
        recommendation_id = db.add_recommendation(
            client_id="client-a",
            brief="Promote a seasonal blend.",
            response="Share a short tasting series.",
            recalled_memories="[]",
            database_path=self.database_path,
        )
        feedback_id = db.add_feedback(
            client_id="client-a",
            recommendation_id=recommendation_id,
            rating="Useful",
            comments="Keep the videos concise.",
            database_path=self.database_path,
        )

        feedback = db.list_feedback("client-a", database_path=self.database_path)
        self.assertEqual(feedback[0]["comments"], "Keep the videos concise.")
        self.assertEqual(feedback[0]["memory_synced"], 0)

        db.mark_feedback_synced(feedback_id, self.database_path)
        feedback = db.list_feedback("client-a", database_path=self.database_path)
        self.assertEqual(feedback[0]["memory_synced"], 1)

    def test_init_migrates_legacy_clients_without_losing_data(self) -> None:
        with db._connect(self.database_path) as connection:
            connection.execute("DROP TABLE clients")
            connection.execute("DROP TABLE recommendations")
            connection.execute(
                """
                CREATE TABLE clients (
                    id TEXT PRIMARY KEY,
                    bank_id TEXT NOT NULL UNIQUE,
                    name TEXT NOT NULL,
                    industry TEXT NOT NULL,
                    description TEXT NOT NULL,
                    brand_voice TEXT NOT NULL,
                    target_audience TEXT NOT NULL,
                    marketing_goals TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            connection.execute(
                """
                CREATE TABLE recommendations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    client_id TEXT NOT NULL REFERENCES clients(id),
                    brief TEXT NOT NULL,
                    response TEXT NOT NULL,
                    recalled_memories TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            connection.execute(
                """
                INSERT INTO clients (
                    id, bank_id, name, industry, description, brand_voice,
                    target_audience, marketing_goals
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    "existing-client",
                    "existing-bank",
                    "Existing Brand",
                    "Retail",
                    "Existing description",
                    "Friendly",
                    "Local customers",
                    "Increase awareness",
                ),
            )
            connection.execute(
                """
                INSERT INTO recommendations (
                    client_id, brief, response, recalled_memories
                ) VALUES (?, ?, ?, ?)
                """,
                ("existing-client", "Old brief", "Old response", "[]"),
            )

        db.init_db(self.database_path)

        existing_client = db.get_client("existing-client", self.database_path)
        self.assertIsNotNone(existing_client)
        self.assertEqual(existing_client["name"], "Existing Brand")
        self.assertEqual(existing_client["profile_memory_synced"], 0)
        legacy_recommendation = db.list_recommendations(
            "existing-client", self.database_path
        )[0]
        self.assertEqual(legacy_recommendation["kind"], "strategy")
        self.add_test_client("new-client", "new-bank", "New Brand")
        self.assertEqual(
            {client["id"] for client in db.list_clients(self.database_path)},
            {"existing-client", "new-client"},
        )
        creative_id = db.add_recommendation(
            client_id="new-client",
            kind="creative",
            brief="Create a seasonal campaign.",
            response='{"concepts": []}',
            recalled_memories="[]",
            database_path=self.database_path,
        )
        self.assertEqual(
            db.list_recommendations(
                "new-client", self.database_path, kind="creative"
            )[0]["id"],
            creative_id,
        )


if __name__ == "__main__":
    unittest.main()
