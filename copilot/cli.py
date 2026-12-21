import argparse
import uuid

from langchain_core.messages import AIMessage, HumanMessage

from copilot.agent import build_agent
from copilot.config import get_model
from copilot.logs import log_event, read_last_logs, summarize_logs
from copilot.store import Store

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
        final_reply = ""

        try:
            for chunk in agent.stream({"messages": [HumanMessage(content=user_input)]}, config=config):
                if "tools" in chunk:
                    tool_msgs = chunk["tools"].get("messages", [])
                    for msg in tool_msgs:
                        name = getattr(msg, "name", "tool")
                        print(f"  [tool] {name}")
                if "model" in chunk:
                    model_msgs = chunk["model"].get("messages", [])
                    for msg in model_msgs:
                        if isinstance(msg, AIMessage) and msg.content and not getattr(msg, "tool_calls", None):
                            final_reply = _extract_text(msg.content)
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


def main() -> None:
    parser = argparse.ArgumentParser(description="QuickBasket Support Copilot CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("chat", help="Start interactive staff chat")

    logs_parser = sub.add_parser("logs", help="View log summary or recent lines")
    logs_parser.add_argument("--last", type=int, default=None, help="Show last N log lines")

    args = parser.parse_args()
    if args.command == "chat":
        run_chat()
    elif args.command == "logs":
        run_logs(last=args.last)


if __name__ == "__main__":
    main()