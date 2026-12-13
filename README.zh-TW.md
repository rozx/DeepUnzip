<p align="center">
  <img src="icons/app_icon.svg" width="128" height="128" alt="DeepUnzip">
</p>

<h1 align="center">深度解壓 DeepUnzip</h1>

<p align="center">
  <a href="https://github.com/rozx/DeepUnzip/releases/latest"><img src="https://img.shields.io/github/v/release/rozx/DeepUnzip" alt="Release"></a>
  <a href="https://github.com/rozx/DeepUnzip/releases/latest"><img src="https://img.shields.io/github/release-date/rozx/DeepUnzip" alt="Release date"></a>
  <a href="https://github.com/rozx/DeepUnzip/releases"><img src="https://img.shields.io/github/downloads/rozx/DeepUnzip/total" alt="Downloads"></a>
  <a href="https://github.com/rozx/DeepUnzip/releases/latest"><img src="https://img.shields.io/github/downloads/rozx/DeepUnzip/latest/total" alt="Latest downloads"></a>
  <a href="https://github.com/rozx/DeepUnzip/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/rozx/DeepUnzip/ci.yml?branch=main&amp;label=CI" alt="CI"></a>
  <a href="https://github.com/rozx/DeepUnzip/stargazers"><img src="https://img.shields.io/github/stars/rozx/DeepUnzip" alt="Stars"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/rozx/DeepUnzip" alt="License"></a>
  <img src="https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20%7C%20Linux-lightgrey" alt="Platform">
</p>

[简体中文](README.md) | [English](README.en.md) | **繁體中文** | [日本語](README.ja.md) | [한국어](README.ko.md)

深度解壓：一次解開巢狀、加密、分卷和偽裝的壓縮檔。

## 執行效果

![深度解壓的圖形介面](docs/images/window-zh-TW.png)

圖形介面程式：把資料夾拖進視窗排隊。按下「開始」之前，就能看到每個資料夾裡有什麼、會怎麼處理。

![深度解壓的執行結果](docs/images/terminal-zh-TW.svg)

命令列程式：一次真實執行的結果。資料夾裡有一個改了名的分卷，另外兩個分卷分別裝在兩個壓縮檔裡，其中一個還加了密碼。深度解壓先打開外層壓縮檔，湊齊三個分卷，用密碼本裡的第二個密碼解開，最後列出每個分卷的來歷。

## 解決什麼問題

壓縮檔用多了，總會遇到下面這些情況：

- 下載資料夾裡累積了幾十個壓縮檔，例如遊戲 Mod、素材包，或是 Google Takeout 拆成的一串照片匯出檔。把整個資料夾交給深度解壓，一次全部解開；解開的壓縮檔會移到資源回收筒，解不開的保持原樣。
- 同一個論壇、群組或作者分享的檔案，密碼來來去去就那幾個。把它們寫進 `passwords.txt`，程式會依序逐一嘗試，不必每次手動輸入；執行中新輸入的密碼也會自動記下來。
- 從論壇、Discord 或 Telegram 下載的 `.part1.rar` 到 `.part8.rar`，或是因為郵件附件大小限制而被拆成 `.zip`、`.z01`、`.z02` 的檔案。只要都在同一個輸入資料夾裡，就算分散在不同的子資料夾，程式也會自己湊齊再解壓縮。
- 壓縮檔裡還有壓縮檔，例如合輯裡的每個作品又各自打包。程式會一層一層解開，直到沒有壓縮檔為止。
- 為了通過郵件或聊天軟體的附件過濾，`.zip` 被改成 `.zip.txt` 這類名稱。程式依檔案內容而不是副檔名辨識壓縮檔。

手動處理這些情況，得一個個打開、試密碼、搬分卷，最後還要自己判斷哪些原始檔可以刪。交給深度解壓，這些一步完成，而且刪除原始檔之前，它會先確認解出的內容都處理好了。

## 功能

