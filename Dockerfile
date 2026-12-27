FROM python:3.12-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 预下载 NLTK 数据，运行时无需联网
RUN python -c "import nltk; nltk.download('punkt_tab','averaged_perceptron_tagger_eng','wordnet', quiet=True)" \
    || python -c "import urllib.request, zipfile, io, os; base='https://raw.githubusercontent.com/nltk/nltk_data/gh-pages/packages/'; pkgs={'tokenizers':'punkt_tab','taggers':'averaged_perceptron_tagger_eng','corpora':'wordnet'}; \
[ (os.makedirs('/root/nltk_data/'+d, exist_ok=True), zipfile.ZipFile(io.BytesIO(urllib.request.urlopen(base+d+'/'+p+'.zip').read())).extractall('/root/nltk_data/'+d)) for d,p in pkgs.items() ]"

COPY app.py ./
COPY englishread/ ./englishread/
COPY data/cefr_lexicon.csv data/dictionary.csv data/lemmas.tsv ./data/
COPY samples/ ./samples/

EXPOSE 8501
CMD ["streamlit", "run", "app.py", "--server.port=8501", "--server.address=0.0.0.0", "--server.headless=true"]
