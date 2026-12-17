import json, math, re, time, os, shutil
from collections import Counter
from flask import current_app

TOKEN_RE = re.compile(r"[\w'-]+", re.UNICODE)

def extract_pdf_pages(path):
    import pymupdf
    pages=[]
    with pymupdf.open(path) as pdf:
        for index, page in enumerate(pdf):
            text=page.get_text("text", sort=True).strip()
            if text:
                pages.append((index+1, re.sub(r"[ \t]+", " ", text)))
        total=len(pdf)
    if not pages:
        raise ValueError("No selectable text was found. This PDF may be scanned; OCR support is not included in this release.")
    return total, pages

def split_pages(pages, size=1200, overlap=180):
    chunks=[]
    for page_no, text in pages:
        text=re.sub(r"\s+", " ", text).strip()
        start=0
        while start < len(text):
            end=min(len(text), start+size)
            if end < len(text):
                boundary=text.rfind(" ", start+size//2, end)
                if boundary > start: end=boundary
            piece=text[start:end].strip()
            if len(piece) > 40: chunks.append((page_no,page_no,piece))
            if end >= len(text): break
            start=max(start+1, end-overlap)
    return chunks

def _post_with_backoff(url, *, headers=None, payload=None, timeout=90):
    """Call an AI endpoint carefully; retry transient rate limits, never quota failures."""
    import requests
    last_error = None
    for attempt in range(3):
        try:
            response = requests.post(url, headers=headers or {}, json=payload or {}, timeout=timeout)
        except requests.RequestException as exc:
            if attempt == 2:
                raise RuntimeError("The AI service could not be reached. Local document search remains available.") from exc
            time.sleep(1 + attempt)
            continue
        if response.status_code != 429:
            if response.status_code in (401, 403):
                raise RuntimeError("The configured AI credentials were not accepted. Check the provider settings.")
            if response.status_code == 404:
                raise RuntimeError("The configured AI model or endpoint was not found. Check the model settings.")
            if response.status_code >= 500:
                if attempt < 2:
                    time.sleep(1 + attempt)
                    continue
                raise RuntimeError("The AI service is temporarily unavailable. Local document search remains available.")
            response.raise_for_status()
            return response
        try:
            body = response.json()
            err = body.get("error", {}) if isinstance(body, dict) else {}
            code = str(err.get("code", ""))
            message = str(err.get("message", ""))
        except Exception:
            code, message = "", ""
        # A quota/billing limit will not clear by waiting. Stop immediately.
        if code in {"insufficient_quota", "billing_hard_limit_reached"} or "quota" in message.lower():
            raise RuntimeError("The AI account has reached its usage or billing limit. Local document search is still available.")
        last_error = response
        if attempt == 2:
            break
        retry_after = response.headers.get("Retry-After")
        try:
            delay = min(12, max(2, float(retry_after))) if retry_after else (2 ** (attempt + 1))
        except ValueError:
            delay = 2 ** (attempt + 1)
        time.sleep(delay)
    if last_error is not None:
        raise RuntimeError("The AI service is temporarily rate-limiting requests. Local document search is still available; try semantic indexing later.")
    raise RuntimeError("The AI service could not be reached.")

def _embed_batch(texts, task_type="RETRIEVAL_DOCUMENT"):
    provider=current_app.config.get("AI_PROVIDER", "gemini").lower()
    timeout=current_app.config.get("AI_TIMEOUT", 90)
    if provider == "ollama":
        base=current_app.config.get("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")
        model=current_app.config.get("OLLAMA_EMBED_MODEL", "nomic-embed-text")
        response=_post_with_backoff(base+"/api/embed", payload={"model":model,"input":texts}, timeout=timeout)
        data=response.json().get("embeddings", [])
        if len(data) != len(texts): raise RuntimeError("The local embedding service returned an unexpected response.")
        return data
    if provider != "gemini":
        raise RuntimeError(f"Unsupported AI provider '{provider}'. Choose 'gemini' or 'ollama'.")
    key=current_app.config.get("GEMINI_API_KEY", "")
    if not key: raise RuntimeError("Gemini embeddings are not configured. Add GEMINI_API_KEY or select Ollama.")
    from langchain_google_genai import GoogleGenerativeAIEmbeddings
    embeddings=GoogleGenerativeAIEmbeddings(
        model=current_app.config.get("GEMINI_EMBED_MODEL", "models/gemini-embedding-001"),
        api_key=key,
        task_type=task_type,
        request_options={"timeout":timeout},
    )
    vectors=embeddings.embed_documents(texts)
    if len(vectors) != len(texts): raise RuntimeError("Gemini returned an incomplete embedding response.")
    return vectors

def build_embeddings(chunks):
    texts=[chunk.content for chunk in chunks]
    vectors=[]
    for start in range(0,len(texts),8):
        vectors.extend(_embed_batch(texts[start:start+8]))
        if start + 8 < len(texts): time.sleep(0.6)
    for chunk, vector in zip(chunks, vectors): chunk.embedding_json=json.dumps(vector,separators=(",",":"))
    # Persist a proper per-document Chroma collection. SQL-stored vectors remain a safe fallback.
    if chunks:
        try:
            from langchain_chroma import Chroma
            from langchain_core.embeddings import Embeddings
            class StoredVectorEmbeddings(Embeddings):
                def embed_documents(self, texts): return _embed_batch(texts, "RETRIEVAL_DOCUMENT")
                def embed_query(self, text): return _embed_batch([text], "RETRIEVAL_QUERY")[0]
            root=current_app.config.get("VECTOR_STORE_FOLDER", os.path.join(current_app.root_path, "..", "vector_store"))
            persist=os.path.join(root, "chroma", str(chunks[0].document_id))
            if os.path.isdir(persist): shutil.rmtree(persist, ignore_errors=True)
            Chroma.from_embeddings(
                text_embeddings=[(chunk.content, vector) for chunk, vector in zip(chunks, vectors)],
                embedding=StoredVectorEmbeddings(),
                metadatas=[{"chunk_id": chunk.id, "page": chunk.page_start} for chunk in chunks],
                ids=[str(chunk.id) for chunk in chunks],
                collection_name=f"study_doc_{chunks[0].document_id}",
                persist_directory=persist,
            )
        except Exception:
            # Keep SQL vectors; retrieval will transparently use cosine similarity.
            pass
    return len(vectors)

def _cosine(a,b):
    if len(a) != len(b): return 0.0
    dot=sum(x*y for x,y in zip(a,b)); na=math.sqrt(sum(x*x for x in a)); nb=math.sqrt(sum(y*y for y in b))
    return dot/(na*nb) if na and nb else 0.0

def _lexical_score(query, text):
    # Lightweight local ranking: term coverage with a length-normalised frequency score.
    q=Counter(t.lower() for t in TOKEN_RE.findall(query) if len(t)>2)
    words=[t.lower() for t in TOKEN_RE.findall(text) if len(t)>2]
    d=Counter(words)
    if not q or not d: return 0.0
    length_norm=0.65 + 0.35*(len(words)/max(1,220))
    matched=sum(min(count,d[t])*(1+math.log1p(d[t])) for t,count in q.items())
    coverage=sum(1 for t in q if d[t]) / max(1,len(q))
    return (matched / math.sqrt(max(1,len(words)))) * (0.5 + 0.5*coverage) / length_norm

def retrieve(document, query, limit=6):
    chunks=list(document.chunks)
    if not chunks: return []
    embedded=[c for c in chunks if c.embedding_json]
    query_vector=None
    if embedded:
        try:
            from langchain_chroma import Chroma
            from langchain_core.embeddings import Embeddings
            class StoredVectorEmbeddings(Embeddings):
                def embed_documents(self, texts): return _embed_batch(texts, "RETRIEVAL_DOCUMENT")
                def embed_query(self, text): return _embed_batch([text], "RETRIEVAL_QUERY")[0]
            root=current_app.config.get("VECTOR_STORE_FOLDER", os.path.join(current_app.root_path, "..", "vector_store"))
            persist=os.path.join(root, "chroma", str(document.id))
            if os.path.isdir(persist):
                store=Chroma(collection_name=f"study_doc_{document.id}", persist_directory=persist, embedding_function=StoredVectorEmbeddings())
                matches=store.similarity_search(query, k=limit)
                by_id={c.id:c for c in chunks}
                selected=[]
                for item in matches:
                    chunk_id=item.metadata.get("chunk_id")
                    if chunk_id in by_id: selected.append(by_id[chunk_id])
                if selected: return selected
        except Exception:
            pass
        try: query_vector=_embed_batch([query], "RETRIEVAL_QUERY")[0]
        except Exception: query_vector=None
    scored=[]
    for chunk in chunks:
        if query_vector is not None and chunk.embedding_json:
            stored_vector=json.loads(chunk.embedding_json)
            score=(_cosine(query_vector,stored_vector) if len(query_vector)==len(stored_vector)
                   else _lexical_score(query,chunk.content))
        else:
            score=_lexical_score(query,chunk.content)
        if score > 0: scored.append((score,chunk))
    scored.sort(key=lambda item:item[0], reverse=True)
    return [chunk for _,chunk in scored[:limit]]

def call_llm(messages, json_mode=False):
    """Run Gemini or Ollama chat calls with explicit message objects."""
    provider=current_app.config.get("AI_PROVIDER", "gemini").lower()
    if provider == "ollama":
        from langchain_ollama import ChatOllama
        ollama_kwargs={
            "base_url":current_app.config.get("OLLAMA_BASE_URL", "http://localhost:11434"),
            "model":current_app.config.get("OLLAMA_MODEL", "llama3.1"),
            "temperature":0.25,
        }
        if json_mode: ollama_kwargs["format"]="json"
        llm=ChatOllama(**ollama_kwargs)
    elif provider == "gemini":
        key=current_app.config.get("GEMINI_API_KEY", "")
        if not key: raise RuntimeError("Gemini is not configured. Add GEMINI_API_KEY or select Ollama.")
        from langchain_google_genai import ChatGoogleGenerativeAI
        gemini_kwargs={
            "api_key":key,
            "model":current_app.config.get("GEMINI_MODEL", "gemini-2.5-flash"),
            "temperature":0.25,
            "request_timeout":current_app.config.get("AI_TIMEOUT",90),
        }
        if json_mode: gemini_kwargs["response_mime_type"]="application/json"
        llm=ChatGoogleGenerativeAI(**gemini_kwargs)
    else:
        raise RuntimeError(f"Unsupported AI provider '{provider}'. Choose 'gemini' or 'ollama'.")

    from langchain_core.messages import SystemMessage, HumanMessage, AIMessage
    from langchain_core.output_parsers import StrOutputParser
    # Keep PDF text literal; braces in source passages must not become template variables.
    lc_messages=[]
    for item in messages:
        role=item.get("role", "user"); content=item.get("content", "")
        if role == "system": lc_messages.append(SystemMessage(content=content))
        elif role == "assistant": lc_messages.append(AIMessage(content=content))
        else: lc_messages.append(HumanMessage(content=content))
    return StrOutputParser().invoke(llm.invoke(lc_messages))

def parse_json_response(text):
    try: return json.loads(text)
    except json.JSONDecodeError:
        match=re.search(r"\{.*\}",text,re.S)
        if not match: raise ValueError("The question service returned an unreadable response. Please try again.")
        return json.loads(match.group(0))


def local_document_answer(question, chunks, max_sentences=8):
    """Deterministic, source-grounded fallback when no chat model is reachable."""
    ranked = []
    q_terms = {t.lower() for t in TOKEN_RE.findall(question) if len(t) > 2}
    for chunk in chunks:
        text = re.sub(r"\s+", " ", chunk.content).strip()
        sentences = re.split(r"(?<=[.!?])\s+", text)
        for sentence in sentences:
            words = {t.lower() for t in TOKEN_RE.findall(sentence) if len(t) > 2}
            overlap = len(q_terms & words)
            if overlap:
                ranked.append((overlap / max(1, len(words)) ** 0.35, chunk.page_start, sentence.strip()))
    ranked.sort(key=lambda item: item[0], reverse=True)
    chosen, seen = [], set()
    for _, page, sentence in ranked:
        key = sentence.lower()
        if key in seen or len(sentence) < 35:
            continue
        seen.add(key)
        chosen.append((page, sentence))
        if len(chosen) >= max_sentences:
            break
    if not chosen:
        excerpts = [c for c in chunks if c.content.strip()]
        if not excerpts:
            return "I could not find readable text to answer this question in the selected document."
        chosen = [(c.page_start, re.sub(r"\s+", " ", c.content).strip()[:420]) for c in excerpts[:2]]
    lines = ["I couldn't connect to the live explanation service, so here is a local answer based only on the matching passages in your document.", ""]
    for page, sentence in chosen:
        lines.append(f"• {sentence} [Page {page}]")
    lines += ["", "For a fuller explanation, compare these passages with the original page. You can try again when the explanation service is available."]
    return "\n".join(lines)
