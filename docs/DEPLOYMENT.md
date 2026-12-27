# EnglishRead 部署方案

## 公开部署版本（2026-12-27 已同步最终版并通过线上验收）

- 分享链接：https://englishread-assess.app.workbuddy.host/?sharecode=3ULX67XQ2T
- 当前状态（2026-12-27 收尾重新发布后实测）：线上运行的是 **最终验收版**（7 个页面，含「调整前后对比」、T-unit / 从句比例、保留度人工核查提示与统一名称），与本地最终代码一致。
- 最终代码状态：本地全量验收（41 项单元测试 + 8 项端到端 + 268 项独立验收检查）+ 线上复验（8 项端到端 + 268 项独立验收检查）全部通过，详见 `docs/ACCEPTANCE_REPORT.md`。
- 线上发布过程中发现并修复的实际问题：线上 Linux 沙箱缺少中文字体，Matplotlib 图表中的中文退化为方框（页面文字正常，仅图内文字受影响）。修复方式为随项目内置一份 Noto Sans SC 子集中文字体（`englishread/assets/NotoSansSC-Regular-subset.ttf`，SIL OFL 1.1，约 24 KB），在 `englishread/charts.py` 中注册并置于字体回退链首位；不改变任何指标、图表结构或页面布局，重新发布后线上图表中文显示正常。
- 发布方式：`workbuddy_sites_deploy` 沿用原 `appId`（`wbapp_DsE8RhjGn0ktEwJNEOLAip`）覆盖发布，分享链接不变。
- 部署方式：单端口 Python HTTP 服务（`python scripts/serve.py` → 自动准备 NLTK 数据并启动 Streamlit，监听 `$PORT`、绑定 `0.0.0.0`）
- 管理入口：「设置—数据管理—应用」
- 线上复验命令：`ENGLISHREAD_URL="<分享链接>" python scripts/e2e_verify.py`（需 Playwright + Chromium）

## 方案一：本地运行（开发/课堂演示）

```bash
pip install -r requirements.txt
python scripts/download_nltk_data.py
streamlit run app.py --server.port 8501
```

访问 `http://localhost:8501`。若需局域网访问，加参数 `--server.address 0.0.0.0` 并放行防火墙端口。

## 方案二：Streamlit Community Cloud（免费公开链接）

1. 将本仓库推送至 GitHub 公开仓库（包含 `app.py`、`requirements.txt`、`englishread/`、`data/*.csv`、`data/lemmas.tsv`、`englishread/components/`）。
2. 登录 https://share.streamlit.io/ ，选择 **New app** → 仓库、分支、主文件路径 `app.py`。
3. 在 **Advanced settings** 中勾选启动时执行 `python scripts/download_nltk_data.py`（或在 requirements 中固定镜像），点击 Deploy。
4. 部署完成后获得 `https://<username>-englishread.streamlit.app` 公开链接。

注意：`data/raw/` 已在 `.gitignore` 中排除，精简词库（约 14 MB）已包含在项目内，可直接随仓库部署；NLTK 数据需在安装阶段下载。

## 方案三：Docker 容器（自托管 / 云服务器）

项目根目录提供 `Dockerfile`：

```bash
docker build -t englishread .
docker run -d -p 8501:8501 --name englishread englishread
```

访问 `http://<服务器IP>:8501`。可配合 Nginx 反向代理与 HTTPS（Let's Encrypt）对外提供公开访问。

## 方案四：Hugging Face Spaces（Streamlit SDK）

1. 新建 Space，SDK 选择 **Streamlit**。
2. 上传本项目文件（不含 `data/raw/`）。
3. 在 `README.md` YAML 头中配置 `sdk: streamlit`、`app_file: app.py`。
4. 在 Space 设置中增加启动脚本执行 `python scripts/download_nltk_data.py`。

## 方案五：Linux 常驻服务（systemd）

```ini
[Unit]
Description=EnglishRead Streamlit App
After=network.target

[Service]
User=www-data
WorkingDirectory=/srv/EnglishRead
ExecStart=/srv/EnglishRead/.venv/bin/streamlit run app.py --server.port 8501 --server.headless true
Restart=always

[Install]
WantedBy=multi-user.target
```

配合 Nginx：

```nginx
server {
    listen 80;
    server_name englishread.example.com;
    location / {
        proxy_pass http://127.0.0.1:8501;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host $host;
    }
}
```

## 资源与性能说明

- 首次启动加载词库约 14 MB 数据，耗时约 1–2 秒；单篇文章分析通常在 1 秒内完成。
- 默认无用户数据持久化，适合无状态部署；所有计算在服务端会话内完成。
- 如需对外公开演示，建议同时保留 `docs/DATA_SOURCES.md` 中的署名信息以满足 CC BY 4.0 要求。
