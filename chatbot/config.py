import os
from pathlib import Path
from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parents[1]

load_dotenv(PROJECT_ROOT / ".env")

# On Render, attach a Persistent Disk (e.g. /var/data) and set DATA_DIR=/var/data
DATA_DIR = Path(os.getenv("DATA_DIR", str(PROJECT_ROOT)))
DATA_DIR.mkdir(parents=True, exist_ok=True)

DATABASE_PATH = Path(os.getenv("CHATBOT_DB_PATH", str(DATA_DIR / "chatbot.db")))

FAISS_INDEX_DIR = Path(os.getenv("FAISS_INDEX_DIR", str(PROJECT_ROOT / "faiss_index")))

LLM_MODEL = os.getenv("LLM_MODEL", "gemini-3.5-flash-lite")






