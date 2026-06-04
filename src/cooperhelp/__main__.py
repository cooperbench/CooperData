from pathlib import Path

from dotenv import load_dotenv

# Load cooperhelp/.env (Qwen endpoint, Redis URL) then root .env (SSL certs etc.)
load_dotenv(Path.cwd() / "cooperhelp" / ".env", override=False)
load_dotenv(Path.cwd() / ".env", override=False)

from cooperhelp.cli import main

if __name__ == "__main__":
    main()
