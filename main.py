import logging

from telegram.ext import Application

from config import TELEGRAM_TOKEN
from modules import onboarding, dialog, pdf_gen, delivery

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)


def main() -> None:
    app = Application.builder().token(TELEGRAM_TOKEN).build()

    onboarding.register_handlers(app)
    dialog.register_handlers(app)
    pdf_gen.register_handlers(app)
    delivery.register_handlers(app)

    logger.info("Avvio in modalità polling...")
    app.run_polling()


if __name__ == "__main__":
    main()
