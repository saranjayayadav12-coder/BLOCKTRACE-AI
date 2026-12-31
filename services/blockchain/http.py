"""Safe async HTTP helper for external blockchain providers.

Security invariants:
- Enforces HTTPS scheme and blocks loopback/link-local/metadata IP literals to prevent SSRF.
- Enforces explicit per-request timeout, bounded response size, and bounded retries.
- Never includes query strings or URL path secrets (e.g., Alchemy /v2/<key>) in logs or errors.
"""

import asyncio
import ipaddress
import random
from typing import Any
from urllib.parse import urlparse

import httpx

from services.blockchain.errors import (
    ProviderInvalidResponseError,
    ProviderRateLimitError,
    ProviderTimeoutError,
    ProviderUnavailableError,
    ResourceNotFoundError,
)

_TRANSIENT_STATUS_CODES = frozenset({429, 502, 503, 504})


def validate_provider_base_url(url: str, *, provider: str) -> str:
    """Validate that a configured provider base URL uses HTTPS and non-private hosts."""
    cleaned = url.strip().rstrip("/")
    parsed = urlparse(cleaned)
    if parsed.scheme != "https" or not parsed.hostname:
        raise ProviderUnavailableError(
            f"{provider} base URL must use https:// with a valid hostname.",
            provider=provider,
        )
    hostname = parsed.hostname.lower()
    if hostname in {"localhost", "metadata.google.internal"}:
        raise ProviderUnavailableError(
            f"{provider} base URL host is not permitted.",
            provider=provider,
        )
    try:
        ip = ipaddress.ip_address(hostname)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
            raise ProviderUnavailableError(
                f"{provider} base URL IP address is not permitted.",
                provider=provider,
            )
    except ValueError:
        # Hostname is a DNS name rather than a literal IP address.
        pass
    return cleaned


async def _read_bounded_bytes(response: httpx.Response, max_bytes: int, provider: str) -> bytes:
    content_length = response.headers.get("content-length")
    if content_length:
        try:
            if int(content_length) > max_bytes:
                raise ProviderInvalidResponseError(
                    f"{provider} response exceeded maximum allowed size ({max_bytes} bytes).",
                    provider=provider,
                )
        except ValueError:
            pass
    chunks: list[bytes] = []
    total = 0
    async for chunk in response.aiter_bytes():
        total += len(chunk)
        if total > max_bytes:
            raise ProviderInvalidResponseError(
                f"{provider} response exceeded maximum allowed size ({max_bytes} bytes).",
                provider=provider,
            )
        chunks.append(chunk)
    return b"".join(chunks)


async def request_with_retry(
    method: str,
    url: str,
    *,
    provider: str,
    timeout_seconds: float = 10.0,
    max_retries: int = 2,
    max_response_bytes: int = 2_097_152,
    json_body: dict[str, Any] | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> bytes:
    """Execute a bounded, retrying HTTPS request without leaking secret URL components."""
    timeout = httpx.Timeout(timeout_seconds, connect=min(timeout_seconds, 5.0))
    last_error: Exception | None = None

    async with httpx.AsyncClient(
        timeout=timeout,
        follow_redirects=False,
        transport=transport,
    ) as client:
        for attempt in range(max_retries + 1):
            try:
                async with client.stream(method, url, json=json_body) as response:
                    status = response.status_code
                    if status == 404:
                        raise ResourceNotFoundError(
                            f"Requested resource was not found on {provider}.",
                            provider=provider,
                        )
                    if status == 429:
                        last_error = ProviderRateLimitError(
                            f"{provider} rate limit exceeded (HTTP 429).",
                            provider=provider,
                        )
                        if attempt < max_retries:
                            retry_after = response.headers.get("retry-after")
                            delay = _compute_backoff(attempt, retry_after)
                            await asyncio.sleep(delay)
                            continue
                        raise last_error
                    if status in {401, 403}:
                        raise ProviderUnavailableError(
                            f"{provider} rejected authentication (HTTP {status}).",
                            provider=provider,
                        )
                    if status in _TRANSIENT_STATUS_CODES:
                        last_error = ProviderUnavailableError(
                            f"{provider} temporarily unavailable (HTTP {status}).",
                            provider=provider,
                        )
                        if attempt < max_retries:
                            await asyncio.sleep(_compute_backoff(attempt, None))
                            continue
                        raise last_error
                    if status >= 400:
                        raise ProviderUnavailableError(
                            f"{provider} returned unexpected status (HTTP {status}).",
                            provider=provider,
                        )
                    return await _read_bounded_bytes(response, max_response_bytes, provider)
            except (
                ResourceNotFoundError,
                ProviderRateLimitError,
                ProviderInvalidResponseError,
                ProviderUnavailableError,
            ):
                raise
            except httpx.TimeoutException as exc:
                last_error = ProviderTimeoutError(
                    f"{provider} request timed out after {timeout_seconds}s.",
                    provider=provider,
                )
                if attempt < max_retries:
                    await asyncio.sleep(_compute_backoff(attempt, None))
                    continue
                raise last_error from exc
            except httpx.RequestError as exc:
                last_error = ProviderUnavailableError(
                    f"{provider} network error ({type(exc).__name__}).",
                    provider=provider,
                )
                if attempt < max_retries:
                    await asyncio.sleep(_compute_backoff(attempt, None))
                    continue
                raise last_error from exc

    raise last_error or ProviderUnavailableError(
        f"{provider} request failed after retries.",
        provider=provider,
    )


def _compute_backoff(attempt: int, retry_after: str | None) -> float:
    if retry_after:
        try:
            parsed = float(retry_after)
            if 0 < parsed <= 10.0:
                return parsed
        except ValueError:
            pass
    base = 0.25 * float(2**attempt)
    jitter = float(random.uniform(0.0, 0.15))  # noqa: S311
    return min(base + jitter, 2.5)
