# QuizMind AI — Phase 7

## What changed
- Authenticated pages now use a responsive left sidebar workspace. The public landing page and sign-in/register pages retain a public navigation header.
- LangChain is used for chat-model integration and prompt/output parsing with Gemini and Ollama.
- Document question answering and MCQ generation use the existing retrieval-augmented workflow: retrieve document chunks, build grounded prompts, then generate answers/questions.
- ChromaDB persistence is added per document when semantic embeddings are successfully created. SQL-stored vectors and lexical retrieval remain fallback paths if Chroma or the embedding service is unavailable.
- User document access remains owner-scoped; admins retain their administrative access.

## Install
1. Extract Phase 7 to a new folder.
2. Copy the Phase 6 `.env` file into the Phase 7 folder.
3. Copy the contents of Phase 6 `uploads` into Phase 7 `uploads` to preserve stored PDFs.
4. Activate a Python 3.11 virtual environment and run `pip install -r requirements.txt`.
5. Start Laragon/MySQL and use the same `quizmind_ai` database.
6. Run `flask init-db` only to create any missing tables, then `python app.py`.

No new relational database tables are required by Phase 7. Existing SQL vectors remain usable. To create Chroma collections for a document, open Study Library and run Build search index again. Existing embeddings can continue to use the SQL cosine-search fallback until re-indexed.

## Provider settings
- Gemini: set `AI_PROVIDER=gemini`, `GEMINI_API_KEY`, and `GEMINI_MODEL`. For semantic indexing, configure `GEMINI_EMBED_MODEL` if you do not want the default.
- Ollama: set `AI_PROVIDER=ollama`, `OLLAMA_BASE_URL`, and `OLLAMA_MODEL`. For semantic indexing, also pull the configured embedding model, commonly `nomic-embed-text`.

## Notes
- An exhausted Gemini quota cannot be repaired by application code. Local document retrieval remains available; generated explanations require a working configured model.
- Chroma persistence is local to the project and should be backed up with the project data.
- Run and verify against the local Laragon database and configured provider before production deployment.
