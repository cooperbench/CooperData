#!/usr/bin/env python3
# Convenience wrapper — equivalent to: uv run --env-file .env python -m cooperhelp <args>
from pathlib import Path

from dotenv import load_dotenv
load_dotenv(Path(__file__).parent / ".env")

from cooperhelp.cli import main

if __name__ == "__main__":
    main()
