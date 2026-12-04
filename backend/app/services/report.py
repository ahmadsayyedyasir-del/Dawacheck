"""Printable pharmacist report (HTML). Pure: no database, no web code."""
from html import escape
from app.services.compare import overall_colour

# One plain sentence for each status that is not fine. The word "safe" is never used.
REASONS = {
    "ALERT_MATCH": "The batch number is listed in a DRAP alert. Contact a pharmacist before use.",
    "POSSIBLE_MATCH": "The batch number is close to one in a DRAP alert. Recheck the batch number.",
    "UNREADABLE": "The batch number could not be read from the photo.",
    "EXPIRED": "The expiry date has passed.",
    "EXPIRES_SOON": "The expiry date is within 90 days.",
    "UNKNOWN": "The expiry date could not be read.",
    "STRENGTH_DIFFERS": "The strength on the pack is different from the prescription.",
    "CHECK_WITH_PHARMACIST": "The name or strength could not be matched with the prescription.",
    "SAME_GENERIC_DIFFERENT_BRAND": "Same generic medicine, but a different brand than the prescription.",
    "NOT_ON_PRESCRIPTION": "This pack is not on the prescription.",
}

NO_PROBLEM = "No problem found in what we could read. Confirm with your pharmacist."


def pack_status(alert_status, expiry_status, line_status=None):
    """Return (colour, reasons) for one pack. colour is RED, AMBER or GREY."""
    statuses = [alert_status, expiry_status]
    if line_status:
        statuses.append(line_status)
    colour = overall_colour(statuses)
    reasons = [REASONS[s] for s in statuses if s in REASONS]
    if not reasons:
        reasons = [NO_PROBLEM]
    return colour, reasons

DISCLAIMER_EN = "Not medical advice. Confirm every medicine with a pharmacist."
DISCLAIMER_UR = "یہ ایپ طبی مشورہ نہیں ہے۔ ہر دوا کی تصدیق فارماسسٹ سے کریں۔"

LABELS = {
    "RED": "RED: problem found",
    "AMBER": "AMBER: needs checking",
    "GREY": "GREY: no problem found in what we could read",
}

CSS = """
@page { size: A4; margin: 15mm; }
body { font-family: Arial, sans-serif; font-size: 12pt; color: #111; }
h1 { font-size: 20pt; margin: 0 0 4px 0; }
h2 { font-size: 14pt; margin: 18px 0 6px 0; }
table { width: 100%; border-collapse: collapse; }
th, td { border: 1px solid #555; padding: 4px 6px; text-align: left; }
.pack { border: 2px solid #555; padding: 8px; margin-bottom: 10px; page-break-inside: avoid; }
.pack.red { border-color: #b00020; }
.pack.amber { border-color: #b36b00; }
.status { font-weight: bold; }
.urdu { direction: rtl; text-align: right; font-size: 14pt; white-space: pre-line;
        font-family: "Noto Nastaliq Urdu", "Jameel Noori Nastaleeq", Tahoma, serif; }
.disclaimer { margin-top: 20px; border-top: 1px solid #555; padding-top: 8px; }
* { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
"""


def _t(value):
    """Escaped text, or a dash when empty."""
    if value is None or value == "":
        return "-"
    return escape(str(value))


def _line_status_for_pack(pack_id, compare):
    for r in compare["results"]:
        if r["pack_id"] == pack_id:
            return r["status"]
    for x in compare["extra_packs"]:
        if x["pack_id"] == pack_id:
            return x["status"]
    return None


def _pack_html(pack, compare):
    line_status = _line_status_for_pack(pack["id"], compare)
    colour, reasons = pack_status(pack["alert_status"], pack["expiry_status"], line_status)
    title = " ".join(x for x in (pack["brand_name"], pack["strength"]) if x) or "Name not readable"
    items = "".join(f"<li>{escape(r)}</li>" for r in reasons)
    alert = f"<p>DRAP alert no: {_t(pack.get('alert_no'))}</p>" if pack.get("alert_no") else ""
    return (
        f'<section class="pack {colour.lower()}">'
        f"<h3>{escape(title)}</h3>"
        f"<p>Batch: {_t(pack['batch_no'])} &nbsp; Expiry: {_t(pack['exp_raw'])}</p>"
        f'<p class="status">{escape(LABELS[colour])}</p>'
        f"<ul>{items}</ul>{alert}"
        "</section>"
    )


def build_report_html(check_id, created_at, lines, packs, compare):
    line_rows = "".join(
        "<tr>"
        f"<td>{_t(ln['line_no'])}</td><td>{_t(ln['drug_text'])}</td><td>{_t(ln['strength'])}</td>"
        f"<td>{_t(ln['frequency_raw'])}</td><td>{_t(ln['duration_raw'])}</td>"
        "</tr>"
        for ln in lines
    )
    if not line_rows:
        line_rows = '<tr><td colspan="5">No confirmed prescription lines.</td></tr>'
    pack_cards = "".join(_pack_html(p, compare) for p in packs) or "<p>No packs were checked.</p>"
    overall = compare["overall"]

    return (
        '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">'
        "<title>DawaCheck Rx: report for the pharmacist</title>"
        f"<style>{CSS}</style></head><body>"
        "<h1>DawaCheck Rx: report for the pharmacist</h1>"
        f"<p>Check no: {_t(check_id)} &nbsp; Date: {_t(created_at)}</p>"
        f'<p class="status">Overall: {escape(LABELS[overall])}</p>'
        "<h2>Prescription lines (confirmed by the user)</h2>"
        "<table><tr><th>No</th><th>Medicine</th><th>Strength</th><th>How often</th><th>How long</th></tr>"
        f"{line_rows}</table>"
        "<h2>Medicine packs</h2>"
        f"{pack_cards}"
        "<h2>Schedule (Urdu)</h2>"
        f'<p class="urdu" lang="ur" dir="rtl">{_t(compare.get("urdu_summary"))}</p>'
        '<div class="disclaimer">'
        f"<p>{escape(DISCLAIMER_EN)}</p>"
        f'<p class="urdu" lang="ur" dir="rtl">{escape(DISCLAIMER_UR)}</p>'
        "</div></body></html>"
    )