- 兩個程式，解壓縮的方式完全一樣：圖形介面程式（`deepunzip-gui`）有工作佇列，開始前可以預覽每個資料夾，執行中可以暫停和取消，密碼本和改名規則都能在視窗裡編輯；命令列程式（`deepunzip`）用在終端機和腳本裡，支援 JSON 輸出和明確的結束代碼。
- 逐層解開巢狀的壓縮檔，直到沒有新東西可解。
- 支援 `.7z.001`、`.part1.rar`、`.rar` + `.r00`、`.zip` + `.z01` 等分卷格式。分卷可以散落在不同資料夾，也可以藏在別的壓縮檔裡。
- 依序嘗試密碼本裡的密碼。執行中輸入的密碼一解開檔案就儲存下來。
- 依規則還原被改壞的檔名，規則可以自己增改。最後沒能解開的檔案，名稱會改回原樣。
- 原始檔只有在它解出的內容全部處理成功後才會刪除，預設移到資源回收筒。解不開的東西保持原樣，並在結尾寫明原因和位置。
- 發布套件內附 Python 和 7-Zip 26.03，下載後直接執行。

## 快速開始

每種系統有兩個發布套件（見「發布套件」），選一個用即可。

### 圖形介面程式

1. 在 [Releases](https://github.com/rozx/DeepUnzip/releases) 下載對應系統的 `deepunzip-gui-…` 並解開。Windows 和 Linux 上程式就是一個檔案，可以放到任何地方。
2. 啟動：
   - Windows：按兩下 `deepunzip-gui.exe`。
   - macOS：第一次開啟前先移除隔離屬性（見「常見問題」），然後開啟 `DeepUnzip.app`。
   - Linux：執行 `./deepunzip-gui`。
3. 把資料夾或壓縮檔拖進視窗，按「開始」。

### 命令列程式

1. 在 [Releases](https://github.com/rozx/DeepUnzip/releases) 下載對應系統的 `deepunzip-…` 並解開。
2. Windows：把要處理的資料夾或壓縮檔拖到 `deepunzip.exe` 上。
3. macOS / Linux：在終端機執行（macOS 上第一次執行前同樣要移除隔離屬性）：

   ```bash
   tar -xzf deepunzip-v3.2.0-macos-arm64.tar.gz
   ./deepunzip ~/Downloads/資源
   ```

解出的檔案預設放在輸入資料夾裡的 `unzipped/`。

## 用法

### 圖形介面程式

- **排隊**：按「加入資料夾…」「加入檔案…」，或把資料夾和檔案拖到視窗的任何位置。每個資料夾是佇列裡的一個項目；內容有重疊的路徑（例如一個資料夾和它裡面的檔案）會合併成一個項目，視窗會提示。
- **預覽**：選取一個等待中的項目，「概覽」會列出資料夾裡有多少壓縮檔、幾組分卷、哪些檔名疑似被偽裝、會依序嘗試幾個密碼，以及結果放到哪裡。按下「開始」之前，不會變動任何檔案。
- **執行**：「開始」依序處理等待中的項目。「暫停」在目前的壓縮檔解完後生效，「繼續」接著處理。「取消」立即停止：已經解好的檔案照常放進輸出資料夾，沒做完的部分對應的原始檔保留，之後可以重新處理。視窗標題顯示進度；需要輸入密碼或一批工作結束時，工作列按鈕會閃爍（macOS 上 Dock 圖示會跳動）。
- **密碼**：所有密碼都不對時，視窗會跳出對話框。可以輸入密碼，並選擇「儲存到全域密碼本」或「儲存到此資料夾的密碼本」；也可以略過這個壓縮檔，或在這批工作結束前不再詢問。
- **結果**：項目結束後顯示結果，可以「開啟輸出資料夾」，或「重新加入佇列」。
- **輸出位置**：預設是每個輸入資料夾裡的 `unzipped`。在「設定」頁可以改成統一放到一個資料夾，每個輸入資料夾在裡面各有一個子資料夾；單一項目在開始前也可以按「變更…」另選。
- **移除**：項目上的「×」、「從佇列移除」和佇列上方的「清空」只是把項目移出佇列，不會變動任何檔案。
- **預設解壓與雙擊直解**：在「設定」頁可依常見壓縮格式（`.zip`、`.7z`、`.rar`、`.tar`、`.gz`/`.tgz`、`.bz2`/`.tbz2`、`.xz`/`.txz`）將打包版程式設為或取消系統預設解壓縮軟體（支援 macOS、Windows、Linux，無需管理員權限），也可開啟「雙擊或透過系統開啟檔案時自動開始解壓」與「自動解壓全部成功後自動關閉視窗」（有未解決項目、失敗或取消時會保持視窗開啟）。
- **其他頁面**：「全域密碼」編輯全域密碼本；「改名規則」編輯還原檔名的規則（見「常見問題」）；「設定」選擇語言、原始檔移到資源回收筒還是永久刪除、預設輸出位置，以及開啟壓縮檔與預設解壓軟體設定。

### 命令列程式

```text
deepunzip [選項] <檔案或資料夾>...
```

傳入資料夾時處理其中的所有檔案。只傳入一個分卷時，同一資料夾裡同組的其餘分卷會自動帶上，包括改過名的。

| 選項 | 作用 |
| --- | --- |
| `--output 資料夾` | 把解出的檔案寫到這個資料夾，而不是 `unzipped/`；一次只能用於一個輸入資料夾 |
| `--permanent-delete`, `-pd` | 直接刪除已解開的原始檔，不移到資源回收筒 |
| `--json` | 輸出供程式讀取的 JSON 行，不詢問任何問題 |
| `--version`, `-v` | 顯示版本 |
| `--help` | 顯示說明 |

所有密碼都不對時，程式會詢問：輸入密碼、略過這個壓縮檔，或略過之後所有的密碼詢問。輸入的密碼解開檔案後，會存進全域密碼本。

`--output` 指定的資料夾可以在輸入資料夾裡面，也可以在另一顆磁碟上。它不能是輸入資料夾本身或包含輸入資料夾，也必須能寫入；不合適時，程式會在動到任何檔案之前以結束代碼 2 結束。檔案總是先解到輸入資料夾裡的工作資料夾，所以輸入資料夾所在的磁碟仍要有足夠的空間。放在輸入資料夾裡面的輸出資料夾，之後不帶 `--output` 再執行時，會被當成一般資料夾處理。

#### 結束代碼

| 結束代碼 | 意義 |
| --- | --- |
| `0` | 全部解開，或沒有需要處理的東西 |
| `1` | 執行完成，但有解不開的項目，對應的原始檔已保留 |
| `2` | 無法執行：找不到 7-Zip、給定的路徑都不存在、輸出資料夾不能用，或程式出錯 |

#### 在腳本裡使用

加上 `--json` 後，標準輸出的每一行是一個 JSON 物件，最後一行一定是 `summary`：

```json
{"event": "summary", "schema_version": 1, "status": "partial", "files": 12, "output_dirs": ["D:\\Downloads\\unzipped"], "sources": {"deleted": 3, "kept": 1}, "duplicates_skipped": 0, "unresolved": [{"root": 1, "path": "locked.7z", "reason": "password"}], "exit": 1}
```

`--json` 模式下不會詢問密碼，也不會在結束時等待按 Enter。標準輸入不是終端機時（例如排程工作）同樣不會詢問。

### 密碼本

在 `passwords.txt` 裡每行寫一個密碼。密碼本有兩種：

- **全域密碼本**：設定檔資料夾（見下一節）裡的 `passwords.txt`，用於所有輸入資料夾。
- **資料夾密碼本**：輸入資料夾（或輸入檔案所在的資料夾）裡的 `passwords.txt`，只用於這個資料夾。

程式先試空密碼，再依序試全域密碼，最後試這個資料夾自己的密碼。一次處理多個資料夾時，別的資料夾的密碼本不會拿來試。以 `#` 開頭的行是註解，以 `#` 開頭的密碼寫成 `\#abc`。檔案可以是 UTF-8、GBK、Big5 或 UTF-16 編碼。

在圖形介面程式裡，「全域密碼」頁編輯全域密碼本；選取佇列裡的項目，「資料夾密碼」分頁編輯這個資料夾的密碼本，還可以把密碼移到全域密碼本。密碼以明文顯示，每次修改立即儲存，執行中加入的密碼會用在之後開啟或重試的壓縮檔上。

輸出裡不會出現密碼本身，只會寫「密碼 #2」這樣的序號。

### 設定檔資料夾

全域密碼本、自己的改名規則（`cloaked_file_rules.json`）和圖形介面程式的設定（`deepunzip-gui-settings.json`）都放在設定檔資料夾裡。兩個程式的設定檔資料夾不同，所以各有各的全域密碼本：

| 程式 | 設定檔資料夾 |
| --- | --- |
| 命令列程式 | 程式本身所在的資料夾（從原始碼執行時是專案根目錄） |
| 圖形介面程式，Windows | `%APPDATA%\DeepUnzip` |
| 圖形介面程式，macOS | `~/Library/Application Support/DeepUnzip` |
| 圖形介面程式，Linux | `~/.config/deepunzip`（設定了 `XDG_CONFIG_HOME` 時是 `$XDG_CONFIG_HOME/deepunzip`） |

圖形介面程式的設定檔資料夾在第一次儲存時才建立，「設定」頁的「關於」裡可以直接開啟它。想讓圖形介面程式也用上命令列程式的密碼，把那份 `passwords.txt` 複製過去即可。

### 語言

程式的文字支援簡體中文、繁體中文、英文、日文和韓文，預設跟隨系統語言，其他語言的系統顯示英文。環境變數 `DEEPUNZIP_LANG` 可以指定語言，可用的值為 `zh`、`zh-TW`、`en`、`ja`、`ko`。圖形介面程式也可以在「設定」頁選擇語言，下次啟動時生效；設定了環境變數時，以環境變數為準。

## 運作原理

1. 掃描輸入資料夾，依規則還原被改壞的檔名。
2. 一輪一輪地處理：每輪把能打開的壓縮檔解開一層，解出來的檔案進入下一輪。
3. 外層都解開以後再組合分卷：先在主卷所在的資料夾裡找同組的分卷，找不齊再逐級擴大範圍，最遠到輸入資料夾。每種組合先用檔案大小和 7z 檔頭篩選一遍，再交給 7-Zip 驗證。
4. 執行中新加入的密碼會用於後面的壓縮檔，之前因為密碼失敗的分卷組也會用它再試一次。
5. 某一輪沒有任何進展時結束。解出的檔案移到輸出資料夾；解出來但處理不了的東西（打不開的內層壓縮檔、湊不齊的分卷）也放到那裡。輸入資料夾裡原有的檔案留在原處。
6. 一個原始檔只有在它解出的所有內容都處理成功後才會被刪除。

執行途中被中斷（例如按了 Ctrl+C，或程式意外結束）時，對同一個資料夾再執行一次即可：程式會把搬走的分卷放回原處，詢問是否還原上次的改名，然後重新解壓縮。輸出資料夾裡已有的相同檔案不會重複儲存，上次留下的工作資料夾會在這次執行結束後清除。

## 發布套件

| 平台 | 命令列程式 | 圖形介面程式 |
| --- | --- | --- |
| Windows x64 | `deepunzip-v3.2.0-windows-x64.zip` | `deepunzip-gui-v3.2.0-windows-x64.zip` |
| macOS Intel | `deepunzip-v3.2.0-macos-x64.tar.gz` | `deepunzip-gui-v3.2.0-macos-x64.tar.gz` |
| macOS Apple Silicon | `deepunzip-v3.2.0-macos-arm64.tar.gz` | `deepunzip-gui-v3.2.0-macos-arm64.tar.gz` |
| Linux x64 | `deepunzip-v3.2.0-linux-x64.tar.gz` | `deepunzip-gui-v3.2.0-linux-x64.tar.gz` |
| Linux ARM64 | `deepunzip-v3.2.0-linux-arm64.tar.gz` | `deepunzip-gui-v3.2.0-linux-arm64.tar.gz` |

每個套件都附有自己的 7-Zip 和授權檔案，圖形介面套件另外附有 Qt for Python 的授權條款文字（`licenses/pyside6/`）。Windows 和 Linux 的圖形介面程式是單一檔案，每次啟動時先把自帶的函式庫解到暫存資料夾，所以啟動比直接執行慢一兩秒；macOS 版是 `DeepUnzip.app`。Release 頁面的 `SHA256SUMS` 列出全部十個套件的雜湊值。Linux 版在 Ubuntu 24.04 上建置。7-Zip 的來源和雜湊值見 [7z/README.md](7z/README.md)。

這一版的變更見[發布說明](docs/releaseNotes/v3.2.0.md)。

## 常見問題

### 為什麼有些原始檔沒被刪除？

它解出的內容裡有東西沒處理成功，例如密碼不對或分卷不全。執行結束時的清單會寫明每一項的原因和位置。補上密碼或分卷後再執行一次即可。

### Windows 顯示「Windows 已保護您的電腦」

程式沒有程式碼簽章，第一次執行時可能出現這個提示。點「其他資訊」，再點「仍要執行」。

### macOS 顯示無法驗證開發者

程式沒有經過公證。第一次執行前，在終端機裡移除解開的程式的隔離屬性：

```bash
xattr -d com.apple.quarantine ./deepunzip        # 命令列程式
xattr -dr com.apple.quarantine DeepUnzip.app     # 圖形介面程式：-r 處理整個 .app
```

### 圖形介面程式對系統有什麼要求？

需要桌面環境。圖形介面程式用 Qt for Python（PySide6 6.12.0）建置，下表是這個函式庫公布的最低需求，不是對發布套件實測的結果。命令列程式不受這些限制。

| 系統 | 最低需求 |
| --- | --- |
| macOS | macOS 14 或更新版本，Intel 和 Apple Silicon 皆可 |
| Linux x64 | glibc 2.34 或更新版本 |
| Linux ARM64 | glibc 2.39 或更新版本 |

Linux 版在 Ubuntu 24.04 上建置，更舊的發行版即使符合上表，也可能缺少需要的系統函式庫。

### 檔名被改成了規則沒涵蓋的樣子

用圖形介面程式的「改名規則」頁最方便：新增一條規則，按「選擇檔案…」用一個真實的檔案試一試，結果對了再儲存。儲存的規則對之後開始的資料夾生效，「還原內建規則」可以隨時回到預設。

只用命令列程式時，把內建規則 [`deepunzip/config/cloaked_file_rules.json`](deepunzip/config/cloaked_file_rules.json) 複製到設定檔資料夾（見「用法」），在裡面加一條規則，格式見 [AGENTS.md](AGENTS.md) 的「Renaming/Uncloaking rules」一節。這個檔案會整個取代內建規則，升級程式也不會遺失；寫錯時，程式會給出警告並改用內建規則。

為了不誤改一般檔案，檔名裡沒有 `.7z`、`.rar` 或 `.zip` 的檔案，只有內容確實是壓縮檔時才會被改名。歡迎把新規則提交回來。

### 資料夾裡出現了 `temp.deepunzip-` 開頭的資料夾

這是上次執行中斷後留下的工作資料夾。對同一個資料夾再執行一次，結束時它會被移到資源回收筒（選擇了永久刪除時直接刪除）。如果裡面還有沒能放回原處的分卷，或另一次執行正在使用它，它會被保留，程式會提示它的位置。

## 開發

需要 Python 3.13+ 和 [Poetry](https://python-poetry.org/)。

```bash
git clone https://github.com/rozx/DeepUnzip.git
cd DeepUnzip
poetry install

poetry run deepunzip <檔案或資料夾>   # 從原始碼執行，也可以用 dz
poetry run pytest -q                   # 執行測試
poetry run build                       # 建置目前平台的獨立命令列程式到 dist/

poetry install --with gui              # 圖形介面程式需要選用的 gui 相依群組
poetry run deepunzip-gui               # 從原始碼執行圖形介面程式
poetry run build --gui                 # 建置目前平台的圖形介面程式到 dist/
```

要在目標系統和架構上建置。架構、開發慣例和發布流程見 [AGENTS.md](AGENTS.md) 和 [CLAUDE.md](CLAUDE.md)。

修改終端機輸出後，用 `poetry run python -m scripts.generate_screenshots` 重新產生上面的終端機截圖；修改視窗後，用 `poetry run python -m scripts.generate_screenshots window` 重新產生視窗截圖（需要 gui 相依群組）。

## 授權與致謝

深度解壓以 MIT 授權條款發布，見 [LICENSE](LICENSE)。解壓縮引擎是 [7-Zip](https://www.7-zip.org/)，隨每個發布套件附上，適用它自己的授權條款（GNU LGPL 和 unRAR 限制）。圖形介面程式使用 [Qt for Python](https://doc.qt.io/qtforpython-6/)（PySide6），適用 GNU LGPL v3，它的授權條款全文隨每個圖形介面套件附上。

作者：[Rozx](https://github.com/rozx)
