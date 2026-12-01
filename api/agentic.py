from __future__ import annotations

import datetime
import json
import math
import re
import time
import urllib.request
from collections import Counter
from pathlib import Path
from typing import Any, Callable

from api.credentials import resolve_secret_value


TOKEN_RE = re.compile(r"[a-zA-Z0-9_]+")
TAG_RE = re.compile(r"<[^>]+>")


def _render(template: str, value: Any) -> str:
    return str(template or "").replace("{{input}}", json.dumps(value, ensure_ascii=False))


def _read_json(path: Path, fallback: Any) -> Any:
    if not path.exists():
        return fallback
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return fallback


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


# ---------------------------------------------------------------------------
# 1. Memory Node
# ---------------------------------------------------------------------------

def _memory_file(data_dir: Path) -> Path:
    return data_dir / "memory.json"


def run_memory(params: dict[str, Any], value: Any, data_dir: Path) -> tuple[Any, str]:
    session_id = str(params.get("session_id", "default")).strip() or "default"
    action = str(params.get("action", "append")).strip().lower()
    window = max(1, min(int(params.get("window", "20")), 200))
    role = str(params.get("role", "user")).strip() or "user"

    store: dict[str, list[dict[str, Any]]] = _read_json(_memory_file(data_dir), {})
    history = list(store.get(session_id, []))

    if action == "clear":
        store[session_id] = []
        _write_json(_memory_file(data_dir), store)
        return {"session_id": session_id, "messages": [], "transcript": ""}, f"Cleared memory session '{session_id}'"

    if action == "append":
        content_tpl = str(params.get("content", "{{input}}"))
        if content_tpl.strip() == "{{input}}" and isinstance(value, str):
            content = value
        elif content_tpl.strip() == "{{input}}" and isinstance(value, dict) and "reply" in value:
            content = str(value["reply"])
        else:
            content = _render(content_tpl, value)
        history.append({"role": role, "content": content, "ts": int(time.time())})
        history = history[-window:]
        store[session_id] = history
        _write_json(_memory_file(data_dir), store)

    recent = history[-window:]
    transcript = "\n".join(f"{m.get('role', 'user')}: {m.get('content', '')}" for m in recent)
    return {
        "session_id": session_id,
        "count": len(recent),
        "messages": recent,
        "transcript": transcript,
        "input": value,
    }, f"Memory ({action}) session '{session_id}' ({len(recent)} message(s))"


# ---------------------------------------------------------------------------
# 2. Document Loader & Text Splitter
# ---------------------------------------------------------------------------

