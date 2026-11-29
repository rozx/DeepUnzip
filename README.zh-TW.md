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

圖形介面：按下「開始」之前，就能看到每個資料夾裡有多少壓縮檔、幾組分卷、哪些檔名像是被偽裝過，以及會依序嘗試幾個密碼。

![深度解壓的執行結果](docs/images/terminal-zh-TW.svg)

上圖是一次實際執行的結果：資料夾裡有一個被改名的分卷，另外兩個分卷分別裝在兩個壓縮檔裡，其中一個還設了密碼。深度解壓先打開外層的壓縮檔，湊齊三個分卷，用密碼本裡的第二個密碼解開，最後列出每個分卷的來源。

## 解決什麼問題

壓縮檔用多了，總會遇到下面這些情況：

- 下載資料夾裡累積了幾十個壓縮檔，例如遊戲 Mod、素材包，或是 Google Takeout 拆成的一串照片匯出檔。把整個資料夾交給深度解壓，一次全部解開；解開的壓縮檔會移到資源回收筒，解不開的保持原樣。
- 同一個論壇、群組或作者分享的檔案，密碼來來去去就那幾個。把它們寫進 `passwords.txt`，程式會依序逐一嘗試，不必每次手動輸入；執行中新輸入的密碼也會自動記下來。
- 從論壇、Discord 或 Telegram 下載的 `.part1.rar` 到 `.part8.rar`，或是因為郵件附件大小限制而被拆成 `.zip`、`.z01`、`.z02` 的檔案。只要都在同一個輸入資料夾裡，就算分散在不同的子資料夾，程式也會自己湊齊再解壓縮。
- 壓縮檔裡還有壓縮檔，例如合輯裡的每個作品又各自打包。程式會一層一層解開，直到沒有壓縮檔為止。
- 為了通過郵件或聊天軟體的附件過濾，`.zip` 被改成 `.zip.txt` 這類名稱。程式依檔案內容而不是副檔名辨識壓縮檔。

手動處理這些情況，得一個個打開、試密碼、搬分卷，最後還要自己判斷哪些原始檔可以刪。深度解壓把這些合成一個指令，刪除原始檔前會確認它解出的內容都處理好了。

## 功能

- 依規則還原被改壞的檔名。規則可以自己改：在你的檔案所在的資料夾（見「密碼」）放一個 `cloaked_file_rules.json`，它會整個取代內建規則。如果檔案最後沒能解開，原本的檔名會被改回來。
- 支援 `.7z.001`、`.part1.rar`、`.rar` + `.r00`、`.zip` + `.z01` 等分卷格式。分卷可以散落在不同資料夾，也可以藏在別的壓縮檔裡。
- 依序嘗試 `passwords.txt` 裡的密碼。執行中手動輸入的密碼會用於之後的壓縮檔，確認能解開檔案後立即儲存。
- 逐層解開巢狀的壓縮檔，直到沒有新東西可解。
- 原始檔只有在解出的內容全部處理成功後才會刪除，預設移到資源回收筒。解不開的東西會保留，並在最後寫明原因和位置。
- 提供 `--json` 輸出和明確的結束代碼，方便寫進腳本。
- 有兩種形式：命令列程式，用在終端機和腳本裡；圖形介面程式（`deepunzip-gui`），有任務佇列、密碼本和改名規則的編輯頁面。
- 發布套件內附 Python 和 7-Zip 26.03，下載後直接執行。

## 快速開始

每個版本都為每種系統提供兩個發布套件（見下方「發布套件」）：圖形介面程式，開啟後是一個視窗；命令列程式，用在終端機和腳本裡。兩者解壓縮的方式完全相同。

### 圖形介面程式

