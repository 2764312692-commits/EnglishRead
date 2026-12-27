# EnglishRead 词汇数据来源与许可说明

本项目所有核心分析均使用本地规则与公开词表完成，不依赖收费 API。随附的精简数据文件位于 `data/`，由 `scripts/build_data.py` 从下列公开原始资源构建。

## 1. Words-CEFR-Dataset（CEFR 等级与词频）

- 来源：https://github.com/Maximax67/Words-CEFR-Dataset
- 原始文件：`word_cefr_minified.db`（SQLite，约 20 MB）
- 许可：**MIT License**（见 `data/raw/LICENSE-Words-CEFR-Dataset`）
- 上游依据：CEFR-J 词表（https://cefr-j.org/）、Google Books Ngrams 1-grams（20200217）、spaCy、LemmInflect、Penn Treebank POS 标签集
- 用途：为英语词形（含词性）提供 A1–C2 近似等级与词频计数
- 处理方式：仅保留主要词性；`level=6.0` 在原始数据中同时表示 C2 与「未匹配时的上限值」，为避免把低频未知词误判为 C2，仅保留词频 ≥ 1,000,000 的 6.0 条目，其余归为「未知/待确认」
- 产出：`data/cefr_lexicon.csv`（85,772 条词性级条目，46,637 个原形词）

## 2. Word Atlas（词光；人工 CEFR 分级、IPA、中文释义、英文例句）

- 来源：https://github.com/designfuchen/word-atlas
- 原始文件：`data/word-atlas.json`（7,298 个雅思核心词条）
- 许可：**CC BY 4.0**（见 `data/raw/CONTENT_LICENSE-word-atlas`；https://creativecommons.org/licenses/by/4.0/）
- 署名要求：**Word Atlas contributors（词光）— CC BY 4.0**；如修改须注明
- 用途：作为人工 CEFR 分级优先来源覆盖对应词条；提供英式 IPA 音标、词性、中文释义、简明英文释义与原创英文例句
- 处理方式：仅抽取 `w / uk / us / senses / ex / cefr` 字段，未使用插画与音频
- 产出：并入 `data/cefr_lexicon.csv` 与 `data/dictionary.csv`

## 3. ECDICT（英汉词典、词频与词形变化）

- 来源：https://github.com/skywind3000/ECDICT
- 原始文件：`ecdict.csv`、`lemma.en.txt`
- 许可：**MIT License**（Copyright (c) 2017 Lin Wei；见 `data/raw/LICENSE-ECDICT`）
- 用途：`lemma.en.txt` 提供 91,008 条 BNC/NodeBox 词形还原映射；`ecdict.csv` 提供音标、中文释义、英文释义、BNC/当代语料库词频与 `exchange` 词形变化
- 处理方式：抽取词库覆盖词及 BNC/FRQ 前 4 万常用词，精简为单个 CSV
- 产出：`data/lemmas.tsv`（91,008 条）、`data/dictionary.csv`（62,387 词）

## 4. NLTK 与 WordNet（分句、词性标注、词形还原兜底）

- 来源：https://www.nltk.org/ 、https://wordnet.princeton.edu/
- 许可：NLTK — Apache License 2.0；WordNet — Princeton University WordNet License（BSD 类开放许可）
- 使用数据：`punkt_tab`（分句）、`averaged_perceptron_tagger_eng`（词性标注）、`wordnet`（WordNetLemmatizer 兜底）
- 下载方式：`python scripts/download_nltk_data.py`

## 4.1 图表中文字体（界面显示资源，不参与任何计算）

- 文件：`englishread/assets/NotoSansSC-Regular-subset.ttf`（约 24 KB）与 `englishread/assets/OFL.txt`
- 来源：[Noto Sans SC](https://fonts.google.com/noto/specimen/Noto+Sans+SC)（Copyright 2014-2021 Adobe，Reserved Font Name "Source"），从本机已安装的可变字体 `NotoSansSC-VF.ttf` 固定为 wght=400 后，用 fontTools 子集化得到
- 许可：**SIL Open Font License 1.1**（允许使用、修改与随软件再分发；子集保留原名，未单独出售）
- 用途：Matplotlib 图表内的中文标题、坐标轴与图例；`charts.py` 启动时用 `font_manager.addfont` 注册并置于回退链首位，避免未安装中文字体的 Linux 服务器中出现方框（□）
- 说明：仅包含图表界面所需字符（约 120 个），不含任何词典或语料内容

## 5. 派生数据汇总

| 文件 | 内容 | 规模 | 许可 |
|---|---|---|---|
| `data/cefr_lexicon.csv` | 词性级 CEFR 等级与词频 | 85,772 条 / 46,637 原形词 | MIT + CC BY 4.0 派生 |
| `data/dictionary.csv` | 音标、词性、中英释义、英文例句 | 62,387 词 | MIT + CC BY 4.0 派生 |
| `data/lemmas.tsv` | 词形 → 原形映射 | 91,008 条 | MIT 派生 |

## 6. 数据局限与处理原则

1. CEFR 等级为多源数据与统计插值的结果，**不是官方 CEFR 测评**，界面与导出文档均显式声明。
2. 词库未收录或低置信度词一律标记为「未知/待确认」，不直接划入 C1/C2。
3. 多义词按词性选择最高频等级；同一词的不同变形按原形合并，保持注释一致。
4. 英文例句仅来自 Word Atlas 收录词，未收录时显示「暂缺」而不编造例句。
5. 若需完全复现精简数据，请按上述仓库下载原始文件至 `data/raw/` 后运行 `python scripts/build_data.py`；原始大文件默认不纳入 Git 仓库（见 `.gitignore`）。
