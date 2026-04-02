import logging
import os

from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes

logger = logging.getLogger(__name__)


# ── Core delivery function ─────────────────────────────────────────────────────

async def send_pdf(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    pdf_path: str,
    quote_number: str,
) -> None:
    """Send the generated PDF to the user and clean up state."""
    user_id = update.effective_user.id
    chat_id = update.effective_chat.id

    await context.bot.send_message(chat_id=chat_id, text="Sto preparando il tuo preventivo... ⏳")

    with open(pdf_path, "rb") as pdf_file:
        await context.bot.send_document(
            chat_id=chat_id,
            document=pdf_file,
            filename=os.path.basename(pdf_path),
            caption=f"Preventivo N.{quote_number} pronto! ✅",
        )

    # Clean up state
    if "histories" in context.bot_data:
        context.bot_data["histories"].pop(user_id, None)
    if "pending_quotes" in context.bot_data:
        context.bot_data["pending_quotes"].pop(user_id, None)

    await context.bot.send_message(
        chat_id=chat_id,
        text="Vuoi creare un altro preventivo? Scrivi /nuovo oppure dimmi direttamente il prossimo.",
    )


# ── Command handlers ───────────────────────────────────────────────────────────

async def cmd_nuovo(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user_id = update.effective_user.id
    if "histories" in context.bot_data:
        context.bot_data["histories"].pop(user_id, None)
    if "pending_quotes" in context.bot_data:
        context.bot_data["pending_quotes"].pop(user_id, None)
    await update.message.reply_text("Dimmi il preventivo da fare 📝")


async def cmd_annulla(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user_id = update.effective_user.id
    if "histories" in context.bot_data:
        context.bot_data["histories"].pop(user_id, None)
    if "pending_quotes" in context.bot_data:
        context.bot_data["pending_quotes"].pop(user_id, None)
    await update.message.reply_text("Preventivo annullato ❌")


async def cmd_aiuto(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    text = (
        "*Comandi disponibili*\n\n"
        "/nuovo — Inizia un nuovo preventivo\n"
        "/annulla — Annulla il preventivo in corso\n"
        "/profilo — Aggiorna i tuoi dati professionali\n"
        "/aiuto — Mostra questo messaggio\n\n"
        "*Come funziona*\n\n"
        "Scrivi o manda un vocale descrivendo il preventivo, ad esempio:\n"
        "_«Preventivo a Mario Rossi per sviluppo sito web, 1500€, pagamento a 30 giorni»_\n\n"
        "Il bot raccoglierà le informazioni mancanti e genererà un PDF professionale."
    )
    await update.message.reply_text(text, parse_mode="Markdown")


# ── Registration ───────────────────────────────────────────────────────────────

def register_handlers(app: Application) -> None:
    app.add_handler(CommandHandler("nuovo", cmd_nuovo))
    app.add_handler(CommandHandler("annulla", cmd_annulla))
    app.add_handler(CommandHandler("aiuto", cmd_aiuto))
