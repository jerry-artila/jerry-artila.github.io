---
name: 更新晨興聖言網頁
description: >-
  執行《晨興聖言》自動化更新管線（pipeline.py），從淡水會所來源網站擷取最新系列與週次內容、清洗資料並依特會／訓練系列歸檔生成每週獨立子目錄網頁與總覽首頁，接著自動將變更同步推送至 GitHub，最後將最新一週的公開網址進行短網址處理並貼出。當使用者告知「來源網站已經更新」、「更新晨興聖言」或要求執行晨興聖言更新流程時啟用此技能。
---

# 更新晨興聖言網頁

此技能定義 `morning-revival` 專案的標準自動化更新、GitHub 同步部署與最新週次短網址產出流程。

---

## 標準作業流程 (Workflow)

### 步驟 1：執行自動化更新與驗證管線
在 `morning-revival` 目錄下執行自動化更新腳本：
```bash
python3 scripts/pipeline.py
```
- 確認腳本成功從來源網站（`https://churchintamsui.wixsite.com/index/morning-revival`）擷取最新系列目錄（`<系列名稱>`）與週次（`<第X週>`）。
- 確認成功生成 `output/<系列名稱>/<第X週>/` 下的 8 個頁面（`index.html`, `綱目.html`, `週一.html` ～ `週六.html`），並自動維護 `series.json` 與更新根目錄分系列總覽頁 `output/index.html`。
- 確認所有系列與週次子目錄皆通過 SRS 品管驗證，並檢查本週週一至週六每日頁面之經文與信息內文均不為空白（若來源網站有某日漏填，須於回覆中明確提醒使用者）。

### 步驟 2：同步推送至 GitHub
確認 `output/` 與專案檔案變更無誤後，檢查本地分支是否落後遠端（若有落後先 `git pull --ff-only`），再將更新提交並推送至遠端 GitHub 儲存庫：
```bash
git status .
git add output/
git commit -m "update"
git push origin main
```
*(若同時有修改規格、腳本或樣式，請一併納入提交)*

### 步驟 3：產生最新一週短網址並貼出
1. 根據步驟 1 解析出的 `<系列名稱>` 與 `<第X週>`，組合公開部署網址（需對中文系列與週次名稱進行 URL Encode）：
   - 原始網址格式：`https://www.blowing-in-the-wind.net/morning-revival/output/<系列名稱>/<第X週>/index.html`
2. 呼叫 `is.gd` API 產生短網址：
   ```bash
   curl -sG "https://is.gd/create.php" --data-urlencode "format=simple" --data-urlencode "url=https://www.blowing-in-the-wind.net/morning-revival/output/<URL-Encoded-系列名稱>/<URL-Encoded-第X週>/index.html"
   ```
3. 在回覆中清楚貼出：
   - **最新系列名稱、週次與篇題名稱**
   - **本週短網址**
   - **本週原始公開連結**與 **總覽首頁連結**（`https://www.blowing-in-the-wind.net/morning-revival/output/`）
