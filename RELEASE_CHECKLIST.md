# DietSense v8.4 公開發布檢查

## 已整理
- 程式、原始碼架構、依賴設定、資料庫 Schema、離線測試及 README。
- .env.example 的 API Key / Client ID / Client Secret 為空。
- 移除五份原始 Excel 與兩類衍生資料（SQLite 資料檔和本機生成向量索引均不交付）。
- 不含個人 health.db、用戶日誌、模型權重或虛擬環境。
- 缺少資料庫時可啟用 Gemini 估算；新增合法 CSV 匯入程式。
- 本機健康紀錄程式預設只對 localhost 服務。

## 作者發布前確認
- [ ] 確認作者擁有程式碼及所有要發布內容的權利。
- [ ] 確認是否要採用 MIT、Apache-2.0 等程式碼授權，或暫不指定授權。
- [ ] 逐一檢查 Git staged files；不要只依賴 .gitignore。
- [ ] 檢查截圖、報告、匯出檔和 Git 舊紀錄是否含健康資料、金鑰或身份資料。
- [ ] 使用自己帳戶測試真實 Gemini API 模型與配額；選用 FatSecret 時核對帳戶權限。
- [ ] 若要發布完整資料集，先查清楚資料來源、授權及署名義務。
- [ ] GitHub Repository 可公開；但是不要將單人、本機 SQLite App 直接開放為多人網站。

## 發布建議

Repository: DietSense

Description: Uncertainty-aware dietary and exercise AI agent using Gemini, local hybrid retrieval, multilingual embeddings, and SQLite.

Visibility: Public

Topics: python, streamlit, gemini, rag, embedding, sqlite, nutrition, ai-agent, hybrid-search

Tag: v8.4-public
