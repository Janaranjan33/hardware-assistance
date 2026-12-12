from __future__ import annotations
import argparse
from .assistant import HardwareAssistant


def main():
    parser = argparse.ArgumentParser(description="Ask questions about your Linux laptop hardware.")
    parser.add_argument("--ollama", action="store_true", help="Use a local Ollama model for natural-language responses.")
    parser.add_argument("--model", default="qwen2.5:3b", help="Ollama model name (default: qwen2.5:3b).")
    parser.add_argument("--host", default="http://localhost:11434", help="Ollama server URL.")
    args = parser.parse_args()

    assistant = HardwareAssistant(use_ollama=args.ollama, model=args.model, host=args.host)
    print("\nLinux Hardware Q&A Assistant")
    print("Ask about RAM, CPU, GPU, storage, or motherboard.")
    print("Type 'help' for examples or 'exit' to quit.")
    print("Mode:", f"Local Ollama ({args.model})" if args.ollama else "Built-in offline mode")
    print("-" * 55)

    while True:
        try:
            question = input("\nYou: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye!")
            break
        if not question:
            continue
        if question.lower() in {"exit", "quit", "bye"}:
            print("Assistant: Goodbye!")
            break
        if question.lower() == "help":
            print("Try: How much RAM do I have? | Can I add more RAM? | What CPU do I have? | Is my drive an SSD? | What GPU is installed?")
            continue
        print("\nAssistant:", assistant.answer(question))


if __name__ == "__main__":
    main()
