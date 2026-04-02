# QuotaBot — Project Reference

## Cos'è questo progetto
Bot Telegram per liberi professionisti che permette di generare preventivi PDF professionali
tramite conversazione testuale o vocale. L'utente descrive il preventivo a voce o per testo,
il bot raccoglie i dati necessari, genera un PDF brandizzato e lo invia direttamente in chat.

---

## Stack tecnico

| Componente | Tecnologia |
|---|---|
| Linguaggio | Python 3.11+ |
| Bot framework | python-telegram-bot 20.x (async) |
| Web server | FastAPI (solo in produzione per webhook) |
| AI dialog | Anthropic Claude API (`claude-sonnet-4-20250514`) |
| Speech-to-text | OpenAI Whisper API |
| Database | Supabase (PostgreSQL) + SQLAlchemy ORM |
| PDF generation | WeasyPrint + Jinja2 templates |
| Image processing | Pillow |
| Config | python-dotenv |
| Deploy | Railway (produzione) |

---

## Modalità di esecuzione

**Locale (sviluppo):** usa polling — nessun URL pubblico necessario.
**Produzione (Railway):** usa webhook via FastAPI.

In `main.py` lo switch avviene automaticamente tramite variabile env:

```python
import os
if os.getenv("WEBHOOK_URL"):
    # produzione: avvia FastAPI + webhook
else:
    # locale: avvia polling
    application.run_polling()
```

---

## Struttura cartelle

```
quotabot/
├── main.py                  # Entry point, registrazione handler, avvio bot
├── config.py                # Caricamento variabili env, costanti globali
├── .env                     # Variabili d'ambiente (NON committare)
├── .env.example             # Template variabili env
├── CLAUDE.md                # Questo file
├── README.md                # Setup e deploy
│
├── modules/
│   ├── onboarding.py        # Flusso onboarding conversazionale (M2)
│   ├── dialog.py            # Dialog manager AI + trascrizione vocale (M3)
│   ├── pdf_gen.py           # Generazione PDF preventivo (M4)
│   └── delivery.py          # Invio PDF + comandi utente (M5)
│
├── db/
│   ├── database.py          # Connessione PostgreSQL, sessione SQLAlchemy
│   └── models.py            # Modelli ORM: User, Quote
│
├── templates/
│   └── preventivo.html      # Template Jinja2 per PDF (layout A4)
│
└── assets/
    ├── logos/               # Logo utente: {telegram_id}.png
    └── quotes/              # PDF generati: {user_id}/{quote_id}.pdf
```

---

## Variabili d'ambiente (.env)

```
TELEGRAM_TOKEN=           # Token da @BotFather
ANTHROPIC_API_KEY=        # sk-ant-... (Claude API)
OPENAI_API_KEY=           # sk-... (Whisper STT)
DATABASE_URL=             # postgresql://postgres.ID:[PASSWORD]@host:6543/postgres
WEBHOOK_URL=              # Solo produzione. Se assente → polling locale
```

---

## Schema database

Le tabelle sono già create su Supabase tramite SQL Editor.
SQLAlchemy le usa tramite ORM — NON usare create_all() o migration automatiche.

### Tabella `users`
```
telegram_id     BIGINT PRIMARY KEY
business_name   TEXT NOT NULL        # Ragione sociale / nome professionista
vat_number      TEXT NOT NULL        # P.IVA (11 cifre, validata)
address         TEXT NOT NULL        # Via, città, CAP
email           TEXT NOT NULL
phone           TEXT NOT NULL
logo_path       TEXT NULLABLE        # Path relativo assets/logos/{telegram_id}.png
onboarded       BOOLEAN DEFAULT FALSE
created_at      TIMESTAMP DEFAULT NOW()
```

### Tabella `quotes`
```
id              SERIAL PRIMARY KEY
user_id         BIGINT FK → users.telegram_id
client_name     TEXT NOT NULL
items           JSONB NOT NULL       # [{descrizione, importo}] o {totale, descrizione_unica}
total           FLOAT NOT NULL
payment_terms   TEXT NOT NULL
created_at      TIMESTAMP DEFAULT NOW()
pdf_path        TEXT NULLABLE
quote_number    TEXT NOT NULL        # Formato YYYY-NNN (es. 2026-001)
```

---

## Flusso principale

