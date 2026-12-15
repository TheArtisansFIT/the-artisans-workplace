"""VietQR (EMVCo / NAPAS 247) payload generation and bank BIN registry (UC-17)."""

from __future__ import annotations

import re
import unicodedata
from typing import Any

from flask import Blueprint, jsonify

vietqr_bp = Blueprint("vietqr", __name__, url_prefix="/api/vietqr")

# Curated Vietnamese bank BINs for NAPAS 247 VietQR transfers.
SUPPORTED_BANKS: list[dict[str, Any]] = [
    {
        "code": "VCB",
        "shortName": "Vietcombank",
        "bin": "970436",
        "name": "Ngan hang TMCP Ngoai thuong Viet Nam",
        "aliases": ["vcb", "vietcombank", "ngan hang ngoai thuong"],
    },
    {
        "code": "TCB",
        "shortName": "Techcombank",
        "bin": "970407",
        "name": "Ngan hang TMCP Ky thuong Viet Nam",
        "aliases": ["tcb", "techcombank", "ky thuong"],
    },
    {
        "code": "BIDV",
        "shortName": "BIDV",
        "bin": "970418",
        "name": "Ngan hang TMCP Dau tu va Phat trien Viet Nam",
        "aliases": ["bidv"],
    },
    {
        "code": "CTG",
        "shortName": "VietinBank",
        "bin": "970415",
        "name": "Ngan hang TMCP Cong thuong Viet Nam",
        "aliases": ["ctg", "vietinbank", "vietin", "cong thuong"],
    },
    {
        "code": "MB",
        "shortName": "MB Bank",
        "bin": "970422",
        "name": "Ngan hang TMCP Quan doi",
        "aliases": ["mb", "mbb", "mb bank", "mbbank", "quan doi"],
    },
    {
        "code": "ACB",
        "shortName": "ACB",
        "bin": "970416",
        "name": "Ngan hang TMCP A Chau",
        "aliases": ["acb", "a chau"],
    },
    {
        "code": "VPB",
        "shortName": "VPBank",
        "bin": "970432",
        "name": "Ngan hang TMCP Viet Nam Thinh Vuong",
        "aliases": ["vpb", "vpbank", "vp bank"],
    },
    {
        "code": "TPB",
        "shortName": "TPBank",
        "bin": "970423",
        "name": "Ngan hang TMCP Tien Phong",
        "aliases": ["tpb", "tpbank", "tp bank", "tien phong"],
    },
    {
        "code": "STB",
        "shortName": "Sacombank",
        "bin": "970403",
        "name": "Ngan hang TMCP Sai Gon Thuong Tin",
        "aliases": ["stb", "sacombank"],
    },
    {
        "code": "VBA",
        "shortName": "Agribank",
        "bin": "970405",
        "name": "Ngan hang Nong nghiep va Phat trien Nong thon Viet Nam",
        "aliases": ["vba", "agribank"],
    },
    {
        "code": "HDB",
        "shortName": "HDBank",
        "bin": "970437",
        "name": "Ngan hang TMCP Phat trien TP.HCM",
        "aliases": ["hdb", "hdbank", "hd bank"],
    },
    {
        "code": "VIB",
        "shortName": "VIB",
        "bin": "970441",
        "name": "Ngan hang TMCP Quoc te Viet Nam",
        "aliases": ["vib"],
    },
    {
        "code": "SHB",
        "shortName": "SHB",
        "bin": "970443",
        "name": "Ngan hang TMCP Sai Gon - Ha Noi",
        "aliases": ["shb"],
    },
    {
        "code": "MSB",
        "shortName": "MSB",
        "bin": "970426",
        "name": "Ngan hang TMCP Hang Hai Viet Nam",
        "aliases": ["msb", "maritime bank"],
    },
    {
        "code": "OCB",
        "shortName": "OCB",
        "bin": "970448",
        "name": "Ngan hang TMCP Phuong Dong",
        "aliases": ["ocb", "phuong dong"],
    },
    {
        "code": "SSB",
        "shortName": "SeABank",
        "bin": "970440",
        "name": "Ngan hang TMCP Dong Nam A",
        "aliases": ["ssb", "seabank", "sea bank"],
    },
    {
        "code": "EIB",
        "shortName": "Eximbank",
        "bin": "970431",
        "name": "Ngan hang TMCP Xuat Nhap khau Viet Nam",
        "aliases": ["eib", "eximbank"],
    },
    {
        "code": "LPB",
        "shortName": "LPBank",
        "bin": "970449",
        "name": "Ngan hang TMCP Loc Phat Viet Nam",
        "aliases": ["lpb", "lpbank", "lienvietpostbank", "lien viet"],
    },
    {
        "code": "NAB",
        "shortName": "Nam A Bank",
        "bin": "970428",
        "name": "Ngan hang TMCP Nam A",
        "aliases": ["nab", "nam a bank", "namabank"],
    },
    {
        "code": "ABB",
        "shortName": "ABBank",
        "bin": "970425",
        "name": "Ngan hang TMCP An Binh",
        "aliases": ["abb", "abbank", "an binh"],
    },
    {
        "code": "BAB",
        "shortName": "Bac A Bank",
        "bin": "970409",
        "name": "Ngan hang TMCP Bac A",
        "aliases": ["bab", "bac a bank", "bacabank"],
    },
    {
        "code": "CAKE",
        "shortName": "Cake by VPBank",
        "bin": "546034",
        "name": "Ngan hang so CAKE by VPBank",
        "aliases": ["cake", "cake by vpbank"],
    },
    {
        "code": "TIMO",
        "shortName": "Timo",
        "bin": "963388",
        "name": "Ngan hang so Timo",
        "aliases": ["timo", "timo by ban viet"],
    },
]


