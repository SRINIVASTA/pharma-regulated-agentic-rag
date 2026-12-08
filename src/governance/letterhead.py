from datetime import datetime
import io
import os
import re
from zoneinfo import ZoneInfo
from PIL import Image, ImageChops
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter, portrait
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Flowable
import streamlit as st

IST_TZ = ZoneInfo("Asia/Kolkata")

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOGO_PATH = os.path.join(ROOT_DIR, "assets", "logo.png")
QR_PATH = os.path.join(ROOT_DIR, "assets", "qr.png")
FONTS_DIR = os.path.join(ROOT_DIR, "assets", "fonts")


def get_letterhead_config() -> dict:
    """Retrieve header/footer details directly from st.secrets."""
    header = st.secrets["header"]
    footer = st.secrets["footer"]

    username = header["username"]
    phone = header["phone"]
    footer_location = footer["location"]

    return {
        "header_company": header["company_name"],
        "header_tagline": header["tagline"],
        "founder_name": header["founder_name"],
        "founder_title": header["founder_title"],
        "header_address": header["address"],
        "username": username,
        "phone": phone,
        "qr_label": header["qr_label"],
        "footer_company": footer["company_name"],
        "footer_founder": footer["founder_name"],
        "footer_services": footer["services"],
        "footer_contact": f"{username} | {phone} | {footer_location}",
    }


def register_unicode_fonts() -> tuple[str, str]:
    """Locate and register DejaVuSans on Linux (Streamlit Cloud) or Windows/Mac."""
    candidate_dirs = [
        "/usr/share/fonts/truetype/dejavu",
        "/usr/share/fonts/dejavu",
        "C:/Windows/Fonts",
        "/Library/Fonts",
    ]
    for font_dir in candidate_dirs:
        regular_path = os.path.join(font_dir, "DejaVuSans.ttf")
        bold_path = os.path.join(font_dir, "DejaVuSans-Bold.ttf")
        if os.path.exists(regular_path) and os.path.exists(bold_path):
            if "DejaVuSans" not in pdfmetrics.getRegisteredFontNames():
                pdfmetrics.registerFont(TTFont("DejaVuSans", regular_path))
                pdfmetrics.registerFont(TTFont("DejaVuSans-Bold", bold_path))
                pdfmetrics.registerFontFamily(
                    "DejaVuSans", normal="DejaVuSans", bold="DejaVuSans-Bold"
                )
            return "DejaVuSans", "DejaVuSans-Bold"
    return "Helvetica", "Helvetica-Bold"


REGULAR_FONT, BOLD_FONT = register_unicode_fonts()


def _get_cropped_image(img_path: str) -> ImageReader | None:
    """Auto-trim transparent and white borders so logos/QRs fit cleanly."""
    if not os.path.exists(img_path):
        return None
    img = Image.open(img_path).convert("RGBA")
    white_bg = Image.new("RGBA", img.size, (255, 255, 255, 255))
    flat = Image.alpha_composite(white_bg, img).convert("RGB")
    diff = ImageChops.difference(flat, Image.new("RGB", img.size, (255, 255, 255)))
    bbox = diff.getbbox()
    if bbox:
        img = img.crop(bbox)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return ImageReader(buf)


CROPPED_LOGO = _get_cropped_image(LOGO_PATH)
CROPPED_QR = _get_cropped_image(QR_PATH)


def clean_pdf_text(text) -> str:
    """Strip markdown markers while preserving Unicode symbols."""
    s = re.sub(r"\*\*|\*", "", str(text))
    if REGULAR_FONT == "Helvetica":
        s = (
            s.replace("₹", "INR ")
            .replace("€", "EUR ")
            .replace("£", "GBP ")
            .replace("¥", "JPY ")
            .replace("—", "-")
            .replace("–", "-")
            .replace("•", "|")
        )
        return s.encode("cp1252", "ignore").decode("cp1252").strip()
    return s.strip()