```
Utente manda testo o vocale
        ↓
[main.py] router → dialog.py handle_message()
        ↓
Se vocale → Whisper API → testo trascritto
        ↓
process_with_claude(user_id, text, history)
        ↓
Claude risponde con JSON strutturato:
{reply, fields_collected, fields_missing, ready_to_generate, quote_data}
        ↓
Se ready_to_generate=False → invia reply, aggiorna history
Se ready_to_generate=True  → mostra riepilogo + InlineKeyboard [Genera PDF] [Modifica]
        ↓
Utente clicca "Genera PDF"
        ↓
pdf_gen.generate_pdf(user, quote_data) → path PDF
        ↓
delivery.send_pdf() → bot.send_document() su Telegram
```

---

## Flusso onboarding

Attivato al primo `/start` se `user.onboarded == False`.
Usa `ConversationHandler` con stati:
`STEP_NAME → STEP_VAT → STEP_ADDRESS → STEP_EMAIL → STEP_PHONE → STEP_LOGO → STEP_CONFIRM`

- Validazione P.IVA: regex `^\d{11}$`
- Logo: accetta immagine Telegram, ridimensiona max 400px con Pillow,
  salva in `assets/logos/{telegram_id}.png`
- Conferma → salva su DB, `onboarded=True`
- Comando `/profilo` → rilancia il ConversationHandler per aggiornare i dati

---

## System prompt Claude (dialog manager)

```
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
}
```

---

## Comandi bot disponibili

| Comando | Comportamento |
|---|---|
| `/start` | Benvenuto + check onboarding. Se non onboardato → avvia M2 |
| `/nuovo` | Resetta history corrente, inizia nuovo preventivo |
| `/annulla` | Annulla preventivo in corso, svuota history |
| `/profilo` | Rilancia onboarding per aggiornare dati professionista |
| `/aiuto` | Lista comandi + tips d'uso |

---

## Struttura PDF (template preventivo.html)

Layout A4, font system-ui, colori neutri.

1. **Header**: logo (se presente, allineato sinistra) + ragione sociale + indirizzo + email + telefono
2. **Titolo**: "Preventivo" + numero (formato `YYYY-NNN`) + data odierna
3. **Box cliente**: etichetta "Cliente:" + nome/ragione sociale
4. **Tabella voci**: colonne Descrizione | Importo — righe alternate bianco/grigio chiaro
   - Se `items` è lista → una riga per voce + riga TOTALE in grassetto
   - Se `items` è totale unico → riga singola descrizione + importo
5. **Nota**: "Importi da intendersi IVA esclusa salvo diversa indicazione"
6. **Condizioni di pagamento**
7. **Footer**: P.IVA + sede legale + contatti

Numero progressivo: `f"{datetime.now().year}-{count_user_quotes + 1:03d}"`

---

## Convenzioni di codice

- Tutto il codice è **async** (python-telegram-bot 20.x lo richiede)
- Ogni modulo ha una funzione `register_handlers(app: Application)` chiamata da `main.py`
- La conversation history di Claude è un `dict[int, list]` in memoria, keyed by `telegram_id`
- Gli errori API (Anthropic, OpenAI) vengono loggati e restituiscono un messaggio friendly
- I path dei file sono sempre **relativi alla root del progetto**
- Nessuna logica di business in `main.py` — solo routing e registrazione handler
- NON usare `Base.metadata.create_all()` — le tabelle esistono già su Supabase

---

## Stato avanzamento moduli

- [x] M1 — Core setup & struttura progetto
- [x] M2 — Onboarding conversazionale
- [x] M3 — Dialog manager AI
- [x] M4 — PDF generator
- [x] M5 — Delivery & comandi utili

> Aggiorna le checkbox man mano che i moduli vengono completati e testati.
> Aggiungi note in fondo a questo file se scopri quirk specifici dell'ambiente.

---

## Note deploy (Railway — produzione)

- Impostare tutte le variabili env direttamente su Railway (non committare `.env`)
- Aggiungere `WEBHOOK_URL=https://tuo-progetto.railway.app` per attivare modalità webhook
- Registrare webhook con:
  `https://api.telegram.org/bot{TOKEN}/setWebhook?url={WEBHOOK_URL}/webhook`
- Assicurarsi che `psycopg2-binary` sia nel `requirements.txt`
- Il piano Free di Supabase va in pausa dopo 1 settimana di inattività — upgrade a Pro per produzione
