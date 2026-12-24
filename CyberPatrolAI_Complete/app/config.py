import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()
BASE_DIR = Path(__file__).resolve().parent.parent
DATABASE_PATH = os.getenv("DATABASE_PATH", "data/cyberpatrol.db")
if not Path(DATABASE_PATH).is_absolute():
    DATABASE_PATH = str(BASE_DIR / DATABASE_PATH)
ENABLE_OLLAMA = os.getenv("ENABLE_OLLAMA", "false").lower() == "true"
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5:3b")
MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "15"))
