"""
Извлечение HTML из MHTML (Chrome/Blink), декодирование quoted-printable.
"""

from __future__ import annotations

import quopri
import re
from pathlib import Path


def extract_html_from_mhtml_bytes(raw: bytes) -> str:
    text = raw.decode("utf-8", errors="replace")
    boundary_m = re.search(r'boundary="([^"]+)"', text)
    if not boundary_m:
        boundary_m = re.search(r"boundary=([^\s;]+)", text)
    if not boundary_m:
        return text

    boundary = boundary_m.group(1).strip()
    marker = "--" + boundary
    parts = text.split(marker)

    for part in parts:
        if "Content-Type: text/html" not in part:
            continue
        sep = "\r\n\r\n"
        if sep not in part:
            sep = "\n\n"
        if sep not in part:
            continue
        _hdr, body = part.split(sep, 1)
        hdr_lower = part[: part.find(sep)].lower()
        body_bytes = body.encode("latin-1", errors="replace")
        if "content-transfer-encoding: quoted-printable" in hdr_lower:
            try:
                decoded = quopri.decodestring(body_bytes)
                return decoded.decode("utf-8", errors="replace")
            except Exception:
                soft = body.replace("=\r\n", "").replace("=\n", "")
                return quopri.decodestring(soft.encode("latin-1", errors="replace")).decode(
                    "utf-8", errors="replace"
                )
        if "content-transfer-encoding: base64" in hdr_lower:
            import base64

            b64 = re.sub(r"\s+", "", body)
            return base64.b64decode(b64).decode("utf-8", errors="replace")
        return body

    return ""


def extract_html_from_mhtml_path(path: Path) -> str:
    return extract_html_from_mhtml_bytes(path.read_bytes())


def decode_qp_soft_breaks(html_qp: str) -> str:
    if "=3D" not in html_qp and "=\n" not in html_qp:
        return html_qp
    soft = html_qp.replace("=\r\n", "").replace("=\n", "")
    try:
        return quopri.decodestring(soft.encode("latin-1", errors="replace")).decode(
            "utf-8", errors="replace"
        )
    except Exception:
        return html_qp
