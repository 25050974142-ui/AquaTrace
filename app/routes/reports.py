from io import BytesIO
import os

from flask import Blueprint, abort, g, send_file
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from xml.sax.saxutils import escape

from app.models import TestResult
from app.routes.auth import role_required
from app.services.hasil import REVIEW_STATUS_LABELS, result_parameter_context, warga_can_view_result
from app.services.ika import calculate_ika

reports_bp = Blueprint("reports", __name__, url_prefix="/reports")


def _register_pdf_font():
    font_name = "AquaTraceReport"
    if font_name in pdfmetrics.getRegisteredFontNames():
        return font_name
    import reportlab

    font_path = os.path.join(
        os.path.dirname(reportlab.__file__), "fonts", "Vera.ttf"
    )
    if os.path.exists(font_path):
        pdfmetrics.registerFont(TTFont(font_name, font_path))
        return font_name
    return "Helvetica"


@reports_bp.get("/results/<int:result_id>.pdf")
@role_required("warga", "petugas_lab", "admin")
def result_pdf(result_id):
    result = TestResult.query.filter_by(id=result_id).first_or_404()
    if g.user.role == "warga" and not warga_can_view_result(result, g.user.id):
        abort(404)

    source = result.source
    result_context = result_parameter_context(result)
    score = (
        calculate_ika(result.ph, result.tds_mgl, result.kekeruhan_ntu)
        if result.kekeruhan_ntu is not None
        else None
    )
    font_name = _register_pdf_font()
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "ReportTitle",
        parent=styles["Title"],
        fontName=font_name,
        alignment=TA_CENTER,
        textColor=colors.HexColor("#0b3b60"),
        spaceAfter=8 * mm,
    )
    body_style = ParagraphStyle(
        "ReportBody", parent=styles["BodyText"], fontName=font_name, leading=15
    )
    heading_style = ParagraphStyle(
        "ReportHeading",
        parent=styles["Heading2"],
        fontName=font_name,
        textColor=colors.HexColor("#0b3b60"),
    )
    safe = lambda value: escape(str(value if value not in (None, "") else "—"))
    story = [
        Paragraph("AquaTrace · Laporan Hasil Uji", title_style),
        Paragraph("Identitas sumber air", heading_style),
        Paragraph(f"Nama: {safe(source.nama)}", body_style),
        Paragraph(f"Jenis: {safe(source.tipe)}", body_style),
        Paragraph(
            f"Wilayah: {safe(source.region.nama if source.region else None)}",
            body_style,
        ),
        Paragraph(f"ID hasil: #{safe(result.id)}", body_style),
        Paragraph(
            f"ID sampel: #{safe(result.sample_id)}"
            if result.sample_id is not None
            else "ID sampel: —",
            body_style,
        ),
        Spacer(1, 4 * mm),
        Paragraph("Hasil pengujian", heading_style),
    ]
    values = [
        ["Parameter", "Hasil", "Satuan", "Pembanding", "Interpretasi"],
    ]
    for parameter in result_context["parameters"]:
        values.append(
            [
                parameter["name"],
                f"{parameter['value']:g}",
                parameter["unit"] or "—",
                parameter["comparison"] or "Belum tersedia",
                (
                    "Dalam rentang screening"
                    if parameter["matches"] is True
                    else "Di luar rentang screening"
                    if parameter["matches"] is False
                    else "Belum diklasifikasikan"
                ),
            ]
        )
    table = Table(
        values,
        colWidths=[35 * mm, 25 * mm, 20 * mm, 42 * mm, 48 * mm],
        repeatRows=1,
    )
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0b3b60")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, -1), font_name),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#dce6ec")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f5f8fa")]),
                ("PADDING", (0, 0), (-1, -1), 8),
            ]
        )
    )
    story.extend(
        [
            table,
            Spacer(1, 5 * mm),
            Paragraph(
                f"Status telaah: {safe(REVIEW_STATUS_LABELS.get(result.review_status, result.review_status))}",
                body_style,
            ),
            Paragraph(
                f"Indikasi screening AquaTrace: {safe(result.vonis or 'Belum diklasifikasikan')}",
                body_style,
            ),
            Paragraph(
                (
                    f"Pembanding yang tersimpan: {safe(result_context['reference'])}. "
                    "Perbandingan ini adalah screening internal dan bukan "
                    "pernyataan kepatuhan terhadap baku mutu resmi."
                    if result_context["comparison_available"]
                    else "Pembanding baku mutu tidak tersedia untuk hasil ini; "
                    "hasil tidak diklasifikasikan berdasarkan standar."
                ),
                body_style,
            ),
            Paragraph(f"Alasan diagnosis: {safe(result.jejak_keputusan)}", body_style),
            Paragraph(
                (
                    f"Skor IKA AquaTrace: {score['score']}/100 · {score['category']}"
                    if score
                    else "Skor IKA AquaTrace tidak tersedia karena data kekeruhan "
                    "tidak dipublikasikan."
                ),
                body_style,
            ),
            Paragraph(
                "Skor IKA merupakan indikator screening internal, bukan sertifikasi "
                "atau pengganti pemeriksaan laboratorium lengkap.",
                body_style,
            ),
            Spacer(1, 4 * mm),
            Paragraph(f"Waktu pengujian: {safe(result.created_at)}", body_style),
            Paragraph(
                f"Petugas penelaah: {safe(result.reviewer.nama if result.reviewer else None)}",
                body_style,
            ),
            Paragraph(
                f"Petugas penguji: {safe(result.tester.nama if result.tester else None)}",
                body_style,
            ),
        ]
    )
    output = BytesIO()
    document = SimpleDocTemplate(
        output,
        pagesize=A4,
        rightMargin=20 * mm,
        leftMargin=20 * mm,
        topMargin=20 * mm,
        bottomMargin=20 * mm,
        title=f"Laporan hasil uji AquaTrace {result.id}",
    )
    document.build(story)
    output.seek(0)
    return send_file(
        output,
        mimetype="application/pdf",
        as_attachment=True,
        download_name=f"aquatrace-hasil-uji-{result.id}.pdf",
    )
