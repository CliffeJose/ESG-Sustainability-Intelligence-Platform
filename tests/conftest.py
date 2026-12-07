import os
import sys
import tempfile
from pathlib import Path

os.environ["ESG_SKIP_DOTENV"] = "1"
os.environ["STORAGE_DIR"] = tempfile.mkdtemp()
os.environ["GROQ_API_KEY"] = ""
os.environ["ENABLE_SEMANTIC"] = "false"   # keep tests offline/fast
os.environ["AGENT_MAX_RETRIES"] = "1"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
