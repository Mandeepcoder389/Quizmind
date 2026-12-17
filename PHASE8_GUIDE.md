# QuizMind AI — Phase 8

## What's new
- LangGraph now orchestrates AI question creation as a clear state workflow: prepare → generate → validate → retry once when the output is incomplete → finish.
- Generated MCQs are checked for complete four-option structure, valid answer keys, minimum question count and duplicate question text before a draft assessment is saved.
- Teacher review remains mandatory; generated assessments are never published automatically.
- Workspace polish: active navigation state, improved focus visibility, reduced-motion support, smoother page transitions, clearer form focus states, and more accessible mobile sidebar behavior (Escape key, aria-expanded, focus handling).
- Existing LangChain model integration, ChromaDB indexing, SQL vector fallback, documents, exams and accounts are retained.

## Upgrade from Phase 7
1. Extract this ZIP into a new folder, e.g. `C:\Projects\QuizMind_AI_Phase8`. Do not overwrite your Phase 7 folder.
2. Copy your Phase 7 `.env` file into the Phase 8 folder.
3. Copy the contents of Phase 7 `uploads` into Phase 8 `uploads`. Keep your existing Laragon MySQL database.
4. Activate your virtual environment (or create a new one) and install the updated requirements:
   ```powershell
   py -3.11 -m venv .venv
   .venv\Scripts\activate
   python -m pip install --upgrade pip
   pip install -r requirements.txt
   ```
5. Start Laragon/MySQL and run:
   ```powershell
   $env:FLASK_APP = "app.py"
   flask init-db
   python app.py
   ```
6. Open `http://127.0.0.1:5000`, sign in as a teacher, then open AI Question Builder.

## Database and data safety
No new database tables or schema changes are introduced in Phase 8. Continue using the same database. Do not delete Phase 7 uploads or vector_store until Phase 8 has been checked. If you use ChromaDB, copy the Phase 7 `vector_store` folder as well to retain existing local indexes; otherwise rebuild the search index from the Study Library.

## Validation performed
Python source compilation, template parsing and ZIP integrity checks are performed before delivery. A full runtime test against your local Laragon/MySQL installation and live Gemini/Ollama credentials cannot be performed from this package build. LangGraph requires the updated dependency install above.
