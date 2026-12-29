"""Network-specific cryptocurrency identifier & evidence file validation.

IMPORTANT:
- Format and checksum validation NEVER prove an address exists on-chain,
  belongs to an exchange, or participated in a transaction.
- Original reported strings are always preserved verbatim.
- EVM addresses are validated for 20-byte hex structure AND strict EIP-55
  mixed-case Keccak-256 checksum (all-lowercase and all-uppercase remain valid
  per EIP-55). Uses pure-Python Keccak-256 (`0x01` padding, NOT FIPS-202
  SHA3-256 `0x06` padding) — zero external crypto dependencies.
- Bitcoin mainnet addresses are validated with real Base58Check double-SHA-256
  checksums (P2PKH `1...`, P2SH `3...`) and real BIP-173 Bech32 (v0) /
  BIP-350 Bech32m (v1+ Taproot) polymod checksums (`bc1...`).
"""

import hashlib
import re
from pathlib import PurePath

from apps.api.app.core.provenance import CHAIN_MODELS, ChainModel, ChainNetwork
from apps.api.app.modules.intake.lifecycle import IdentifierVerificationStatus

_EVM_ADDRESS_RE = re.compile(r"^0x[0-9a-fA-F]{40}$")
_EVM_TX_HASH_RE = re.compile(r"^0x[0-9a-fA-F]{64}$")
_BTC_TX_HASH_RE = re.compile(r"^[0-9a-fA-F]{64}$")

_BASE58_ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
_BASE58_INDEX = {ch: idx for idx, ch in enumerate(_BASE58_ALPHABET)}

_BECH32_CHARSET = "qpzry9x8gf2tvdw0s3jn54khce6mua7l"
_BECH32_GENERATOR = (0x3B6A57B2, 0x26508E6D, 0x1EA119FA, 0x3D4233DD, 0x2A1462B3)
_BECH32_CONST = 1
_BECH32M_CONST = 0x2BC830A3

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


_KECCAK_ROUND_CONSTANTS = (
    0x0000000000000001,
    0x0000000000008082,
    0x800000000000808A,
    0x8000000080008000,
    0x000000000000808B,
    0x0000000080000001,
    0x8000000080008081,
    0x8000000000008009,
    0x000000000000008A,
    0x0000000000000088,
    0x0000000080008009,
    0x000000008000000A,
    0x000000008000808B,
    0x800000000000008B,
    0x8000000000008089,
    0x8000000000008003,
    0x8000000000008002,
    0x8000000000000080,
    0x000000000000800A,
    0x800000008000000A,
    0x8000000080008081,
    0x8000000000008080,
    0x0000000080000001,
    0x8000000080008008,
)
_KECCAK_RHO = (
    0,
    1,
    62,
    28,
    27,
    36,
    44,
    6,
    55,
    20,
    3,
    10,
    43,
    25,
    39,
    41,
    45,
    15,
    21,
    8,
    18,
    2,
    61,
    56,
    14,
)
_MASK64 = (1 << 64) - 1


def _rotl64(x: int, n: int) -> int:
    return ((x << n) | (x >> (64 - n))) & _MASK64


def _keccak_f1600(state: list[int]) -> None:
    for rc in _KECCAK_ROUND_CONSTANTS:
        # Theta
        c = [
            state[x] ^ state[x + 5] ^ state[x + 10] ^ state[x + 15] ^ state[x + 20]
            for x in range(5)
        ]
        d = [c[(x - 1) % 5] ^ _rotl64(c[(x + 1) % 5], 1) for x in range(5)]
        for i in range(25):
            state[i] ^= d[i % 5]
        # Rho & Pi
        b = [0] * 25
        for x in range(5):
            for y in range(5):
                idx = x + 5 * y
                b[y + 5 * ((2 * x + 3 * y) % 5)] = _rotl64(state[idx], _KECCAK_RHO[idx])
        # Chi
        for y in range(5):
            row = 5 * y
            for x in range(5):
                state[row + x] = b[row + x] ^ ((~b[row + ((x + 1) % 5)]) & b[row + ((x + 2) % 5)])
        # Iota
        state[0] ^= rc


