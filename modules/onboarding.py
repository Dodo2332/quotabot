import logging
import os
import re

from PIL import Image
from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    ConversationHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from config import LOGO_DIR
from db.database import get_session
from db.models import User

logger = logging.getLogger(__name__)

STEP_NAME, STEP_VAT, STEP_ADDRESS, STEP_EMAIL, STEP_PHONE, STEP_LOGO, STEP_CONFIRM = range(7)

VAT_RE = re.compile(r"^\d{11}$")


# ── Entry points ──────────────────────────────────────────────────────────────

async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    telegram_id = update.effective_user.id
    with get_session() as session:
        user = session.get(User, telegram_id)

    if user and user.onboarded:
        await update.message.reply_text(
            "Ciao! Sono pronto. Usa /nuovo per iniziare un preventivo o /aiuto per i comandi disponibili."
        )
        return ConversationHandler.END

    await update.message.reply_text(
        "Benvenuto in QuotaBot! 👋\n\n"
        "Prima di iniziare ho bisogno di configurare il tuo profilo professionale.\n\n"
        "Come si chiama la tua azienda o il tuo nome da professionista?"
    )
    return STEP_NAME


async def cmd_profilo(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    await update.message.reply_text(
        "Aggiorniamo il tuo profilo. Puoi modificare tutti i dati.\n\n"
        "Come si chiama la tua azienda o il tuo nome da professionista?"
    )
    return STEP_NAME


# ── Steps ─────────────────────────────────────────────────────────────────────

async def step_name(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    name = update.message.text.strip()
    if not name:
        await update.message.reply_text("Il nome non può essere vuoto. Riprova:")
        return STEP_NAME

    context.user_data["business_name"] = name
    await update.message.reply_text(
        f"Perfetto, *{name}*.\n\nQual è la tua Partita IVA? (11 cifre)",
        parse_mode="Markdown",
    )
    return STEP_VAT


async def step_vat(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    vat = update.message.text.strip()
    if not VAT_RE.match(vat):
        await update.message.reply_text(
            "La Partita IVA deve essere esattamente 11 cifre numeriche. Riprova:"
        )
        return STEP_VAT

    context.user_data["vat_number"] = vat
    await update.message.reply_text(
        "Qual è il tuo indirizzo completo? (via, città, CAP)"
    )
    return STEP_ADDRESS


async def step_address(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    address = update.message.text.strip()
    if not address:
        await update.message.reply_text("L'indirizzo non può essere vuoto. Riprova:")
        return STEP_ADDRESS

    context.user_data["address"] = address
    await update.message.reply_text("Qual è il tuo indirizzo email?")
    return STEP_EMAIL


async def step_email(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    email = update.message.text.strip()
    if "@" not in email or "." not in email.split("@")[-1]:
        await update.message.reply_text("L'email non sembra valida. Riprova:")
        return STEP_EMAIL

    context.user_data["email"] = email
    await update.message.reply_text("Qual è il tuo numero di telefono?")
    return STEP_PHONE


async def step_phone(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    phone = update.message.text.strip()
    if not phone:
        await update.message.reply_text("Il numero di telefono non può essere vuoto. Riprova:")
        return STEP_PHONE

    context.user_data["phone"] = phone
    await update.message.reply_text(
        "Vuoi aggiungere il tuo logo?\n\n"
        "Inviami un'immagine oppure scrivi *salta* per continuare senza logo.",
        parse_mode="Markdown",
    )
    return STEP_LOGO


async def step_logo_photo(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    telegram_id = update.effective_user.id
    photo = update.message.photo[-1]  # highest resolution

    os.makedirs(LOGO_DIR, exist_ok=True)
    logo_path = os.path.join(LOGO_DIR, f"{telegram_id}.png")

    file = await photo.get_file()
    await file.download_to_drive(logo_path)

    img = Image.open(logo_path)
    img.thumbnail((400, 400), Image.LANCZOS)
    img.save(logo_path, "PNG")

    context.user_data["logo_path"] = logo_path
    logger.info("Logo salvato: %s", logo_path)

    await _show_summary(update, context)
    return STEP_CONFIRM


async def step_logo_skip(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = update.message.text.strip().lower()
    if text != "salta":
        await update.message.reply_text(
            "Inviami un'immagine oppure scrivi *salta* per continuare senza logo.",
            parse_mode="Markdown",
        )
        return STEP_LOGO

    context.user_data["logo_path"] = None
    await _show_summary(update, context)
    return STEP_CONFIRM


async def step_confirm(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    answer = update.message.text.strip().lower()

    if answer in ("sì", "si", "s", "yes", "ok", "confermo"):
        await _save_user(update, context)
        return ConversationHandler.END

    if answer in ("modifica", "no", "n", "ricomincia"):
        await update.message.reply_text(
            "Nessun problema, ricominciamo.\n\nCome si chiama la tua azienda o il tuo nome da professionista?"
        )
        context.user_data.clear()
        return STEP_NAME

    await update.message.reply_text(
        "Rispondi *sì* per confermare o *modifica* per ricominciare.",
        parse_mode="Markdown",
    )
    return STEP_CONFIRM


# ── Helpers ───────────────────────────────────────────────────────────────────

async def _show_summary(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    d = context.user_data
    logo_line = f"Logo: {d.get('logo_path')}" if d.get("logo_path") else "Logo: non caricato"
    summary = (
        "Ecco un riepilogo del tuo profilo:\n\n"
        f"🏢 *Ragione sociale:* {d['business_name']}\n"
        f"🔢 *P.IVA:* {d['vat_number']}\n"
        f"📍 *Indirizzo:* {d['address']}\n"
        f"📧 *Email:* {d['email']}\n"
        f"📞 *Telefono:* {d['phone']}\n"
        f"🖼 {logo_line}\n\n"
        "È tutto corretto? Rispondi *sì* per salvare o *modifica* per ricominciare."
    )
    await update.message.reply_text(summary, parse_mode="Markdown")


async def _save_user(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    telegram_id = update.effective_user.id
    d = context.user_data

    with get_session() as session:
        user = session.get(User, telegram_id)
        if user is None:
            user = User(telegram_id=telegram_id)
            session.add(user)

        user.business_name = d["business_name"]
        user.vat_number = d["vat_number"]
        user.address = d["address"]
        user.email = d["email"]
        user.phone = d["phone"]
        user.logo_path = d.get("logo_path")
        user.onboarded = True

    context.user_data.clear()
    await update.message.reply_text(
        "Profilo salvato! ✅\n\nOra puoi usare /nuovo per creare il tuo primo preventivo."
    )


# ── Registration ──────────────────────────────────────────────────────────────

def register_handlers(app: Application) -> None:
    conv = ConversationHandler(
        entry_points=[
            CommandHandler("start", cmd_start),
            CommandHandler("profilo", cmd_profilo),
        ],
        states={
            STEP_NAME: [MessageHandler(filters.TEXT & ~filters.COMMAND, step_name)],
            STEP_VAT: [MessageHandler(filters.TEXT & ~filters.COMMAND, step_vat)],
            STEP_ADDRESS: [MessageHandler(filters.TEXT & ~filters.COMMAND, step_address)],
            STEP_EMAIL: [MessageHandler(filters.TEXT & ~filters.COMMAND, step_email)],
            STEP_PHONE: [MessageHandler(filters.TEXT & ~filters.COMMAND, step_phone)],
            STEP_LOGO: [
                MessageHandler(filters.PHOTO, step_logo_photo),
                MessageHandler(filters.TEXT & ~filters.COMMAND, step_logo_skip),
            ],
            STEP_CONFIRM: [MessageHandler(filters.TEXT & ~filters.COMMAND, step_confirm)],
        },
        fallbacks=[],
        name="onboarding",
        persistent=False,
    )
    app.add_handler(conv)
