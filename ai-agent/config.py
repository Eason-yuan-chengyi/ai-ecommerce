import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent


def _load_env():
    env_file = BASE_DIR / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())


_load_env()

DEEPSEEK_API_KEY = os.environ.get("DEEPSEEK_API_KEY", "")
DEEPSEEK_BASE_URL = os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com").rstrip("/")
DEEPSEEK_MODEL = os.environ.get("DEEPSEEK_MODEL", "deepseek-chat")
JAVA_MALL_BASE_URL = os.environ.get("JAVA_MALL_BASE_URL", "http://127.0.0.1:28089").rstrip("/")
SHORT_TERM_WINDOW = int(os.environ.get("SHORT_TERM_WINDOW", "5"))
DB_PATH = str(BASE_DIR / "agent_memory.db")
