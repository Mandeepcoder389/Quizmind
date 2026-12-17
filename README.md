# QuizMind

QuizMind is a Flask learning workspace for students, teachers, and administrators. It brings private PDF study libraries, document-grounded explanations, teacher-reviewed question drafts, timed assessments, and results into one application.

## Features

- Role-based student, teacher, and administrator workspaces.
- Private PDF uploads with text extraction and source-page references.
- Gemini-powered document explanations and question generation.
- Gemini semantic embeddings with local keyword-search fallback.
- Optional Ollama chat and embedding models for local inference.
- Teacher review before generated assessments can be published.
- Responsive interface, CSRF-protected forms, and account-scoped document access.

AI-generated study material can be incorrect. Verify answers and generated questions against the original course materials.

## Requirements

- Python 3.11 or newer.
- MySQL or MariaDB.
- A Google Gemini API key for hosted AI features, or a running Ollama service.

## Windows setup

1. Start MySQL/MariaDB and create a database for QuizMind.
2. From the project folder, create and activate a virtual environment:

   ```powershell
   py -3.11 -m venv .venv
   .venv\Scripts\activate
   python -m pip install --upgrade pip
   pip install -r requirements.txt
   ```

3. Configure the environment variables below in a local `.env` file. Keep this file private and do not commit API keys.
4. Initialize any missing database tables and start the application:

   ```powershell
   $env:FLASK_APP = "app.py"
   flask init-db
   python app.py
   ```

5. Open `http://127.0.0.1:5000`.

## Practice assessment packs

To add the five built-in practice assessments and the 30 college-level packs (25 questions each), first create a teacher account, then run:

```powershell
flask create-user
flask seed-practice-quizzes
flask seed-college-quizzes
```

The college packs cover computer science, mathematics and statistics, business and economics, life sciences, physics and chemistry, engineering, academic English and research, social sciences, and JEE preparation. Both seed commands create **drafts** owned by the first teacher account. Review each assessment in the teacher workspace before publishing it; students cannot see drafts. Running either command again safely skips packs that already exist. To choose a specific teacher, pass `--teacher-email`.

## Assessment and account management

Teachers can preview answer keys and explanations, and edit assessments they own. Once an assessment has learner attempts, its questions and time limit are locked so past results and active attempts remain consistent; its title, subject, and instructions can still be updated.

Administrators can manage all assessments and user accounts from the administration workspace. Admins can edit assessment content, publish or unpublish, or permanently delete an assessment; deleting an assessment also deletes its questions, attempts, and results. Account details and roles can be edited, and account access can be deactivated or restored without deleting that user's learning history or study documents.

Administrators can also create student and teacher accounts by setting an initial password, and create new assessment drafts directly from the control centre. Share initial passwords with users through a secure channel; QuizMind does not email or display them after account creation. New assessments remain drafts until reviewed and published.

## Configuration

The default AI provider is Gemini. Set a valid key from Google AI Studio:

```dotenv
SECRET_KEY=replace-with-a-long-random-secret
DB_HOST=127.0.0.1
DB_PORT=3306
DB_NAME=quizmind_ai
DB_USER=root
DB_PASSWORD=
AI_PROVIDER=gemini
GEMINI_API_KEY=your-gemini-api-key
GEMINI_MODEL=gemini-2.5-flash
GEMINI_EMBED_MODEL=models/gemini-embedding-001
```

`GEMINI_API_KEY` is required for hosted chat and semantic indexing. Without it, local document keyword search remains available, but Gemini-powered explanations and embeddings cannot run.

To use Ollama instead, set `AI_PROVIDER=ollama`, configure `OLLAMA_BASE_URL` and `OLLAMA_MODEL`, and pull the selected chat and embedding models in Ollama. Gemini is the default when `AI_PROVIDER` is omitted.

For an existing installation, change `AI_PROVIDER` to `gemini` and add your Gemini key as `GEMINI_API_KEY`; previous provider-specific keys are no longer used. Restart QuizMind after changing `.env`. Never publish `.env` or paste API keys into bug reports.

## Existing documents and indexes

When moving an existing installation from a different embedding provider to Gemini, rebuild each document's search index from **Study library → Build search index**. Embeddings from different providers are not interchangeable. Until reindexed, retrieval falls back to local keyword matching when vector dimensions do not match.

Back up the database, `uploads`, and `vector_store` before upgrading or moving the application. Existing database records do not need a schema migration for the Gemini change.

## Troubleshooting

- **Gemini configuration error:** check `GEMINI_API_KEY`, then restart the app.
- **Model unavailable or quota reached:** confirm the configured Gemini model and API access in your Google account; application retries cannot restore exhausted quota.
- **Semantic indexing unavailable:** confirm the embedding model and network access. The document remains searchable with local keyword matching.
- **MySQL connection errors:** check that MySQL/MariaDB is running and the `DB_*` values point to the correct database.

No live provider or database credentials are included in this repository. Validate hosted AI features against your own Gemini account and local database before production use.
