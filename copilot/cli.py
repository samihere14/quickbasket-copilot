import argparse
import json
import os
import uuid

from langchain_core.messages import AIMessage, HumanMessage
from langgraph.types import Command

from copilot.agent import build_agent
from copilot.config import get_embeddings, get_model, get_vector_client
from copilot.kb import ingest_data, search_kb
from copilot.knowledge import build_index
from copilot.logs import log_event, read_last_logs, summarize_logs
from copilot.store import Store
from copilot.triage import triage_message

DEFAULT_LOG_PATH = "logs/copilot.jsonl"


def _extract_text(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for block in content:
            if isinstance(block, dict) and block.get("type") == "text":
                parts.append(block.get("text", ""))
            elif isinstance(block, str):
                parts.append(block)
        return "".join(parts)
    return str(content)


def _run_turn(agent, payload, config, thread_id: str, log_path: str) -> tuple[str, list]:
    final_reply = ""
    interrupts = []

    for chunk in agent.stream(payload, config=config):
        if "__interrupt__" in chunk:
            interrupts.extend(chunk["__interrupt__"])
            continue

        for node_name, node_output in chunk.items():
            if not isinstance(node_output, dict):
                continue
            msgs = node_output.get("messages", [])
            if not isinstance(msgs, list):
                continue

            if "tools" in node_name:
                for msg in msgs:
                    name = getattr(msg, "name", "tool")
                    print(f"  [tool] {name}")
                continue

            for msg in msgs:
                if isinstance(msg, AIMessage) and msg.content and not getattr(msg, "tool_calls", None):
                    final_reply = _extract_text(msg.content)

    return final_reply, interrupts


def run_chat(log_path: str = DEFAULT_LOG_PATH) -> None:
    store = Store(data_dir="data")
    model = get_model()
    agent = build_agent(model=model, store=store, log_path=log_path)

    thread_id = str(uuid.uuid4())
    print("QuickBasket Support Copilot ready. Type 'new' for a new chat, 'exit' to quit.")

    while True:
        try:
            user_input = input("\nYou: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nExiting.")
            break

        if user_input.lower() == "exit":
            print("Goodbye.")
            break
        if user_input.lower() == "new":
            thread_id = str(uuid.uuid4())
            print(f"Started new chat (thread: {thread_id[:8]}).")
            continue
        if not user_input:
            continue

        log_event(
            log_path,
            "message_in",
            level="INFO",
            thread_id=thread_id,
            text=user_input,
            chars=len(user_input),
        )

        config = {"configurable": {"thread_id": thread_id}}
        payload = {"messages": [HumanMessage(content=user_input)]}
        final_reply = ""

        try:
            while True:
                reply, interrupts = _run_turn(agent, payload, config, thread_id, log_path)
                if reply:
                    final_reply = reply
                if not interrupts:
                    break

                # G8: Staff approval for issue_refund
                decisions = []
                for intr in interrupts:
                    action_reqs = intr.value.get("action_requests", []) if isinstance(intr.value, dict) else []
                    for req in action_reqs:
                        tool_name = req.get("name", "issue_refund")
                        args = req.get("args", {})
                        print(f"\n[APPROVAL REQUIRED] {tool_name}({args})")
                        choice = input("Approve refund? (y/n): ").strip().lower()
                        reason = input("Reason: ").strip() or ("approved by staff" if choice == "y" else "rejected by staff")
                        if choice == "y":
                            decisions.append({"type": "approve"})
                            log_event(
                                log_path,
                                "approval",
                                level="INFO",
                                thread_id=thread_id,
                                tool=tool_name,
                                decision="approve",
                                reason=reason,
                            )
                        else:
                            decisions.append({"type": "reject", "message": f"Refund rejected by staff: {reason}"})
                            log_event(
                                log_path,
                                "approval",
                                level="INFO",
                                thread_id=thread_id,
                                tool=tool_name,
                                decision="reject",
                                reason=reason,
                            )
                payload = Command(resume={"decisions": decisions})
        except Exception as exc:
            log_event(log_path, "error", level="ERROR", where="cli:chat", error=str(exc), thread_id=thread_id)
            final_reply = "Sorry, something went wrong. Please try again or start a new chat."

        if not final_reply:
            final_reply = "Sorry, I could not generate a reply."

        log_event(log_path, "message_out", level="INFO", thread_id=thread_id, text=final_reply)
        print(f"Copilot: {final_reply}")


def run_logs(last: int | None = None, log_path: str = DEFAULT_LOG_PATH) -> None:
    if last is None:
        summary = summarize_logs(log_path)
        print("Log Summary:")
        for key, value in summary.items():
            print(f"  {key}: {value}")
        return

    entries = read_last_logs(log_path, limit=last)
    if not entries:
        print("No log entries found.")
        return

    for entry in entries:
        time_str = entry.get("time", "")
        level = entry.get("level", "INFO")
        event = entry.get("event", "")
        tid = entry.get("thread_id", "-")
        tid_short = tid[:8] if isinstance(tid, str) and tid != "-" else "-"
        details = {k: v for k, v in entry.items() if k not in ("time", "level", "event", "thread_id")}
        print(f"[{time_str}] {level:7s} {event:20s} thread={tid_short} {details}")


def run_triage(message: str) -> None:
    result = triage_message(message, get_model())
    print(result.model_dump_json(indent=2))


def run_kb_ingest(data_dir: str = "data") -> None:
    result = ingest_data(data_dir)
    if not result:
        print("No markdown or text documents found to index.")
        return
    print(json.dumps(result, ensure_ascii=False, indent=2))


def run_kb_search(query: str, top_k: int = 3) -> None:
    results = search_kb(query, top_k=top_k)
    print(json.dumps(results, ensure_ascii=False, indent=2))


def run_rebuild_index() -> None:
    client = get_vector_client()
    try:
        embeddings = get_embeddings()
        collection = os.getenv("QDRANT_COLLECTION", "quickbasket_help").strip() or "quickbasket_help"
        result = build_index(
            client=client,
            embeddings=embeddings,
            collection=collection,
            folder="data/help",
        )
        print(f"Rebuilt '{collection}': {result['pages']} pages, {result['chunks']} chunks.")
    finally:
        client.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="QuickBasket Support Copilot CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("chat", help="Start interactive staff chat")

    triage_parser = sub.add_parser("triage", help="Classify one customer message")
    triage_parser.add_argument("message", help="Customer message to classify")

    kb_parser = sub.add_parser("kb", help="Ingest and search the Pinecone knowledge base")
    kb_sub = kb_parser.add_subparsers(dest="kb_command", required=True)
    kb_ingest_parser = kb_sub.add_parser("ingest", help="Index markdown and text files from data/")
    kb_ingest_parser.add_argument("--data-dir", default="data", help="Folder containing knowledge files")
    kb_search_parser = kb_sub.add_parser("search", help="Search the indexed knowledge base")
    kb_search_parser.add_argument("query", help="Text query")
    kb_search_parser.add_argument("--top-k", type=int, default=3, help="Maximum number of matches")

    logs_parser = sub.add_parser("logs", help="View log summary or recent lines")
    logs_parser.add_argument("--last", type=int, default=None, help="Show last N log lines")

    sub.add_parser("rebuild-index", help="Rebuild the Qdrant help center index from data/help")

    args = parser.parse_args()
    if args.command == "chat":
        run_chat()
    elif args.command == "triage":
        run_triage(args.message)
    elif args.command == "kb":
        if args.kb_command == "ingest":
            run_kb_ingest(args.data_dir)
        elif args.kb_command == "search":
            run_kb_search(args.query, top_k=args.top_k)
    elif args.command == "logs":
        run_logs(last=args.last)
    elif args.command == "rebuild-index":
        run_rebuild_index()


if __name__ == "__main__":
    main()