class Page1LetterheadBlock(Flowable):
    """Draws the Page 1 letterhead using st.secrets configuration."""

    def __init__(
        self,
        cfg: dict,
        generated_at_ist: str | None = None,
        width: float = 540,
        height: float = 68,
    ):
        super().__init__()
        self.cfg = cfg
        self.generated_at_ist = generated_at_ist or datetime.now(IST_TZ).strftime(
            "%d-%b-%Y %I:%M %p IST"
        )
        self.width = width
        self.height = height

    def _draw_pin_icon(self, c, x, y):
        c.saveState()
        c.setFillColor(colors.HexColor("#1A2B4C"))
        c.circle(x + 3.2, y + 4.8, 2.5, stroke=0, fill=1)
        p = c.beginPath()
        p.moveTo(x + 0.8, y + 3.8)
        p.lineTo(x + 3.2, y + 0.2)
        p.lineTo(x + 5.6, y + 3.8)
        p.close()
        c.drawPath(p, stroke=0, fill=1)
        c.setFillColor(colors.white)
        c.circle(x + 3.2, y + 4.8, 1.0, stroke=0, fill=1)
        c.restoreState()

    def _draw_mail_icon(self, c, x, y):
        c.saveState()
        c.setFillColor(colors.HexColor("#1A2B4C"))
        c.roundRect(x, y + 0.8, 7.6, 5.2, 0.8, stroke=0, fill=1)
        c.setStrokeColor(colors.white)
        c.setLineWidth(0.75)
        p = c.beginPath()
        p.moveTo(x + 0.5, y + 5.6)
        p.lineTo(x + 3.8, y + 3.1)
        p.lineTo(x + 7.1, y + 5.6)
        c.drawPath(p, stroke=1, fill=0)
        c.restoreState()

    def _draw_phone_icon(self, c, x, y):
        c.saveState()
        c.setFillColor(colors.HexColor("#1A2B4C"))
        c.circle(x + 3.8, y + 3.5, 3.6, stroke=0, fill=1)
        c.setStrokeColor(colors.white)
        c.setLineWidth(1.0)
        c.arc(x + 1.8, y + 1.5, x + 5.8, y + 5.5, 110, 140)
        c.restoreState()

    def draw(self):
        c = self.canv
        c.saveState()

        left_x = 0
        top_y = 52
        text_start_x = left_x

        if CROPPED_LOGO is not None:
            logo_height = 46
            orig_w, orig_h = CROPPED_LOGO.getSize()
            logo_width = logo_height * (orig_w / orig_h)
            c.drawImage(
                CROPPED_LOGO,
                left_x,
                15,
                width=logo_width,
                height=logo_height,
                preserveAspectRatio=True,
                mask="auto",
            )
            text_start_x = left_x + logo_width + 10

        c.setFont(BOLD_FONT, 13.5)
        c.setFillColor(colors.HexColor("#1A2B4C"))
        c.drawString(text_start_x, top_y, clean_pdf_text(self.cfg["header_company"]))

        c.setFont(REGULAR_FONT, 8.0)
        c.setFillColor(colors.HexColor("#4A5568"))
        c.drawString(text_start_x, top_y - 12, clean_pdf_text(self.cfg["header_tagline"]))

        founder_line = (
            f"{clean_pdf_text(self.cfg['founder_name'])} | {clean_pdf_text(self.cfg['founder_title'])}"
        )
        c.setFont(BOLD_FONT, 7.8)
        c.setFillColor(colors.HexColor("#1E293B"))
        c.drawString(text_start_x, top_y - 23.5, founder_line)

        self._draw_pin_icon(c, text_start_x, top_y - 35.5)
        c.setFont(REGULAR_FONT, 7.5)
        c.setFillColor(colors.HexColor("#475569"))
        c.drawString(
            text_start_x + 11, top_y - 34.5, clean_pdf_text(self.cfg["header_address"])
        )

        right_edge = self.width
        info_right_x = right_edge
        if CROPPED_QR is not None:
            qr_size = 42
            qr_x = right_edge - qr_size
            c.drawImage(
                CROPPED_QR,
                qr_x,
                19,
                width=qr_size,
                height=qr_size,
                preserveAspectRatio=True,
                mask="auto",
            )
            c.setFont(REGULAR_FONT, 6.2)
            c.setFillColor(colors.HexColor("#64748B"))
            c.drawCentredString(
                qr_x + (qr_size / 2), 11.5, clean_pdf_text(self.cfg["qr_label"])
            )
            info_right_x = qr_x - 10

        email_txt = clean_pdf_text(self.cfg["username"])
        c.setFont(REGULAR_FONT, 7.5)
        c.setFillColor(colors.HexColor("#1E293B"))
        ew = c.stringWidth(email_txt, REGULAR_FONT, 7.5)
        self._draw_mail_icon(c, info_right_x - ew - 11, top_y - 10)
        c.drawRightString(info_right_x, top_y - 9, email_txt)

        if self.cfg.get("phone"):
            phone_txt = clean_pdf_text(self.cfg["phone"])
            pw = c.stringWidth(phone_txt, REGULAR_FONT, 7.5)
            self._draw_phone_icon(c, info_right_x - pw - 11, top_y - 22)
            c.drawRightString(info_right_x, top_y - 21, phone_txt)

        c.setFont(REGULAR_FONT, 7.0)
        c.setFillColor(colors.HexColor("#64748B"))
        c.drawRightString(
            info_right_x, top_y - 33.5, f"Generated: {self.generated_at_ist}"
        )

        c.setStrokeColor(colors.HexColor("#1A2B4C"))
        c.setLineWidth(1.2)
        c.line(0, 5, self.width, 5)
        c.restoreState()


def draw_letterhead_footer(canvas, doc_obj, cfg: dict) -> None:
    """Draws the footer using st.secrets configuration on every PDF page."""
    canvas.saveState()
    w, _ = portrait(letter)
    canvas.setStrokeColor(colors.HexColor("#CBD5E1"))
    canvas.setLineWidth(0.7)
    canvas.line(36, 30, w - 36, 30)

    canvas.setFont(BOLD_FONT, 7.2)
    canvas.setFillColor(colors.HexColor("#1A2B4C"))
    canvas.drawString(
        36,
        20,
        clean_pdf_text(f"{cfg['footer_company']} • {cfg['footer_founder']}"),
    )

    canvas.setFont(REGULAR_FONT, 6.8)
    canvas.setFillColor(colors.HexColor("#475569"))
    canvas.drawRightString(w - 36, 20, clean_pdf_text(cfg["footer_contact"]))

    canvas.setFont(REGULAR_FONT, 6.3)
    canvas.setFillColor(colors.HexColor("#64748B"))
    canvas.drawString(36, 11, clean_pdf_text(cfg["footer_services"]))
    canvas.drawRightString(w - 36, 11, f"Page {doc_obj.page}")
    canvas.restoreState()