1. 在 [Releases](https://github.com/rozx/DeepUnzip/releases) 下載對應系統的 `deepunzip-gui-…` 並解開。解出的檔案要放在一起：程式少不了跟它一起的那些資料夾。
2. 啟動：
   - Windows：按兩下 `deepunzip-gui` 資料夾裡的 `deepunzip-gui.exe`。
   - macOS：先移除隔離屬性（見「常見問題」），再開啟 `DeepUnzip.app`。
   - Linux：執行 `deepunzip-gui/deepunzip-gui`。
3. 把資料夾或壓縮檔拖進視窗，或按「加入資料夾…」「加入檔案…」，然後按「開始」。

解壓結果預設放在每個輸入資料夾裡的 `unzipped` 資料夾。想放到別處：在按「開始」之前選取佇列裡的資料夾，按「變更…」；或在「設定」頁選一個資料夾統一存放，每個輸入資料夾會在裡面有自己的子資料夾。項目上的「×」或佇列上方的「清空」可以移除不在執行的項目，不會更動任何檔案。

### 命令列程式

1. 在 [Releases](https://github.com/rozx/DeepUnzip/releases) 下載對應系統的 `deepunzip-…`。
2. Windows：解開 `.zip`，把要處理的資料夾或壓縮檔拖到 `deepunzip.exe` 上。
3. macOS / Linux：解開 `.tar.gz`，在終端機執行：

   ```bash
   tar -xzf deepunzip-v3.0.0-macos-arm64.tar.gz
   ./deepunzip ~/Downloads/archives
   ```

不論用哪個程式，解出的檔案預設都在輸入資料夾裡的 `unzipped/` 下。

## 用法

```text
deepunzip [選項] <檔案或資料夾>...
```

傳入資料夾時會處理其中所有檔案；只傳入一個分卷時，同一資料夾裡同組的其餘分卷會自動帶上，包括被改過名的。輸出寫到輸入資料夾（或檔案所在資料夾）下的 `unzipped/`，也可以用 `--output` 另選資料夾。

| 選項 | 作用 |
| --- | --- |
| `--permanent-delete`, `-pd` | 直接刪除已解開的原始檔，不移到資源回收筒 |
| `--json` | 輸出供程式讀取的 JSON 行，不詢問任何問題 |
| `--output 資料夾` | 把解出的檔案寫到指定資料夾，而不是 `unzipped/`；只能用於一個輸入資料夾 |
| `--version`, `-v` | 顯示版本 |
| `--help` | 顯示說明 |

### 輸出資料夾

預設情況下，解出的檔案寫到輸入資料夾下的 `unzipped/`。用 `--output 資料夾` 可以改寫到別的資料夾，可以在輸入資料夾裡面，也可以在別處，例如另一顆磁碟。這個資料夾在寫入第一個檔案時才建立。

- `--output` 一次只能用於一個輸入資料夾。傳入多個輸入資料夾時，程式以結束代碼 2 結束，因為它們的檔案會混在同一個資料夾裡。
- 下列情況會在動任何檔案之前拒絕這個資料夾，並以結束代碼 2 結束：它就是輸入資料夾，或包含輸入資料夾；它就是某個傳入的路徑，或包含它；它在 `temp.deepunzip-` 開頭的工作資料夾裡；它無法寫入。同一個資料夾的不同寫法、大小寫和符號連結都算同一個資料夾。
- 解壓縮仍然需要輸入資料夾所在的磁碟有足夠的空間：檔案先解到輸入資料夾裡的工作資料夾，最後才移到輸出資料夾。把輸出放到另一顆磁碟，並不能緩解輸入磁碟空間不足。
- 輸入資料夾裡面的輸出資料夾，只在用 `--output` 指定它的那次執行裡不會被當作輸入。之後不帶這個選項執行時，它就是一個普通資料夾，裡面的壓縮檔會被解開。

### 密碼

在 `passwords.txt` 裡每行寫一個密碼。密碼本有兩種：

- 全域密碼本：你的檔案所在的資料夾裡的 `passwords.txt`，對所有輸入資料夾都有效。命令列程式用程式自己所在的資料夾（從原始碼執行時是專案根目錄）；圖形介面程式不管裝在哪裡，都用你自己的資料夾：macOS 是 `~/Library/Application Support/DeepUnzip`，Windows 是 `%APPDATA%\DeepUnzip`，Linux 是 `~/.config/deepunzip`，「設定」頁會顯示這個資料夾並可以開啟它。所以兩個程式的全域密碼本是分開的；
- 資料夾密碼本：輸入資料夾（或輸入檔案所在資料夾）裡的 `passwords.txt`，只對這個資料夾有效。

一次處理多個資料夾時，每個資料夾只使用全域密碼本和它自己的密碼本，不會拿別的資料夾的密碼本來試。先試全域密碼，再試資料夾密碼。

空密碼一定最先嘗試。以 `#` 開頭的行是註解，以 `#` 開頭的密碼寫成 `\#abc`。檔案可以是 UTF-8、GBK、Big5 或 UTF-16 編碼。

所有密碼都不對時，程式會詢問：輸入密碼、略過這個壓縮檔，或略過之後所有的密碼詢問。輸入的密碼如果解開了檔案，會加到全域密碼本。輸出不會出現密碼本身，只會寫「密碼 #2」這樣的序號。

在圖形介面（`deepunzip-gui`）裡，兩種密碼本都可以直接編輯。在「任務」頁面選取一個資料夾，它的「資料夾密碼」分頁顯示這個資料夾的密碼本，可以新增密碼、移除密碼，或把密碼移到全域密碼本；「全域密碼」頁面顯示全域密碼本，可以新增和移除密碼，移除前會先確認。密碼以明文顯示，每次修改都會立即儲存。解壓縮過程中新增的密碼，會用在這之後開啟或重試的壓縮檔上。解壓縮中需要輸入密碼時，視窗會跳出對話框，可以選擇「儲存到全域密碼本」或「儲存到此資料夾的密碼本」。每個密碼前面的序號是它目前的位置；密碼清單變動之後，已完成的資料夾的結果裡的序號可能與它對不上。

### 語言

輸出支援繁體中文、簡體中文、英文、日文和韓文，預設跟隨系統介面語言，其他語言的系統輸出英文。設定環境變數 `DEEPUNZIP_LANG` 可以指定語言，可選值為 `zh-TW`、`zh`、`en`、`ja`、`ko`。

圖形介面程式（`deepunzip-gui`）可以在「設定」頁選擇語言：跟隨系統，或上面五種語言之一。它的順序是：環境變數 `DEEPUNZIP_LANG`，然後是「設定」頁儲存的語言，然後是系統介面語言，最後是英文。變更後下次啟動時生效。選擇儲存在你的檔案所在的資料夾（見「密碼」）裡的 `deepunzip-gui-settings.json`，命令列程式不會讀取這個檔案。

### 結束代碼

| 結束代碼 | 意義 |
| --- | --- |
| `0` | 全部解開，或沒有需要處理的東西 |
| `1` | 執行完成，但有解不開的項目，對應的原始檔已保留 |
| `2` | 無法執行：找不到 7-Zip、給出的路徑都不存在、輸出資料夾不能用，或程式出錯 |

### 在腳本裡使用

加上 `--json` 後，標準輸出每行是一個 JSON 物件，最後一行一定是 `summary`：

```json
{"event": "summary", "schema_version": 1, "status": "partial", "files": 12, "output_dirs": ["D:\\Downloads\\unzipped"], "sources": {"deleted": 3, "kept": 1}, "duplicates_skipped": 0, "unresolved": [{"root": 1, "path": "locked.7z", "reason": "password"}], "exit": 1}
```

`--json` 模式下不會詢問密碼，也不會在結束時等待按 Enter。標準輸入不是終端機時（例如排程工作）同樣不會詢問。

## 運作原理

1. 掃描輸入資料夾，依規則還原被改壞的檔名。
2. 一輪一輪地處理。每輪把能打開的壓縮檔解開一層，解出來的檔案進入下一輪。
3. 外層都解開以後，開始組合分卷。程式先在第一卷所在的資料夾裡找同組的分卷，湊不齊再往外層資料夾擴大範圍，最遠到輸入資料夾。每種組合先用檔案大小和 7z 檔頭篩選，再交給 7-Zip 驗證。
4. 執行中輸入的新密碼會用於之後的壓縮檔，之前因密碼失敗的分卷組也會用它再試一次。
5. 某一輪沒有任何進展時結束。解出的檔案移到 `unzipped/`（或 `--output` 指定的資料夾）。從壓縮檔裡解出、但處理不了的東西（打不開的內層壓縮檔、湊不齊的分卷）也放到那裡；輸入資料夾裡原有的檔案留在原處。
6. 一個原始檔只有在它解出的所有內容都處理成功後才會被刪除。

執行途中被中斷時，下次執行會把搬走的分卷放回原處，詢問是否還原上次的改名，然後重新解壓縮。已經放進 `unzipped/` 的相同檔案不會重複複製，上次留下的工作資料夾會在這次執行結束後清理掉。

## 發布套件

| 平台 | 命令列程式 | 圖形介面程式 |
| --- | --- | --- |
| Windows x64 | `deepunzip-v3.0.0-windows-x64.zip` | `deepunzip-gui-v3.0.0-windows-x64.zip` |
| macOS Intel | `deepunzip-v3.0.0-macos-x64.tar.gz` | `deepunzip-gui-v3.0.0-macos-x64.tar.gz` |
| macOS Apple Silicon | `deepunzip-v3.0.0-macos-arm64.tar.gz` | `deepunzip-gui-v3.0.0-macos-arm64.tar.gz` |
| Linux x64 | `deepunzip-v3.0.0-linux-x64.tar.gz` | `deepunzip-gui-v3.0.0-linux-x64.tar.gz` |
| Linux ARM64 | `deepunzip-v3.0.0-linux-arm64.tar.gz` | `deepunzip-gui-v3.0.0-linux-arm64.tar.gz` |

每個套件包含程式、內附的 7-Zip 和授權檔案，Release 頁面另有 `SHA256SUMS`，列出全部十個套件的校驗值。圖形介面套件解開後是一個 `deepunzip-gui` 資料夾（macOS 上是 `DeepUnzip.app`），另外附有圖形介面函式庫 Qt for Python 的授權條款全文，放在 `licenses/pyside6/` 裡。Linux 版在 Ubuntu 24.04 上建置。程式沒有程式碼簽章，macOS 版也沒有經過公證。7-Zip 的來源和校驗值見 [7z/README.md](7z/README.md)。

這一版的變更見[發布說明](docs/releaseNotes/v3.0.0.md)。

## 常見問題

### 為什麼有些原始檔沒被刪除？

它解出的內容裡有東西沒處理成功，例如密碼不對或分卷不全。執行結束時的清單會寫明每一項的原因和位置。補上密碼或分卷後再執行一次即可。

### Windows 顯示「Windows 已保護您的電腦」

程式沒有程式碼簽章，第一次執行時可能出現這個提示。點「其他資訊」，再點「仍要執行」。

### macOS 顯示無法驗證開發者

程式沒有經過公證。在終端機執行下面的指令後再啟動：命令列程式用 `xattr -d com.apple.quarantine ./deepunzip`，圖形介面程式用 `xattr -dr com.apple.quarantine DeepUnzip.app`。

圖形介面程式請在第一次開啟之前就執行這道指令。

### 圖形介面程式對系統有什麼要求？

需要桌面環境，以及下表中的系統。這些要求只針對圖形介面套件，命令列套件裡沒有圖形介面函式庫。圖形介面程式以 Qt for Python（PySide6 6.12.0）建置，下面是這個函式庫為該版本公布的最低需求，不是對深度解壓發布套件實測的結果：

| 系統 | 圖形介面函式庫公布的最低需求 |
| --- | --- |
| Windows | x64 |
| macOS | macOS 14 或更新版本，Intel 和 Apple Silicon 皆可 |
| Linux x64 | glibc 2.34 或更新版本 |
| Linux ARM64 | glibc 2.39 或更新版本 |

Linux 版在 Ubuntu 24.04 上建置，比它舊的系統即使達到上面的最低需求，也可能缺少程式需要的東西。

macOS 上第一次開啟前要先移除隔離屬性（見上面的「macOS 顯示無法驗證開發者」）。Windows 上第一次執行時，可能出現和命令列程式一樣的「Windows 已保護您的電腦」提示。

### 檔名被改成了規則沒涵蓋的樣子

最方便的辦法是用圖形介面程式（`deepunzip-gui`）的「改名規則」頁：新增一條規則，用一個真實的檔案試一試，確認結果後儲存。儲存的規則對之後開始的資料夾生效。不用圖形介面時，也可以依下面的方法直接改檔案。

把內建規則 [`deepunzip/config/cloaked_file_rules.json`](deepunzip/config/cloaked_file_rules.json) 複製到你的檔案所在的資料夾（見「密碼」），檔名仍叫 `cloaked_file_rules.json`，再在裡面加一條規則，格式見 [AGENTS.md](AGENTS.md) 的「Renaming/Uncloaking rules」一節。這個檔案會整個取代內建規則，升級程式也不會遺失；如果寫錯了，程式會提出警告並改用內建規則。檔名裡沒有 `.7z`、`.rar` 或 `.zip` 的檔案，只有內容確實是壓縮檔時才會被改名。歡迎把新規則提交回來。

### 資料夾裡出現了 `temp.deepunzip-` 開頭的資料夾

這是上次執行中斷後留下的工作資料夾。對同一個資料夾再執行一次即可：執行結束時會把它移到資源回收筒（使用 `--permanent-delete` 時直接刪除）。如果裡面還有沒能放回原處的原始分卷，或者另一次執行還在使用它，或者這次執行也必須保留自己的工作資料夾，它會被保留，程式會提示它的位置。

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
