"""下载 EnglishRead 所需 NLTK 数据（punkt_tab / averaged_perceptron_tagger_eng / wordnet）。

优先使用 nltk.downloader；在代理环境下可直接以 HTTP 流式下载官方 zip 包。
运行：python scripts/download_nltk_data.py
"""

from __future__ import annotations

import io
import os
import zipfile

PACKAGES = {
    "tokenizers/punkt_tab": "https://raw.githubusercontent.com/nltk/nltk_data/gh-pages/packages/tokenizers/punkt_tab.zip",
    "taggers/averaged_perceptron_tagger_eng": "https://raw.githubusercontent.com/nltk/nltk_data/gh-pages/packages/taggers/averaged_perceptron_tagger_eng.zip",
    "corpora/wordnet": "https://raw.githubusercontent.com/nltk/nltk_data/gh-pages/packages/corpora/wordnet.zip",
}


def main() -> None:
    try:
        import nltk

        for resource in PACKAGES:
            try:
                nltk.data.find(resource)
                print(f"已存在：{resource}")
                continue
            except LookupError:
                pass
            try:
                nltk.download(resource.split("/")[-1], quiet=True)
                print(f"下载完成：{resource}")
                continue
            except Exception as exc:  # noqa: BLE001
                print(f"nltk.download 失败（{type(exc).__name__}），改用直连下载：{resource}")

        import requests

        for folder, url in PACKAGES.items():
            try:
                nltk.data.find(folder)
                continue
            except LookupError:
                pass
            base = nltk.data.path[0] if nltk.data.path else os.path.expanduser("~/nltk_data")
            target = os.path.join(base, os.path.dirname(folder))
            resp = requests.get(url, timeout=(15, 120))
            resp.raise_for_status()
            os.makedirs(target, exist_ok=True)
            zipfile.ZipFile(io.BytesIO(resp.content)).extractall(target)
            print(f"直连下载完成：{folder} -> {target}")
    except ImportError as exc:
        raise SystemExit("请先安装依赖：pip install -r requirements.txt") from exc


if __name__ == "__main__":
    main()
