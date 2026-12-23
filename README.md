# DietSense

**DietSense: Related Work on Uncertainty-Aware Domain AI Agents for Dietary and Exercise Management**

中文自然語言飲食與運動紀錄研究專案。結合 Google Gemini、Python、Streamlit、SQLite 與選用的多語言 Embedding，探索具來源追蹤及不確定性標示的領域 AI Agent。

**版本：v8.4（GitHub 公開程式版）**

本版保留原有 v8.4 的模型選擇、營養換算、自動儲存、詳細分析及 Gemini 503 重試架構。公開版不包含第三方完整營養資料庫、原始 Excel、向量索引、API 金鑰或個人健康紀錄。這是本機、單人研究原型，而不是線上多人服務或醫療產品。

## 系統介面（Interface）

![DietSense v8.4 系統主畫面](docs/images/dietsense-interface.webp)

*DietSense 主畫面：個人設定、熱量總覽、飲食與運動紀錄、每日分析及 Gemini 一鍵記錄。*

## 功能

- Gemini 解析中文口語，自動區分食物、餐次、份量、運動項目及時間等欄位。
- 可信食品匹配可採用本機營養值，依重量或明確體積換算；否則保留 AI 估算。
- 混合檢索：字串與俗名比對、SQLite FTS5，以及選用的 E5 多語言語意搜尋。
- 運動 MET 參考與消耗估算，區分估計時間與明確運動時間。
- SQLite 自動寫入飲食、運動、估算區間、假設和資料來源。
- 每日十節分析、歷史趨勢、選用的 Gemini 深入分析及 Markdown/CSV 匯出。
- 選用 FatSecret 即時查詢；不將其完整回傳或營養數值持久保存。

## 系統架構

```mermaid
flowchart TD
    A[中文自然語言輸入] --> B[Gemini 解析食物與運動]
    B --> C{有可用本機資料?}
    C -->|有| D[字串 / 俗名 / FTS5]
    D --> E[選用 E5 Embedding]
    E --> F[候選匹配與 Gemini 重排序]
    F --> G{可信且單位明確?}
    G -->|是| H[Python 份量換算與 MET 估算]
    G -->|否| I[Gemini 估算]
    C -->|無| I
    I --> J[選用 FatSecret 即時參考]
    H --> K[SQLite 自動寫入與來源追蹤]
    J --> K
    K --> L[每日報告與歷史趨勢]
```

向量相似度只協助候選檢索，不直接預測熱量，也不是校準後的匹配機率。此圖為簡化總覽，詳細見 [DESIGN.md](DESIGN.md)。

## 環境

- 建議 Python 3.12（Windows CMD 指令如下，無須使用虛擬環境）。
- Google AI Studio API Key；手動紀錄及本機規則式報告不需 API。
- SQLite 需支援 FTS5（本機 Python 可執行 `python -c "import sqlite3; print(sqlite3.sqlite_version)"` 檢查版本）。
- Embedding 為選用功能，需額外套件與首次模型下載。

## Windows 安裝

下載並解壓縮本專案，或建立 Repository 後執行 `git clone`。在專案根目錄開啟 CMD：

```bat
python -m pip install -r requirements.txt
copy .env.example .env
notepad .env
python -m streamlit run app.py
```

填入自己的金鑰，不要將 .env 上傳：

```dotenv
GEMINI_API_KEY=YOUR_OWN_API_KEY
GEMINI_MODEL=gemini-3.8-flash
FATSECRET_ENABLED=0
USE_EMBEDDING=0
```

模型 ID 保留原專案指定的 `gemini-3.8-flash`。**此公開版未使用真實 API Key 驗證其可用性**；若帳戶無該模型，請改用自己的 Google AI Studio 可用模型 ID（參見 https://ai.google.dev/gemini-api/docs/models ）。API 配額、費用、地區與模型服務狀態需自行確認。

預設只綁定 `127.0.0.1`，在本機瀏覽器開啟 Streamlit 顯示的網址。先儲存左側個人設定，再前往「Gemini 一鍵記錄」。沒有本機參考資料庫時，仍可使用 Gemini 估算模式；手動示例食物表僅供程式展示，不是核實營養標示。

## 恢復本機食品與運動檢索

### 方式 A：已有合法取得的 v8.4 資料庫

將自己原專案中的 `data/nutrition_catalog.sqlite` 複製到新專案同一路徑。**僅限本機或獲授權使用的環境**，不要將該檔案提交到公共 Repository。

### 方式 B：以有權使用的資料重新建置 SQLite