def run_document_loader(params: dict[str, Any], value: Any, root_dir: Path) -> tuple[Any, str]:
    source = _render(str(params.get("source", "")), value).strip()
    if not source:
        raise ValueError("Document source (file path or URL) is required")

    if source.startswith(("http://", "https://")):
        req = urllib.request.Request(source, headers={"User-Agent": "Chandu-Studio/1.0"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
        text = re.sub(r"\s+", " ", TAG_RE.sub(" ", raw)).strip()
        return {"source": source, "text": text, "chars": len(text)}, f"Loaded URL document ({len(text)} chars)"

    requested = Path(source)
    target = requested if requested.is_absolute() else root_dir / requested
    target.resolve().relative_to(root_dir.resolve())
    if not target.exists():
        raise FileNotFoundError(f"Document not found: {target}")
    text = target.read_text(encoding="utf-8", errors="replace")
    return {"source": str(target), "text": text, "chars": len(text)}, f"Loaded file document ({len(text)} chars)"


def run_text_splitter(params: dict[str, Any], value: Any) -> tuple[Any, str]:
    chunk_size = max(50, int(params.get("chunk_size", "500")))
    chunk_overlap = max(0, min(int(params.get("chunk_overlap", "50")), chunk_size // 2))

    source = "input"
    if isinstance(value, dict):
        source = str(value.get("source", "input"))
        text = str(value.get("text") or value.get("content") or json.dumps(value, ensure_ascii=False))
    else:
        text = str(value or "")

    chunks: list[dict[str, Any]] = []
    start = 0
    idx = 0
    step = max(1, chunk_size - chunk_overlap)
    while start < len(text):
        piece = text[start : start + chunk_size].strip()
        if piece:
            chunks.append({"id": f"chunk_{idx}", "index": idx, "source": source, "text": piece})
            idx += 1
        start += step
        if start >= len(text):
            break

    return {"source": source, "count": len(chunks), "chunks": chunks}, f"Split text into {len(chunks)} chunk(s)"


# ---------------------------------------------------------------------------
# 3. Local Vector Store & Retrieval (Offline TF-IDF + Ollama/OpenAI embeddings)
# ---------------------------------------------------------------------------

def _vectors_file(data_dir: Path) -> Path:
    return data_dir / "vectors.json"


def _local_sparse_vector(text: str) -> dict[str, float]:
    tokens = [tok.lower() for tok in TOKEN_RE.findall(text)]
    if not tokens:
        return {}
    counts = Counter(tokens)
    norm = math.sqrt(sum(c * c for c in counts.values())) or 1.0
    return {k: v / norm for k, v in counts.items()}


def _cosine_sparse(a: dict[str, float], b: dict[str, float]) -> float:
    if not a or not b:
        return 0.0
    if len(a) > len(b):
        a, b = b, a
    return sum(val * b.get(key, 0.0) for key, val in a.items())


def _cosine_dense(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a)) or 1.0
    nb = math.sqrt(sum(y * y for y in b)) or 1.0
    return dot / (na * nb)


def _embed_text(
    text: str,
    provider: str,
    model: str | None,
    base_url: str | None,
    api_key: str | None,
) -> tuple[str, Any]:
    prov = (provider or "local").strip().lower()
    if prov == "ollama":
        root = (base_url or "http://127.0.0.1:11434").rstrip("/")
        req = urllib.request.Request(
            f"{root}/api/embeddings",
            data=json.dumps({"model": model or "nomic-embed-text", "prompt": text}).encode("utf-8"),
            method="POST",
        )
        req.add_header("Content-Type", "application/json")
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return "dense", data.get("embedding", [])
    if prov in {"openai", "openai-compatible", "compatible"}:
        root = (base_url or "https://api.openai.com/v1").rstrip("/")
        req = urllib.request.Request(
            f"{root}/embeddings",
            data=json.dumps({"model": model or "text-embedding-3-small", "input": text}).encode("utf-8"),
            method="POST",
        )
        req.add_header("Content-Type", "application/json")
        if api_key:
            req.add_header("Authorization", f"Bearer {api_key}")
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        vec = data.get("data", [{}])[0].get("embedding", [])
        return "dense", vec
    return "sparse", _local_sparse_vector(text)


def run_vector_store(params: dict[str, Any], value: Any, data_dir: Path) -> tuple[Any, str]:
    collection = str(params.get("collection", "default")).strip() or "default"
    action = str(params.get("action", "upsert")).strip().lower()
    emb_provider = str(params.get("embedding_provider", "local")).strip().lower()
    emb_model = str(params.get("embedding_model", "")).strip() or None
    base_url = str(params.get("base_url", "")).strip() or None
    api_key = resolve_secret_value(data_dir, params.get("api_key"), params.get("credential")) or None

    store: dict[str, list[dict[str, Any]]] = _read_json(_vectors_file(data_dir), {})
    docs = list(store.get(collection, []))

    if action == "clear":
        store[collection] = []
        _write_json(_vectors_file(data_dir), store)
        return {"collection": collection, "count": 0, "cleared": True}, f"Cleared vector collection '{collection}'"

    if action == "stats":
        return {"collection": collection, "count": len(docs)}, f"Collection '{collection}' has {len(docs)} vector(s)"

    # Normalize incoming items into chunks
    incoming: list[dict[str, Any]] = []
    if isinstance(value, dict) and isinstance(value.get("chunks"), list):
        incoming = value["chunks"]
    elif isinstance(value, list):
        incoming = [item if isinstance(item, dict) else {"text": str(item)} for item in value]
    elif isinstance(value, dict):
        incoming = [{"text": str(value.get("text") or value.get("content") or json.dumps(value)), "source": value.get("source", "input")}]
    else:
        incoming = [{"text": str(value or ""), "source": "input"}]

    added = 0
    for item in incoming:
        text = str(item.get("text", "")).strip()
        if not text:
            continue
        vec_type, vector = _embed_text(text, emb_provider, emb_model, base_url, api_key)
        docs.append(
            {
                "id": f"vec_{len(docs)}_{int(time.time())}",
                "source": item.get("source", "input"),
                "text": text,
                "vec_type": vec_type,
                "vector": vector,
            }
        )
        added += 1

    store[collection] = docs
    _write_json(_vectors_file(data_dir), store)
    return {
        "collection": collection,
        "added": added,
        "total": len(docs),
        "embedding_provider": emb_provider,
    }, f"Stored {added} vector(s) in '{collection}' (total {len(docs)})"


def run_retrieval(params: dict[str, Any], value: Any, data_dir: Path) -> tuple[Any, str]:
    collection = str(params.get("collection", "default")).strip() or "default"
    top_k = max(1, min(int(params.get("top_k", "3")), 20))
    query_tpl = str(params.get("query", "{{input}}"))
    if query_tpl.strip() == "{{input}}" and isinstance(value, str):
        query = value
    elif query_tpl.strip() == "{{input}}" and isinstance(value, dict) and "query" in value:
        query = str(value["query"])
    else:
        query = _render(query_tpl, value)

    emb_provider = str(params.get("embedding_provider", "local")).strip().lower()
    emb_model = str(params.get("embedding_model", "")).strip() or None
    base_url = str(params.get("base_url", "")).strip() or None
    api_key = resolve_secret_value(data_dir, params.get("api_key"), params.get("credential")) or None

    store: dict[str, list[dict[str, Any]]] = _read_json(_vectors_file(data_dir), {})
    docs = store.get(collection, [])
    if not docs:
        return {"collection": collection, "query": query, "matches": [], "context": ""}, f"No documents in '{collection}'"

    q_type, q_vec = _embed_text(query, emb_provider, emb_model, base_url, api_key)
    scored: list[tuple[float, dict[str, Any]]] = []
    for doc in docs:
        d_type = doc.get("vec_type", "sparse")
        if d_type == "dense" and q_type == "dense":
            score = _cosine_dense(q_vec, doc.get("vector", []))
        else:
            d_sparse = doc.get("vector") if d_type == "sparse" else _local_sparse_vector(doc.get("text", ""))
            q_sparse = q_vec if q_type == "sparse" else _local_sparse_vector(query)
            score = _cosine_sparse(q_sparse, d_sparse)
        scored.append((round(float(score), 4), doc))

    scored.sort(key=lambda pair: pair[0], reverse=True)
    matches = [
        {"score": score, "source": doc.get("source"), "text": doc.get("text")}
        for score, doc in scored[:top_k]
    ]
    context = "\n\n---\n\n".join(m["text"] for m in matches)
    return {
        "collection": collection,
        "query": query,
        "matches": matches,
        "context": context,
    }, f"Retrieved {len(matches)} match(es) from '{collection}'"


# ---------------------------------------------------------------------------
# 4. AI Agent Node (ReAct Loop with Tool Calling & Step Logs)
# ---------------------------------------------------------------------------

def _safe_calculator(expr: str) -> str:
    cleaned = str(expr or "").strip()
    if not re.fullmatch(r"[0-9\.\+\-\*\/\(\)\s,%]+", cleaned):
        return f"Invalid math expression: {cleaned}"
    try:
        result = eval(cleaned, {"__builtins__": {}}, {})
        return str(result)
    except Exception as exc:  # noqa: BLE001
        return f"Calculator error: {exc}"


def _execute_agent_tool(
    tool_name: str,
    tool_input: str,
    root_dir: Path,
    data_dir: Path,
    collection: str,
) -> str:
    name = tool_name.strip().lower()
    if name == "calculator":
        return _safe_calculator(tool_input)
    if name == "current_time":
        return datetime.datetime.now(datetime.timezone.utc).isoformat()
    if name == "read_file":
        try:
            res, _ = run_document_loader({"source": tool_input}, {}, root_dir)
            return str(res["text"])[:2000]
        except Exception as exc:  # noqa: BLE001
            return f"read_file error: {exc}"
    if name == "http_get":
        try:
            res, _ = run_document_loader({"source": tool_input}, {}, root_dir)
            return str(res["text"])[:2000]
        except Exception as exc:  # noqa: BLE001
            return f"http_get error: {exc}"
    if name == "search_knowledge":
        res, _ = run_retrieval({"collection": collection, "query": tool_input, "top_k": "3"}, {}, data_dir)
        return res.get("context") or "No matching knowledge found."
    return f"Unknown tool: {tool_name}"


def _parse_react_response(raw_text: str) -> dict[str, Any]:
    text = str(raw_text or "").strip()
    # Try direct JSON or fenced JSON block
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    candidate = fenced.group(1) if fenced else text
    try:
        parsed = json.loads(candidate)
        if isinstance(parsed, dict) and "action" in parsed:
            return parsed
    except json.JSONDecodeError:
        pass
    # Fallback regex for Thought / Action / Action Input / Final Answer
    action_match = re.search(r"Action\s*:\s*([a-zA-Z0-9_\-]+)", text)
    input_match = re.search(r"Action Input\s*:\s*(.+)", text)
    thought_match = re.search(r"Thought\s*:\s*(.+)", text)
    if action_match:
        return {
            "thought": thought_match.group(1).strip() if thought_match else "",
            "action": action_match.group(1).strip(),
            "action_input": input_match.group(1).strip() if input_match else "",
        }
    return {"thought": "Providing final answer", "action": "final", "action_input": text}


def run_ai_agent(
    params: dict[str, Any],
    value: Any,
    root_dir: Path,
    data_dir: Path,
    chat_fn: Callable[..., dict[str, Any]],
) -> tuple[Any, str]:
    goal_tpl = str(params.get("goal", "{{input}}"))
    goal = value if (goal_tpl.strip() == "{{input}}" and isinstance(value, str)) else _render(goal_tpl, value)
    provider = str(params.get("provider", "ollama")).strip().lower()
    model = str(params.get("model", "")).strip() or None
    base_url = str(params.get("base_url", "")).strip() or None
    api_key = resolve_secret_value(data_dir, params.get("api_key"), params.get("credential")) or None
    max_steps = max(1, min(int(params.get("max_steps", "5")), 12))
    allowed_tools = [t.strip().lower() for t in str(params.get("tools", "calculator,search_knowledge,read_file,current_time")).split(",") if t.strip()]
    session_id = str(params.get("session_id", "")).strip()
    collection = str(params.get("collection", "default")).strip() or "default"

    memory_context = ""
    if session_id:
        mem_res, _ = run_memory({"session_id": session_id, "action": "get", "window": "10"}, {}, data_dir)
        if mem_res.get("transcript"):
            memory_context = f"\nRecent conversation memory:\n{mem_res['transcript']}\n"

    trace: list[dict[str, Any]] = []
    scratchpad = ""
    final_answer = ""

    for step_num in range(1, max_steps + 1):
        prompt = (
            "You are an autonomous ReAct AI Agent inside Chandu Studio.\n"
            f"Available tools: {', '.join(allowed_tools) if allowed_tools else 'none'}.\n"
            "Respond ONLY with a valid JSON object:\n"
            '{"thought": "your reasoning", "action": "<tool_name or final>", "action_input": "input for tool or final answer"}\n'
            f"{memory_context}"
            f"Goal: {goal}\n"
            f"{scratchpad}"
        )
        llm_res = chat_fn(
            prompt,
            provider=provider,
            model=model,
            base_url=base_url,
            api_key=api_key,
        )
        reply_text = str(llm_res.get("reply", ""))
        parsed = _parse_react_response(reply_text)
        thought = str(parsed.get("thought", ""))
        action = str(parsed.get("action", "final")).strip().lower()
        action_input = str(parsed.get("action_input", ""))

        if action == "final" or action == "final_answer":
            final_answer = action_input or reply_text
            trace.append({"step": step_num, "thought": thought, "action": "final", "answer": final_answer})
            break

        if action not in allowed_tools:
            observation = f"Tool '{action}' is not enabled. Allowed tools: {', '.join(allowed_tools)}"
        else:
            observation = _execute_agent_tool(action, action_input, root_dir, data_dir, collection)

        trace.append(
            {
                "step": step_num,
                "thought": thought,
                "action": action,
                "action_input": action_input,
                "observation": observation,
            }
        )
        scratchpad += (
            f"\nStep {step_num} Thought: {thought}"
            f"\nStep {step_num} Action: {action}({action_input})"
            f"\nStep {step_num} Observation: {observation}\n"
        )
    else:
        final_answer = trace[-1].get("observation", "Reached max steps without final answer.") if trace else "No steps run."

    if session_id:
        run_memory({"session_id": session_id, "action": "append", "role": "user", "content": goal}, {}, data_dir)
        run_memory({"session_id": session_id, "action": "append", "role": "assistant", "content": final_answer}, {}, data_dir)

    return {
        "goal": goal,
        "answer": final_answer,
        "steps_taken": len(trace),
        "trace": trace,
        "provider": provider,
        "model": model,
    }, f"AI Agent completed in {len(trace)} step(s)"