def keccak256(data: bytes) -> bytes:
    """Compute Ethereum Keccak-256 (original 0x01 padding, NOT FIPS-202 SHA3-256)."""
    rate = 136  # 1088 bits for Keccak-256
    padded = bytearray(data)
    padded.append(0x01)
    while len(padded) % rate != 0:
        padded.append(0x00)
    padded[-1] |= 0x80

    state = [0] * 25
    for offset in range(0, len(padded), rate):
        block = padded[offset : offset + rate]
        for i in range(rate // 8):
            state[i] ^= int.from_bytes(block[i * 8 : (i + 1) * 8], "little")
        _keccak_f1600(state)

    out = bytearray()
    for i in range(4):
        out.extend(state[i].to_bytes(8, "little"))
    return bytes(out)


def is_valid_eip55_address(address: str) -> bool:
    """Return True if address is valid 20-byte EVM hex satisfying EIP-55."""
    if not _EVM_ADDRESS_RE.match(address):
        return False
    hex_body = address[2:]
    if hex_body == hex_body.lower() or hex_body == hex_body.upper():
        return True
    digest_hex = keccak256(hex_body.lower().encode("ascii")).hex()
    expected = "".join(
        ch.upper() if int(digest_hex[i], 16) >= 8 else ch.lower() for i, ch in enumerate(hex_body)
    )
    return hex_body == expected


def _base58check_valid(address: str) -> bool:
    """Validate Bitcoin Base58Check encoding and double-SHA-256 checksum."""
    if not address or len(address) < 26 or len(address) > 35:
        return False
    num = 0
    for ch in address:
        val = _BASE58_INDEX.get(ch)
        if val is None:
            return False
        num = num * 58 + val
    leading_ones = len(address) - len(address.lstrip("1"))
    raw = num.to_bytes((num.bit_length() + 7) // 8, "big") if num else b""
    decoded = (b"\x00" * leading_ones) + raw
    if len(decoded) != 25:
        return False
    payload, checksum = decoded[:-4], decoded[-4:]
    expected = hashlib.sha256(hashlib.sha256(payload).digest()).digest()[:4]
    if checksum != expected:
        return False
    # Mainnet P2PKH (0x00) or P2SH (0x05)
    return payload[0] in {0x00, 0x05}


def _bech32_polymod(values: list[int]) -> int:
    chk = 1
    for value in values:
        top = chk >> 25
        chk = ((chk & 0x1FFFFFF) << 5) ^ value
        for i in range(5):
            if (top >> i) & 1:
                chk ^= _BECH32_GENERATOR[i]
    return chk


def _bech32_hrp_expand(hrp: str) -> list[int]:
    return [ord(x) >> 5 for x in hrp] + [0] + [ord(x) & 31 for x in hrp]


def _bech32_valid(address: str) -> bool:
    """Validate Bitcoin mainnet SegWit address (BIP-173 Bech32 / BIP-350 Bech32m)."""
    if address.lower() != address and address.upper() != address:
        return False  # Mixed case forbidden by BIP-173
    lower = address.lower()
    if not lower.startswith("bc1") or len(lower) < 14 or len(lower) > 90:
        return False
    pos = lower.rfind("1")
    hrp = lower[:pos]
    data_part = lower[pos + 1 :]
    if hrp != "bc" or len(data_part) < 7:
        return False
    data: list[int] = []
    for ch in data_part:
        idx = _BECH32_CHARSET.find(ch)
        if idx == -1:
            return False
        data.append(idx)
    witness_version = data[0]
    if witness_version > 16:
        return False
    spec = _bech32_polymod(_bech32_hrp_expand(hrp) + data)
    if witness_version == 0:
        if spec != _BECH32_CONST:
            return False
        # v0 witness program must be 20 or 32 bytes (32 or 52 5-bit groups + 1 ver + 6 chk)
        return len(data) - 7 in {32, 52}
    return spec == _BECH32M_CONST


def validate_wallet_address(
    network: ChainNetwork,
    reported_address: str,
) -> tuple[str | None, IdentifierVerificationStatus]:
    """Validate address format/checksum for its declared chain model.

    Returns `(normalized_address, status)` while caller preserves `reported_address` verbatim.
    """
    cleaned = reported_address.strip()
    model = CHAIN_MODELS[network]

    if model == ChainModel.EVM_ACCOUNT:
        if is_valid_eip55_address(cleaned):
            return cleaned.lower(), IdentifierVerificationStatus.FORMAT_VALID
        return None, IdentifierVerificationStatus.FORMAT_INVALID

    if model == ChainModel.BITCOIN_UTXO:
        if _base58check_valid(cleaned):
            return cleaned, IdentifierVerificationStatus.FORMAT_VALID
        if _bech32_valid(cleaned):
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
