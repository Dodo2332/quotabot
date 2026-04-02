import os
from dotenv import load_dotenv

load_dotenv()

TELEGRAM_TOKEN: str = os.environ["TELEGRAM_TOKEN"]
ANTHROPIC_API_KEY: str = os.environ["ANTHROPIC_API_KEY"]
OPENAI_API_KEY: str = os.environ["OPENAI_API_KEY"]
DATABASE_URL: str = os.environ["DATABASE_URL"]
WEBHOOK_URL: str | None = os.getenv("WEBHOOK_URL")

CLAUDE_MODEL = "claude-sonnet-4-20250514"
LOGO_DIR = "assets/logos"
QUOTES_DIR = "assets/quotes"
