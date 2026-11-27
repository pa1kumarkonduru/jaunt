#!/usr/bin/env python3
"""Build the client-facing JAUNT PDF with live dashboard screenshots."""

from pathlib import Path

from PIL import Image
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.platypus import (
    BaseDocTemplate,
    Frame,
    Image as RLImage,
    KeepTogether,
    PageBreak,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "submission" / "JAUNT Client Guide for client.pdf"
SHOTS = ROOT / "docs" / "client-guide"

INK = colors.HexColor("#111827")
MUTED = colors.HexColor("#667085")
NAVY = colors.HexColor("#17212E")
BLUE = colors.HexColor("#2C7FB8")
GREEN = colors.HexColor("#276749")
RED = colors.HexColor("#D64545")
AMBER = colors.HexColor("#B7791F")
PALE = colors.HexColor("#F4F7FA")
GRID = colors.HexColor("#D9D9D9")


def setup_styles():
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(
        name="GuideTitle", parent=styles["Title"], fontName="Helvetica-Bold", fontSize=25,
        leading=30, textColor=colors.black, alignment=TA_LEFT, spaceAfter=5,
    ))
    styles.add(ParagraphStyle(
        name="GuideSubtitle", parent=styles["Normal"], fontName="Helvetica", fontSize=13,
        leading=17, textColor=MUTED, spaceAfter=18,
    ))
    styles.add(ParagraphStyle(
        name="H1Guide", parent=styles["Heading1"], fontName="Helvetica-Bold", fontSize=17,
        leading=21, textColor=colors.black, spaceBefore=8, spaceAfter=7,
    ))
    styles.add(ParagraphStyle(
        name="H2Guide", parent=styles["Heading2"], fontName="Helvetica-Bold", fontSize=12.5,
        leading=16, textColor=colors.black, spaceBefore=8, spaceAfter=4,
    ))
    styles.add(ParagraphStyle(
        name="BodyGuide", parent=styles["BodyText"], fontName="Helvetica", fontSize=9.6,
        leading=13.2, textColor=INK, spaceAfter=6,
    ))
    styles.add(ParagraphStyle(
        name="Caption", parent=styles["Normal"], fontName="Helvetica-Oblique", fontSize=8.2,
        leading=10.5, textColor=MUTED, alignment=TA_CENTER, spaceBefore=3, spaceAfter=9,
    ))
    styles.add(ParagraphStyle(
        name="Small", parent=styles["Normal"], fontName="Helvetica", fontSize=8.3,
        leading=11, textColor=INK, spaceAfter=3,
    ))
    styles.add(ParagraphStyle(
        name="SmallHeader", parent=styles["Small"], fontName="Helvetica-Bold",
        textColor=colors.white, spaceAfter=0,
    ))
    styles.add(ParagraphStyle(
        name="Step", parent=styles["Normal"], fontName="Helvetica", fontSize=9.2,
        leading=13, textColor=INK, leftIndent=15, firstLineIndent=-11, spaceAfter=3,
    ))
    return styles


STYLES = setup_styles()


def p(text, style="BodyGuide"):
    return Paragraph(text, STYLES[style])


def screenshot(name: str, caption: str, max_height: float = 4.25):
    path = SHOTS / name
    with Image.open(path) as image:
        w, h = image.size
    max_width = 6.95 * inch
    width = min(max_width, max_height * inch * w / h)
    height = width * h / w
    im = RLImage(str(path), width=width, height=height)
    im.hAlign = "CENTER"
    return [im, p(caption, "Caption")]


def rule(canvas, doc):
    canvas.saveState()
    canvas.setStrokeColor(colors.HexColor("#4577C6"))
    canvas.setLineWidth(0.8)
    canvas.line(doc.leftMargin, letter[1] - 52, letter[0] - doc.rightMargin, letter[1] - 52)
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(MUTED)
    canvas.drawRightString(letter[0] - doc.rightMargin, 28, f"JAUNT client guide  |  Page {doc.page}")
    canvas.restoreState()


def make_table(headers, rows, widths):
    header_cells = [p(cell, "SmallHeader") for cell in headers]
    data = [header_cells] + [[p(cell, "Small") for cell in row] for row in rows]
    table = Table(data, colWidths=[w * inch for w in widths], repeatRows=1, hAlign="LEFT")
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), 0.5, GRID),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, PALE]),
    ]))
    return table


