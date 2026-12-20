"""Report Generator for Project DARKMATTER (PDF, DOCX, HTML).

Generates:
- Executive Governance Summary Report
- Detailed Investigation Case Report
"""

import html
import io
import json
from datetime import datetime, timezone

from docx import Document
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


LAB_BANNER_TEXT = "LAB / FICTIONAL DATA ONLY — Project DARKMATTER Academic Prototype"


def build_executive_report(summary: dict, format_type: str = "pdf") -> tuple[bytes, str, str]:
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    fmt = format_type.lower()

    if fmt == "html":
        html_doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>DARKMATTER Executive Governance Report</title>
<style>
  body {{ font-family: Segoe UI, Arial, sans-serif; margin: 32px; color: #0f172a; background: #fff; }}
  .banner {{ background: #fef3c7; border: 1px solid #f59e0b; padding: 10px 14px; font-weight: 700; color: #92400e; margin-bottom: 20px; border-radius: 6px; }}
  h1 {{ color: #1e3a8a; margin-bottom: 4px; }}
  .meta {{ color: #475569; margin-bottom: 20px; font-size: 13px; }}
  table {{ border-collapse: collapse; width: 100%; margin: 14px 0 24px; }}
  th, td {{ border: 1px solid #cbd5e1; padding: 8px 10px; text-align: left; font-size: 13px; }}
  th {{ background: #f1f5f9; }}
</style>
</head>
<body>
  <div class="banner">{html.escape(LAB_BANNER_TEXT)}</div>
  <h1>Project DARKMATTER — Executive Governance Summary</h1>
  <div class="meta">Generated: {now_str} | Total Activities Evaluated: {summary['total_activities']}</div>
  <h2>Decision State Breakdown</h2>
  <table>
    <tr><th>Decision State</th><th>Count</th></tr>
    {"".join(f"<tr><td>{html.escape(k)}</td><td>{v}</td></tr>" for k, v in summary['by_state'].items())}
  </table>
  <h2>Department Breakdown</h2>
  <table>
    <tr><th>Department</th><th>Total</th><th>Likely Violations</th><th>Needs Review</th></tr>
    {"".join(f"<tr><td>{html.escape(d['department'])}</td><td>{d['total']}</td><td>{d['likely_violation']}</td><td>{d['needs_review']}</td></tr>" for d in summary['by_department'])}
  </table>
  <h2>Vendor Exposure &amp; Open Cases</h2>
  <p>Open / Active Governance Cases: <strong>{summary['open_cases']}</strong></p>
  <table>
    <tr><th>Vendor</th><th>Contract End</th><th>DSA</th><th>Total Events</th><th>Violations</th></tr>
    {"".join(f"<tr><td>{html.escape(v['name'])}</td><td>{html.escape(v['contract_end'])}</td><td>{'Yes' if v['dsa_flag'] else 'No'}</td><td>{v['events']}</td><td>{v['violations']}</td></tr>" for v in summary['vendor_exposure'])}
  </table>
</body>
</html>"""
        return html_doc.encode("utf-8"), "text/html; charset=utf-8", "darkmatter_executive_summary.html"

    if fmt == "docx":
        doc = Document()
        doc.add_paragraph(LAB_BANNER_TEXT)
        doc.add_heading("Project DARKMATTER — Executive Governance Summary", level=1)
        doc.add_paragraph(f"Generated: {now_str} | Total Activities: {summary['total_activities']} | Open Cases: {summary['open_cases']}")

        doc.add_heading("Decision State Breakdown", level=2)
        t1 = doc.add_table(rows=1, cols=2)
        t1.rows[0].cells[0].text = "State"
        t1.rows[0].cells[1].text = "Count"
        for k, v in summary["by_state"].items():
            row = t1.add_row().cells
            row[0].text = str(k)
            row[1].text = str(v)

        doc.add_heading("Department Breakdown", level=2)
        t2 = doc.add_table(rows=1, cols=4)
        for i, h in enumerate(["Department", "Total", "Likely Violations", "Needs Review"]):
            t2.rows[0].cells[i].text = h
        for d in summary["by_department"]:
            row = t2.add_row().cells
            row[0].text = str(d["department"])
            row[1].text = str(d["total"])
            row[2].text = str(d["likely_violation"])
            row[3].text = str(d["needs_review"])

        doc.add_heading("Vendor Exposure", level=2)
        t3 = doc.add_table(rows=1, cols=5)
        for i, h in enumerate(["Vendor", "Contract End", "DSA", "Events", "Violations"]):
            t3.rows[0].cells[i].text = h
        for v in summary["vendor_exposure"]:
            row = t3.add_row().cells
            row[0].text = str(v["name"])
            row[1].text = str(v["contract_end"])
            row[2].text = "Yes" if v["dsa_flag"] else "No"
            row[3].text = str(v["events"])
            row[4].text = str(v["violations"])

        buf = io.BytesIO()
        doc.save(buf)
        return buf.getvalue(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "darkmatter_executive_summary.docx"

    # Default: PDF
    buf = io.BytesIO()
    pdf = SimpleDocTemplate(buf, pagesize=letter, topMargin=36, bottomMargin=36)
    styles = getSampleStyleSheet()
    banner_style = ParagraphStyle("Banner", parent=styles["Normal"], backColor=colors.HexColor("#FEF3C7"), textColor=colors.HexColor("#92400E"), fontName="Helvetica-Bold", fontSize=9, leading=14)
    elems = [
        Paragraph(LAB_BANNER_TEXT, banner_style),
        Spacer(1, 10),
        Paragraph("Project DARKMATTER — Executive Governance Summary", styles["Title"]),
        Paragraph(f"Generated: {now_str} | Total Activities: {summary['total_activities']} | Open Cases: {summary['open_cases']}", styles["Normal"]),
        Spacer(1, 14),
        Paragraph("Decision State Breakdown", styles["Heading2"]),
    ]
    t1_data = [["Decision State", "Count"]] + [[k, str(v)] for k, v in summary["by_state"].items()]
    t1 = Table(t1_data, colWidths=[260, 120])
    t1.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E3A8A")), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white), ("GRID", (0, 0), (-1, -1), 0.5, colors.grey)]))
    elems.extend([t1, Spacer(1, 14), Paragraph("Department Exposure", styles["Heading2"])])

    t2_data = [["Department", "Total", "Likely Violations", "Needs Review"]] + [
        [d["department"], str(d["total"]), str(d["likely_violation"]), str(d["needs_review"])] for d in summary["by_department"]
    ]
    t2 = Table(t2_data, colWidths=[180, 70, 110, 100])
    t2.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E3A8A")), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white), ("GRID", (0, 0), (-1, -1), 0.5, colors.grey)]))
    elems.extend([t2, Spacer(1, 14), Paragraph("Third-Party Vendor Exposure", styles["Heading2"])])

    t3_data = [["Vendor", "Contract End", "DSA", "Events", "Violations"]] + [
        [v["name"], v["contract_end"], "Yes" if v["dsa_flag"] else "No", str(v["events"]), str(v["violations"])] for v in summary["vendor_exposure"]
    ]
    t3 = Table(t3_data, colWidths=[170, 90, 50, 70, 80])
    t3.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E3A8A")), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white), ("GRID", (0, 0), (-1, -1), 0.5, colors.grey)]))
    elems.append(t3)

    pdf.build(elems)
    return buf.getvalue(), "application/pdf", "darkmatter_executive_summary.pdf"


def build_case_report(case_data: dict, format_type: str = "pdf") -> tuple[bytes, str, str]:
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    fmt = format_type.lower()
    six_q = case_data.get("six_questions", {})
    cid = case_data["case_id"]

    if fmt == "html":
        notes_html = "".join(
            f"<li><strong>{html.escape(n['author'])}</strong> ({html.escape(str(n['created_at']))}): {html.escape(n['note_text'])}</li>"
            for n in case_data.get("notes", [])
        ) or "<li>No notes recorded.</li>"
        html_doc = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8" /><title>Case Report {html.escape(cid)}</title>
<style>
  body {{ font-family: Segoe UI, Arial, sans-serif; margin: 32px; color: #0f172a; }}
  .banner {{ background: #fef3c7; border: 1px solid #f59e0b; padding: 10px 14px; font-weight: 700; color: #92400e; margin-bottom: 20px; border-radius: 6px; }}
  h1 {{ color: #1e3a8a; }}
  .card {{ border: 1px solid #cbd5e1; border-radius: 6px; padding: 14px; margin-bottom: 14px; }}
</style></head><body>
  <div class="banner">{html.escape(LAB_BANNER_TEXT)}</div>
  <h1>Case Investigation Report: {html.escape(cid)}</h1>
  <p><strong>Title:</strong> {html.escape(case_data['title'])} | <strong>Status:</strong> {html.escape(case_data['status'])} | <strong>Priority:</strong> {html.escape(case_data['priority'])} | <strong>Assignee:</strong> {html.escape(case_data.get('assignee') or 'Unassigned')}</p>
  <p><strong>Original Decision State:</strong> {html.escape(case_data['decision_state'])} | <strong>Reviewer Override:</strong> {html.escape(case_data.get('reviewer_override_state') or 'None')}</p>
  <p><strong>Closure Reason:</strong> {html.escape(case_data.get('closure_reason') or 'N/A (not closed)')} | <strong>Generated:</strong> {now_str}</p>
  <div class="card"><h3>1. What happened?</h3><p>{html.escape(six_q.get('what_happened', ''))}</p></div>
  <div class="card"><h3>2. Which policy applies?</h3><p>{html.escape(six_q.get('which_policy_applies', ''))}</p></div>
  <div class="card"><h3>3. Who owns the data?</h3><p>{html.escape(six_q.get('who_owns_the_data', ''))}</p></div>
  <div class="card"><h3>4. What evidence supports it?</h3><pre>{html.escape(json.dumps(six_q.get('what_evidence_supports_it', {}), indent=2))}</pre></div>
  <div class="card"><h3>5. What remains uncertain?</h3><p>{html.escape(', '.join(six_q.get('what_remains_uncertain', [])))}</p></div>
  <div class="card"><h3>6. What action is required?</h3><p>{html.escape(six_q.get('what_action_is_required', ''))}</p></div>
  <div class="card"><h3>Investigation Notes</h3><ul>{notes_html}</ul></div>
</body></html>"""
        return html_doc.encode("utf-8"), "text/html; charset=utf-8", f"case_report_{cid}.html"

    if fmt == "docx":
        doc = Document()
        doc.add_paragraph(LAB_BANNER_TEXT)
        doc.add_heading(f"Case Investigation Report: {cid}", level=1)
        doc.add_paragraph(f"Title: {case_data['title']}")
        doc.add_paragraph(f"Status: {case_data['status']} | Priority: {case_data['priority']} | Assignee: {case_data.get('assignee') or 'Unassigned'}")
        doc.add_paragraph(f"Original Decision: {case_data['decision_state']} | Reviewer Override: {case_data.get('reviewer_override_state') or 'None'}")
        doc.add_paragraph(f"Closure Reason: {case_data.get('closure_reason') or 'N/A'}")

        doc.add_heading("Six-Question Investigation Framework", level=2)
        doc.add_paragraph(f"1. What happened? {six_q.get('what_happened', '')}")
        doc.add_paragraph(f"2. Which policy applies? {six_q.get('which_policy_applies', '')}")
        doc.add_paragraph(f"3. Who owns the data? {six_q.get('who_owns_the_data', '')}")
        doc.add_paragraph(f"4. Evidence: {json.dumps(six_q.get('what_evidence_supports_it', {}))}")
        doc.add_paragraph(f"5. Uncertainty: {', '.join(six_q.get('what_remains_uncertain', []))}")
        doc.add_paragraph(f"6. Required action: {six_q.get('what_action_is_required', '')}")

        doc.add_heading("Case Notes", level=2)
        for n in case_data.get("notes", []):
            doc.add_paragraph(f"[{n['created_at']}] {n['author']}: {n['note_text']}")

        buf = io.BytesIO()
        doc.save(buf)
        return buf.getvalue(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document", f"case_report_{cid}.docx"

    buf = io.BytesIO()
    pdf = SimpleDocTemplate(buf, pagesize=letter, topMargin=36, bottomMargin=36)
    styles = getSampleStyleSheet()
    banner_style = ParagraphStyle("Banner", parent=styles["Normal"], backColor=colors.HexColor("#FEF3C7"), textColor=colors.HexColor("#92400E"), fontName="Helvetica-Bold", fontSize=9, leading=14)
    elems = [
        Paragraph(LAB_BANNER_TEXT, banner_style),
        Spacer(1, 10),
        Paragraph(f"Case Investigation Report: {html.escape(cid)}", styles["Title"]),
        Paragraph(f"Title: {html.escape(case_data['title'])}", styles["Normal"]),
        Paragraph(f"Status: {case_data['status']} | Priority: {case_data['priority']} | Assignee: {case_data.get('assignee') or 'Unassigned'}", styles["Normal"]),
        Paragraph(f"Original Decision: {case_data['decision_state']} | Override: {case_data.get('reviewer_override_state') or 'None'}", styles["Normal"]),
        Paragraph(f"Closure Reason: {html.escape(case_data.get('closure_reason') or 'N/A')} | Generated: {now_str}", styles["Normal"]),
        Spacer(1, 12),
        Paragraph("1. What happened?", styles["Heading3"]),
        Paragraph(html.escape(six_q.get("what_happened", "")), styles["Normal"]),
        Paragraph("2. Which policy applies?", styles["Heading3"]),
        Paragraph(html.escape(six_q.get("which_policy_applies", "")), styles["Normal"]),
        Paragraph("3. Who owns the data?", styles["Heading3"]),
        Paragraph(html.escape(six_q.get("who_owns_the_data", "")), styles["Normal"]),
        Paragraph("4. What evidence supports it?", styles["Heading3"]),
        Paragraph(html.escape(json.dumps(six_q.get("what_evidence_supports_it", {}))), styles["Normal"]),
        Paragraph("5. What remains uncertain?", styles["Heading3"]),
        Paragraph(html.escape("; ".join(six_q.get("what_remains_uncertain", []))), styles["Normal"]),
        Paragraph("6. What action is required?", styles["Heading3"]),
        Paragraph(html.escape(six_q.get("what_action_is_required", "")), styles["Normal"]),
    ]
    pdf.build(elems)
    return buf.getvalue(), "application/pdf", f"case_report_{cid}.pdf"


def build_endpoint_report(endpoints: list[dict], format_type: str = "pdf") -> tuple[bytes, str, str]:
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    fmt = format_type.lower()

    if fmt == "html":
        rows = "".join(
            f"<tr><td>{html.escape(e['endpoint_id'])}</td><td>{html.escape(e['device_name'])}</td>"
            f"<td>{html.escape(e['os_version'])}</td><td>{html.escape(e.get('enrolled_user') or '—')}</td>"
            f"<td>{html.escape(e['status'])}</td><td>{html.escape(e['monitoring_status'])}</td>"
            f"<td>{html.escape(e['sync_status'])}</td><td>{html.escape(e.get('last_seen_at') or 'Never')}</td></tr>"
            for e in endpoints
        ) or "<tr><td colspan='8'>No endpoints enrolled.</td></tr>"
        doc_html = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8" /><title>DARKMATTER Endpoint Fleet Report</title>
<style>
  body {{ font-family: Segoe UI, Arial, sans-serif; margin: 32px; color: #0f172a; }}
  h1 {{ color: #1e3a8a; }}
  table {{ border-collapse: collapse; width: 100%; margin-top: 16px; }}
  th, td {{ border: 1px solid #cbd5e1; padding: 8px 10px; font-size: 12.5px; text-align: left; }}
  th {{ background: #f1f5f9; }}
</style></head><body>
  <h1>Project DARKMATTER — Endpoint Fleet &amp; Monitoring Report</h1>
  <p>Generated: {now_str} | Enrolled Endpoints: {len(endpoints)}</p>
  <table>
    <tr><th>Endpoint ID</th><th>Device</th><th>OS</th><th>User</th><th>Status</th><th>Monitoring</th><th>Sync</th><th>Last Seen</th></tr>
    {rows}
  </table>
</body></html>"""
        return doc_html.encode("utf-8"), "text/html; charset=utf-8", "darkmatter_endpoints_report.html"

    if fmt == "docx":
        doc = Document()
        doc.add_heading("Project DARKMATTER — Endpoint Fleet & Monitoring Report", level=1)
        doc.add_paragraph(f"Generated: {now_str} | Total Endpoints: {len(endpoints)}")
        tbl = doc.add_table(rows=1, cols=7)
        for i, h in enumerate(["Endpoint ID", "Device", "OS", "User", "Status", "Monitoring", "Sync"]):
            tbl.rows[0].cells[i].text = h
        for e in endpoints:
            row = tbl.add_row().cells
            row[0].text = e["endpoint_id"]
            row[1].text = e["device_name"]
            row[2].text = e["os_version"]
            row[3].text = e.get("enrolled_user") or "—"
            row[4].text = e["status"]
            row[5].text = e["monitoring_status"]
            row[6].text = e["sync_status"]
        buf = io.BytesIO()
        doc.save(buf)
        return buf.getvalue(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "darkmatter_endpoints_report.docx"

    buf = io.BytesIO()
    pdf = SimpleDocTemplate(buf, pagesize=letter, topMargin=36, bottomMargin=36)
    styles = getSampleStyleSheet()
    elems = [
        Paragraph("Project DARKMATTER — Endpoint Fleet & Monitoring Report", styles["Title"]),
        Paragraph(f"Generated: {now_str} | Total Endpoints: {len(endpoints)}", styles["Normal"]),
        Spacer(1, 12),
    ]
    data = [["Endpoint ID", "Device", "User", "Status", "Monitoring", "Sync"]] + [
        [e["endpoint_id"], e["device_name"], e.get("enrolled_user") or "—", e["status"], e["monitoring_status"], e["sync_status"]]
        for e in endpoints
    ]
    if len(data) == 1:
        data.append(["No endpoints enrolled", "", "", "", "", ""])
    t = Table(data, colWidths=[95, 115, 85, 75, 85, 75])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E3A8A")), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white), ("GRID", (0, 0), (-1, -1), 0.5, colors.grey)]))
    elems.append(t)
    pdf.build(elems)
    return buf.getvalue(), "application/pdf", "darkmatter_endpoints_report.pdf"
