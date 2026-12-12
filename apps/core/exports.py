"""One report shape -> CSV, Excel, PDF and printable HTML.

A section is {"title": str, "columns": [..], "rows": [[..]], "summary": [(label, value)]}.
"""
import csv
import io
from decimal import Decimal
from xml.sax.saxutils import escape

from django.http import HttpResponse
from django.shortcuts import render

from apps.settings_app.models import GymSettings

from .pdf import report_pdf
from .utils import fmt, log


def safe_cell(value):
    """Block spreadsheet formula injection from user-entered text."""
    if isinstance(value, (int, float, Decimal)):
        return value
    text = fmt(value)
    if text != "-" and text.startswith(("=", "+", "-", "@", "\t", "\r")):
        return "'" + text
    return text


def _attachment(content, content_type, filename):
    response = HttpResponse(content, content_type=content_type)
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response


def export(request, title, sections, filename, subtitle=""):
    kind = request.GET.get("format", "print")
    if kind != "print":
        log(request.user, "Exported report", title, kind)
    if kind == "csv":
        out = io.StringIO()
        writer = csv.writer(out)
        writer.writerow([safe_cell(GymSettings.load().title), title, subtitle])
        for section in sections:
            writer.writerow([])
            writer.writerow([section["title"]])
            writer.writerow(section["columns"])
            writer.writerows([[safe_cell(c) for c in row] for row in section["rows"]])
            writer.writerows([[label, safe_cell(value)] for label, value in section.get("summary", [])])
        return _attachment("﻿" + out.getvalue(), "text/csv; charset=utf-8", f"{filename}.csv")
    if kind == "xlsx":
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill

        book = Workbook()
        book.remove(book.active)
        for section in sections:
            sheet = book.create_sheet("".join(c for c in section["title"] if c not in r"[]:*?/\\")[:31])
            sheet.append([f"{GymSettings.load().title} - {title}"])
            sheet["A1"].font = Font(bold=True, size=14)
            sheet.append([subtitle])
            sheet.append(section["columns"])
            for cell in sheet[3]:
                cell.font = Font(bold=True, color="FFFFFF")
                cell.fill = PatternFill("solid", fgColor="1F1F24")
            for row in section["rows"]:
                sheet.append([safe_cell(c) for c in row])
            for label, value in section.get("summary", []):
                sheet.append([label, safe_cell(value)])
            for index, _ in enumerate(section["columns"]):
                sheet.column_dimensions[chr(65 + index) if index < 26 else "A" + chr(39 + index)].width = 20
        out = io.BytesIO()
        book.save(out)
        return _attachment(out.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                           f"{filename}.xlsx")
    if kind == "pdf":
        return _attachment(report_pdf(title, subtitle, sections), "application/pdf", f"{filename}.pdf")
    printable = [{**s, "rows": [[fmt(c) for c in row] for row in s["rows"]]} for s in sections]
    return render(request, "reports/print.html", {"title": title, "subtitle": subtitle, "sections": printable})
