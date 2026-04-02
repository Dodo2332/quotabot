import json
import logging
import os
import tempfile

import anthropic
import openai
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from config import ANTHROPIC_API_KEY, CLAUDE_MODEL, OPENAI_API_KEY
from db.database import get_session
from db.models import User
from modules.pdf_gen import generate_pdf
from modules.delivery import send_pdf

logger = logging.getLogger(__name__)

anthropic_client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
openai_client = openai.OpenAI(api_key=OPENAI_API_KEY)

SYSTEM_PROMPT = """\
Sei un assistente per la generazione di preventivi professionali. Il tuo compito è
raccogliere le informazioni necessarie tramite conversazione naturale in italiano.

Dati da raccogliere:
- client_name: nome o ragione sociale del cliente
- items: lista voci [{descrizione, importo}] oppure totale unico {totale, descrizione_unica}
- payment_terms: condizioni di pagamento (scadenza, rate, modalità)

Regole:
1. Estrai tutte le informazioni presenti nel messaggio senza chiedere ciò che è già stato fornito
2. Fai UNA sola domanda alla volta per i dati mancanti
3. Se l'utente fornisce un totale unico senza voci separate, va bene così
4. Sii conciso e conversazionale, non formale
5. Quando hai tutti i dati, NON generare ancora — imposta ready_to_generate: true

Rispondi SEMPRE con JSON valido:
{
  "reply": "messaggio all'utente in italiano",
  "fields_collected": ["client_name"],
  "fields_missing": ["items", "payment_terms"],
  "ready_to_generate": false,
  "quote_data": {
    "client_name": null,
    "items": [],
    "payment_terms": null
  }
}"""

CALLBACK_GENERATE = "quote:generate"
CALLBACK_EDIT = "quote:edit"


# ── Helpers ───────────────────────────────────────────────────────────────────

def _get_history(context: ContextTypes.DEFAULT_TYPE, user_id: int) -> list:
    if "histories" not in context.bot_data:
        context.bot_data["histories"] = {}
    return context.bot_data["histories"].setdefault(user_id, [])


def _set_history(context: ContextTypes.DEFAULT_TYPE, user_id: int, history: list) -> None:
    if "histories" not in context.bot_data:
        context.bot_data["histories"] = {}
    context.bot_data["histories"][user_id] = history


def _clear_history(context: ContextTypes.DEFAULT_TYPE, user_id: int) -> None:
    if "histories" in context.bot_data:
        context.bot_data["histories"].pop(user_id, None)


def _is_onboarded(user_id: int) -> bool:
    with get_session() as session:
        user = session.get(User, user_id)
        return bool(user and user.onboarded)


async def _transcribe_voice(file_path: str) -> str:
    with open(file_path, "rb") as audio_file:
        result = openai_client.audio.transcriptions.create(
            model="whisper-1",
            file=audio_file,
        )
    return result.text


def _format_summary(quote_data: dict) -> str:
    lines = ["*Riepilogo preventivo:*\n"]

    if quote_data.get("client_name"):
        lines.append(f"👤 *Cliente:* {quote_data['client_name']}")

    items = quote_data.get("items")
    if items:
        if isinstance(items, list):
            lines.append("\n📋 *Voci:*")
            for item in items:
                desc = item.get("descrizione", "")
                amount = item.get("importo", "")
                lines.append(f"  • {desc} — {amount}")
        elif isinstance(items, dict):
            desc = items.get("descrizione_unica", "")
            total = items.get("totale", "")
            lines.append(f"\n📋 *Servizio:* {desc}")
            lines.append(f"💰 *Totale:* {total}")

    if quote_data.get("payment_terms"):
        lines.append(f"\n💳 *Pagamento:* {quote_data['payment_terms']}")

    return "\n".join(lines)


# ── Core logic ────────────────────────────────────────────────────────────────

