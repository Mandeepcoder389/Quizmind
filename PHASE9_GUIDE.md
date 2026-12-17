# QuizMind AI — Phase 9

## What's improved
- Study Assistant now distinguishes a live AI explanation from a local PDF-based fallback answer.
- If the provider fails, the page shows a concise diagnostic message derived from the provider error instead of only a generic flash message. No API key or request headers are displayed.
- Fixed LangChain chat invocation: messages are sent as explicit SystemMessage/HumanMessage/AIMessage objects. PDF text containing braces such as `{x}` is treated as literal source text, not as prompt-template variables. This addresses a class of avoidable prompt formatting failures.
- Improved the Study Assistant layout, empty-library guidance, source status, error state, responsive behavior and reduced-motion support.
- Sidebar now marks the current page, and the assistant disables its submit button while a request is processing.
- MCQ validation now rejects repeated answer options and trims oversized generated fields. Difficulty input is constrained to supported values.
- Existing accounts, PDF library, ChromaDB, LangChain, LangGraph, exams and results remain included.

## Upgrade from Phase 8
1. Extract this ZIP into a new folder such as `C:\Projects\QuizMind_AI_Phase9`. Keep Phase 8 as backup.
2. Copy the Phase 8 `.env` file into Phase 9.
3. Copy Phase 8 `uploads` and `vector_store` folder contents into Phase 9. Keep using the same Laragon MySQL database.
4. Open PowerShell in the Phase 9 folder and install/update packages:
   ```powershell
   py -3.11 -m venv .venv
   .venv\Scripts\activate
   python -m pip install --upgrade pip
   pip install -r requirements.txt
   ```
   If you already have a virtual environment, activate it and run `pip install -r requirements.txt`.
5. Start Laragon/MySQL and run:
   ```powershell
   $env:FLASK_APP = "app.py"
   flask init-db
   python app.py
   ```
6. Visit `http://127.0.0.1:5000` and open Study Assistant.

## If live explanations still fail
The Study Assistant now shows the provider error rather than hiding it. Check `.env`:
- For Gemini: `AI_PROVIDER=gemini`, a valid `GEMINI_API_KEY`, and a model available to your account in `GEMINI_MODEL`. Semantic indexing uses `GEMINI_EMBED_MODEL`.
- For Ollama: `AI_PROVIDER=ollama`, ensure Ollama is running, `OLLAMA_BASE_URL` is reachable, and the model named in `OLLAMA_MODEL` is already pulled.
- A quota/billing restriction, invalid key, unavailable model or network failure must be corrected at the provider/account/network level; application code cannot restore exhausted API quota.

Restart `python app.py` after editing `.env`. Never share your API key or upload the `.env` file publicly. If the message persists, send only the visible error text with secrets removed.

## Database and file safety
No new database schema or migration is required. Keep the previous project, database, uploads and vector_store as backups until the upgraded project is confirmed working.

## Validation performed
Python compilation, Jinja template parsing, JavaScript syntax check and ZIP integrity check are performed before delivery. Live provider calls and your local Laragon/MySQL runtime are not testable from this package build.