def _normalize_bank_key(value: str) -> str:
    stripped = unicodedata.normalize("NFKD", value)
    ascii_only = "".join(ch for ch in stripped if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]+", " ", ascii_only.lower()).strip()


_BANK_LOOKUP: dict[str, dict[str, Any]] = {}
for _bank in SUPPORTED_BANKS:
    for _key in (_bank["code"], _bank["shortName"], _bank["bin"], _bank["name"], *_bank["aliases"]):
        _BANK_LOOKUP[_normalize_bank_key(_key)] = _bank


def list_supported_banks() -> list[dict[str, str]]:
    """Return the public list of supported Vietnamese banks."""
    return [
        {
            "code": bank["code"],
            "shortName": bank["shortName"],
            "bin": bank["bin"],
            "name": bank["name"],
        }
        for bank in SUPPORTED_BANKS
    ]


def resolve_bank(bank_name: str | None) -> dict[str, str] | None:
    """Resolve a user-entered bank name, code, or BIN to a supported VietQR bank."""
    if not isinstance(bank_name, str) or not bank_name.strip():
        return None
    bank = _BANK_LOOKUP.get(_normalize_bank_key(bank_name))
    if bank is None:
        return None
    return {
        "code": bank["code"],
        "shortName": bank["shortName"],
        "bin": bank["bin"],
        "name": bank["name"],
    }


def sanitize_account_number(account_number: str | None) -> str:
    """Normalize a bank account number for EMVCo VietQR encoding."""
    if not isinstance(account_number, str):
        return ""
    return re.sub(r"[\s-]+", "", account_number.strip())


def sanitize_description(description: str | None, fallback: str = "SplitNest repayment") -> str:
    """Sanitize transfer description to ASCII characters supported by VietQR."""
    raw = (description or "").strip() or fallback
    normalized = unicodedata.normalize("NFKD", raw)
    ascii_text = "".join(ch for ch in normalized if not unicodedata.combining(ch))
    ascii_text = ascii_text.replace("\u0111", "d").replace("\u0110", "D")
    cleaned = re.sub(r"[^A-Za-z0-9 ._-]+", " ", ascii_text)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return (cleaned or fallback)[:50]


def _tlv(tag: str, value: str) -> str:
    return f"{tag}{len(value):02d}{value}"


def crc16_ccitt_false(payload: str) -> str:
    """Compute CRC-16/CCITT-FALSE (poly 0x1021, init 0xFFFF) as 4 uppercase hex chars."""
    crc = 0xFFFF
    for byte in payload.encode("utf-8"):
        crc ^= byte << 8
        for _ in range(8):
            if crc & 0x8000:
                crc = ((crc << 1) ^ 0x1021) & 0xFFFF
            else:
                crc = (crc << 1) & 0xFFFF
    return f"{crc:04X}"


def build_vietqr_payload(
    *,
    bank_bin: str,
    account_number: str,
    amount: int,
    description: str,
) -> str:
    """Build an EMVCo / NAPAS 247 VietQR payment string."""
    clean_account = sanitize_account_number(account_number)
    if not re.fullmatch(r"\d{6}", bank_bin):
        raise ValueError("Bank BIN must be a 6-digit string.")
    if not re.fullmatch(r"[A-Za-z0-9]{4,40}", clean_account):
        raise ValueError("Account number must be 4-40 alphanumeric characters.")
    if amount < 0:
        raise ValueError("Amount must be non-negative.")

    clean_desc = sanitize_description(description)
    beneficiary_info = _tlv("00", bank_bin) + _tlv("01", clean_account)
    merchant_account = (
        _tlv("00", "A000000727")
        + _tlv("01", beneficiary_info)
        + _tlv("02", "QRIBFTTA")
    )

    parts = [
        _tlv("00", "01"),
        _tlv("01", "12" if amount > 0 else "11"),
        _tlv("38", merchant_account),
        _tlv("53", "704"),
    ]
    if amount > 0:
        parts.append(_tlv("54", str(amount)))
    parts.append(_tlv("58", "VN"))
    if clean_desc:
        parts.append(_tlv("62", _tlv("08", clean_desc)))

    body = "".join(parts) + "6304"
    return body + crc16_ccitt_false(body)


@vietqr_bp.get("/banks")
def get_supported_banks():
    return jsonify(banks=list_supported_banks()), 200
