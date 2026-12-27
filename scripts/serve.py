"""跨平台启动入口：自动准备 NLTK 数据并在 PORT 端口启动 Streamlit。"""

from __future__ import annotations

import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PORT = os.environ.get("PORT", "8501")

if __name__ == "__main__":
    subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "download_nltk_data.py")], check=False)
    cmd = [
        sys.executable, "-m", "streamlit", "run", os.path.join(ROOT, "app.py"),
        "--server.port", PORT,
        "--server.address", "0.0.0.0",
        "--server.headless", "true",
        "--browser.gatherUsageStats", "false",
    ]
    raise SystemExit(subprocess.call(cmd, cwd=ROOT))