先自行從原始來源整理為 UTF-8 正規化 CSV。程式不下載任何資料，也不自動判斷授權。詳細欄位和來源管理請參閱 [DATA_SOURCES.md](DATA_SOURCES.md)。

```bat
python scripts\build_catalog.py --foods data\private\foods.csv --exercise data\private\exercise.csv
```

可僅傳入其中一種 CSV。預設輸出 `data/nutrition_catalog.sqlite`，建立 SQL Schema 及 FTS5 索引，不會覆寫既有資料庫。此匯入工具接收**已正規化的 CSV**，不會直接解析原始五份 Excel。原私有版本的 7,725 / 65 筆資料以及相同的實驗結果，不會因執行腳本而自動取得。

## 選用：Embedding

匯入有食品資料的資料庫之後執行：

```bat
set "USE_TF=0"
python -m pip install -r requirements-embedding.txt
python scripts\build_embeddings.py
```

首次需要下載 Hugging Face 的 `intfloat/multilingual-e5-small` 預訓練模型。模型採 Transformer Encoder + Mean Pooling + L2 Normalization，產生 384 維向量。原專案沒有 fine-tuning。使用正規化向量與 cosine similarity，建立 `data/food_embeddings_e5_small.npz`。

把 .env 的 `USE_EMBEDDING` 改為 `1`，重啟並在 UI 啟用 Embedding。**換用或更新資料庫時必須重新建立索引**，避免舊 ID/向量與新資料對應錯誤；重建後重啟 Streamlit。預設只有字串/FTS5 檢索，沒有 Embedding 索引時可退回傳統搜尋。

## 選用：FatSecret 即時參考

預設關閉。若有適用的 FatSecret 帳戶，請在自己本機的 .env 填入 `FATSECRET_CLIENT_ID`、`FATSECRET_CLIENT_SECRET`，並設定 `FATSECRET_ENABLED=1`。程式限制呼叫方法為 `foods.search` 與 `food.get.v5`；實際授權、配額及保存限制以服務商與帳戶條款為準。請不要提交 API 回傳、快取、金鑰或含個人資料的輸出。

## 專案結構

```text
DietSense/
├── app.py                     Streamlit UI
├── core/
│   ├── auto_log.py            自動解析、檢索、儲存流程
│   ├── gemini_client.py       Gemini JSON / 503 重試
│   ├── catalog.py             食品及運動混合檢索
│   ├── embedding_index.py     本機 E5 向量索引
│   ├── database.py            SQLite 紀錄
│   ├── activity.py            運動解析與估算
│   ├── daily_analysis.py      詳細每日分析
│   └── fatsecret.py           選用 API
├── data/
│   └── seed_foods.csv         原有少量程式示例
├── scripts/
│   ├── build_catalog.py       從正規化 CSV 建立 SQLite/FTS5
│   └── build_embeddings.py    建立向量索引
├── tests/                     離線單元與模擬測試
├── schema.sql                 個人紀錄資料庫 Schema
├── catalog_schema.sql         營養資料庫 Schema（無資料列）
├── requirements.txt
├── requirements-embedding.txt
├── .env.example
├── .gitignore
├── DESIGN.md
└── DATA_SOURCES.md
```

## 測試

```bat
python -m unittest discover -s tests -v
```

公開版的測試使用暫存 SQLite、合成資料、模擬 Gemini/FatSecret 回應，無需完整原始資料集或真實 API 金鑰。GitHub Actions 工作流程也會執行這些離線測試。

## 隱私、安全與研究限制

- 個人身高、體重、日誌與運動紀錄只應保存在自己控制的 `data/health.db`；匯出也可能含個人資訊。
- Gemini 功能需將輸入文字或報告上下文傳送給 Google；選用 FatSecret 時會傳送食品查詢詞。請勿輸入不必要的可識別資訊。
- 本機原型只有單一使用者資料庫，沒有正式登入、隔離或多人權限管理。**不要直接將它部署為可讓陌生人共用的公開網站。** 公開 GitHub 原始碼與公開部署是不同操作。
- 本機參考值和 AI 都可能有誤差；示意範圍不是統計信賴區間。未記錄的餐次不等於沒有攝取，不可把單日差額當作真實熱量赤字。
- 食品每 100 g 與每 100 mL 基準不可直接互換；基準不明時不自動按重量換算。
- 本專案不是診療工具，沒有臨床驗證。

## 授權

程式碼授權由專案作者另行決定；本準備發布版尚未指定開源授權。能公開檢視原始碼不代表已授權任意重製或再發布。第三方資料及預訓練模型各適用原授權，不能以程式碼授權涵蓋。
