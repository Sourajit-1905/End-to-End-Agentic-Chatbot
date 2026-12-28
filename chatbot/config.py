from pathlib import Path
from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parents[1]

load_dotenv(PROJECT_ROOT / ".env")

DATABASE_PATH = PROJECT_ROOT / "chatbot.db"

FAISS_INDEX_DIR = PROJECT_ROOT / "faiss_index"

LLM_MODEL = "gemini-3.5-flash-lite"