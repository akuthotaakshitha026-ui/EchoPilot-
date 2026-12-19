import asyncio
import os
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass

import aiohttp
from dotenv import load_dotenv
from hindsight_client import Hindsight
from hindsight_client_api.exceptions import OpenApiException
from urllib3.exceptions import (
    HTTPError as UrllibHTTPError,
    TimeoutError as UrllibTimeoutError,
)

from creative_strategy import (
    CREATIVE_RESPONSE_SCHEMA,
    CreativeConcept,
    parse_creative_output,
)


@dataclass(frozen=True)
class RecalledMemory:
    memory_type: str
    text: str


class HindsightServiceError(Exception):
    def __init__(self, user_message: str, operation: str) -> None:
        super().__init__(user_message)
        self.user_message = user_message
        self.operation = operation


_HINDSIGHT_API_EXCEPTIONS = (
    aiohttp.ClientError,
    asyncio.TimeoutError,
    TimeoutError,
    OpenApiException,
    UrllibHTTPError,
)


def _status_code(exc: Exception) -> int | None:
    for attribute in ("status", "status_code"):
        status = getattr(exc, attribute, None)
        if isinstance(status, int):
            return status
    return None


def _safe_error_message(exc: Exception, operation: str) -> str:
    status = _status_code(exc)
    if status in (401, 403):
        return (
            "Hindsight authentication failed. Check the HINDSIGHT_API_KEY "
            "setting in your local environment."
        )
    if status in (429, 503):
        if operation in ("recall", "reflect"):
            return (
                "Hindsight remained at capacity after its allowed retries. "
                "Please try again shortly."
            )
        if operation == "retain":
            return (
                "Hindsight is temporarily at capacity. Memory retention was not "
                "automatically retried; please try again later."
            )
        return "Hindsight is temporarily at capacity. Please try again later."
    if isinstance(
        exc,
        (
            aiohttp.ServerTimeoutError,
            asyncio.TimeoutError,
            TimeoutError,
            UrllibTimeoutError,
        ),
    ):
        if operation == "retain":
            return (
                "The memory request timed out, so Hindsight may already have stored "
                "it. EchoPilot did not retry it. Check this client's Memory Center "
                "before manually retrying to avoid a duplicate."
            )
        if operation == "create_bank":
            return (
                "Memory-bank creation timed out, so the bank may already exist. "
                "Verify it in Hindsight before submitting the client again."
            )
        return "The Hindsight request timed out. Please try again."
    if isinstance(exc, (aiohttp.ClientConnectionError, ConnectionError)):
        return (
            "EchoPilot could not connect to Hindsight Cloud. Check your internet "
            "connection and try again."
        )
    if isinstance(exc, aiohttp.ClientError):
        return "Hindsight Cloud could not complete the network request. Please try again."
    if isinstance(exc, (OpenApiException, UrllibHTTPError)):
        if status is not None and status >= 500:
            return "Hindsight Cloud is temporarily unavailable. Please try again later."
        return "Hindsight Cloud could not complete the request. Please try again."
    return "An unexpected Hindsight error occurred. Please try again."


def user_facing_error_message(exc: Exception) -> str:
    if isinstance(exc, HindsightServiceError):
        return exc.user_message
    return _safe_error_message(exc, "request")


@contextmanager
def hindsight_client() -> Generator[Hindsight, None, None]:
    load_dotenv()
    api_key = os.getenv("HINDSIGHT_API_KEY")
    if not api_key:
        raise HindsightServiceError(
            "HINDSIGHT_API_KEY is not configured. Add it to your local "
            "environment before using Hindsight.",
            "configuration",
        )
    base_url = os.getenv("HINDSIGHT_BASE_URL", "https://api.hindsight.ai")
    client = Hindsight(base_url=base_url, api_key=api_key)
    try:
        yield client
    finally:
        client.close()


@contextmanager
def _hindsight_operation(operation: str) -> Generator[Hindsight, None, None]:
    try:
        with hindsight_client() as client:
            yield client
    except HindsightServiceError:
        raise
    except _HINDSIGHT_API_EXCEPTIONS as exc:
        raise HindsightServiceError(
            _safe_error_message(exc, operation), operation
        ) from None


def create_client_bank(bank_id: str, client_name: str, background: str) -> None:
    with _hindsight_operation("create_bank") as client:
        client.create_bank(
            bank_id=bank_id,
            name=f"EchoPilot - {client_name}",
            background=background,
            mission=(
                "Remember this client's brand, audience, campaign results, "
                "preferences, and marketer feedback. Keep recommendations "
                "grounded in this client's history."
            ),
        )


def retain_memory(bank_id: str, content: str, context: str) -> None:
    with _hindsight_operation("retain") as client:
        client.retain(bank_id=bank_id, content=content, context=context)


def recall_memories(bank_id: str, query: str) -> list[RecalledMemory]:
    with _hindsight_operation("recall") as client:
        result = client.recall(bank_id=bank_id, query=query, max_tokens=4096)
    return [
        RecalledMemory(memory_type=memory.type, text=memory.text)
        for memory in result.results
    ]


def reflect_on_memories(
    bank_id: str, query: str, context: str
) -> str:
    with _hindsight_operation("reflect") as client:
        result = client.reflect(
            bank_id=bank_id,
            query=query,
            context=context,
            budget="mid",
        )
    if not result.text.strip():
        raise RuntimeError("Hindsight reflect returned an empty recommendation.")
    return result.text


def reflect_creative_concepts(
    bank_id: str, query: str, context: str
) -> list[CreativeConcept]:
    with _hindsight_operation("reflect") as client:
        result = client.reflect(
            bank_id=bank_id,
            query=query,
            context=context,
            budget="mid",
            max_tokens=3000,
            response_schema=CREATIVE_RESPONSE_SCHEMA,
        )
    if result.structured_output is None:
        detail = result.structured_output_error or "No structured output was returned."
        raise RuntimeError(f"Hindsight could not structure the creative concepts: {detail}")
    try:
        return parse_creative_output(result.structured_output)
    except ValueError as exc:
        raise RuntimeError(f"Hindsight returned invalid creative concepts: {exc}") from exc