async def process_with_claude(
    user_id: int,
    text: str,
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    history = _get_history(context, user_id)
    history.append({"role": "user", "content": text})

    try:
        response = anthropic_client.messages.create(
            model=CLAUDE_MODEL,
            max_tokens=1024,
            system=SYSTEM_PROMPT,
            messages=history,
        )
        raw = response.content[0].text
    except Exception as e:
        logger.error("Anthropic API error for user %s: %s", user_id, e)
        await update.effective_message.reply_text(
            "Si è verificato un errore con l'AI. Riprova tra qualche secondo."
        )
        history.pop()
        return

    clean = raw.strip()
    if clean.startswith("```"):
        clean = clean.split("```")[1]
        if clean.startswith("json"):
            clean = clean[4:]
        clean = clean.strip()

    try:
        parsed = json.loads(clean)
    except json.JSONDecodeError:
        logger.error("Claude returned invalid JSON for user %s: %s", user_id, raw)
        await update.effective_message.reply_text(
            "Si è verificato un errore interno. Riprova."
        )
        history.pop()
        return

    history.append({"role": "assistant", "content": raw})
    _set_history(context, user_id, history)

    if not parsed.get("ready_to_generate"):
        await update.effective_message.reply_text(parsed["reply"])
        return

    # Ready to generate — show summary + inline keyboard
    quote_data = parsed.get("quote_data", {})
    if "pending_quotes" not in context.bot_data:
        context.bot_data["pending_quotes"] = {}
    context.bot_data["pending_quotes"][user_id] = quote_data

    summary = _format_summary(quote_data)
    keyboard = InlineKeyboardMarkup([
        [
            InlineKeyboardButton("✅ Genera PDF", callback_data=CALLBACK_GENERATE),
            InlineKeyboardButton("✏️ Modifica", callback_data=CALLBACK_EDIT),
        ]
    ])
    await update.effective_message.reply_text(
        summary,
        parse_mode="Markdown",
        reply_markup=keyboard,
    )


# ── Handlers ──────────────────────────────────────────────────────────────────

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user_id = update.effective_user.id

    if not _is_onboarded(user_id):
        await update.message.reply_text(
            "Prima completa il profilo con /start per poter usare il bot."
        )
        return

    if update.message.voice:
        voice = update.message.voice
        tg_file = await voice.get_file()

        with tempfile.NamedTemporaryFile(suffix=".ogg", delete=False) as tmp:
            tmp_path = tmp.name

        try:
            await tg_file.download_to_drive(tmp_path)
            text = await _transcribe_voice(tmp_path)
        except Exception as e:
            logger.error("Whisper transcription error for user %s: %s", user_id, e)
            await update.message.reply_text(
                "Non sono riuscito a trascrivere il messaggio vocale. Riprova o scrivi il testo."
            )
            return
        finally:
            os.unlink(tmp_path)

        await update.message.reply_text(f"Ho trascritto: «{text}»")
    else:
        text = update.message.text

    await process_with_claude(user_id, text, update, context)


async def handle_generate_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()

    user_id = update.effective_user.id
    quote_data = context.bot_data.get("pending_quotes", {}).get(user_id)

    if not quote_data:
        await query.edit_message_text("Nessun preventivo in attesa. Usa /nuovo per ricominciare.")
        return

    try:
        pdf_path = generate_pdf(user_id, quote_data)
    except Exception as e:
        logger.error("PDF generation failed for user %s: %s", user_id, e)
        await query.edit_message_text(
            "Si è verificato un errore nella generazione del PDF. Riprova con /nuovo."
        )
        return

    quote_number = os.path.splitext(os.path.basename(pdf_path))[0]
    await query.delete_message()
    await send_pdf(update, context, pdf_path, quote_number)


async def handle_edit_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()

    user_id = update.effective_user.id
    _clear_history(context, user_id)
    context.bot_data.get("pending_quotes", {}).pop(user_id, None)

    await query.edit_message_text("Ok, ricominciamo. Dimmi il preventivo.")


# ── Registration ──────────────────────────────────────────────────────────────

def register_handlers(app: Application) -> None:
    app.add_handler(
        MessageHandler(
            (filters.TEXT | filters.VOICE) & ~filters.COMMAND,
            handle_message,
        )
    )
    app.add_handler(CallbackQueryHandler(handle_generate_callback, pattern=f"^{CALLBACK_GENERATE}$"))
    app.add_handler(CallbackQueryHandler(handle_edit_callback, pattern=f"^{CALLBACK_EDIT}$"))
