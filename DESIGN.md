# DietSense v8 系統設計

## Architecture

```text
使用者自然語言（中文飲食/運動）
   │
   ▼
Gemini（模型 ID 可設定）：解析食品、餐次、重量、運動時間/組數
   │
   ├── 食品 → SQLite FTS5 + 中文俗名/字串檢索
   │              │
   │              ├── optional: multilingual-e5-small Embedding
   │              │
   │              └── 精確匹配直接採用；模糊候選交 Gemini 重排序
   │                         │
   │                         ├── 合適且單位可換算 → 本機營養值 × 份量
   │                         └── 不可信 → 保留 Gemini 估算
   │
   ├── 運動 → 本機運動 MET 表 → 淨熱量估算（扣除靜息代謝）
   │
   └── unmatched foods → optional FatSecret Basic Free 即時參考
   │
   ▼
SQLite data/health.db（原子新增，不覆寫舊紀錄）
   │
   ▼
10 節詳細每日報告（規則式）→ optional Gemini 營養師風格深入分析
```

## 兩個 SQLite 資料庫

- `data/nutrition_catalog.sqlite`：離線唯讀食品/運動參考資料、來源 metadata、FTS5。原私有研究版本含 7,725 食品來源紀錄及 65 運動來源紀錄；公開版不附資料庫檔案。若未匯入資料，採 Gemini 估算。
- `data/health.db`：使用者資料、日誌、AI 區間、FatSecret ID、本機來源追蹤。保留 v7 schema，新增 `food_catalog_matches` 與 `exercise_catalog_matches`。不覆寫歷史 AI 紀錄。

## Embedding

- 模型：`intfloat/multilingual-e5-small`，384 維，`query:` / `passage:` 格式。
- 透過 `scripts/build_embeddings.py` 預先產生 `.npz`，執行時讀取並用 cosine similarity 取 Top-K。
- 默認關閉，沒有模型時退回 FTS5；沒有必要的情況下不增加 CPU 與下載負擔。
- Embedding 相似度不是食品匹配可信度。數值欄位只能由已選定的原始食品來源計算。

## 每日報告

1. 紀錄完整性、來源可信度
2. 熱量、TDEE、目標與限制
3. 三大營養素與 4/4/9 差異
4. 蛋白質與運動恢復
5. 餐次分布
6. 蔬果、纖維、糖、鈉與缺漏
7. 運動、淨消耗、重訓時間
8. 生活情境
9. 7 日有紀錄日趨勢
10. 可執行的溫和建議

**安全性：** 只評估已記錄內容，未記錄不視為零；不得把單日估算當作實際熱量赤字或營養師診斷。
