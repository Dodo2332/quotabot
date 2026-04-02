# QuotaBot

Bot Telegram per la generazione di preventivi PDF professionali.

## Setup locale

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Compila .env con i tuoi valori
python main.py
```

## Variabili d'ambiente

| Variabile | Descrizione |
|---|---|
| `TELEGRAM_TOKEN` | Token da @BotFather |
| `ANTHROPIC_API_KEY` | Chiave API Anthropic (Claude) |
| `OPENAI_API_KEY` | Chiave API OpenAI (Whisper) |
| `DATABASE_URL` | URL PostgreSQL Supabase |
| `WEBHOOK_URL` | Solo produzione — assente = polling locale |

## Deploy su Railway

1. Imposta tutte le variabili env su Railway (non committare `.env`)
2. Aggiungi `WEBHOOK_URL=https://tuo-progetto.railway.app`
3. Registra il webhook:
   ```
   https://api.telegram.org/bot{TOKEN}/setWebhook?url={WEBHOOK_URL}/webhook
   ```
