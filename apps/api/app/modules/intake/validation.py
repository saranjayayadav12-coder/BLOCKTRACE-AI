"""Network-specific cryptocurrency identifier & evidence file validation.

IMPORTANT:
- Format validation NEVER proves a wallet belongs to an exchange or that a
  transaction exists on-chain.
- Original reported strings are always preserved verbatim.
"""

import re
from pathlib import PurePath

from apps.api.app.core.provenance import CHAIN_MODELS, ChainModel, ChainNetwork
from apps.api.app.modules.intake.lifecycle import IdentifierVerificationStatus

_EVM_ADDRESS_RE = re.compile(r"^0x[0-9a-fA-F]{40}$")
_EVM_TX_HASH_RE = re.compile(r"^0x[0-9a-fA-F]{64}$")
_BTC_BASE58_RE = re.compile(r"^[13][a-km-zA-HJ-NP-Z1-9]{25,34}$")
_BTC_BECH32_RE = re.compile(r"^bc1[qpzry9x8gf2tvdw0s3jn54khce6mua7l]{11,71}$", re.IGNORECASE)
_BTC_TX_HASH_RE = re.compile(r"^[0-9a-fA-F]{64}$")

# Explicitly disallow HTML, SVG, JS, and executables.
ALLOWED_EVIDENCE_EXTENSIONS: dict[str, set[str]] = {
    ".png": {"image/png"},
    ".jpg": {"image/jpeg"},
    ".jpeg": {"image/jpeg"},
    ".pdf": {"application/pdf"},
    ".txt": {"text/plain"},
    ".csv": {"text/csv", "text/plain"},
    ".json": {"application/json", "text/plain"},
    ".eml": {"message/rfc822", "text/plain"},
}

MAX_EVIDENCE_BYTES_DEFAULT = 10 * 1024 * 1024  # 10 MiB


def validate_wallet_address(
    network: ChainNetwork,
    reported_address: str,
) -> tuple[str | None, IdentifierVerificationStatus]:
    """Validate address format for its declared chain model.

    Returns `(normalized_address, status)` while caller preserves `reported_address` verbatim.
    """
    cleaned = reported_address.strip()
    model = CHAIN_MODELS[network]

    if model == ChainModel.EVM_ACCOUNT:
        if _EVM_ADDRESS_RE.match(cleaned):
            return cleaned.lower(), IdentifierVerificationStatus.FORMAT_VALID
        return None, IdentifierVerificationStatus.FORMAT_INVALID

    if model == ChainModel.BITCOIN_UTXO:
        if _BTC_BASE58_RE.match(cleaned):
            return cleaned, IdentifierVerificationStatus.FORMAT_VALID
        if _BTC_BECH32_RE.match(cleaned):
            return cleaned.lower(), IdentifierVerificationStatus.FORMAT_VALID
        return None, IdentifierVerificationStatus.FORMAT_INVALID

    return None, IdentifierVerificationStatus.FORMAT_INVALID


def validate_transaction_hash(
    network: ChainNetwork,
    reported_hash: str,
) -> tuple[str | None, IdentifierVerificationStatus]:
    """Validate transaction hash format for its declared chain model."""
    cleaned = reported_hash.strip()
    model = CHAIN_MODELS[network]

    if model == ChainModel.EVM_ACCOUNT:
        if _EVM_TX_HASH_RE.match(cleaned):
            return cleaned.lower(), IdentifierVerificationStatus.FORMAT_VALID
        return None, IdentifierVerificationStatus.FORMAT_INVALID

    if model == ChainModel.BITCOIN_UTXO:
        if _BTC_TX_HASH_RE.match(cleaned):
            return cleaned.lower(), IdentifierVerificationStatus.FORMAT_VALID
        return None, IdentifierVerificationStatus.FORMAT_INVALID

    return None, IdentifierVerificationStatus.FORMAT_INVALID


def sanitize_original_filename(filename: str) -> str:
    """Strip directory traversal components and control chars for metadata storage."""
    name = PurePath(filename.replace("\\", "/")).name
    name = re.sub(r"[\x00-\x1f\x7f]+", "", name).strip()
    return name[:255] if name else "unnamed_evidence"


def validate_evidence_file(
    filename: str,
    content_type: str,
    data: bytes,
    max_bytes: int = MAX_EVIDENCE_BYTES_DEFAULT,
) -> str:
    """Validate evidence extension, MIME type, size, and binary magic bytes.

    Returns the sanitized original filename or raises ValueError.
    """
    if not data:
        raise ValueError("Evidence file must not be empty.")
    if len(data) > max_bytes:
        raise ValueError(f"Evidence file exceeds maximum allowed size ({max_bytes} bytes).")

    safe_name = sanitize_original_filename(filename)
    ext = PurePath(safe_name).suffix.lower()
    allowed_mimes = ALLOWED_EVIDENCE_EXTENSIONS.get(ext)
    if not allowed_mimes:
        raise ValueError(f"Unsupported evidence file extension: {ext or '(none)'}.")

    normalized_mime = content_type.split(";", 1)[0].strip().lower()
    if normalized_mime not in allowed_mimes:
        raise ValueError(
            f"Content type '{normalized_mime}' is not allowed for '{ext}' evidence files."
        )

    # Magic-byte signature checks for binary document/image formats.
    if ext == ".png" and not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("File signature does not match PNG format.")
    if ext in {".jpg", ".jpeg"} and not data.startswith(b"\xff\xd8\xff"):
        raise ValueError("File signature does not match JPEG format.")
    if ext == ".pdf" and not data.startswith(b"%PDF-"):
        raise ValueError("File signature does not match PDF format.")

    return safe_name