def bullets(items):
    return [p(f"•&nbsp;&nbsp;{item}", "Step") for item in items]


def heading(story, text, level=1):
    story.append(p(text, "H1Guide" if level == 1 else "H2Guide"))


def build():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    doc = BaseDocTemplate(
        str(OUT), pagesize=letter,
        leftMargin=0.72 * inch, rightMargin=0.72 * inch,
        topMargin=0.75 * inch, bottomMargin=0.55 * inch,
        title="JAUNT Client Guide",
        author="JAUNT",
    )
    frame = Frame(doc.leftMargin, doc.bottomMargin, doc.width, doc.height, id="main")
    doc.addPageTemplates([PageTemplate(id="client", frames=[frame], onPage=rule)])
    story = []

    story += [
        p("JAUNT Client Guide", "GuideTitle"),
        p("How to explain pedestrian GPS matching case by case", "GuideSubtitle"),
        p("<b>Purpose.</b> This guide explains how to demonstrate JAUNT using the real dashboard. It separates what the system shows from what can be claimed: a GPS trace covered by the local network is not automatically a verified walked route."),
    ]
    story += screenshot("case-00-overview.png", "The live JAUNT dashboard before a scenario or real recording is loaded.", 3.8)
    heading(story, "The key message")
    story.append(p("JAUNT keeps the raw GPS observations visible and proposes a route on a bundled OpenStreetMap pedestrian network. When the evidence is ambiguous, the dashboard shows a warning; the output should not be presented as navigation guidance."))
    story.append(PageBreak())

    heading(story, "Reading the map")
    story += screenshot("case-01-zigzag-hmm.png", "A live controlled zig-zag test. Red is raw GPS; blue dotted is the independently defined reference; dark-teal, ivory-outlined line is the candidate.", 3.6)
    story.append(make_table(
        ["Element", "What to say", "What not to say"],
        [
            ("Red raw GPS", "Readings received from the device.", "This is the exact path walked."),
            ("Blue dotted reference", "Independently defined intended route.", "The matcher created this route."),
            ("Dark-teal candidate", "Path proposed by the selected matcher; ivory is only its outline.", "This is already verified."),
            ("Muted blue-grey network", "Local network available to the matcher.", "Every entrance and path is mapped."),
            ("Amber warning", "Ambiguous or weakly supported result.", "The route is reliable for navigation."),
        ], [1.35, 2.6, 2.55]
    ))
    story.append(PageBreak())

    heading(story, "Case 1  Controlled zig zag demonstration")
    story.append(p("Select <b>Zig-zag GPS around a known route</b>, load it, set Algorithm to <b>hmm</b>, and run matching. HMM is used here for the controlled comparison; the product default is <b>nearest</b>."))
    story += bullets([
        "The red readings intentionally swing around a route to imitate GPS noise.",
        "The reference route was defined before noise was added, which makes the comparison fair.",
        "All 7 observations are recovered; mean reference deviation is 5.08 m and 95th-percentile deviation is 9.39 m.",
        "A low-confidence badge may still appear. It is an ambiguity signal, not a contradiction of the controlled deviation measurement.",
    ])
    heading(story, "What to say", 2)
    story.append(p("This controlled test shows how JAUNT converts deliberately noisy GPS into a close, network-constrained candidate when the intended route is known independently. It demonstrates behaviour under this test condition, not universal real-world navigation accuracy."))
    story += screenshot("case-01b-zigzag-nearest-default.png", "The same known-route scenario using nearest, the product default. Compare modes instead of claiming one is always best.", 2.7)
    story.append(PageBreak())

    heading(story, "Case 2  Real GPX or CSV upload")
    story.append(p("Upload the file. JAUNT compares its coordinates with the bundled regions and selects the region with the strongest local network coverage. Confirm the choice before running the match."))
    story += screenshot("case-02-real-gpx-upload.png", "Real GPX upload at AMK. The dashboard selects singapore-amk from GPS coverage.", 3.5)
    story.append(make_table(
        ["Screen outcome", "Meaning", "Next step"],
        [
            ("Region selected automatically", "The trace overlaps this network better than alternatives.", "Confirm it makes geographic sense."),
            ("High coverage", "Most observations have nearby candidates.", "Call the area supported, not the route correct."),
            ("Unmatched observations", "No candidate is nearby in the selected network.", "Check the region and network completeness."),
        ], [1.65, 2.35, 2.5]
    ))
    story.append(PageBreak())

    heading(story, "Case 3: Low-confidence candidate", 2)
    story.append(p("A continuous route can still disagree with the path actually walked. The AMK partial-loop recording is the honest example: its HMM candidate is low confidence, so it should be discussed as ambiguity rather than navigation evidence."))
    story += screenshot("case-03-low-confidence-amk-hmm.png", "Live AMK low-confidence HMM result. The amber message remains visible because the candidate is not reliable for navigation.", 4.0)
    heading(story, "What to say", 2)
    story.append(p("JAUNT found a possible route, but the data and local network do not support calling it the verified walk. We keep the warning visible, compare the raw GPS and matching modes, and collect stronger reference evidence before making an accuracy claim."))
    story.append(PageBreak())

    heading(story, "Case 4: Choosing a matching mode", 2)
    story.append(make_table(
        ["Mode", "Best used for", "Limitation"],
        [
            ("Nearest default", "Transparent baseline: each reading to its closest edge.", "Parallel paths can create jumps."),
            ("HMM Viterbi", "Continuous candidate using the sequence of observations.", "A connected candidate can still be the wrong connected route."),
            ("Uncertainty-aware HMM", "Cautious candidate that may abstain.", "Lower coverage can be an honest outcome."),
        ], [1.45, 2.55, 2.5]
    ))
    story.append(Spacer(1, 0.14 * inch))
    story += screenshot("case-04a-mode-nearest.png", "Nearest on a parallel-street scenario. It is the product default and the transparent baseline.", 2.15)
    story += screenshot("case-04b-mode-hmm.png", "HMM on the same observations. A continuous route is not automatically the correct route.", 2.15)
    story.append(PageBreak())

    heading(story, "Case 5: Online/offline tiles")
    story.append(p("Online tiles add familiar OpenStreetMap context and attribution. Matching uses the bundled local pedestrian network; switching tiles does not change the algorithm or improve a route result."))
    story += screenshot("case-05a-online-tiles.png", "Online tiles on: the background map supplies visual context.", 2.9)
    story += screenshot("case-05b-offline-tiles.png", "Online tiles off: the bundled OSM network remains visible, with offline display context.", 2.9)
    story.append(PageBreak())

    heading(story, "Case 6  Coverage warning or missing network")
    story.append(p("When observations have no nearby pedestrian candidate, the selected regional network does not adequately represent the uploaded coordinates. This is a valuable warning; JAUNT should not invent a route."))
    story += screenshot("case-06-coverage-warning.png", "Coverage warning: an AMK trace is deliberately shown against the non-overlapping Manhattan region.", 3.9)
    story.append(make_table(
        ["If you see", "What it means", "Recommended action"],
        [
            ("Coverage warning", "Trace is outside or poorly represented by this network.", "Check automatic region selection."),
            ("No network for trace", "No suitable local coverage is bundled for the journey.", "Do not infer a route; obtain appropriate network data."),
            ("File import error", "The file is unsupported or above the upload limit.", "Use valid GPX or timestamped CSV under 5 MiB."),
        ], [1.45, 2.45, 2.6]
    ))
    heading(story, "Safe client wording", 2)
    story.append(p("JAUNT makes noisy GPS traces auditable by keeping the original observations visible, proposing a network-constrained candidate, and showing uncertainty. In the controlled known-route zig-zag test, the candidate was within 5.08 m on average and 9.39 m at the 95th percentile of the independently defined reference. For real walks, we report coverage and confidence honestly; a low-confidence result is not used for navigation guidance."))
    heading(story, "What JAUNT does not claim", 2)
    story += bullets([
        "A fully matched route is necessarily the walked route.",
        "High coverage proves physical accuracy.",
        "One algorithm is best for every city, recording quality, or path geometry.",
        "Online tiles are required for matching.",
        "A low-confidence candidate can guide a pedestrian safely.",
    ])
    doc.build(story)
    print(OUT)


if __name__ == "__main__":
    build()
