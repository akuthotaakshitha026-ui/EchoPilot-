import os
import uuid

from dotenv import load_dotenv
from hindsight_client import Hindsight


def main() -> None:
    load_dotenv()
    api_key = os.getenv("HINDSIGHT_API_KEY")
    if not api_key:
        raise SystemExit(
            "HINDSIGHT_API_KEY is missing. Add it to the project .env file."
        )

    base_url = os.getenv("HINDSIGHT_BASE_URL", "https://api.hindsight.ai")
    bank_id = f"echopilot-test-{uuid.uuid4().hex[:12]}"
    memory_text = (
        "EchoPilot test campaign: Northstar Coffee's short behind-the-scenes "
        "Instagram Reels about its roasting process performed well."
    )

    client = Hindsight(base_url=base_url, api_key=api_key)
    try:
        bank = client.create_bank(
            bank_id=bank_id,
            name="EchoPilot Connection Test",
            background=(
                "Temporary test bank for verifying EchoPilot's Hindsight connection."
            ),
        )
        print(f"Created test memory bank: {bank.bank_id}")

        client.retain(
            bank_id=bank_id,
            content=memory_text,
            context="EchoPilot Hindsight connection test",
        )
        print("Retain: completed")

        recalled = client.recall(
            bank_id=bank_id,
            query="What Northstar Coffee Instagram content performed well?",
        )
        if not recalled.results:
            raise RuntimeError(
                "Recall returned no memories. The retained memory may still be "
                "processing; rerun the test shortly."
            )
        print(f"Recall: returned {len(recalled.results)} memory/memories")

        reflected = client.reflect(
            bank_id=bank_id,
            query=(
                "Based on the Northstar Coffee campaign memory, what type of "
                "Instagram content should the brand consider making again?"
            ),
        )
        if not reflected.text.strip():
            raise RuntimeError("Reflect completed but returned an empty answer.")
        print("Reflect: returned an answer")
        print("Hindsight Cloud connection test passed.")
    finally:
        client.close()


if __name__ == "__main__":
    main()
