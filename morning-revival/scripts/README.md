# 《晨興聖言》Markdown 擷取腳本說明

本工具遵循 [`專案規格.md`](../專案規格.md)（SRS 3.0）設計，以零第三方套件依賴的 Python 3 標準庫，從淡水會所來源網站擷取最新一週的晨興聖言，依 `<特會名稱>/<第X週>/` 結構輸出 8 個獨立 Markdown 檔案並自動進行品質驗證。

---

## 快速開始

在專案根目錄（`morning-revival/`）下執行：

```bash
# macOS / Linux
python3 scripts/fetch_mr.py

# Windows
py scripts/fetch_mr.py
```

執行後會自動建立：
- `<特會名稱>/series.json`
- `<特會名稱>/<第X週>/經文匯總.md`
- `<特會名稱>/<第X週>/綱目.md`
- `<特會名稱>/<第X週>/週一.md` ～ `週六.md`

---

## 命令列參數 (CLI Options)

| 參數 | 預設值 | 說明 |
| :--- | :--- | :--- |
| *(無參數)* | 淡水會所晨興網址 | 抓取最新週次、輸出 8 個 `.md` 檔案並執行品管驗證 |
| `--dry-run` | `False` | 僅抓取與解析並顯示統計摘要，不寫入檔案 |
| `--verify-only` | `False` | 僅驗證現有特會與週次目錄下所有 `.md` 檔案品質 |
| `--series <NAME>` | 自動擷取特會主題 | 手動覆寫特會資料夾名稱 |
| `--input-file <PATH>` | `None` | 從本地 HTML 快取檔離線解析（測試／除錯用） |
| `--url <URL>` | 官方預設網址 | 指定其他來源網址 |
| `--root-dir <DIR>` | 專案根目錄 | 指定輸出根目錄 |
