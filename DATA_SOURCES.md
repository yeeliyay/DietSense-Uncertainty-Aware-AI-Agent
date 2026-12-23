# 資料來源與公開發布限制

原本的私有 v8 開發版本使用 5 份整理過的 Excel 產生 `data/nutrition_catalog.sqlite`。公開 GitHub 版本不包含這些 Excel 或 SQLite 衍生資料庫，以下僅記錄歷史研究資料規模，並非本 Repository 所附資料。未自行從第三方網站大量抓取資料。

| 來源 ID | 原始檔案 | 有效紀錄 | 單位／基準 |
|---|---|---:|---|
| OFF_TW | taiwan_foods.xlsx（四項營養完整） | 3,062 | 100g / 100ml / ambiguous |
| TFDA_2025 | 食品營養成分資料庫2025版.xlsx | 2,503 | 100g |
| TW_FOOD_EXTRA | 食品營養成分(1).xlsx | 2,160 | 100g |
| HPA_TABLE | 運動熱量消耗對照表.xlsx（30分鐘體重對照） | 49 | kcal/kg/h |
| CDC_HOURLY | 常見身體活動熱量消耗.xlsx | 16 | kcal/h，參考體重69.9kg |

食品原始來源筆數合計 7,725 筆（包含跨表重複品名）；運動原始來源筆數 65 筆（包含重複運動項目）。部分食品資料因缺欄位、數值不合理或非數值而排除，並非直接代表原始資料筆數。

## 授權

- `taiwan_foods.xlsx` 看起來是從 Open Food Facts 整理的商品資料。**如確實來自 Open Food Facts，原始資料庫採 ODbL**，對外發布衍生資料庫時可能涉及署名、Share-Alike 及提供衍生資料庫的義務。請參閱 https://world.openfoodfacts.org/data 與 https://opendatacommons.org/licenses/odbl/1-0/ 。這份使用者整理檔的完整來源與授權尚未逐筆核實。
- 台灣政府開放食品營養資料可能採政府資料開放授權條款第 1 版，需標示來源；但本次 Excel 是使用者整理版，**尚未逐筆確認與政府原檔的對應及授權**。請參閱 https://data.gov.tw/license 。
- 運動對照表可能整理自台灣國民健康署與美國 CDC；這次依使用者檔案欄位保留來源 ID，**未驗證完整原始文獻或再散布授權**。
- 公開版只包含程式、資料庫結構及建置工具。若將來要發布第三方資料或衍生資料庫，必須先逐一確認來源、授權及所需署名。

## 研究注意事項

- `ambiguous` 的食品沒有明確 g/mL 基準，不能自動換算熱量。
- `100ml` 只在使用者明確提供 mL/cc 時換算，不以克數直接當毫升。
- HPA 消耗率與 CDC kcal/h 轉換的 MET 都是近似，不能視為個人量測。
- 同名不同品牌、同名不同烹調方式不可視為同一食品；Hybrid Search 的候選匹配需要可信度判斷。

## 正規化 CSV 匯入規格（僅限自行合法取得的資料）

食品 CSV 必填欄位：
```csv
source,source_row,name,kcal,protein,fat,carbs,unit
```

選填欄位：external_id、aliases、note。unit 只接受 100g、100ml 或 ambiguous；kcal、protein、fat、carbs 對應同一基準，需為非負有限數值。source 是自行管理的資料來源 ID；source_row 是該來源中唯一的正整數列識別。別名可用逗號、頓號或分號隔開。

運動 CSV 必填欄位：
```csv
source,source_row,name,met
```

選填欄位：name_en、category、intensity、reference_weight_kg、reference_kcal_hour、note。MET 需為正有限值，並保留引用來源和適用限制。

資料匯入命令（Windows CMD）：
```bat
python scripts\build_catalog.py --foods data\private\foods.csv --exercise data\private\exercise.csv
```

腳本建立本機 SQLite/FTS5，不會覆寫舊資料庫。使用者應自行保存來源網址、原始版本、下載日期、授權及必要署名；source_meta 的預設說明不代表授權已確認。匯入完成後如需 Embedding，請重建索引。

原有 data/seed_foods.csv 只是少量程式示例，不是公開版的完整研究資料庫。測試內的 TEST 營養/運動數值是合成測試資料，不能當作飲食或運動建議。
