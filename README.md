# `jerry-artila.github.io` 專案說明

這個專案對您的 GitHub 帳號（`jerry-artila`）具有特殊地位，是您帳號專屬的 **GitHub Pages 主網站（User Site）**。

---

## 1. 帳號專屬的 GitHub Pages 主網站

- 專案名稱 `jerry-artila.github.io` 符合 `<GitHub帳號>.github.io` 的特殊命名規則。
- 每個 GitHub 帳號**只能有一個**以此命名的專案，GitHub 會自動將其內容發佈為個人主網站的根目錄。

---

## 2. 自訂網域綁定（`CNAME`）

根目錄的 `CNAME` 檔案設定為：

```text
www.blowing-in-the-wind.net
```

這表示此專案會直接對應到 `https://www.blowing-in-the-wind.net/`：

- **網站首頁**：對應根目錄的 `index.html`。
- **子資料夾網址**：放置在此專案內的資料夾與網頁，會直接對應為網域下的公開路徑，例如：
  - `https://www.blowing-in-the-wind.net/<資料夾名稱>/<檔名>.html`
- **其他專案的 GitHub Pages**：您帳號底下其他有啟用 GitHub Pages 的專案（Project Sites），也會自動掛載在這個網域的子路徑下：
  - `https://www.blowing-in-the-wind.net/<其他專案名稱>/`

---

## 3. 日常維護注意事項

1. **請勿刪除或更名此專案，也不要刪除 `CNAME`**
   - 若刪除 `CNAME`、更名或刪除專案，會導致 `www.blowing-in-the-wind.net` 的網域綁定失效，並影響掛在此網域下的其他 GitHub Pages 子網站網址。
2. **刪除資料夾＝網頁下架**
   - 凡是從此專案移除並推送至 GitHub 的資料夾或網頁，原本對外分享的對應網址會立即變成 `404 找不到頁面`。
3. **內容具公開存取性質**
   - 透過 GitHub Pages 發佈的網頁與檔案（包含 HTML、PDF 等）皆為公開資源，只要知道網址即可瀏覽；公司內部或機密文件請勿放置於此專案中。
4. **檔案同步提醒**
   - 若在多台電腦（例如 Windows 與 Mac）操作此專案，修改前建議先執行 `git pull` 取得最新版本，可避免合併衝突。
   - 根目錄 `.gitignore` 已忽略 `.DS_Store`、`node_modules`、`.vscode`，不需手動將系統或編輯器暫存檔加入版控。
