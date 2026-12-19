# 美股股利觀察站

以 GitHub Pages 發布的美股股利與價格查詢網站。頁面整理自選標的的股價、本月配息合計、配息次數，以及最近 4 次配息日期與每股金額。

> 本站僅整理公開資料，不提供投資或買賣建議。第三方資料來源可能延遲、變更或暫時無法使用。

## 目前自選標的

自動更新清單目前在 [`data/watchlist.json`](data/watchlist.json) 設定：

`GOOY`、`NVDY`、`YQQQ`、`USOY`、`QDTE`、`YMAX`、`IWMY`、`TBB`、`PFF`、`SCHD`、`GOF`、`CLM`

網站表格會依雲端清單顯示資料。若要新增或移除標的，編輯 `data/watchlist.json` 的 `symbols` 陣列並發布變更。

## 資料來源

- **股價：** Yahoo Finance Chart API（非官方介面）。
- **配息：** 優先使用可讀取的發行商資料：
  - YieldMax：GOOY、NVDY、YMAX、YQQQ
  - Defiance：USOY、IWMY
  - iShares：PFF
  - Roundhill：QDTE，透過其官方網站使用的資料請求流程讀取配息歷史。
- **其他標的：** TBB、SCHD、GOF、CLM 使用 Yahoo Finance 配息資料。
- **備援：** 官方來源請求失敗或資料格式無法解析時，更新程式會記錄錯誤並改用 Yahoo Finance 配息資料。

配息與股價資料由 [`scripts/update_dividends.py`](scripts/update_dividends.py) 更新，結果寫入 [`data/dividends.json`](data/dividends.json)。目前保留最近五年的配息歷史。QDTE 使用的 Roundhill 頁面資料請求流程並非穩定、公開文件化的 API；若 Roundhill 調整網站，該標的會回退至 Yahoo。

## 更新與發布

GitHub Actions 工作流程位於 [`.github/workflows/publish-dividends.yml`](.github/workflows/publish-dividends.yml)：

- **自動排程：** 每週二、三、四、五 14:00 UTC，也就是台灣時間 22:00。GitHub 排程可能延遲。
- **推送至 `main`：** 部署網站變更，但不會重新抓取配息資料。
- **手動更新：** 前往 GitHub 專案的 **Actions → Update dividends and publish site → Run workflow**，選擇 `main` 後執行。這會更新資料並部署網站。

第一次設定 GitHub Pages 時，請在專案的 **Settings → Pages** 將發布來源設為 **GitHub Actions**，並確認 Actions 工作流程已啟用。部署網址可在 **Settings → Pages** 查看。

> 若只是推送程式或頁面修改，而希望同時更新配息資料，合併或推送後仍需手動執行一次 workflow。

## 本機預覽與測試

需安裝 Python。於專案根目錄執行：

```powershell
py -m http.server 8000
```

接著在瀏覽器開啟 <http://localhost:8000/>。請使用 HTTP 網址預覽，不要直接以 `file://` 開啟，因為頁面會載入 `data/` 內的 JSON 檔案。

執行資料更新程式：

```powershell
py -m pip install -r requirements.txt
py scripts/update_dividends.py
```

執行測試：

```powershell
py -m unittest discover -s tests -v
```

## 專案檔案

- [`index.html`](index.html)：網站頁面與前端顯示邏輯。
- [`data/watchlist.json`](data/watchlist.json)：自動更新的自選標的清單。
- [`data/dividends.json`](data/dividends.json)：最近一次更新的配息與股價資料。
- [`scripts/update_dividends.py`](scripts/update_dividends.py)：抓取、解析及儲存資料。
- [`.github/workflows/publish-dividends.yml`](.github/workflows/publish-dividends.yml)：排程更新與 GitHub Pages 部署。
- [`DEPLOY.md`](DEPLOY.md)：GitHub Pages 初始設定說明。