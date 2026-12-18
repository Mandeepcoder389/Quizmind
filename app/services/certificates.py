"""Certificate eligibility, HMAC signing, and QR verification service."""

from __future__ import annotations

import hashlib
import hmac
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from flask import current_app
from sqlalchemy.orm import joinedload

from app.models import Attempt
from app.services.qrcode_svg import generate_qr_matrix, render_qr_svg

PASSING_CERTIFICATE_PCT = 50
_CERT_CODE_RE = re.compile(r"^QM-(\d{4})-(\d+)-([A-F0-9]{8})$")


def attempt_percentage(attempt: Attempt | None) -> int:
    """Return rounded integer score percentage for a submitted attempt."""
    if not attempt or not attempt.total_questions:
        return 0
    return int(round((attempt.score / attempt.total_questions) * 100))


def is_certificate_eligible(attempt: Attempt | None) -> bool:
    """Return True when a submitted attempt scores at least 50%."""
    if not attempt or attempt.status != "submitted":
        return False
    total = int(attempt.total_questions or 0)
    if total <= 0:
        return False
    return int(attempt.score or 0) * 100 >= total * PASSING_CERTIFICATE_PCT


def certificate_honors_label(pct: int) -> str:
    """Return formal academic honors label matching the passing score band."""
    if pct >= 85:
        return "With Distinction"
    if pct >= 65:
        return "With Merit"
    return "Passed"


def generate_certificate_code(attempt: Attempt) -> str:
    """Generate a deterministic HMAC-authenticated certificate identifier."""
    issued = attempt.submitted_at or attempt.started_at or datetime.now(timezone.utc)
    year = issued.year
    secret = str(current_app.config.get("SECRET_KEY") or "quizmind-secret").encode("utf-8")
    payload = (
        f"qm-cert-v1:{attempt.id}:{attempt.student_id}:{attempt.quiz_id}:"
        f"{attempt.score}:{attempt.total_questions}:{year}"
    ).encode("utf-8")
    sig = hmac.new(secret, payload, hashlib.sha256).hexdigest()[:8].upper()
    return f"QM-{year}-{attempt.id:04d}-{sig}"


def parse_certificate_code(cert_code: str) -> tuple[int, str] | None:
    """Parse certificate ID string into (attempt_id, normalized_code) or None."""
    normalized = (cert_code or "").strip().upper()
    match = _CERT_CODE_RE.fullmatch(normalized)
    if not match:
        return None
    attempt_id = int(match.group(2))
    if attempt_id <= 0:
        return None
    return attempt_id, normalized


def verify_certificate_code(cert_code: str) -> dict[str, Any] | None:
    """Verify certificate authenticity against live Attempt record & HMAC signature."""
    parsed = parse_certificate_code(cert_code)
    if not parsed:
        return None
    attempt_id, normalized = parsed
    attempt = (
        Attempt.query.options(
            joinedload(Attempt.student),
            joinedload(Attempt.quiz),
        )
        .filter_by(id=attempt_id)
        .first()
    )
    if not is_certificate_eligible(attempt) or not attempt.student or not attempt.quiz:
        return None
    expected = generate_certificate_code(attempt)
    if not hmac.compare_digest(expected, normalized):
        return None
    pct = attempt_percentage(attempt)
    issued_at = attempt.submitted_at or attempt.started_at or datetime.now(timezone.utc)
    return {
        "attempt": attempt,
        "cert_code": expected,
        "pct": pct,
        "honors": certificate_honors_label(pct),
        "issued_at": issued_at,
        "student": attempt.student,
        "quiz": attempt.quiz,
        "instructor": attempt.quiz.creator,
    }



def build_certificate_bundle(attempt: Attempt, verify_url: str) -> dict[str, Any]:
    """Assemble full certificate presentation metadata including inline QR SVG."""
    cert_code = generate_certificate_code(attempt)
    pct = attempt_percentage(attempt)
    issued_at = attempt.submitted_at or attempt.started_at or datetime.now(timezone.utc)
    return {
        "attempt": attempt,
        "cert_code": cert_code,
        "pct": pct,
        "honors": certificate_honors_label(pct),
        "issued_at": issued_at,
        "verify_url": verify_url,
        "qr_svg": render_qr_svg(
            verify_url,
            pixel_size=96,
            dark_color="#111827",
            light_color="#ffffff",
            label=f"QR verification code for certificate {cert_code}",
        ),
        "student": attempt.student,
        "quiz": attempt.quiz,
        "instructor": attempt.quiz.creator,
    }


