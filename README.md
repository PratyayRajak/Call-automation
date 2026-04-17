# Call Automation

Simple outbound call automation dashboard built with FastAPI, Twilio media streaming, and LLM-based conversation relevance scoring.

## Features
- Upload contacts from CSV
- Run one-by-one automated calls
- Track Twilio final call status and logs
- View analytics, transcript, and summary
- Auto relevance evaluation with Groq (with fallback)

## Run Locally
1. Create and activate a virtual environment
2. Install dependencies from `req.txt`
3. Configure environment values in `.env`
4. Start the app:

```bash
uvicorn main:app --reload
```

Open: `http://127.0.0.1:8000`
