import logging
import os
from datetime import datetime

from jinja2 import Environment, FileSystemLoader
from sqlalchemy import func
from telegram.ext import Application
from weasyprint import HTML

from config import QUOTES_DIR
from db.database import get_session
from db.models import Quote, User

logger = logging.getLogger(__name__)

_TEMPLATE_DIR = os.path.join(os.path.dirname(__file__), "..", "templates")
_jinja_env = Environment(loader=FileSystemLoader(_TEMPLATE_DIR), autoescape=True)

_MONTHS_IT = [
    "", "gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno",
    "luglio", "agosto", "settembre", "ottobre", "novembre", "dicembre",
]


def _today_it() -> str:
    d = datetime.now()
    return f"{d.day} {_MONTHS_IT[d.month]} {d.year}"


def generate_pdf(user_id: int, quote_data: dict) -> str:
    """Generate a PDF quote and persist it to DB. Returns the absolute PDF path."""

    # ── Read user data inside the session ─────────────────────────────────────
    with get_session() as session:
        user = session.get(User, user_id)
        if user is None:
            raise ValueError(f"User {user_id} not found")

        business_name = user.business_name
        vat_number = user.vat_number
        address = user.address
        email = user.email
        phone = user.phone
        logo_path = user.logo_path

        quote_count = session.query(func.count(Quote.id)).filter(
            Quote.user_id == user_id
        ).scalar() or 0

    # ── Derive quote number ────────────────────────────────────────────────────
    year = datetime.now().year
    quote_number = f"{year}-{quote_count + 1:03d}"

    # ── Prepare template context ───────────────────────────────────────────────
    items = quote_data.get("items", [])
    items_is_list = isinstance(items, list)

    if items_is_list:
        total_display = quote_data.get("total", "")
        if not total_display:
            # Try to sum numeric amounts if possible
            try:
                total_display = f"€ {sum(float(str(i.get('importo', 0)).replace('€', '').replace('.', '').replace(',', '.').strip()) for i in items):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
            except Exception:
                total_display = ""
    else:
        total_display = items.get("totale", "") if isinstance(items, dict) else ""

    # Resolve logo to an absolute path for WeasyPrint
    if logo_path and os.path.isfile(logo_path):
        abs_logo = os.path.abspath(logo_path)
    else:
        abs_logo = None

    template_context = {
        "business_name": business_name,
        "vat_number": vat_number,
        "address": address,
        "email": email,
        "phone": phone,
        "logo_path": abs_logo,
        "quote_number": quote_number,
        "today": _today_it(),
        "client_name": quote_data.get("client_name", ""),
        "items": items,
        "items_is_list": items_is_list,
        "total_display": total_display,
        "payment_terms": quote_data.get("payment_terms", ""),
    }

    # ── Render HTML ────────────────────────────────────────────────────────────
    template = _jinja_env.get_template("preventivo.html")
    html_content = template.render(**template_context)

    # ── Write PDF ──────────────────────────────────────────────────────────────
    output_dir = os.path.join(QUOTES_DIR, str(user_id))
    os.makedirs(output_dir, exist_ok=True)
    pdf_filename = f"{quote_number}.pdf"
    pdf_path = os.path.join(output_dir, pdf_filename)

    HTML(string=html_content, base_url=os.path.abspath(".")).write_pdf(pdf_path)
    logger.info("PDF generated: %s", pdf_path)

    # ── Persist quote to DB ────────────────────────────────────────────────────
    try:
        total_float = float(quote_data.get("total", 0) or 0)
    except (ValueError, TypeError):
        total_float = 0.0

    with get_session() as session:
        quote = Quote(
            user_id=user_id,
            client_name=quote_data.get("client_name", ""),
            items=items,
            total=total_float,
            payment_terms=quote_data.get("payment_terms", ""),
            quote_number=quote_number,
            pdf_path=pdf_path,
        )
        session.add(quote)

    return os.path.abspath(pdf_path)


def register_handlers(app: Application) -> None:
    pass  # M4 has no telegram handlers — called from dialog.py