def _hex_rgb(hex_color: str) -> tuple[float, float, float]:
    h = hex_color.lstrip("#")
    return tuple(int(h[i : i + 2], 16) / 255.0 for i in (0, 2, 4))


def _fit_font_size(text: str, fontname: str, start_size: float, max_width: float, min_size: float = 12.0) -> float:
    import fitz

    size = start_size
    while size > min_size and fitz.get_text_length(text, fontname=fontname, fontsize=size) > max_width:
        size -= 0.5
    return size


def _insert_centered_text(
    page: Any,
    y: float,
    text: str,
    *,
    fontname: str,
    fontsize: float,
    color: tuple[float, float, float],
    center_x: float = 421.0,
) -> None:
    import fitz

    width = fitz.get_text_length(text, fontname=fontname, fontsize=fontsize)
    page.insert_text(
        fitz.Point(center_x - width / 2.0, y),
        text,
        fontname=fontname,
        fontsize=fontsize,
        color=color,
    )


def render_certificate_pdf_bytes(cert: dict[str, Any], verify_url: str) -> bytes:
    """Render a single-page A4 landscape vector PDF certificate with embedded QR code."""
    import fitz

    page_w, page_h = 842.0, 595.0  # A4 Landscape (points)
    cx = page_w / 2.0

    doc = fitz.open()
    page = doc.new_page(width=page_w, height=page_h)

    ivory = _hex_rgb("#fdfcf8")
    paper_inner = _hex_rgb("#fffefb")
    navy = _hex_rgb("#1e293b")
    ink = _hex_rgb("#0f172a")
    slate = _hex_rgb("#475569")
    muted = _hex_rgb("#64748b")
    gold = _hex_rgb("#b59449")
    gold_muted = _hex_rgb("#8c6d27")
    hairline = _hex_rgb("#e5decb")
    band_bg = _hex_rgb("#eef5f2")
    band_border = _hex_rgb("#c5dbd4")
    emerald = _hex_rgb("#0d4f43")
    green = _hex_rgb("#16845b")
    white = _hex_rgb("#ffffff")
    dark_qr = _hex_rgb("#111827")

    # Outer parchment surface + double academic borders
    page.draw_rect(fitz.Rect(0, 0, page_w, page_h), color=ivory, fill=ivory)
    page.draw_rect(fitz.Rect(24, 24, page_w - 24, page_h - 24), color=navy, fill=ivory, width=2.2)
    page.draw_rect(fitz.Rect(31, 31, page_w - 31, page_h - 31), color=gold, fill=paper_inner, width=1.0)

    # Header: Logo assets (left) + Certificate ID & Issue Date (right)
    static_root = Path(current_app.static_folder or "")
    mark_path = static_root / "img" / "quizmind-mark.png"
    wordmark_path = static_root / "img" / "quizmind-wordmark.png"
    if mark_path.is_file():
        page.insert_image(fitz.Rect(54, 48, 88, 82), filename=str(mark_path), keep_proportion=True)
    if wordmark_path.is_file():
        page.insert_image(fitz.Rect(96, 48, 198, 68), filename=str(wordmark_path), keep_proportion=True)
    page.insert_text(
        fitz.Point(96, 80),
        "ACADEMIC ASSESSMENT RECORD",
        fontname="hebo",
        fontsize=7.5,
        color=muted,
    )

    cert_code = cert["cert_code"]
    issued_str = f"Issued {cert['issued_at'].strftime('%d %B %Y')}"
    lbl_text = "CERTIFICATE NO."
    lbl_w = fitz.get_text_length(lbl_text, fontname="hebo", fontsize=8.0)
    code_w = fitz.get_text_length(cert_code, fontname="cobo", fontsize=10.5)
    iss_w = fitz.get_text_length(issued_str, fontname="helv", fontsize=9.0)
    right_x = page_w - 54.0
    # Icon: Certificate ID badge (gold)
    id_icon_x = right_x - lbl_w - 13.0
    page.draw_rect(fitz.Rect(id_icon_x, 48.2, id_icon_x + 9.0, 55.2), color=gold_muted, width=0.8)
    page.draw_line(fitz.Point(id_icon_x + 2.0, 50.6), fitz.Point(id_icon_x + 7.0, 50.6), color=gold_muted, width=0.7)
    page.draw_line(fitz.Point(id_icon_x + 2.0, 52.8), fitz.Point(id_icon_x + 5.5, 52.8), color=gold_muted, width=0.7)
    page.insert_text(fitz.Point(right_x - lbl_w, 55), lbl_text, fontname="hebo", fontsize=8.0, color=muted)
    page.insert_text(fitz.Point(right_x - code_w, 69), cert_code, fontname="cobo", fontsize=10.5, color=navy)
    # Icon: Calendar check (muted slate)
    cal_x = right_x - iss_w - 12.5
    cal_y = 75.0
    page.draw_rect(fitz.Rect(cal_x, cal_y, cal_x + 8.5, cal_y + 7.5), color=muted, width=0.8)
    page.draw_line(fitz.Point(cal_x, cal_y + 2.4), fitz.Point(cal_x + 8.5, cal_y + 2.4), color=muted, width=0.7)
    page.draw_line(fitz.Point(cal_x + 2.2, cal_y - 1.2), fitz.Point(cal_x + 2.2, cal_y + 0.8), color=muted, width=0.8)
    page.draw_line(fitz.Point(cal_x + 6.3, cal_y - 1.2), fitz.Point(cal_x + 6.3, cal_y + 0.8), color=muted, width=0.8)
    page.draw_polyline(
        [fitz.Point(cal_x + 2.3, cal_y + 5.0), fitz.Point(cal_x + 3.8, cal_y + 6.3), fitz.Point(cal_x + 6.4, cal_y + 3.7)],
        color=muted,
        width=0.8,
    )
    page.insert_text(fitz.Point(right_x - iss_w, 82), issued_str, fontname="helv", fontsize=9.0, color=muted)

    page.draw_line(fitz.Point(54, 96), fitz.Point(page_w - 54, 96), color=hairline, width=1.0)

    # Center Credential Body
    _insert_centered_text(
        page,
        142,
        "C E R T I F I C A T E   O F   A C H I E V E M E N T",
        fontname="tibo",
        fontsize=15.0,
        color=navy,
        center_x=cx,
    )
    # Divider with centered Award medal + ribbon icon
    page.draw_line(fitz.Point(cx - 88, 156), fitz.Point(cx - 16, 156), color=gold, width=1.1)
    page.draw_line(fitz.Point(cx + 16, 156), fitz.Point(cx + 88, 156), color=gold, width=1.1)
    page.draw_circle(fitz.Point(cx, 154.5), 5.8, color=gold_muted, fill=_hex_rgb("#f7f1e1"), width=1.1)
    page.draw_circle(fitz.Point(cx, 154.5), 2.7, color=gold_muted, fill=gold, width=0.6)
    page.draw_polyline(
        [fitz.Point(cx - 3.2, 159.4), fitz.Point(cx - 4.8, 165.0), fitz.Point(cx - 1.2, 163.2), fitz.Point(cx - 0.3, 160.2)],
        color=gold_muted,
        fill=gold_muted,
        width=0.4,
    )
    page.draw_polyline(
        [fitz.Point(cx + 3.2, 159.4), fitz.Point(cx + 4.8, 165.0), fitz.Point(cx + 1.2, 163.2), fitz.Point(cx + 0.3, 160.2)],
        color=gold_muted,
        fill=gold_muted,
        width=0.4,
    )

    _insert_centered_text(
        page,
        186,
        "This is to certify that",
        fontname="tiit",
        fontsize=14.5,
        color=slate,
        center_x=cx,
    )

    student_name = str(cert["student"].full_name or "").strip()
    name_size = _fit_font_size(student_name, "tibi", 36.0, 620.0, min_size=20.0)
    _insert_centered_text(
        page,
        232,
        student_name,
        fontname="tibi",
        fontsize=name_size,
        color=ink,
        center_x=cx,
    )
    page.draw_line(fitz.Point(cx - 120, 246), fitz.Point(cx + 120, 246), color=_hex_rgb("#cbd5e1"), width=0.9)

    _insert_centered_text(
        page,
        275,
        "has successfully completed and passed the assessment",
        fontname="helv",
        fontsize=11.5,
        color=slate,
        center_x=cx,
    )

    # Distinct Assessment Spotlight Band
    band_rect = fitz.Rect(142, 294, page_w - 142, 372)
    page.draw_rect(band_rect, color=band_bg, fill=band_bg)
    page.draw_line(fitz.Point(band_rect.x0, band_rect.y0), fitz.Point(band_rect.x1, band_rect.y0), color=band_border, width=1.0)
    page.draw_line(fitz.Point(band_rect.x0, band_rect.y1), fitz.Point(band_rect.x1, band_rect.y1), color=band_border, width=1.0)

    quiz_title = str(cert["quiz"].title or "").strip()
    course_size = _fit_font_size(quiz_title, "tibo", 22.0, band_rect.width - 40.0, min_size=14.0)
    _insert_centered_text(
        page,
        327,
        quiz_title,
        fontname="tibo",
        fontsize=course_size,
        color=emerald,
        center_x=cx,
    )

    # Inline Subject + Score row with vector book-open and green circle-check icons
    subj_str = str(cert["quiz"].subject or "").strip()
    sep_str = "  \u00b7  "
    score_part = f"Score: {cert['attempt'].score}/{cert['attempt'].total_questions} ({cert['pct']}%)"
    icon_w = 13.0
    subj_w = fitz.get_text_length(subj_str, fontname="helv", fontsize=11.0)
    sep_w = fitz.get_text_length(sep_str, fontname="hebo", fontsize=11.0)
    score_w = fitz.get_text_length(score_part, fontname="hebo", fontsize=11.0)
    row_w = icon_w + subj_w + sep_w + icon_w + score_w
    rx = cx - row_w / 2.0
    ry = 355.0

    # Open book icon (slate)
    bx, by = rx, ry - 8.2
    page.draw_polyline(
        [fitz.Point(bx, by + 0.5), fitz.Point(bx + 4.4, by + 1.5), fitz.Point(bx + 4.4, by + 8.0), fitz.Point(bx, by + 7.0), fitz.Point(bx, by + 0.5)],
        color=muted,
        width=0.85,
    )
    page.draw_polyline(
        [fitz.Point(bx + 8.8, by + 0.5), fitz.Point(bx + 4.4, by + 1.5), fitz.Point(bx + 4.4, by + 8.0), fitz.Point(bx + 8.8, by + 7.0), fitz.Point(bx + 8.8, by + 0.5)],
        color=muted,
        width=0.85,
    )
    rx += icon_w
    page.insert_text(fitz.Point(rx, ry), subj_str, fontname="helv", fontsize=11.0, color=slate)
    rx += subj_w
    page.insert_text(fitz.Point(rx, ry), sep_str, fontname="hebo", fontsize=11.0, color=_hex_rgb("#94a3b8"))
    rx += sep_w

    # Green circle-check icon
    ccx, ccy = rx + 4.6, ry - 3.8
    page.draw_circle(fitz.Point(ccx, ccy), 4.6, color=green, fill=green, width=0.5)
    page.draw_polyline(
        [fitz.Point(ccx - 2.3, ccy + 0.1), fitz.Point(ccx - 0.6, ccy + 1.8), fitz.Point(ccx + 2.5, ccy - 1.7)],
        color=white,
        width=1.25,
    )
    rx += icon_w
    page.insert_text(fitz.Point(rx, ry), score_part, fontname="hebo", fontsize=11.0, color=green)

    # Footer separator
    page.draw_line(fitz.Point(54, 412), fitz.Point(page_w - 54, 412), color=hairline, width=1.0)

    # Left: Instructor signature block with gold pen-nib icon
    instructor_name = (
        cert["instructor"].full_name if cert.get("instructor") else "QuizMind Faculty"
    )
    sig_size = _fit_font_size(instructor_name, "tiit", 19.0, 210.0, min_size=12.0)
    page.insert_text(fitz.Point(58, 466), instructor_name, fontname="tiit", fontsize=sig_size, color=ink)
    page.draw_line(fitz.Point(58, 476), fitz.Point(252, 476), color=muted, width=0.9)
    # Pen-nib icon
    page.draw_polyline(
        [fitz.Point(58.5, 491.5), fitz.Point(61.5, 484.8), fitz.Point(65.0, 488.3), fitz.Point(58.5, 491.5)],
        color=gold_muted,
        fill=gold_muted,
        width=0.6,
    )
    page.draw_line(fitz.Point(61.8, 484.5), fitz.Point(63.4, 482.9), color=gold_muted, width=1.0)
    page.insert_text(fitz.Point(69, 492), "ASSESSMENT INSTRUCTOR", fontname="hebo", fontsize=8.5, color=navy)
    page.insert_text(fitz.Point(58, 506), "QuizMind Assessment Board", fontname="helv", fontsize=9.0, color=muted)

    # Center: Flat double-ring Registrar Stamp with shield icon
    stamp_center = fitz.Point(cx, 480)
    page.draw_circle(stamp_center, 38.0, color=gold, width=1.4)
    page.draw_circle(stamp_center, 33.5, color=navy, width=0.9)
    page.draw_polyline(
        [
            fitz.Point(cx, 452.8),
            fitz.Point(cx + 4.4, 454.5),
            fitz.Point(cx + 4.0, 459.0),
            fitz.Point(cx, 462.2),
            fitz.Point(cx - 4.0, 459.0),
            fitz.Point(cx - 4.4, 454.5),
            fitz.Point(cx, 452.8),
        ],
        color=gold_muted,
        fill=gold,
        width=0.8,
    )
    _insert_centered_text(page, 472, "QUIZMIND", fontname="hebo", fontsize=6.6, color=gold_muted, center_x=cx)
    _insert_centered_text(page, 486, "VERIFIED", fontname="tibo", fontsize=9.2, color=navy, center_x=cx)
    _insert_centered_text(page, 499, cert["issued_at"].strftime("%Y"), fontname="hebo", fontsize=7.5, color=muted, center_x=cx)

    # Right: Vector QR Box + Verification label with mini QR icon
    qr_matrix = generate_qr_matrix(verify_url)
    dim = len(qr_matrix)
    qr_box_size = 86.0
    qr_pad = 5.0
    qr_inner = qr_box_size - 2.0 * qr_pad
    module = qr_inner / float(dim)

    qr_x0 = page_w - 238.0
    qr_y0 = 434.0
    qr_rect = fitz.Rect(qr_x0, qr_y0, qr_x0 + qr_box_size, qr_y0 + qr_box_size)
    page.draw_rect(qr_rect, color=_hex_rgb("#cbd5e1"), fill=white, width=0.9)
    for r_idx, row in enumerate(qr_matrix):
        for c_idx, dark in enumerate(row):
            if dark:
                mx0 = qr_x0 + qr_pad + c_idx * module
                my0 = qr_y0 + qr_pad + r_idx * module
                page.draw_rect(
                    fitz.Rect(mx0, my0, mx0 + module + 0.08, my0 + module + 0.08),
                    color=None,
                    fill=dark_qr,
                )

    cap_x = qr_x0 + qr_box_size + 11.0
    # Mini QR icon
    qi_x, qi_y = cap_x, 454.5
    page.draw_rect(fitz.Rect(qi_x, qi_y, qi_x + 3.4, qi_y + 3.4), color=navy, width=0.75)
    page.draw_rect(fitz.Rect(qi_x + 4.4, qi_y, qi_x + 7.8, qi_y + 3.4), color=navy, width=0.75)
    page.draw_rect(fitz.Rect(qi_x, qi_y + 4.4, qi_x + 3.4, qi_y + 7.8), color=navy, width=0.75)
    page.draw_rect(fitz.Rect(qi_x + 4.8, qi_y + 4.8, qi_x + 6.2, qi_y + 6.2), color=navy, fill=navy)
    page.draw_rect(fitz.Rect(qi_x + 6.4, qi_y + 6.4, qi_x + 7.8, qi_y + 7.8), color=navy, fill=navy)
    page.insert_text(fitz.Point(cap_x + 11.5, 462), "Verify Credential", fontname="hebo", fontsize=9.5, color=ink)
    page.insert_text(fitz.Point(cap_x, 476), "Scan QR or visit:", fontname="helv", fontsize=8.5, color=muted)
    page.insert_text(fitz.Point(cap_x, 492), cert_code, fontname="cobo", fontsize=8.2, color=navy)

    link_rect = fitz.Rect(qr_x0, qr_y0, page_w - 50.0, qr_y0 + qr_box_size)
    page.insert_link({"kind": fitz.LINK_URI, "from": link_rect, "uri": verify_url})

    pdf_bytes = doc.tobytes(garbage=3, deflate=True)
    doc.close()
    return pdf_bytes

