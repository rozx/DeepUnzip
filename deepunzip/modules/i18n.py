"""
User-facing text in five languages.
面向用户的五种语言文案。

Every user-facing string lives in CATALOG with an entry for each language in
LANGUAGES (English, Simplified Chinese, Traditional Chinese, Japanese,
Korean); code calls `t(key, **params)`. An entry may add "en_one", used when
the `count` parameter is 1 ("1 file" rather than "1 files").

The language is chosen once per run: DEEPUNZIP_LANG if it names a supported
language, otherwise the system UI language, otherwise English. The graphical
program puts the language saved in its settings between the first two.
tests/test_i18n.py fails if a key lacks a language or a placeholder differs.
"""

import os
import sys
from typing import Callable, Mapping, Optional, Sequence

LANGUAGES = ("en", "zh", "zh-TW", "ja", "ko")

CATALOG: dict[str, dict[str, str]] = {
    # ---------- product and CLI ----------
    "product": {
        "en": "DeepUnzip",
        "zh": "深度解压",
        "zh-TW": "深度解壓",
        "ja": "DeepUnzip",
        "ko": "DeepUnzip",
    },
    "version": {
        "en": "{product} {version}",
        "zh": "{product} {version}",
        "zh-TW": "{product} {version}",
        "ja": "{product} {version}",
        "ko": "{product} {version}",
    },
    "cli.help": {
        "en": "Extract nested, password-protected, multipart and disguised archives.",
        "zh": "解开嵌套、加密、分卷和伪装的压缩包。",
        "zh-TW": "解開巢狀、加密、分卷和偽裝的壓縮檔。",
        "ja": "入れ子、パスワード付き、分割、偽装されたアーカイブを展開します。",
        "ko": "중첩, 암호, 분할, 위장된 압축 파일을 풉니다.",
    },
    "cli.paths": {
        "en": "Archives or folders to extract",
        "zh": "要解压的压缩包或文件夹",
        "zh-TW": "要解壓縮的壓縮檔或資料夾",
        "ja": "展開するアーカイブまたはフォルダー",
        "ko": "압축을 풀 파일 또는 폴더",
    },
    "cli.version": {
        "en": "Show the version and exit",
        "zh": "显示版本后退出",
        "zh-TW": "顯示版本後結束",
        "ja": "バージョンを表示して終了",
        "ko": "버전을 표시하고 종료",
    },
    "cli.permanent_delete": {
        "en": "Delete extracted sources permanently instead of moving them "
        "to the recycle bin",
        "zh": "永久删除已解压的原文件，而不是移到回收站",
        "zh-TW": "永久刪除已解壓縮的原始檔，而不是移到資源回收筒",
        "ja": "展開済みの元ファイルをごみ箱に移さず完全に削除",
        "ko": "압축을 푼 원본 파일을 휴지통으로 옮기지 않고 영구 삭제",
    },
    "cli.json": {
        "en": "Write JSON lines for programs instead of the terminal view; "
        "never prompts",
        "zh": "输出供程序读取的 JSON 行而不是终端界面；不会询问",
        "zh-TW": "輸出供程式讀取的 JSON 行，而不是終端機畫面；不會詢問",
        "ja": "端末表示の代わりにプログラム向けの JSON 行を出力（入力を求めない）",
        "ko": "터미널 화면 대신 프로그램용 JSON 줄을 출력 (질문하지 않음)",
    },
    "cli.version_command": {
        "en": "Show the version",
        "zh": "显示版本",
        "zh-TW": "顯示版本",
        "ja": "バージョンを表示",
        "ko": "버전 표시",
    },
    "cli.unknown_option": {
        "en": "Ignoring unknown option: {token}",
        "zh": "忽略未知选项：{token}",
        "zh-TW": "忽略未知選項：{token}",
        "ja": "不明なオプションを無視します: {token}",
        "ko": "알 수 없는 옵션을 무시합니다: {token}",
    },
    "cli.pause": {
        "en": "Press Enter to exit...",
        "zh": "按回车键退出...",
        "zh-TW": "按 Enter 鍵結束...",
        "ja": "Enter キーを押すと終了します...",
        "ko": "Enter 키를 누르면 종료합니다...",
    },
    # ---------- errors ----------
    "error.no_input": {
        "en": "None of the given paths exists: {paths}",
        "zh": "给出的路径都不存在：{paths}",
        "zh-TW": "給出的路徑都不存在：{paths}",
        "ja": "指定されたパスがどれも存在しません: {paths}",
        "ko": "지정한 경로가 모두 존재하지 않습니다: {paths}",
    },
    "error.engine": {
        "en": "{detail}",
        "zh": "{detail}",
        "zh-TW": "{detail}",
        "ja": "{detail}",
        "ko": "{detail}",
    },
    "error.unexpected": {
        "en": "Unexpected error: {detail}",
        "zh": "意外错误：{detail}",
        "zh-TW": "意外錯誤：{detail}",
        "ja": "予期しないエラー: {detail}",
        "ko": "예기치 않은 오류: {detail}",
    },
    "error.cancelled": {
        "en": "Cancelled.",
        "zh": "已取消。",
        "zh-TW": "已取消。",
        "ja": "キャンセルしました。",
        "ko": "취소했습니다.",
    },
    # ---------- chosen output folder ----------
    "cli.output": {
        "en": "Write the extracted files to this folder instead of unzipped/ "
        "in the input folder; only with one input folder",
        "zh": "把解出的文件写到这个文件夹，而不是输入文件夹里的 unzipped/；"
        "只能用于一个输入文件夹",
        "zh-TW": "把解出的檔案寫到這個資料夾，而不是輸入資料夾裡的 unzipped/；"
        "只能用於一個輸入資料夾",
        "ja": "展開したファイルを入力フォルダー内の unzipped/ ではなく"
        "このフォルダーに出力（入力フォルダーが 1 つのときのみ）",
        "ko": "압축을 푼 파일을 입력 폴더의 unzipped/ 대신 이 폴더에 저장 "
        "(입력 폴더가 하나일 때만)",
    },
    "error.output_multiple_roots": {
        "en": "--output needs exactly one input folder, but this run has "
        "several. Output folder: {folder}",
        "zh": "--output 只能用于一个输入文件夹，这次运行有多个。输出文件夹：{folder}",
        "zh-TW": "--output 只能用於一個輸入資料夾，這次執行有多個。輸出資料夾：{folder}",
        "ja": "--output は入力フォルダーが 1 つのときだけ使えますが、"
        "今回は複数あります。出力フォルダー: {folder}",
        "ko": "--output은 입력 폴더가 하나일 때만 쓸 수 있는데, 이번 실행에는 "
        "여러 개가 있습니다. 출력 폴더: {folder}",
    },
    "error.output_is_root": {
        "en": "The output folder is the input folder itself: {folder}",
        "zh": "输出文件夹就是输入文件夹本身：{folder}",
        "zh-TW": "輸出資料夾就是輸入資料夾本身：{folder}",
        "ja": "出力フォルダーが入力フォルダーそのものです: {folder}",
        "ko": "출력 폴더가 입력 폴더 자체입니다: {folder}",
    },
    "error.output_contains_root": {
        "en": "The output folder {folder} contains the input folder {root}",
        "zh": "输出文件夹 {folder} 包含了输入文件夹 {root}",
        "zh-TW": "輸出資料夾 {folder} 包含了輸入資料夾 {root}",
        "ja": "出力フォルダー {folder} の中に入力フォルダー {root} があります",
        "ko": "출력 폴더 {folder} 안에 입력 폴더 {root}이(가) 있습니다",
    },
    "error.output_in_other_root": {
        "en": "The output folder {folder} is, or is inside, another input "
        "folder: {other}",
        "zh": "输出文件夹 {folder} 是另一个输入文件夹，或在它里面：{other}",
        "zh-TW": "輸出資料夾 {folder} 是另一個輸入資料夾，或在它裡面：{other}",
        "ja": "出力フォルダー {folder} は別の入力フォルダーそのもの、"
        "またはその中にあります: {other}",
        "ko": "출력 폴더 {folder}이(가) 다른 입력 폴더이거나 그 안에 있습니다: {other}",
    },
    "error.output_contains_input": {
        "en": "The output folder {folder} is, or contains, an input path: {other}",
        "zh": "输出文件夹 {folder} 就是输入路径，或包含了输入路径：{other}",
        "zh-TW": "輸出資料夾 {folder} 就是輸入路徑，或包含了輸入路徑：{other}",
        "ja": "出力フォルダー {folder} は入力パスそのもの、"
        "または入力パスを含んでいます: {other}",
        "ko": "출력 폴더 {folder}이(가) 입력 경로이거나 입력 경로를 포함합니다: {other}",
    },
    "error.output_in_work_dir": {
        "en": "The output folder is inside a work folder (temp.deepunzip-*) of "
        "the input folder, which is removed after a run: {folder}",
        "zh": "输出文件夹在输入文件夹的工作目录（temp.deepunzip-*）里，"
        "这类目录会在运行后被清理：{folder}",
        "zh-TW": "輸出資料夾在輸入資料夾的工作資料夾（temp.deepunzip-*）裡，"
        "這類資料夾會在執行後被清理：{folder}",
        "ja": "出力フォルダーが入力フォルダーの作業フォルダー（temp.deepunzip-*）の"
        "中にあります。作業フォルダーは実行後に削除されます: {folder}",
        "ko": "출력 폴더가 입력 폴더의 작업 폴더(temp.deepunzip-*) 안에 있습니다. "
        "작업 폴더는 실행 후 삭제됩니다: {folder}",
    },
    "error.output_shared": {
        "en": "Two input folders have the same output folder {folder}: "
        "{root} and {other}",
        "zh": "两个输入文件夹用了同一个输出文件夹 {folder}：{root} 和 {other}",
        "zh-TW": "兩個輸入資料夾用了同一個輸出資料夾 {folder}：{root} 和 {other}",
        "ja": "2 つの入力フォルダーが同じ出力フォルダー {folder} を使っています: "
        "{root} と {other}",
        "ko": "입력 폴더 두 개가 같은 출력 폴더 {folder}을(를) 씁니다: {root}, {other}",
    },
    "error.output_conflict": {
        "en": "The input folder {root} was given two output folders: "
        "{folder} and {other}",
        "zh": "输入文件夹 {root} 被指定了两个输出文件夹：{folder} 和 {other}",
        "zh-TW": "輸入資料夾 {root} 被指定了兩個輸出資料夾：{folder} 和 {other}",
        "ja": "入力フォルダー {root} に出力フォルダーが 2 つ指定されています: "
        "{folder} と {other}",
        "ko": "입력 폴더 {root}에 출력 폴더가 두 개 지정되었습니다: {folder}, {other}",
    },
    "error.output_not_writable": {
        "en": "The output folder cannot be created or written to: {folder}",
        "zh": "无法创建或写入输出文件夹：{folder}",
        "zh-TW": "無法建立或寫入輸出資料夾：{folder}",
        "ja": "出力フォルダーを作成できないか、書き込めません: {folder}",
        "ko": "출력 폴더를 만들거나 쓸 수 없습니다: {folder}",
    },
    # ---------- counted nouns ----------
    "count.files": {
        "en": "{count} files",
        "en_one": "1 file",
        "zh": "{count} 个文件",
        "zh-TW": "{count} 個檔案",
        "ja": "ファイル {count} 個",
        "ko": "파일 {count}개",
    },
    "count.sources": {
        "en": "{count} sources",
        "en_one": "1 source",
        "zh": "{count} 个原文件",
        "zh-TW": "{count} 個原始檔",
        "ja": "元ファイル {count} 個",
        "ko": "원본 {count}개",
    },
    # ---------- item lines ----------
    "line.opened": {
        "en": "{name}  opened → {files}{password}",
        "zh": "{name}  已打开 → {files}{password}",
        "zh-TW": "{name}  已開啟 → {files}{password}",
        "ja": "{name}  展開 → {files}{password}",
        "ko": "{name}  압축 해제 → {files}{password}",
    },
    "line.assembled": {
        "en": "{name}  {volumes} volumes assembled → {files}{password}",
        "zh": "{name}  已拼合 {volumes} 卷 → {files}{password}",
        "zh-TW": "{name}  已合併 {volumes} 卷 → {files}{password}",
        "ja": "{name}  分割 {volumes} 個を結合 → {files}{password}",
        "ko": "{name}  분할 {volumes}개 결합 → {files}{password}",
    },
    "line.kept": {
        "en": "{name}  kept (not an archive)",
        "zh": "{name}  已保留（不是压缩包）",
        "zh-TW": "{name}  已保留（不是壓縮檔）",
        "ja": "{name}  保持（アーカイブではない）",
        "ko": "{name}  유지 (압축 파일 아님)",
    },
    "line.unresolved": {
        "en": "{name}  unresolved: {reason}",
        "zh": "{name}  未解决：{reason}",
        "zh-TW": "{name}  未解決：{reason}",
        "ja": "{name}  未解決: {reason}",
        "ko": "{name}  미해결: {reason}",
    },
    "line.more": {
        "en": "… and {count} more",
        "zh": "…… 另有 {count} 项",
        "zh-TW": "…… 另有 {count} 項",
        "ja": "… ほか {count} 件",
        "ko": "… 외 {count}건",
    },
    "password.index": {
        "en": " · password #{index}",
        "zh": " · 密码 #{index}",
        "zh-TW": " · 密碼 #{index}",
        "ja": " · パスワード #{index}",
        "ko": " · 비밀번호 #{index}",
    },
    "password.entered": {
        "en": " · entered password",
        "zh": " · 手动输入的密码",
        "zh-TW": " · 手動輸入的密碼",
        "ja": " · 入力したパスワード",
        "ko": " · 입력한 비밀번호",
    },
    # ---------- live progress ----------
    "live.overall": {
        "en": "Overall",
        "zh": "总体",
        "zh-TW": "整體",
        "ja": "全体",
        "ko": "전체",
    },
    "live.archives": {
        "en": "{done}/{total} archives",
        "zh": "{done}/{total} 个压缩包",
        "zh-TW": "{done}/{total} 個壓縮檔",
        "ja": "アーカイブ {done}/{total}",
        "ko": "압축 파일 {done}/{total}",
    },
    "live.round": {
        "en": "round {number}",
        "zh": "第 {number} 轮",
        "zh-TW": "第 {number} 輪",
        "ja": "ラウンド {number}",
        "ko": "{number}회차",
    },
    "live.current": {
        "en": "Current",
        "zh": "当前",
        "zh-TW": "目前",
        "ja": "処理中",
        "ko": "현재",
    },
    # ---------- final tree and summary ----------
    "tree.root": {
        "en": "{root}  {sources} → {files}  {elapsed}",
        "zh": "{root}  {sources} → {files}  {elapsed}",
        "zh-TW": "{root}  {sources} → {files}  {elapsed}",
        "ja": "{root}  {sources} → {files}  {elapsed}",
        "ko": "{root}  {sources} → {files}  {elapsed}",
    },
    "tree.set": {
        "en": "{name}  {files}",
        "zh": "{name}  {files}",
        "zh-TW": "{name}  {files}",
        "ja": "{name}  {files}",
        "ko": "{name}  {files}",
    },
    "tree.volume": {
        "en": "{volume} ← {source}",
        "zh": "{volume} ← {source}",
        "zh-TW": "{volume} ← {source}",
        "ja": "{volume} ← {source}",
        "ko": "{volume} ← {source}",
    },
    "tree.input": {
        "en": "input folder",
        "zh": "输入目录",
        "zh-TW": "輸入資料夾",
        "ja": "入力フォルダー",
        "ko": "입력 폴더",
    },
    "tree.uncloaked": {
        "en": "uncloaked from {original}",
        "zh": "原名 {original}",
        "zh-TW": "原名 {original}",
        "ja": "元の名前 {original}",
        "ko": "원래 이름 {original}",
    },
    "tree.unresolved": {
        "en": "{name}: {reason} → {location}",
        "zh": "{name}：{reason} → {location}",
        "zh-TW": "{name}：{reason} → {location}",
        "ja": "{name}: {reason} → {location}",
        "ko": "{name}: {reason} → {location}",
    },
    "tree.in_place": {
        "en": "kept in place",
        "zh": "保留在原处",
        "zh-TW": "保留在原處",
        "ja": "元の場所に保持",
        "ko": "원래 위치에 유지",
    },
    "summary.output": {
        "en": "output: {files} → {folder}",
        "zh": "输出：{files} → {folder}",
        "zh-TW": "輸出：{files} → {folder}",
        "ja": "出力: {files} → {folder}",
        "ko": "출력: {files} → {folder}",
    },
    "summary.recycled": {
        "en": "sources: {count} moved to the recycle bin",
        "zh": "原文件：{count} 个已移到回收站",
        "zh-TW": "原始檔：{count} 個已移到資源回收筒",
        "ja": "元ファイル: {count} 個をごみ箱に移動",
        "ko": "원본: {count}개를 휴지통으로 이동",
    },
    "summary.deleted": {
        "en": "sources: {count} deleted",
        "zh": "原文件：{count} 个已删除",
        "zh-TW": "原始檔：{count} 個已刪除",
        "ja": "元ファイル: {count} 個を削除",
        "ko": "원본: {count}개 삭제",
    },
    "summary.kept": {
        "en": "sources kept: {count}",
        "zh": "保留的原文件：{count} 个",
        "zh-TW": "保留的原始檔：{count} 個",
        "ja": "保持した元ファイル: {count} 個",
        "ko": "유지한 원본: {count}개",
    },
    "summary.duplicates_skipped": {
        "en": "identical files already in the output, skipped: {count}",
        "zh": "输出中已有相同文件，已跳过：{count} 个",
        "zh-TW": "輸出中已有相同檔案，已略過：{count} 個",
        "ja": "出力に同一のファイルがあるためスキップ: {count} 個",
        "ko": "출력에 동일한 파일이 있어 건너뜀: {count}개",
    },
    "summary.work_dir_kept": {
        "en": "work directory kept: {path}",
        "zh": "工作目录已保留：{path}",
        "zh-TW": "工作資料夾已保留：{path}",
        "ja": "作業フォルダーを残しました: {path}",
        "ko": "작업 폴더를 남겨 두었습니다: {path}",
    },
    "summary.done": {
        "en": "Done in {elapsed} · exit code {code}",
        "zh": "完成，用时 {elapsed} · 退出码 {code}",
        "zh-TW": "完成，用時 {elapsed} · 結束代碼 {code}",
        "ja": "完了 {elapsed} · 終了コード {code}",
        "ko": "완료 {elapsed} · 종료 코드 {code}",
    },
    "summary.passwords_saved": {
        "en": "New passwords saved to {path}",
        "zh": "新密码已保存到 {path}",
        "zh-TW": "新密碼已儲存到 {path}",
        "ja": "新しいパスワードを保存しました: {path}",
        "ko": "새 비밀번호를 저장했습니다: {path}",
    },
    "summary.passwords_failed": {
        "en": "Could not save passwords to {path} ({error}). Check write permissions.",
        "zh": "无法保存密码本 {path}（{error}），请检查写入权限。",
        "zh-TW": "無法儲存密碼本 {path}（{error}），請檢查寫入權限。",
        "ja": "パスワードを保存できませんでした: {path}（{error}）。"
        "書き込み権限を確認してください。",
        "ko": "비밀번호를 저장하지 못했습니다: {path} ({error}). 쓰기 권한을 확인하세요.",
    },
    "summary.folder_book_linked_out": {
        "en": "A password was to be saved for this folder alone, but {path} is "
        "a link to a file that is not directly in its folder, so it could not "
        "be saved there (nor anywhere else). It is still tried in this run.",
        "zh": "本应把密码只保存给此文件夹，但 {path} 是一个链接，指向的文件不直接位于其所在文件夹中，"
        "因此无法保存到那里（也不会保存到别处）。本次运行中仍会尝试它。",
        "zh-TW": "本應把密碼只儲存給此資料夾，但 {path} 是一個連結，指向的檔案不直接位於其所在資料夾中，"
        "因此無法儲存到那裡（也不會儲存到別處）。本次執行中仍會嘗試它。",
        "ja": "このフォルダー専用にパスワードを保存するはずでしたが、{path} は"
        "フォルダーの直下にないファイルへのリンクのため、そこには保存できませんでした"
        "（ほかの場所にも保存しません）。今回の実行では引き続き試します。",
        "ko": "이 폴더 전용으로 비밀번호를 저장하려 했지만 {path}은(는) 폴더 바로 안에 "
        "있지 않은 파일을 가리키는 링크이므로 그곳에 저장할 수 없었습니다(다른 곳에도 "
        "저장하지 않습니다). 이번 실행에서는 계속 시도합니다.",
    },
    "notice.passwords_backup": {
        "en": "The password book was not UTF-8; its original is kept as {path}.",
        "zh": "密码本原先不是 UTF-8 编码，原文件已另存为 {path}。",
        "zh-TW": "密碼本原先不是 UTF-8 編碼，原始檔案已另存為 {path}。",
        "ja": "パスワード帳は UTF-8 ではなかったため、元のファイルを {path} として残しました。",
        "ko": "비밀번호 파일이 UTF-8이 아니어서 원본을 {path}(으)로 보관했습니다.",
    },
    # ---------- unresolved reasons ----------
    "reason.password": {
        "en": "wrong or missing password",
        "zh": "密码错误或缺失",
        "zh-TW": "密碼錯誤或缺少密碼",
        "ja": "パスワードが違うか不明",
        "ko": "비밀번호가 틀리거나 없음",
    },
    "reason.missing volume": {
        "en": "missing volume",
        "zh": "缺少分卷",
        "zh-TW": "缺少分卷",
        "ja": "分割ボリュームが不足",
        "ko": "분할 볼륨 누락",
    },
    "reason.unmatched volume": {
        "en": "volume without its set",
        "zh": "找不到所属的分卷组",
        "zh-TW": "找不到所屬的分卷組",
        "ja": "対応する分割セットがない",
        "ko": "속한 분할 세트를 찾지 못함",
    },
    "reason.assembly failed": {
        "en": "volumes do not form a set",
        "zh": "分卷无法组成完整的压缩包",
        "zh-TW": "分卷無法組成完整的壓縮檔",
        "ja": "分割ボリュームを結合できない",
        "ko": "분할 볼륨을 하나로 결합하지 못함",
    },
    "reason.too many combinations": {
        "en": "too many volume combinations",
        "zh": "分卷组合过多",
        "zh-TW": "分卷組合過多",
        "ja": "ボリュームの組み合わせが多すぎる",
        "ko": "볼륨 조합이 너무 많음",
    },
    "reason.unsupported": {
        "en": "not a supported archive",
        "zh": "不支持的压缩格式",
        "zh-TW": "不支援的壓縮格式",
        "ja": "対応していない形式",
        "ko": "지원하지 않는 형식",
    },
    "reason.not a valid archive": {
        "en": "not a valid archive",
        "zh": "不是有效的压缩包",
        "zh-TW": "不是有效的壓縮檔",
        "ja": "有効なアーカイブではない",
        "ko": "올바른 압축 파일이 아님",
    },
    "reason.empty": {
        "en": "empty archive",
        "zh": "空压缩包",
        "zh-TW": "空的壓縮檔",
        "ja": "空のアーカイブ",
        "ko": "빈 압축 파일",
    },
    "reason.max depth": {
        "en": "nested too deep",
        "zh": "嵌套层数过多",
        "zh-TW": "巢狀層數過多",
        "ja": "入れ子が深すぎる",
        "ko": "중첩이 너무 깊음",
    },
    "reason.move failed": {
        "en": "could not move to output",
        "zh": "无法移到输出目录",
        "zh-TW": "無法移到輸出資料夾",
        "ja": "出力先に移動できない",
        "ko": "출력 폴더로 옮기지 못함",
    },
    "reason.error": {
        "en": "extraction error",
        "zh": "解压出错",
        "zh-TW": "解壓縮出錯",
        "ja": "展開エラー",
        "ko": "압축 해제 오류",
    },
    # ---------- run control (cancelled roots) ----------
    "reason.cancelled": {
        "en": "cancelled",
        "zh": "已取消",
        "zh-TW": "已取消",
        "ja": "キャンセル",
        "ko": "취소됨",
    },
    "tree.discarded": {
        "en": "not kept; {source} produces it again",
        "zh": "未保留；重新解压 {source} 即可再次得到",
        "zh-TW": "未保留；重新解壓縮 {source} 即可再次取得",
        "ja": "保持していません。{source} を再度展開すると得られます",
        "ko": "보관하지 않음. {source} 압축을 다시 풀면 생성됩니다",
    },
    # ---------- password prompt ----------
    "prompt.title": {
        "en": "No known password opens {name}.",
        "zh": "已知密码都无法打开 {name}。",
        "zh-TW": "已知密碼都無法開啟 {name}。",
        "ja": "既知のパスワードでは {name} を開けません。",
        "ko": "{name}: 알려진 비밀번호로는 열 수 없습니다.",
    },
    "prompt.choices": {
        "en": "1) enter a password   2) skip this archive   "
        "3) skip all password prompts",
        "zh": "1) 输入密码   2) 跳过此压缩包   3) 跳过所有密码提示",
        "zh-TW": "1) 輸入密碼   2) 略過此壓縮檔   3) 略過所有密碼詢問",
        "ja": "1) パスワードを入力   2) このアーカイブをスキップ   "
        "3) 以降のパスワード入力をすべてスキップ",
        "ko": "1) 비밀번호 입력   2) 이 파일 건너뛰기   3) 이후 비밀번호 질문 모두 건너뛰기",
    },
    "prompt.choose": {
        "en": "Choose 1/2/3 [2]: ",
        "zh": "请选择 1/2/3 [2]：",
        "zh-TW": "請選擇 1/2/3 [2]：",
        "ja": "1/2/3 を選択 [2]: ",
        "ko": "1/2/3 중 선택 [2]: ",
    },
    "prompt.password": {
        "en": "Password: ",
        "zh": "密码：",
        "zh-TW": "密碼：",
        "ja": "パスワード: ",
        "ko": "비밀번호: ",
    },
    "prompt.invalid": {
        "en": "Enter 1, 2 or 3.",
        "zh": "请输入 1、2 或 3。",
        "zh-TW": "請輸入 1、2 或 3。",
        "ja": "1、2、3 のいずれかを入力してください。",
        "ko": "1, 2, 3 중 하나를 입력하세요.",
    },
    # ---------- recovery at startup ----------
    "recovery.work_dir": {
        "en": "Work directory left by an interrupted run: {path}",
        "zh": "发现中断运行遗留的工作目录：{path}",
        "zh-TW": "發現中斷執行遺留的工作資料夾：{path}",
        "ja": "中断された実行の作業フォルダーが残っています: {path}",
        "ko": "중단된 실행이 남긴 작업 폴더가 있습니다: {path}",
    },
    "recovery.work_dir_in_use": {
        "en": "Work directory of another run that is still going, left alone: {path}",
        "zh": "另一个仍在运行的任务正在使用这个工作目录，不会动它：{path}",
        "zh-TW": "另一個仍在執行的工作正在使用這個工作資料夾，不會動它：{path}",
        "ja": "実行中の別の処理が使っている作業フォルダーのため、そのままにします: {path}",
        "ko": "아직 실행 중인 다른 작업이 쓰는 작업 폴더라서 그대로 둡니다: {path}",
    },
    "recovery.work_dir_recycled": {
        "en": "Moved the interrupted run's work directory to the recycle bin: {path}",
        "zh": "已把中断运行遗留的工作目录移到回收站：{path}",
        "zh-TW": "已把中斷執行遺留的工作資料夾移到資源回收筒：{path}",
        "ja": "中断された実行の作業フォルダーをごみ箱に移動しました: {path}",
        "ko": "중단된 실행이 남긴 작업 폴더를 휴지통으로 옮겼습니다: {path}",
    },
    "recovery.work_dir_deleted": {
        "en": "Deleted the interrupted run's work directory: {path}",
        "zh": "已删除中断运行遗留的工作目录：{path}",
        "zh-TW": "已刪除中斷執行遺留的工作資料夾：{path}",
        "ja": "中断された実行の作業フォルダーを削除しました: {path}",
        "ko": "중단된 실행이 남긴 작업 폴더를 삭제했습니다: {path}",
    },
    "recovery.restored": {
        "en": "Restored {count} source volume(s) moved by an interrupted run",
        "zh": "已还原中断运行移动的 {count} 个原始分卷",
        "zh-TW": "已還原中斷執行時移動的 {count} 個原始分卷",
        "ja": "中断された実行で移動した元の分割ボリューム {count} 個を戻しました",
        "ko": "중단된 실행에서 옮긴 원본 분할 볼륨 {count}개를 되돌렸습니다",
    },
    "recovery.pending": {
        "en": "A previous run left {count} rename(s):",
        "zh": "上次运行遗留了 {count} 条改名记录：",
        "zh-TW": "上次執行遺留了 {count} 筆改名紀錄：",
        "ja": "前回の実行で名前変更が {count} 件残っています:",
        "ko": "이전 실행에서 남은 이름 변경 {count}건:",
    },
    "recovery.other_root": {
        "en": "These were recorded for another input folder: {root}",
        "zh": "这些记录来自另一个输入目录：{root}",
        "zh-TW": "這些紀錄來自另一個輸入資料夾：{root}",
        "ja": "これらは別の入力フォルダーの記録です: {root}",
        "ko": "다른 입력 폴더의 기록입니다: {root}",
    },
    "recovery.entry": {
        "en": "{renamed} → {original}",
        "zh": "{renamed} → {original}",
        "zh-TW": "{renamed} → {original}",
        "ja": "{renamed} → {original}",
        "ko": "{renamed} → {original}",
    },
    "recovery.more": {
        "en": "… and {count} more",
        "zh": "…… 另有 {count} 条",
        "zh-TW": "…… 另有 {count} 筆",
        "ja": "… ほか {count} 件",
        "ko": "… 외 {count}건",
    },
    "recovery.ask": {
        "en": "Revert these renames before starting? (y/N): ",
        "zh": "开始前回滚这些改名吗？(y/N)：",
        "zh-TW": "開始前還原這些改名嗎？(y/N)：",
        "ja": "開始前にこれらの名前変更を元に戻しますか? (y/N): ",
        "ko": "시작하기 전에 이 이름 변경을 되돌릴까요? (y/N): ",
    },
    "recovery.skipped": {
        "en": "Renames kept; this run overwrites the history file.",
        "zh": "保留改名；本次运行会覆盖历史记录。",
        "zh-TW": "保留改名；這次執行會覆寫紀錄檔。",
        "ja": "名前はそのままにします。今回の実行で履歴ファイルを上書きします。",
        "ko": "이름을 그대로 둡니다. 이번 실행에서 기록 파일을 덮어씁니다.",
    },
    "recovery.reverted": {
        "en": "Reverted {count} rename(s).",
        "zh": "已回滚 {count} 个改名。",
        "zh-TW": "已還原 {count} 個改名。",
        "ja": "名前変更を {count} 件元に戻しました。",
        "ko": "이름 변경 {count}건을 되돌렸습니다.",
    },
    "history.reverted": {
        "en": "Reverted {count} rename(s) of kept files",
        "zh": "已回滚 {count} 个保留文件的改名",
        "zh-TW": "已還原 {count} 個保留檔案的改名",
        "ja": "保持したファイルの名前変更を {count} 件元に戻しました",
        "ko": "유지한 파일의 이름 변경 {count}건을 되돌렸습니다",
    },
    # ---------- notices from library code ----------
    "notice.rename_duplicate": {
        "en": "{name} duplicates {existing}; renamed to {target}",
        "zh": "{name} 与 {existing} 重复，已改名为 {target}",
        "zh-TW": "{name} 與 {existing} 重複，已改名為 {target}",
        "ja": "{name} は {existing} と重複するため、{target} に名前を変更しました",
        "ko": "{name}: {existing} 파일과 중복되어 이름 변경 → {target}",
    },
    "notice.rename_failed": {
        "en": "Could not rename {name}: {error}",
        "zh": "无法重命名 {name}：{error}",
        "zh-TW": "無法重新命名 {name}：{error}",
        "ja": "{name} の名前を変更できません: {error}",
        "ko": "{name}: 이름을 바꾸지 못했습니다 ({error})",
    },
    "notice.path_fallback": {
        "en": "Path problem while extracting {name}; retrying with safe file names",
        "zh": "解压 {name} 时遇到路径问题，改用安全的文件名重试",
        "zh-TW": "解壓縮 {name} 時遇到路徑問題，改用安全的檔名重試",
        "ja": "{name} の展開中にパスの問題が起きたため、安全なファイル名で再試行します",
        "ko": "{name} 압축 해제 중 경로 문제가 생겨 안전한 파일 이름으로 다시 시도합니다",
    },
    "notice.remove_failed": {
        "en": "{detail}",
        "zh": "{detail}",
        "zh-TW": "{detail}",
        "ja": "{detail}",
        "ko": "{detail}",
    },
    "notice.missing_path": {
        "en": "Path not found, skipped: {path}",
        "zh": "路径不存在，已跳过：{path}",
        "zh-TW": "路徑不存在，已略過：{path}",
        "ja": "パスが見つからないためスキップしました: {path}",
        "ko": "경로가 없어 건너뜁니다: {path}",
    },
    "notice.rules_failed": {
        "en": "Could not load the uncloaking rules from {path}: {error}",
        "zh": "无法加载伪装文件规则 {path}：{error}",
        "zh-TW": "無法載入偽裝檔名規則 {path}：{error}",
        "ja": "偽装ファイル名のルールを読み込めません: {path}: {error}",
        "ko": "위장 파일 이름 규칙을 불러오지 못했습니다: {path}: {error}",
    },
    # ---------- uncloaking rules: the user rules file ----------
    "notice.rules_invalid": {
        "en": "The uncloaking rules in {path} are not valid ({problem}); "
        "using the built-in rules",
        "zh": "{path} 中的伪装文件规则无效（{problem}），改用内置规则",
        "zh-TW": "{path} 中的偽裝檔名規則無效（{problem}），改用內建規則",
        "ja": "{path} の偽装ファイル名のルールが正しくありません（{problem}）。内蔵のルールを使います",
        "ko": "{path}의 위장 파일 이름 규칙이 올바르지 않습니다 ({problem}). 기본 규칙을 사용합니다",
    },
    "notice.rules_builtin_changed": {
        "en": "The built-in uncloaking rules have changed since {path} was "
        "saved; your rules are still used",
        "zh": "内置的伪装文件规则在 {path} 保存之后有更新，仍使用你的规则",
        "zh-TW": "內建的偽裝檔名規則在 {path} 儲存之後有更新，仍使用你的規則",
        "ja": "{path} を保存した後に内蔵の偽装ファイル名のルールが変更されました。引き続きあなたのルールを使います",
        "ko": "{path}을(를) 저장한 뒤 기본 위장 파일 이름 규칙이 바뀌었습니다. 계속 사용자 규칙을 사용합니다",
    },
    "rules.save_invalid": {
        "en": "The rules were not saved: {problem}",
        "zh": "规则未保存：{problem}",
        "zh-TW": "規則未儲存：{problem}",
        "ja": "ルールを保存しませんでした: {problem}",
        "ko": "규칙을 저장하지 않았습니다: {problem}",
    },
    "rules.save_failed": {
        "en": "Could not save the rules to {path}: {error}",
        "zh": "无法把规则保存到 {path}：{error}",
        "zh-TW": "無法把規則儲存到 {path}：{error}",
        "ja": "ルールを {path} に保存できません: {error}",
        "ko": "규칙을 {path}에 저장하지 못했습니다: {error}",
    },
    "rules.reset_failed": {
        "en": "Could not remove the rules file {path}: {error}",
        "zh": "无法移除规则文件 {path}：{error}",
        "zh-TW": "無法移除規則檔 {path}：{error}",
        "ja": "ルールファイル {path} を削除できません: {error}",
        "ko": "규칙 파일 {path}을(를) 제거하지 못했습니다: {error}",
    },
    "rules.problem.unreadable": {
        "en": "the file cannot be read: {detail}",
        "zh": "文件无法读取：{detail}",
        "zh-TW": "檔案無法讀取：{detail}",
        "ja": "ファイルを読み取れません: {detail}",
        "ko": "파일을 읽을 수 없습니다: {detail}",
    },
    "rules.problem.not_json": {
        "en": "the file is not valid JSON: {detail}",
        "zh": "文件不是有效的 JSON：{detail}",
        "zh-TW": "檔案不是有效的 JSON：{detail}",
        "ja": "ファイルが正しい JSON ではありません: {detail}",
        "ko": "파일이 올바른 JSON이 아닙니다: {detail}",
    },
    "rules.problem.no_rules_list": {
        "en": 'there is no "rules" list',
        "zh": '缺少 "rules" 列表',
        "zh-TW": '缺少 "rules" 清單',
        "ja": '"rules" のリストがありません',
        "ko": '"rules" 목록이 없습니다',
    },
    "rules.problem.not_an_object": {
        "en": "rule {rule} is not a JSON object",
        "zh": "规则 {rule} 不是 JSON 对象",
        "zh-TW": "規則 {rule} 不是 JSON 物件",
        "ja": "ルール {rule} が JSON オブジェクトではありません",
        "ko": "규칙 {rule}이(가) JSON 객체가 아닙니다",
    },
    "rules.problem.name": {
        "en": "rule {rule} has no name",
        "zh": "规则 {rule} 没有名称",
        "zh-TW": "規則 {rule} 沒有名稱",
        "ja": "ルール {rule} に名前がありません",
        "ko": "규칙 {rule}에 이름이 없습니다",
    },
    "rules.problem.duplicate_name": {
        "en": "more than one rule is named {rule}",
        "zh": "有多条规则都叫 {rule}",
        "zh-TW": "有多條規則都叫 {rule}",
        "ja": "{rule} という名前のルールが複数あります",
        "ko": "이름이 {rule}인 규칙이 둘 이상 있습니다",
    },
    "rules.problem.priority": {
        "en": "rule {rule}: priority must be a whole number",
        "zh": "规则 {rule}：priority 必须是整数",
        "zh-TW": "規則 {rule}：priority 必須是整數",
        "ja": "ルール {rule}: priority は整数でなければなりません",
        "ko": "규칙 {rule}: priority는 정수여야 합니다",
    },
    "rules.problem.matching_type": {
        "en": "rule {rule}: matching_type must be both, filename or ext",
        "zh": "规则 {rule}：matching_type 必须是 both、filename 或 ext",
        "zh-TW": "規則 {rule}：matching_type 必須是 both、filename 或 ext",
        "ja": "ルール {rule}: matching_type は both、filename、ext のいずれかでなければなりません",
        "ko": "규칙 {rule}: matching_type은 both, filename, ext 중 하나여야 합니다",
    },
    "rules.problem.type": {
        "en": "rule {rule}: type may only contain letters and digits",
        "zh": "规则 {rule}：type 只能包含字母和数字",
        "zh-TW": "規則 {rule}：type 只能包含字母和數字",
        "ja": "ルール {rule}: type に使えるのは英数字だけです",
        "ko": "규칙 {rule}: type에는 영문자와 숫자만 쓸 수 있습니다",
    },
    "rules.problem.pattern_missing": {
        "en": "rule {rule}: {field} is missing or is not text",
        "zh": "规则 {rule}：缺少 {field}，或它不是文本",
        "zh-TW": "規則 {rule}：缺少 {field}，或它不是文字",
        "ja": "ルール {rule}: {field} がないか、文字列ではありません",
        "ko": "규칙 {rule}: {field}이(가) 없거나 문자열이 아닙니다",
    },
    "rules.problem.pattern_invalid": {
        "en": "rule {rule}: {field} is not a valid regular expression ({detail})",
        "zh": "规则 {rule}：{field} 不是有效的正则表达式（{detail}）",
        "zh-TW": "規則 {rule}：{field} 不是有效的規則運算式（{detail}）",
        "ja": "ルール {rule}: {field} が正しい正規表現ではありません（{detail}）",
        "ko": "규칙 {rule}: {field}이(가) 올바른 정규식이 아닙니다 ({detail})",
    },
    "rules.problem.pattern_empty": {
        "en": "rule {rule}: {field} must not be empty for this matching type",
        "zh": "规则 {rule}：这种匹配方式下 {field} 不能为空",
        "zh-TW": "規則 {rule}：這種比對方式下 {field} 不能是空的",
        "ja": "ルール {rule}: この matching_type では {field} を空にできません",
        "ko": "규칙 {rule}: 이 matching_type에서는 {field}을(를) 비워 둘 수 없습니다",
    },
    "rules.problem.no_group": {
        "en": "rule {rule}: {field} needs at least one capturing group",
        "zh": "规则 {rule}：{field} 至少需要一个捕获组",
        "zh-TW": "規則 {rule}：{field} 至少需要一個擷取群組",
        "ja": "ルール {rule}: {field} にはキャプチャグループが 1 つ以上必要です",
        "ko": "규칙 {rule}: {field}에는 캡처 그룹이 하나 이상 필요합니다",
    },
    "rules.problem.enabled": {
        "en": "rule {rule}: enabled must be true or false",
        "zh": "规则 {rule}：enabled 必须是 true 或 false",
        "zh-TW": "規則 {rule}：enabled 必須是 true 或 false",
        "ja": "ルール {rule}: enabled は true か false でなければなりません",
        "ko": "규칙 {rule}: enabled는 true 또는 false여야 합니다",
    },
    "notice.signature_failed": {
        "en": "Could not check the file signature of {name}: {error}",
        "zh": "无法检查 {name} 的文件签名：{error}",
        "zh-TW": "無法檢查 {name} 的檔案簽章：{error}",
        "ja": "{name} のファイルシグネチャを確認できません: {error}",
        "ko": "{name}: 파일 시그니처를 확인하지 못했습니다 ({error})",
    },
    "notice.move_failed": {
        "en": "Could not move {name}: {error}",
        "zh": "无法移动 {name}：{error}",
        "zh-TW": "無法移動 {name}：{error}",
        "ja": "{name} を移動できません: {error}",
        "ko": "{name}: 옮기지 못했습니다 ({error})",
    },
    "notice.unused_volume": {
        "en": "{name}  not used: the set extracted with another volume of "
        "this number; the file is kept",
        "zh": "{name}  未使用：该分卷组已用同编号的另一个分卷解出，文件已保留",
        "zh-TW": "{name}  未使用：該分卷組已用同編號的另一個分卷解出，檔案已保留",
        "ja": "{name}  未使用：同じ番号の別のボリュームでセットを展開済み。"
        "ファイルは保持されます",
        "ko": "{name}  사용 안 함: 같은 번호의 다른 볼륨으로 세트를 풀었습니다. "
        "파일은 유지됩니다",
    },
    # ---------- file helper messages (passed to callbacks) ----------
    "file.rename_error": {
        "en": "Error renaming file {old} to {new}: {error}",
        "zh": "重命名文件出错 {old} → {new}：{error}",
        "zh-TW": "重新命名檔案出錯 {old} → {new}：{error}",
        "ja": "ファイル名の変更に失敗しました {old} → {new}: {error}",
        "ko": "파일 이름 변경 오류 {old} → {new}: {error}",
    },
    "file.remove_error": {
        "en": "Error removing file {path}: {error}",
        "zh": "删除文件出错 {path}：{error}",
        "zh-TW": "刪除檔案出錯 {path}：{error}",
        "ja": "ファイルの削除に失敗しました {path}: {error}",
        "ko": "파일 삭제 오류 {path}: {error}",
    },
    "file.moved": {
        "en": "Moved: {path}",
        "zh": "已移动：{path}",
        "zh-TW": "已移動：{path}",
        "ja": "移動しました: {path}",
        "ko": "이동함: {path}",
    },
    "file.move_error": {
        "en": "Error moving {path}: {error}",
        "zh": "移动出错 {path}：{error}",
        "zh-TW": "移動出錯 {path}：{error}",
        "ja": "移動に失敗しました {path}: {error}",
        "ko": "이동 오류 {path}: {error}",
    },
    # ---------- graphical program: queue entries ----------
    "gui.state.waiting": {
        "en": "Waiting",
        "zh": "等待中",
        "zh-TW": "等待中",
        "ja": "待機中",
        "ko": "대기 중",
    },
    "gui.state.running": {
        "en": "Extracting",
        "zh": "正在解压",
        "zh-TW": "正在解壓縮",
        "ja": "展開中",
        "ko": "압축 푸는 중",
    },
    "gui.state.needs_answer": {
        "en": "Needs an answer",
        "zh": "等待回答",
        "zh-TW": "等待回答",
        "ja": "回答待ち",
        "ko": "응답 필요",
    },
    "gui.state.done": {
        "en": "Done",
        "zh": "已完成",
        "zh-TW": "已完成",
        "ja": "完了",
        "ko": "완료",
    },
    "gui.state.done_unresolved": {
        "en": "Done, with unresolved items",
        "zh": "已完成，有未解决的项目",
        "zh-TW": "已完成，有未解決的項目",
        "ja": "完了（未解決の項目あり）",
        "ko": "완료 (해결되지 않은 항목 있음)",
    },
    "gui.state.cancelled": {
        "en": "Cancelled",
        "zh": "已取消",
        "zh-TW": "已取消",
        "ja": "キャンセル済み",
        "ko": "취소됨",
    },
    "gui.state.failed": {
        "en": "Failed",
        "zh": "失败",
        "zh-TW": "失敗",
        "ja": "失敗",
        "ko": "실패",
    },
    "gui.add.missing": {
        "en": "Not added, it does not exist: {path}",
        "zh": "未添加，路径不存在：{path}",
        "zh-TW": "未加入，路徑不存在：{path}",
        "ja": "存在しないため追加しませんでした: {path}",
        "ko": "존재하지 않아 추가하지 않았습니다: {path}",
    },
    # ---------- graphical program: checks at Start ----------
    "gui.failed.missing_path": {
        "en": "No longer there, or no longer the folder or file that was "
        "added: {path}",
        "zh": "路径已不存在，或已不是添加时的文件夹或文件：{path}",
        "zh-TW": "路徑已不存在，或已不是加入時的資料夾或檔案：{path}",
        "ja": "存在しないか、追加したときのフォルダーやファイルではなくなっています: {path}",
        "ko": "더 이상 없거나, 추가할 때의 폴더나 파일이 아닙니다: {path}",
    },
    "gui.failed.in_use": {
        "en": "Another running DeepUnzip is working on this folder: {root}",
        "zh": "另一个正在运行的深度解压正在处理这个文件夹：{root}",
        "zh-TW": "另一個正在執行的深度解壓正在處理這個資料夾：{root}",
        "ja": "実行中の別の DeepUnzip がこのフォルダーを処理しています: {root}",
        "ko": "실행 중인 다른 DeepUnzip이 이 폴더를 처리하고 있습니다: {root}",
    },
    # ---------- graphical program: the running batch ----------
    "gui.title.progress": {
        "en": "{done}/{total} – {product}",
        "zh": "{done}/{total} – {product}",
        "zh-TW": "{done}/{total} – {product}",
        "ja": "{done}/{total} – {product}",
        "ko": "{done}/{total} – {product}",
    },
    "gui.title.question": {
        "en": "Answer needed – {product}",
        "zh": "等待你的回答 – {product}",
        "zh-TW": "等待你的回答 – {product}",
        "ja": "回答を待っています – {product}",
        "ko": "응답을 기다리는 중 – {product}",
    },
    "gui.title.state": {
        "en": "{state} – {product}",
        "zh": "{state} – {product}",
        "zh-TW": "{state} – {product}",
        "ja": "{state} – {product}",
        "ko": "{state} – {product}",
    },
    "gui.batch.running": {
        "en": "Extracting…",
        "zh": "正在解压……",
        "zh-TW": "正在解壓縮……",
        "ja": "展開しています…",
        "ko": "압축을 푸는 중…",
    },
    "gui.batch.pausing": {
        "en": "Pausing after the current archive…",
        "zh": "当前压缩包完成后暂停……",
        "zh-TW": "目前的壓縮檔完成後暫停……",
        "ja": "現在のアーカイブが終わったら一時停止します…",
        "ko": "현재 압축 파일을 마친 뒤 일시 중지합니다…",
    },
    "gui.batch.paused": {
        "en": "Paused",
        "zh": "已暂停",
        "zh-TW": "已暫停",
        "ja": "一時停止中",
        "ko": "일시 중지됨",
    },
    "gui.batch.cancelling": {
        "en": "Cancelling; the current folder is being finished…",
        "zh": "正在取消；正在收尾当前文件夹……",
        "zh-TW": "正在取消；正在收尾目前的資料夾……",
        "ja": "キャンセルしています。現在のフォルダーを後始末中です…",
        "ko": "취소하는 중입니다. 현재 폴더를 마무리하고 있습니다…",
    },
    # ---------- graphical program: the result of an entry ----------
    "gui.result.resolved": {
        "en": "Everything was extracted.",
        "zh": "全部解压完成。",
        "zh-TW": "全部解壓縮完成。",
        "ja": "すべて展開しました。",
        "ko": "모두 압축을 풀었습니다.",
    },
    "gui.result.unresolved": {
        "en": "{count} items could not be extracted.",
        "en_one": "1 item could not be extracted.",
        "zh": "有 {count} 个项目未能解压。",
        "zh-TW": "有 {count} 個項目未能解壓縮。",
        "ja": "{count} 件を展開できませんでした。",
        "ko": "{count}개 항목의 압축을 풀지 못했습니다.",
    },
    "gui.result.cancelled": {
        "en": "Cancelled. What was finished is kept.",
        "zh": "已取消。已完成的部分已保留。",
        "zh-TW": "已取消。已完成的部分已保留。",
        "ja": "キャンセルしました。完了した分は残しています。",
        "ko": "취소했습니다. 완료된 부분은 그대로 둡니다.",
    },
    "gui.result.failed": {
        "en": "Not extracted: {reason}",
        "zh": "未解压：{reason}",
        "zh-TW": "未解壓縮：{reason}",
        "ja": "展開していません: {reason}",
        "ko": "압축을 풀지 않았습니다: {reason}",
    },
    "gui.place.input": {
        "en": "still in the input folder",
        "zh": "仍在输入文件夹中",
        "zh-TW": "仍在輸入資料夾中",
        "ja": "入力フォルダーに残っています",
        "ko": "입력 폴더에 그대로 있음",
    },
    "gui.place.output": {
        "en": "kept in the output folder: {location}",
        "zh": "已保留在输出文件夹：{location}",
        "zh-TW": "已保留在輸出資料夾：{location}",
        "ja": "出力フォルダーに保持: {location}",
        "ko": "출력 폴더에 보관: {location}",
    },
    "gui.place.discarded": {
        "en": "not kept; {source} is still in the input folder and produces "
        "it again",
        "zh": "未保留；{source} 仍在输入文件夹中，重新解压即可再次得到",
        "zh-TW": "未保留；{source} 仍在輸入資料夾中，重新解壓縮即可再次取得",
        "ja": "保持していません。{source} は入力フォルダーに残っており、再度展開すると得られます",
        "ko": "보관하지 않음. {source} 파일이 입력 폴더에 그대로 있으며, 다시 풀면 생성됩니다",
    },
    "gui.place.work_dir": {
        "en": "left in the work directory: {path}",
        "zh": "留在工作目录中：{path}",
        "zh-TW": "留在工作資料夾中：{path}",
        "ja": "作業フォルダーに残っています: {path}",
        "ko": "작업 폴더에 남아 있음: {path}",
    },
    # ---------- graphical program: the interrupted-run question ----------
    "gui.recovery.ask": {
        "en": "Revert these renames before starting?",
        "zh": "开始前回滚这些改名吗？",
        "zh-TW": "開始前還原這些改名嗎？",
        "ja": "開始前にこれらの名前変更を元に戻しますか?",
        "ko": "시작하기 전에 이 이름 변경을 되돌릴까요?",
    },
    # ---------- graphical program: the window (toolkit layer) ----------
    "gui.missing_toolkit": {
        "en": "The graphical program needs PySide6, which is not installed. "
        'Install the optional "gui" group: poetry install --with gui',
        "zh": "图形界面需要 PySide6，但尚未安装。请安装可选的 gui 依赖组："
        "poetry install --with gui",
        "zh-TW": "圖形介面需要 PySide6，但尚未安裝。請安裝選用的 gui 相依群組："
        "poetry install --with gui",
        "ja": "グラフィカル版には PySide6 が必要ですが、インストールされていません。"
        "オプションの gui グループをインストールしてください: poetry install --with gui",
        "ko": "그래픽 프로그램에는 PySide6가 필요하지만 설치되어 있지 않습니다. "
        "선택 그룹 gui를 설치하세요: poetry install --with gui",
    },
    # The version under the product name in the rail.
    "gui.rail.version": {
        "en": "v{version}",
        "zh": "v{version}",
        "zh-TW": "v{version}",
        "ja": "v{version}",
        "ko": "v{version}",
    },
    "gui.settings.about.author": {
        "en": "By {author}",
        "zh": "作者：{author}",
        "zh-TW": "作者：{author}",
        "ja": "作者：{author}",
        "ko": "만든 이: {author}",
    },
    # The overview of a waiting entry (gui/overview.py).
    "gui.overview.contents": {
        "en": "In this folder",
        "zh": "这个文件夹里",
        "zh-TW": "這個資料夾裡",
        "ja": "このフォルダーの中",
        "ko": "이 폴더 안",
    },
    "gui.overview.looking": {
        "en": "Looking into the folder…",
        "zh": "正在查看文件夹…",
        "zh-TW": "正在查看資料夾…",
        "ja": "フォルダーを確認しています…",
        "ko": "폴더를 살펴보는 중…",
    },
    "gui.overview.summary": {
        "en": "Archives: {archives} (multipart sets: {sets}), {size} in all",
        "zh": "压缩包 {archives} 个（其中分卷 {sets} 组），共 {size}",
        "zh-TW": "壓縮檔 {archives} 個（其中分卷 {sets} 組），共 {size}",
        "ja": "アーカイブ {archives} 個（うち分割 {sets} 組）、合計 {size}",
        "ko": "압축 파일 {archives}개(그중 분할 {sets}묶음), 모두 {size}",
    },
    "gui.overview.no_archives": {
        "en": "No archive found by name. Files with unusual names are checked "
        "when the run starts.",
        "zh": "按文件名没有找到压缩包。名字不寻常的文件会在开始后再检查。",
        "zh-TW": "依檔名沒有找到壓縮檔。名稱不尋常的檔案會在開始後再檢查。",
        "ja": "名前からはアーカイブが見つかりません。変わった名前のファイルは開始後に確認します。",
        "ko": "이름으로는 압축 파일을 찾지 못했습니다. 이름이 특이한 파일은 시작한 뒤에 확인합니다.",
    },
    "gui.overview.disguised_count": {
        "en": "{count} file names look disguised; they are restored when the "
        "run starts.",
        "en_one": "{count} file name looks disguised; it is restored when the "
        "run starts.",
        "zh": "{count} 个文件名疑似被伪装，开始后会尝试还原。",
        "zh-TW": "{count} 個檔名疑似被偽裝，開始後會嘗試還原。",
        "ja": "{count} 個のファイル名が偽装されているようです。開始後に元に戻します。",
        "ko": "파일 이름 {count}개가 위장된 것 같습니다. 시작하면 되돌립니다.",
    },
    "gui.overview.others": {
        "en": "Other files: {count} (not archives by name; checked at Start)",
        "zh": "其他文件 {count} 个（按名字不是压缩包，开始后会再检查）",
        "zh-TW": "其他檔案 {count} 個（依檔名不是壓縮檔，開始後會再檢查）",
        "ja": "その他のファイル {count} 個（名前ではアーカイブではありません。開始後に確認します）",
        "ko": "기타 파일 {count}개(이름으로는 압축 파일이 아님, 시작한 뒤에 확인)",
    },
    "gui.overview.volumes": {
        "en": "{count} volumes",
        "zh": "{count} 卷",
        "zh-TW": "{count} 卷",
        "ja": "全 {count} ボリューム",
        "ko": "볼륨 {count}개",
    },
    "gui.overview.disguised": {
        "en": "name looks disguised",
        "zh": "名字疑似被伪装",
        "zh-TW": "名稱疑似被偽裝",
        "ja": "名前が偽装されているよう",
        "ko": "이름이 위장된 듯함",
    },
    "gui.overview.more": {
        "en": "…and {count} more",
        "zh": "…还有 {count} 个",
        "zh-TW": "…還有 {count} 個",
        "ja": "…ほか {count} 個",
        "ko": "…외 {count}개",
    },
    "gui.overview.partial": {
        "en": "Only the first {count} files were looked at.",
        "zh": "只查看了前 {count} 个文件。",
        "zh-TW": "只查看了前 {count} 個檔案。",
        "ja": "最初の {count} 個のファイルだけを確認しました。",
        "ko": "처음 {count}개 파일만 확인했습니다.",
    },
    "gui.overview.unreadable": {
        "en": "The folder could not be read: {detail}",
        "zh": "无法读取文件夹：{detail}",
        "zh-TW": "無法讀取資料夾：{detail}",
        "ja": "フォルダーを読み取れませんでした: {detail}",
        "ko": "폴더를 읽을 수 없습니다: {detail}",
    },
    "gui.overview.plan": {
        "en": "When it runs",
        "zh": "开始后",
        "zh-TW": "開始後",
        "ja": "開始すると",
        "ko": "시작하면",
    },
    "gui.overview.passwords": {
        "en": "Passwords: tries {count} ({shared} global, {own} of this folder)",
        "zh": "密码：依次尝试 {count} 个（全局 {shared} 个，此文件夹 {own} 个）",
        "zh-TW": "密碼：依序嘗試 {count} 個（全域 {shared} 個，此資料夾 {own} 個）",
        "ja": "パスワード: {count} 個を順に試します（全体 {shared} 個、このフォルダー {own} 個）",
        "ko": "비밀번호: {count}개를 차례로 시도(전역 {shared}개, 이 폴더 {own}개)",
    },
    "gui.overview.no_passwords": {
        "en": "Passwords: none yet; a locked archive asks for one.",
        "zh": "密码：还没有；遇到加密的压缩包时会询问。",
        "zh-TW": "密碼：還沒有；遇到加密的壓縮檔時會詢問。",
        "ja": "パスワード: まだありません。暗号化されたアーカイブでは入力を求めます。",
        "ko": "비밀번호: 아직 없음. 암호가 걸린 압축 파일이면 물어봅니다.",
    },
    "gui.overview.recycle": {
        "en": "Originals: moved to the recycle bin once extracted; any that fail "
        "are kept.",
        "zh": "原文件：解开后移到回收站；没解开的保留。",
        "zh-TW": "原始檔：解開後移到資源回收筒；沒解開的保留。",
        "ja": "元のファイル: 展開後にごみ箱へ移動。展開できなかったものは残します。",
        "ko": "원본: 압축을 풀면 휴지통으로 이동, 풀지 못한 것은 남깁니다.",
    },
    "gui.overview.delete": {
        "en": "Originals: deleted permanently once extracted; any that fail are kept.",
        "zh": "原文件：解开后永久删除；没解开的保留。",
        "zh-TW": "原始檔：解開後永久刪除；沒解開的保留。",
        "ja": "元のファイル: 展開後に完全に削除。展開できなかったものは残します。",
        "ko": "원본: 압축을 풀면 영구 삭제, 풀지 못한 것은 남깁니다.",
    },
    # A path that lies in a queued folder: it is extracted with it.
    "gui.add.merged": {
        "en": "{path} is inside {root}, which is already queued: it is "
        "extracted with it.",
        "zh": "{path} 在已加入队列的 {root} 里面，会随它一起解压。",
        "zh-TW": "{path} 在已加入佇列的 {root} 裡面，會隨它一起解壓縮。",
        "ja": "{path} はキューにある {root} の中にあるため、一緒に展開されます。",
        "ko": "{path}은(는) 대기열에 있는 {root} 안에 있으므로 함께 압축 해제됩니다.",
    },
    # The queue's Clear: every entry that is not running.
    "gui.queue.clear": {
        "en": "Clear",
        "zh": "清空",
        "zh-TW": "清空",
        "ja": "クリア",
        "ko": "비우기",
    },
    "gui.queue.clear_tip": {
        "en": "Remove every entry that is not running. No file is changed.",
        "zh": "移除所有不在运行的条目，不会改动任何文件。",
        "zh-TW": "移除所有不在執行的項目，不會更動任何檔案。",
        "ja": "実行中でない項目をすべて取り除きます。ファイルは変更しません。",
        "ko": "실행 중이 아닌 항목을 모두 지웁니다. 파일은 바뀌지 않습니다.",
    },
    # Settings: where extracted files go by default.
    "gui.settings.output": {
        "en": "Extracted files go",
        "zh": "解压结果放到",
        "zh-TW": "解壓結果放到",
        "ja": "展開したファイルの保存先",
        "ko": "압축 해제한 파일 위치",
    },
    "gui.settings.output.inside": {
        "en": "Into each input folder (unzipped)",
        "zh": "每个输入文件夹里的 unzipped",
        "zh-TW": "每個輸入資料夾裡的 unzipped",
        "ja": "各入力フォルダーの中の unzipped",
        "ko": "각 입력 폴더 안의 unzipped",
    },
    "gui.settings.output.folder": {
        "en": "Into one folder, with a folder for each input folder",
        "zh": "统一放到一个文件夹，每个输入文件夹在里面各有一个子文件夹",
        "zh-TW": "統一放到一個資料夾，每個輸入資料夾在裡面各有一個子資料夾",
        "ja": "1 つのフォルダーにまとめる（入力フォルダーごとにフォルダーを作成）",
        "ko": "한 폴더에 모으기(입력 폴더마다 하위 폴더 생성)",
    },
    "gui.settings.output.change": {
        "en": "Change…",
        "zh": "更改…",
        "zh-TW": "變更…",
        "ja": "変更…",
        "ko": "변경…",
    },
    "gui.settings.output.dialog": {
        "en": "Folder for extracted files",
        "zh": "选择存放解压结果的文件夹",
        "zh-TW": "選擇存放解壓結果的資料夾",
        "ja": "展開したファイルの保存先フォルダー",
        "ko": "압축 해제한 파일을 둘 폴더",
    },
    "gui.settings.output.note": {
        "en": "Applies to folders that start afterwards. A folder chosen for "
        "one entry on the Tasks page wins.",
        "zh": "对之后开始的文件夹生效；在「任务」页给单个条目选的文件夹优先。",
        "zh-TW": "對之後開始的資料夾生效；在「任務」頁為單一項目選的資料夾優先。",
        "ja": "これから開始するフォルダーに適用されます。「タスク」ページで項目ごとに"
        "選んだフォルダーが優先されます。",
        "ko": "이후에 시작하는 폴더에 적용됩니다. '작업' 페이지에서 항목별로 고른 "
        "폴더가 우선합니다.",
    },
    "gui.nav.tasks": {
        "en": "Tasks",
        "zh": "任务",
        "zh-TW": "任務",
        "ja": "タスク",
        "ko": "작업",
    },
    "gui.link.project": {
        "en": "Project page",
        "zh": "项目主页",
        "zh-TW": "專案首頁",
        "ja": "プロジェクトページ",
        "ko": "프로젝트 페이지",
    },
    "gui.link.issue": {
        "en": "Report a problem",
        "zh": "反馈问题",
        "zh-TW": "回報問題",
        "ja": "問題を報告",
        "ko": "문제 신고",
    },
    "gui.link.tip": {
        "en": "Opens in your browser: {url}",
        "zh": "在浏览器中打开：{url}",
        "zh-TW": "在瀏覽器中開啟：{url}",
        "ja": "ブラウザーで開きます: {url}",
        "ko": "브라우저에서 엽니다: {url}",
    },
    "gui.queue.title": {
        "en": "Queue",
        "zh": "队列",
        "zh-TW": "佇列",
        "ja": "キュー",
        "ko": "대기열",
    },
    "gui.add.folder": {
        "en": "Add folder…",
        "zh": "添加文件夹…",
        "zh-TW": "加入資料夾…",
        "ja": "フォルダーを追加…",
        "ko": "폴더 추가…",
    },
    "gui.add.files": {
        "en": "Add files…",
        "zh": "添加文件…",
        "zh-TW": "加入檔案…",
        "ja": "ファイルを追加…",
        "ko": "파일 추가…",
    },
    "gui.add.hint": {
        "en": "You can also drop folders and files anywhere on the window.",
        "zh": "也可以把文件夹和文件拖到窗口的任意位置。",
        "zh-TW": "也可以把資料夾和檔案拖到視窗的任何位置。",
        "ja": "フォルダーやファイルをウィンドウにドロップしても追加できます。",
        "ko": "폴더와 파일을 창 아무 곳에나 끌어다 놓아도 됩니다.",
    },
    "gui.add.choose_folder": {
        "en": "Choose a folder to extract",
        "zh": "选择要解压的文件夹",
        "zh-TW": "選擇要解壓縮的資料夾",
        "ja": "展開するフォルダーを選択",
        "ko": "압축을 풀 폴더 선택",
    },
    "gui.add.choose_files": {
        "en": "Choose archives to extract",
        "zh": "选择要解压的压缩包",
        "zh-TW": "選擇要解壓縮的壓縮檔",
        "ja": "展開するアーカイブを選択",
        "ko": "압축을 풀 파일 선택",
    },
    "gui.empty.title": {
        "en": "Drop folders or archives here",
        "zh": "把文件夹或压缩包拖到这里",
        "zh-TW": "把資料夾或壓縮檔拖到這裡",
        "ja": "フォルダーやアーカイブをここにドロップ",
        "ko": "폴더나 압축 파일을 여기에 놓으세요",
    },
    "gui.empty.text": {
        "en": "Each folder becomes one task. Nothing is touched until you "
        "press Start.",
        "zh": "每个文件夹是一个任务。按下“开始”之前不会改动任何文件。",
        "zh-TW": "每個資料夾是一個任務。按下「開始」之前不會變更任何檔案。",
        "ja": "フォルダーごとに 1 つのタスクになります。「開始」を押すまで何も変更しません。",
        "ko": "폴더마다 작업 하나가 됩니다. '시작'을 누르기 전에는 아무것도 바꾸지 않습니다.",
    },
    "gui.action.start": {
        "en": "Start",
        "zh": "开始",
        "zh-TW": "開始",
        "ja": "開始",
        "ko": "시작",
    },
    "gui.action.start_count": {
        "en": "Start ({count})",
        "zh": "开始 ({count})",
        "zh-TW": "開始 ({count})",
        "ja": "開始 ({count})",
        "ko": "시작 ({count})",
    },
    "gui.action.start.tip": {
        "en": "Extract the waiting folders one after another",
        "zh": "依次解压等待中的文件夹",
        "zh-TW": "依序解壓縮等待中的資料夾",
        "ja": "待機中のフォルダーを順番に展開します",
        "ko": "대기 중인 폴더를 차례로 압축 풉니다",
    },
    "gui.action.pause": {
        "en": "Pause",
        "zh": "暂停",
        "zh-TW": "暫停",
        "ja": "一時停止",
        "ko": "일시 중지",
    },
    "gui.action.pause.tip": {
        "en": "Pause after the current archive",
        "zh": "当前压缩包完成后暂停",
        "zh-TW": "目前的壓縮檔完成後暫停",
        "ja": "現在のアーカイブが終わったら一時停止します",
        "ko": "현재 압축 파일을 마친 뒤 일시 중지합니다",
    },
    "gui.action.resume": {
        "en": "Resume",
        "zh": "继续",
        "zh-TW": "繼續",
        "ja": "再開",
        "ko": "계속",
    },
    "gui.action.cancel": {
        "en": "Cancel",
        "zh": "取消",
        "zh-TW": "取消",
        "ja": "キャンセル",
        "ko": "취소",
    },
    "gui.action.cancel.tip": {
        "en": "Stop now. What is finished is kept; waiting folders stay in "
        "the queue.",
        "zh": "立即停止。已完成的部分会保留，等待中的文件夹仍留在队列中。",
        "zh-TW": "立即停止。已完成的部分會保留，等待中的資料夾仍留在佇列中。",
        "ja": "すぐに停止します。完了した分は残り、待機中のフォルダーはキューに残ります。",
        "ko": "지금 중지합니다. 완료된 부분은 그대로 두고, 대기 중인 폴더는 대기열에 남습니다.",
    },
    "gui.entry.output": {
        "en": "Output to",
        "zh": "输出到",
        "zh-TW": "輸出到",
        "ja": "出力先",
        "ko": "출력 위치",
    },
    "gui.entry.change": {
        "en": "Change…",
        "zh": "更改…",
        "zh-TW": "變更…",
        "ja": "変更…",
        "ko": "변경…",
    },
    "gui.entry.default_output": {
        "en": "Use default",
        "zh": "恢复默认",
        "zh-TW": "恢復預設",
        "ja": "既定に戻す",
        "ko": "기본값 사용",
    },
    "gui.entry.choose_output": {
        "en": "Choose the output folder",
        "zh": "选择输出文件夹",
        "zh-TW": "選擇輸出資料夾",
        "ja": "出力フォルダーを選択",
        "ko": "출력 폴더 선택",
    },
    "gui.entry.added": {
        "en": "Added for this folder",
        "zh": "为此文件夹添加的项目",
        "zh-TW": "為此資料夾加入的項目",
        "ja": "このフォルダーに追加した項目",
        "ko": "이 폴더에 추가한 항목",
    },
    "gui.entry.waiting_hint": {
        "en": "Nothing in this folder is touched until you press Start.",
        "zh": "按下“开始”之前，不会改动此文件夹中的任何文件。",
        "zh-TW": "按下「開始」之前，不會變更此資料夾中的任何檔案。",
        "ja": "「開始」を押すまで、このフォルダーの内容は変更されません。",
        "ko": "'시작'을 누르기 전에는 이 폴더의 어떤 것도 바꾸지 않습니다.",
    },
    "gui.entry.remove": {
        "en": "Remove from queue",
        "zh": "从队列移除",
        "zh-TW": "從佇列移除",
        "ja": "キューから削除",
        "ko": "대기열에서 제거",
    },
    "gui.running.done": {
        "en": "{count} finished",
        "zh": "已完成 {count} 个",
        "zh-TW": "已完成 {count} 個",
        "ja": "完了 {count} 件",
        "ko": "완료 {count}개",
    },
    "gui.running.pending": {
        "en": "{count} pending",
        "zh": "待处理 {count} 个",
        "zh-TW": "待處理 {count} 個",
        "ja": "残り {count} 件",
        "ko": "남은 {count}개",
    },
    "gui.running.no_current": {
        "en": "No archive in progress",
        "zh": "当前没有正在处理的压缩包",
        "zh-TW": "目前沒有正在處理的壓縮檔",
        "ja": "処理中のアーカイブはありません",
        "ko": "처리 중인 압축 파일이 없습니다",
    },
    "gui.running.no_lines": {
        "en": "Nothing finished yet.",
        "zh": "还没有完成的项目。",
        "zh-TW": "還沒有完成的項目。",
        "ja": "完了した項目はまだありません。",
        "ko": "아직 완료된 항목이 없습니다.",
    },
    "gui.section.archives": {
        "en": "Archives",
        "zh": "压缩包",
        "zh-TW": "壓縮檔",
        "ja": "アーカイブ",
        "ko": "압축 파일",
    },
    "gui.section.messages": {
        "en": "Messages",
        "zh": "消息",
        "zh-TW": "訊息",
        "ja": "メッセージ",
        "ko": "메시지",
    },
    "gui.section.unresolved": {
        "en": "Not extracted",
        "zh": "未解压的项目",
        "zh-TW": "未解壓縮的項目",
        "ja": "展開できなかった項目",
        "ko": "압축을 풀지 못한 항목",
    },
    "gui.section.lineage": {
        "en": "Extracted",
        "zh": "已解压的项目",
        "zh-TW": "已解壓縮的項目",
        "ja": "展開した項目",
        "ko": "압축을 푼 항목",
    },
    "gui.section.summary": {
        "en": "Summary",
        "zh": "摘要",
        "zh-TW": "摘要",
        "ja": "概要",
        "ko": "요약",
    },
    "gui.result.open_output": {
        "en": "Open output folder",
        "zh": "打开输出文件夹",
        "zh-TW": "開啟輸出資料夾",
        "ja": "出力フォルダーを開く",
        "ko": "출력 폴더 열기",
    },
    "gui.result.requeue": {
        "en": "Queue again",
        "zh": "重新加入队列",
        "zh-TW": "重新加入佇列",
        "ja": "もう一度キューに追加",
        "ko": "다시 대기열에 추가",
    },
    "gui.result.open_failed": {
        "en": "Could not open the folder: {path}",
        "zh": "无法打开文件夹：{path}",
        "zh-TW": "無法開啟資料夾：{path}",
        "ja": "フォルダーを開けませんでした: {path}",
        "ko": "폴더를 열 수 없습니다: {path}",
    },
    "gui.password.window": {
        "en": "Password needed",
        "zh": "需要密码",
        "zh-TW": "需要密碼",
        "ja": "パスワードが必要です",
        "ko": "비밀번호 필요",
    },
    "gui.password.root": {
        "en": "Folder",
        "zh": "文件夹",
        "zh-TW": "資料夾",
        "ja": "フォルダー",
        "ko": "폴더",
    },
    "gui.password.archive": {
        "en": "Archive",
        "zh": "压缩包",
        "zh-TW": "壓縮檔",
        "ja": "アーカイブ",
        "ko": "압축 파일",
    },
    "gui.password.placeholder": {
        "en": "Password",
        "zh": "密码",
        "zh-TW": "密碼",
        "ja": "パスワード",
        "ko": "비밀번호",
    },
    "gui.password.note": {
        "en": "The password is shown as you type. If it opens the archive, "
        "it is saved to the book chosen below, if you choose one; with "
        '"this run only" it is saved nowhere.',
        "zh": "输入的密码以明文显示。如果能打开压缩包，会保存到下面选择的密码本（如果选了的话）；"
        "选择“仅在本次运行中使用”则不保存。",
        "zh-TW": "輸入的密碼以明文顯示。如果能開啟壓縮檔，會儲存到下面選擇的密碼本（如果選了的話）；"
        "選擇「僅在本次執行中使用」則不儲存。",
        "ja": "入力したパスワードはそのまま表示されます。アーカイブを開けた場合は、"
        "下でパスワード帳を選んでいればそこに保存します。「今回の実行だけ使う」では保存しません。",
        "ko": "입력한 비밀번호는 그대로 표시됩니다. 압축 파일이 열리면 아래에서 비밀번호 "
        '목록을 고른 경우 그곳에 저장합니다. "이번 실행에서만 사용"을 고르면 저장하지 않습니다.',
    },
    "gui.password.save_global": {
        "en": "Save to the global password book",
        "zh": "保存到全局密码本",
        "zh-TW": "儲存到全域密碼本",
        "ja": "全体のパスワード帳に保存",
        "ko": "전역 비밀번호 목록에 저장",
    },
    "gui.password.save_folder": {
        "en": "Save to this folder's password book",
        "zh": "保存到此文件夹的密码本",
        "zh-TW": "儲存到此資料夾的密碼本",
        "ja": "このフォルダーのパスワード帳に保存",
        "ko": "이 폴더의 비밀번호 목록에 저장",
    },
    "gui.password.use": {
        "en": "Use this password",
        "zh": "使用此密码",
        "zh-TW": "使用此密碼",
        "ja": "このパスワードを使う",
        "ko": "이 비밀번호 사용",
    },
    "gui.password.skip": {
        "en": "Skip this archive",
        "zh": "跳过此压缩包",
        "zh-TW": "略過此壓縮檔",
        "ja": "このアーカイブをスキップ",
        "ko": "이 압축 파일 건너뛰기",
    },
    "gui.password.skip_all": {
        "en": "Skip and do not ask again",
        "zh": "跳过，且不再询问",
        "zh-TW": "略過，且不再詢問",
        "ja": "スキップして以後は確認しない",
        "ko": "건너뛰고 다시 묻지 않기",
    },
    "gui.password.skip_all.tip": {
        "en": "No more password questions until this batch has finished",
        "zh": "本批任务结束前不再询问密码",
        "zh-TW": "本批任務結束前不再詢問密碼",
        "ja": "このバッチが終わるまでパスワードを確認しません",
        "ko": "이번 일괄 작업이 끝날 때까지 비밀번호를 묻지 않습니다",
    },
    "gui.recovery.window": {
        "en": "Interrupted run",
        "zh": "上次运行被中断",
        "zh-TW": "上次執行被中斷",
        "ja": "中断された実行",
        "ko": "중단된 실행",
    },
    "gui.recovery.keep": {
        "en": "Keep the names",
        "zh": "保留现在的文件名",
        "zh-TW": "保留目前的檔名",
        "ja": "名前をそのままにする",
        "ko": "이름 그대로 두기",
    },
    "gui.recovery.revert": {
        "en": "Revert the renames",
        "zh": "回滚改名",
        "zh-TW": "還原改名",
        "ja": "名前変更を元に戻す",
        "ko": "이름 변경 되돌리기",
    },
    "gui.close.window": {
        "en": "Close the program",
        "zh": "关闭程序",
        "zh-TW": "關閉程式",
        "ja": "プログラムを閉じる",
        "ko": "프로그램 닫기",
    },
    "gui.close.title": {
        "en": "Extraction is still running.",
        "zh": "解压仍在进行。",
        "zh-TW": "解壓縮仍在進行。",
        "ja": "展開はまだ実行中です。",
        "ko": "아직 압축을 푸는 중입니다.",
    },
    "gui.close.text": {
        "en": "Closing cancels the run. What is finished is kept, and the "
        "program exits once the current folder has been finished in order.",
        "zh": "关闭会取消本次运行。已完成的部分会保留，当前文件夹收尾完成后程序退出。",
        "zh-TW": "關閉會取消本次執行。已完成的部分會保留，目前的資料夾收尾完成後程式結束。",
        "ja": "閉じると実行をキャンセルします。完了した分は残り、現在のフォルダーの"
        "後始末が終わるとプログラムを終了します。",
        "ko": "닫으면 실행이 취소됩니다. 완료된 부분은 그대로 두고, 현재 폴더를 마무리한 뒤 "
        "프로그램을 종료합니다.",
    },
    "gui.close.confirm": {
        "en": "Cancel and exit",
        "zh": "取消并退出",
        "zh-TW": "取消並結束",
        "ja": "キャンセルして終了",
        "ko": "취소하고 종료",
    },
    "gui.close.stay": {
        "en": "Keep running",
        "zh": "继续运行",
        "zh-TW": "繼續執行",
        "ja": "実行を続ける",
        "ko": "계속 실행",
    },
    # ---------- gui: password books ----------
    "gui.nav.passwords": {
        "en": "Global passwords",
        "zh": "全局密码",
        "zh-TW": "全域密碼",
        "ja": "全体のパスワード",
        "ko": "전역 비밀번호",
    },
    "gui.books.tab.state": {
        "en": "Overview",
        "zh": "概览",
        "zh-TW": "概覽",
        "ja": "概要",
        "ko": "개요",
    },
    "gui.books.tab.folder": {
        "en": "Folder passwords",
        "zh": "文件夹密码",
        "zh-TW": "資料夾密碼",
        "ja": "フォルダーのパスワード",
        "ko": "폴더 비밀번호",
    },
    "gui.books.folder.file": {
        "en": "This folder's password book",
        "zh": "此文件夹的密码本",
        "zh-TW": "此資料夾的密碼本",
        "ja": "このフォルダーのパスワード帳",
        "ko": "이 폴더의 비밀번호 목록",
    },
    "gui.books.global.file": {
        "en": "Global password book",
        "zh": "全局密码本",
        "zh-TW": "全域密碼本",
        "ja": "全体のパスワード帳",
        "ko": "전역 비밀번호 목록",
    },
    "gui.books.folder.global_count": {
        "en": "{count} global passwords are also tried on this folder, before these.",
        "en_one": "{count} global password is also tried on this folder, "
        "before these.",
        "zh": "另有 {count} 个全局密码也会用于此文件夹，并且先于这里的密码尝试。",
        "zh-TW": "另有 {count} 個全域密碼也會用於此資料夾，並且先於這裡的密碼嘗試。",
        "ja": "全体のパスワード {count} 件もこのフォルダーに使い、ここのパスワードより先に試します。",
        "ko": "전역 비밀번호 {count}개도 이 폴더에 사용하며, 여기의 비밀번호보다 먼저 시도합니다.",
    },
    "gui.books.folder.global_none": {
        "en": "The global book is empty: only this folder's passwords are tried.",
        "zh": "全局密码本是空的：只会尝试此文件夹的密码。",
        "zh-TW": "全域密碼本是空的：只會嘗試此資料夾的密碼。",
        "ja": "全体のパスワード帳は空です。このフォルダーのパスワードだけを試します。",
        "ko": "전역 비밀번호 목록이 비어 있습니다. 이 폴더의 비밀번호만 시도합니다.",
    },
    "gui.books.open_global": {
        "en": "Open global passwords",
        "zh": "打开全局密码",
        "zh-TW": "開啟全域密碼",
        "ja": "全体のパスワードを開く",
        "ko": "전역 비밀번호 열기",
    },
    "gui.books.folder.linked_out": {
        "en": "{path} is a link to a file that is not directly in this folder, "
        "so it is not used as this folder's book: nothing is saved through "
        "this folder's book.",
        "zh": "{path} 是一个链接，指向的文件不直接位于此文件夹中，因此不作为此文件夹的密码本："
        "不会通过此文件夹的密码本保存任何内容。",
        "zh-TW": "{path} 是一個連結，指向的檔案不直接位於此資料夾中，因此不作為此資料夾的密碼本："
        "不會透過此資料夾的密碼本儲存任何內容。",
        "ja": "{path} はこのフォルダーの直下にないファイルへのリンクのため、"
        "このフォルダーのパスワード帳としては使いません。このフォルダーのパスワード帳を通して"
        "保存されるものはありません。",
        "ko": "{path}은(는) 이 폴더 바로 안에 있지 않은 파일을 가리키는 링크이므로 "
        "이 폴더의 목록으로 쓰지 않습니다. 이 폴더의 목록을 통해서는 아무것도 저장되지 않습니다.",
    },
    "gui.books.folder.is_global": {
        "en": "This folder is where the program keeps your files: its "
        "passwords.txt is the global book, which is edited on the Global "
        "passwords page.",
        "zh": "此文件夹就是程序保存你的文件的地方：它的 passwords.txt 就是全局密码本，请在「全局密码」页面编辑。",
        "zh-TW": "此資料夾就是程式保存你的檔案的地方：它的 passwords.txt 就是全域密碼本，請在「全域密碼」頁面編輯。",
        "ja": "このフォルダーはプログラムがあなたのファイルを保存する場所です。その passwords.txt が"
        "全体のパスワード帳で、「全体のパスワード」ページで編集します。",
        "ko": "이 폴더는 프로그램이 내 파일을 보관하는 곳입니다. 이 폴더의 passwords.txt가 전역 비밀번호 "
        "목록이며, '전역 비밀번호' 페이지에서 편집합니다.",
    },
    "gui.books.folder.no_file": {
        "en": "This folder has no passwords.txt yet. It is created when you "
        "add the first password.",
        "zh": "此文件夹还没有 passwords.txt。添加第一个密码时会创建它。",
        "zh-TW": "此資料夾還沒有 passwords.txt。新增第一個密碼時會建立它。",
        "ja": "このフォルダーにはまだ passwords.txt がありません。最初のパスワードを"
        "追加したときに作成します。",
        "ko": "이 폴더에는 아직 passwords.txt가 없습니다. 첫 비밀번호를 추가할 때 만듭니다.",
    },
    "gui.books.folder.empty": {
        "en": "This folder's book holds no password.",
        "zh": "此文件夹的密码本里没有密码。",
        "zh-TW": "此資料夾的密碼本裡沒有密碼。",
        "ja": "このフォルダーのパスワード帳にパスワードはありません。",
        "ko": "이 폴더의 비밀번호 목록에 비밀번호가 없습니다.",
    },
    "gui.books.global.empty": {
        "en": "The global book holds no password.",
        "zh": "全局密码本里没有密码。",
        "zh-TW": "全域密碼本裡沒有密碼。",
        "ja": "全体のパスワード帳にパスワードはありません。",
        "ko": "전역 비밀번호 목록에 비밀번호가 없습니다.",
    },
    "gui.books.global.intro": {
        "en": "These passwords are tried on every folder, before the folder's "
        "own passwords. A folder's own passwords are edited on the Folder "
        "passwords tab of its entry on the Tasks page.",
        "zh": "这些密码会用于每个文件夹，并且先于文件夹自己的密码尝试。"
        "文件夹自己的密码，在「任务」页面选中该条目后，在「文件夹密码」标签页里编辑。",
        "zh-TW": "這些密碼會用於每個資料夾，並且先於資料夾自己的密碼嘗試。"
        "資料夾自己的密碼，在「任務」頁面選取該項目後，在「資料夾密碼」分頁裡編輯。",
        "ja": "これらのパスワードはすべてのフォルダーに使い、フォルダー自身の"
        "パスワードより先に試します。フォルダー自身のパスワードは、「タスク」ページで"
        "その項目を選び、「フォルダーのパスワード」タブで編集します。",
        "ko": "이 비밀번호는 모든 폴더에 사용하며, 폴더 자신의 비밀번호보다 먼저 "
        "시도합니다. 폴더 자신의 비밀번호는 '작업' 페이지에서 해당 항목을 선택한 뒤 "
        "'폴더 비밀번호' 탭에서 편집합니다.",
    },
    "gui.books.stale": {
        "en": "The password list has changed since this entry finished: the "
        "numbers in its result may no longer match the numbers here.",
        "zh": "此条目完成后密码列表有改动：结果里的密码序号可能与这里的序号对不上。",
        "zh-TW": "此項目完成後密碼清單有變動：結果裡的密碼序號可能與這裡的序號對不上。",
        "ja": "この項目の完了後にパスワードの一覧が変わりました。結果に表示された"
        "番号は、ここの番号と一致しないことがあります。",
        "ko": "이 항목이 끝난 뒤 비밀번호 목록이 바뀌었습니다. 결과에 표시된 번호가 "
        "여기의 번호와 맞지 않을 수 있습니다.",
    },
    "gui.books.section": {
        "en": "Passwords",
        "zh": "密码",
        "zh-TW": "密碼",
        "ja": "パスワード",
        "ko": "비밀번호",
    },
    "gui.books.add.placeholder": {
        "en": "New password",
        "zh": "新密码",
        "zh-TW": "新密碼",
        "ja": "新しいパスワード",
        "ko": "새 비밀번호",
    },
    "gui.books.add": {
        "en": "Add",
        "zh": "添加",
        "zh-TW": "新增",
        "ja": "追加",
        "ko": "추가",
    },
    "gui.books.note": {
        "en": "Passwords are shown as text. Every change is saved at once.",
        "zh": "密码以明文显示。每次修改都会立即保存。",
        "zh-TW": "密碼以明文顯示。每次修改都會立即儲存。",
        "ja": "パスワードはそのまま表示されます。変更はすぐに保存します。",
        "ko": "비밀번호는 그대로 표시됩니다. 변경할 때마다 바로 저장합니다.",
    },
    "gui.books.remove": {
        "en": "Remove",
        "zh": "移除",
        "zh-TW": "移除",
        "ja": "削除",
        "ko": "삭제",
    },
    "gui.books.move": {
        "en": "Move to global",
        "zh": "移到全局",
        "zh-TW": "移到全域",
        "ja": "全体へ移動",
        "ko": "전역으로 이동",
    },
    "gui.books.move.tip": {
        "en": "Take it out of this folder's book and add it to the global book",
        "zh": "从此文件夹的密码本移除，并加入全局密码本",
        "zh-TW": "從此資料夾的密碼本移除，並加入全域密碼本",
        "ja": "このフォルダーのパスワード帳から外し、全体のパスワード帳に追加します",
        "ko": "이 폴더의 목록에서 빼고 전역 비밀번호 목록에 추가합니다",
    },
    "gui.books.also_global": {
        "en": "also in the global book",
        "zh": "全局密码本里也有",
        "zh-TW": "全域密碼本裡也有",
        "ja": "全体のパスワード帳にもあります",
        "ko": "전역 목록에도 있음",
    },
    "gui.password.folder_linked_out": {
        "en": "This folder's passwords.txt is a link to a file that is not "
        "directly in the folder, so a password cannot be saved for this "
        "folder alone. You can use it for this run only.",
        "zh": "此文件夹的 passwords.txt 是一个链接，指向的文件不直接位于文件夹中，"
        "因此无法只为此文件夹保存密码。可以只在本次运行中使用它。",
        "zh-TW": "此資料夾的 passwords.txt 是一個連結，指向的檔案不直接位於資料夾中，"
        "因此無法只為此資料夾儲存密碼。可以只在本次執行中使用它。",
        "ja": "このフォルダーの passwords.txt はフォルダーの直下にないファイルへのリンクのため、"
        "このフォルダー専用にパスワードを保存できません。今回の実行だけ使うことはできます。",
        "ko": "이 폴더의 passwords.txt는 폴더 바로 안에 있지 않은 파일을 가리키는 링크이므로 "
        "이 폴더 전용으로 비밀번호를 저장할 수 없습니다. 이번 실행에서만 사용할 수 있습니다.",
    },
    "gui.password.save_run": {
        "en": "Use for this run only (save nowhere)",
        "zh": "仅在本次运行中使用（不保存）",
        "zh-TW": "僅在本次執行中使用（不儲存）",
        "ja": "今回の実行だけ使う（保存しない）",
        "ko": "이번 실행에서만 사용(저장하지 않음)",
    },
    "gui.password.folder_is_global": {
        "en": "This folder is the data folder: its passwords are the global "
        "ones, so a password that works is saved to the global book.",
        "zh": "此文件夹就是数据文件夹：它的密码就是全局密码，因此可用的密码会保存到全局密码本。",
        "zh-TW": "此資料夾就是設定檔資料夾：它的密碼就是全域密碼，因此可用的密碼會儲存到全域密碼本。",
        "ja": "このフォルダーはデータフォルダーです。そのパスワードは全体のパスワードなので、"
        "使えたパスワードは全体のパスワード帳に保存されます。",
        "ko": "이 폴더는 데이터 폴더입니다. 이 폴더의 비밀번호는 전체 비밀번호이므로 "
        "작동한 비밀번호는 전체 비밀번호 목록에 저장됩니다.",
    },
    "gui.books.show_more": {
        "en": "Show {count} more ({hidden} not shown)",
        "zh": "再显示 {count} 个（还有 {hidden} 个未显示）",
        "zh-TW": "再顯示 {count} 個（還有 {hidden} 個未顯示）",
        "ja": "さらに {count} 個表示（未表示 {hidden} 個）",
        "ko": "{count}개 더 보기 (표시되지 않은 항목 {hidden}개)",
    },
    "gui.books.busy": {
        "en": "Another program is saving {path} right now. Try again in a moment.",
        "zh": "另一个程序正在保存 {path}，请稍后再试。",
        "zh-TW": "另一個程式正在儲存 {path}，請稍後再試。",
        "ja": "別のプログラムが {path} を保存中です。少し待ってからもう一度お試しください。",
        "ko": "다른 프로그램이 지금 {path}을(를) 저장하고 있습니다. 잠시 후 다시 시도하세요.",
    },
    "gui.books.duplicate": {
        "en": "This password is already in the book.",
        "zh": "密码本里已经有这个密码。",
        "zh-TW": "密碼本裡已經有這個密碼。",
        "ja": "このパスワードはすでにパスワード帳にあります。",
        "ko": "이 비밀번호는 이미 목록에 있습니다.",
    },
    "gui.books.confirm.text": {
        "en": "Remove this password from the global book? "
        "Other folders may rely on it.",
        "zh": "要从全局密码本移除这个密码吗？其他文件夹可能也要用它。",
        "zh-TW": "要從全域密碼本移除這個密碼嗎？其他資料夾可能也要用它。",
        "ja": "このパスワードを全体のパスワード帳から削除しますか？"
        "ほかのフォルダーで必要な場合があります。",
        "ko": "이 비밀번호를 전역 비밀번호 목록에서 삭제할까요? 다른 폴더에서 필요할 수 "
        "있습니다.",
    },
    "gui.books.confirm.keep": {
        "en": "Keep",
        "zh": "保留",
        "zh-TW": "保留",
        "ja": "残す",
        "ko": "유지",
    },
    # ---------- gui: settings ----------
    "gui.nav.settings": {
        "en": "Settings",
        "zh": "设置",
        "zh-TW": "設定",
        "ja": "設定",
        "ko": "설정",
    },
    "gui.settings.language": {
        "en": "Language",
        "zh": "语言",
        "zh-TW": "語言",
        "ja": "言語",
        "ko": "언어",
    },
    "gui.settings.language.system": {
        "en": "Follow the system",
        "zh": "跟随系统",
        "zh-TW": "跟隨系統",
        "ja": "システムに合わせる",
        "ko": "시스템 언어 따르기",
    },
    # Each language is named in its own language, whatever the run's is.
    "gui.settings.language.en": {
        "en": "English",
        "zh": "English",
        "zh-TW": "English",
        "ja": "English",
        "ko": "English",
    },
    "gui.settings.language.zh": {
        "en": "简体中文",
        "zh": "简体中文",
        "zh-TW": "简体中文",
        "ja": "简体中文",
        "ko": "简体中文",
    },
    "gui.settings.language.zh-TW": {
        "en": "繁體中文",
        "zh": "繁體中文",
        "zh-TW": "繁體中文",
        "ja": "繁體中文",
        "ko": "繁體中文",
    },
    "gui.settings.language.ja": {
        "en": "日本語",
        "zh": "日本語",
        "zh-TW": "日本語",
        "ja": "日本語",
        "ko": "日本語",
    },
    "gui.settings.language.ko": {
        "en": "한국어",
        "zh": "한국어",
        "zh-TW": "한국어",
        "ja": "한국어",
        "ko": "한국어",
    },
    "gui.settings.language.restart": {
        "en": "A changed language applies the next time the program starts.",
        "zh": "更改语言后，下次启动程序时生效。",
        "zh-TW": "變更語言後，下次啟動程式時生效。",
        "ja": "言語の変更は、次回プログラムを起動したときに反映されます。",
        "ko": "언어를 바꾸면 다음에 프로그램을 시작할 때 적용됩니다.",
    },
    "gui.settings.language.override": {
        "en": "The environment variable {variable} is set ({language}) and "
        "comes before this choice.",
        "zh": "环境变量 {variable} 的设置（{language}）优先于这里的选择。",
        "zh-TW": "環境變數 {variable} 的設定（{language}）優先於這裡的選擇。",
        "ja": "環境変数 {variable} の設定（{language}）が、この選択より優先されます。",
        "ko": "환경 변수 {variable}의 설정({language})이 이 선택보다 우선합니다.",
    },
    "gui.settings.originals": {
        "en": "Extracted originals",
        "zh": "已解压的原文件",
        "zh-TW": "已解壓縮的原始檔",
        "ja": "展開済みの元ファイル",
        "ko": "압축을 푼 원본 파일",
    },
    "gui.settings.originals.recycle": {
        "en": "Move to the recycle bin",
        "zh": "移到回收站",
        "zh-TW": "移到資源回收筒",
        "ja": "ごみ箱に移動",
        "ko": "휴지통으로 이동",
    },
    "gui.settings.originals.permanent": {
        "en": "Delete permanently",
        "zh": "永久删除",
        "zh-TW": "永久刪除",
        "ja": "完全に削除",
        "ko": "영구 삭제",
    },
    "gui.settings.originals.note": {
        "en": "Applies to folders that start after the change. A folder that "
        "is running keeps the choice it started with.",
        "zh": "对更改后才开始的文件夹生效，正在运行的文件夹沿用开始时的选择。",
        "zh-TW": "對變更後才開始的資料夾生效，正在執行的資料夾沿用開始時的選擇。",
        "ja": "変更後に開始するフォルダーに適用されます。実行中のフォルダーは開始時の選択のままです。",
        "ko": "변경한 뒤에 시작하는 폴더에 적용됩니다. 실행 중인 폴더는 시작할 때의 선택을 유지합니다.",
    },
    "gui.settings.confirm.title": {
        "en": "Delete extracted originals permanently?",
        "zh": "永久删除已解压的原文件？",
        "zh-TW": "永久刪除已解壓縮的原始檔？",
        "ja": "展開済みの元ファイルを完全に削除しますか？",
        "ko": "압축을 푼 원본 파일을 영구 삭제할까요?",
    },
    "gui.settings.confirm.text": {
        "en": "They will not go to the recycle bin and cannot be brought back. "
        "This applies to folders that start from now on.",
        "zh": "原文件不会进入回收站，删除后无法恢复。此选择对之后开始的文件夹生效。",
        "zh-TW": "原始檔不會進入資源回收筒，刪除後無法復原。此選擇對之後開始的資料夾生效。",
        "ja": "元ファイルはごみ箱に移されず、削除後は元に戻せません。この選択は、これから開始するフォルダーに適用されます。",
        "ko": "원본 파일은 휴지통으로 가지 않으며 삭제한 뒤에는 되돌릴 수 없습니다. 이 선택은 지금부터 시작하는 폴더에 적용됩니다.",
    },
    "gui.settings.confirm.keep": {
        "en": "Keep the recycle bin",
        "zh": "继续使用回收站",
        "zh-TW": "繼續使用資源回收筒",
        "ja": "ごみ箱を使い続ける",
        "ko": "휴지통 계속 사용",
    },
    "gui.settings.save_failed": {
        "en": "Could not save the settings to {path} ({error}). Your choices "
        "apply until the program closes.",
        "zh": "无法把设置保存到 {path}（{error}）。你的选择在程序关闭前仍然有效。",
        "zh-TW": "無法把設定儲存到 {path}（{error}）。你的選擇在程式關閉前仍然有效。",
        "ja": "設定を {path} に保存できませんでした（{error}）。選択した内容は、プログラムを閉じるまで有効です。",
        "ko": "설정을 {path}에 저장하지 못했습니다 ({error}). 선택한 내용은 프로그램을 닫을 때까지 적용됩니다.",
    },
    "gui.settings.open": {
        "en": "Opening archives & default archiver",
        "zh": "打开压缩包与默认解压软件",
        "zh-TW": "開啟壓縮檔與預設解壓軟體",
        "ja": "アーカイブの起動と既定の展開アプリ",
        "ko": "압축 파일 열기 및 기본 압축 해제 앱",
    },
    "gui.settings.open.auto_extract": {
        "en": "Start extracting automatically when opened from the system",
        "zh": "双击或通过系统打开文件时自动开始解压",
        "zh-TW": "雙擊或透過系統開啟檔案時自動開始解壓",
        "ja": "システムからファイルを開いたときに自動で展開を始める",
        "ko": "시스템에서 파일을 열면 자동으로 압축 해제 시작",
    },
    "gui.settings.open.auto_close": {
        "en": "Close the window when automatic extraction finishes without issues",
        "zh": "自动解压全部成功后自动关闭窗口",
        "zh-TW": "自動解壓全部成功後自動關閉視窗",
        "ja": "自動展開がすべて問題なく終わったらウィンドウを閉じる",
        "ko": "자동 압축 해제가 문제없이 끝나면 창 자동으로 닫기",
    },
    "gui.settings.open.note": {
        "en": "Applies to double-click, Open With, and program arguments. "
        "Dragging files onto the window still only queues them. If anything "
        "is unresolved, fails, or is cancelled, the window stays open.",
        "zh": "适用于双击、右键“打开方式”或命令行传入的文件；拖入窗口仍只加入队列。"
        "若有未解决项、失败或取消，窗口会保持打开。",
        "zh-TW": "適用於雙擊、右鍵「開啟檔案」或命令列傳入的檔案；拖入視窗仍只加入佇列。"
        "若有未解決項目、失敗或取消，視窗會保持開啟。",
        "ja": "ダブルクリック、「このアプリケーションで開く」、引数で渡したファイルに適用されます。"
        "ウィンドウへのドラッグはこれまで通りキューに追加するだけです。"
        "未解決・失敗・キャンセルがある場合はウィンドウを閉じません。",
        "ko": "더블 클릭, 연결 프로그램, 실행 인자로 연 파일에 적용됩니다. "
        "창에 끌어다 놓은 파일은 계속 대기열에만 추가됩니다. "
        "미해결 항목, 실패, 취소가 있으면 창을 닫지 않습니다.",
    },
    "gui.settings.default_app": {
        "en": "Default archiver",
        "zh": "默认解压缩软件",
        "zh-TW": "預設解壓縮軟體",
        "ja": "既定の展開アプリ",
        "ko": "기본 압축 해제 앱",
    },
    "gui.settings.default_app.summary_none": {
        "en": "Not set as the default archiver.",
        "zh": "尚未设为任何格式的默认解压软件。",
        "zh-TW": "尚未設為任何格式的預設解壓軟體。",
        "ja": "どの形式にも既定のアプリとして設定されていません。",
        "ko": "아직 어떤 형식의 기본 앱으로도 설정되지 않았습니다.",
    },
    "gui.settings.default_app.summary_some": {
        "en": "Default for {count} of {total} formats.",
        "zh": "已设为 {count} / {total} 种格式的默认解压软件。",
        "zh-TW": "已設為 {count} / {total} 種格式的預設解壓軟體。",
        "ja": "{total} 形式中 {count} 形式の既定のアプリです。",
        "ko": "{total}개 형식 중 {count}개 형식의 기본 앱입니다.",
    },
    "gui.settings.default_app.summary_all": {
        "en": "Default for all {total} formats.",
        "zh": "已设为全部 {total} 种格式的默认解压软件。",
        "zh-TW": "已設為全部 {total} 種格式的預設解壓軟體。",
        "ja": "全 {total} 形式の既定のアプリに設定されています。",
        "ko": "전체 {total}개 형식의 기본 앱으로 설정되어 있습니다.",
    },
    "gui.settings.default_app.summary_unavailable": {
        "en": "Available in the packaged application.",
        "zh": "仅打包版程序支持设为系统默认解压软件。",
        "zh-TW": "僅打包版程式支援設為系統預設解壓軟體。",
        "ja": "既定のアプリ設定はパッケージ版で利用できます。",
        "ko": "기본 앱 설정은 패키지 버전에서 사용할 수 있습니다.",
    },
    "gui.settings.default_app.status.default": {
        "en": "Default",
        "zh": "默认",
        "zh-TW": "預設",
        "ja": "既定",
        "ko": "기본",
    },
    "gui.settings.default_app.status.partial": {
        "en": "Partial",
        "zh": "部分默认",
        "zh-TW": "部分預設",
        "ja": "一部既定",
        "ko": "일부 기본",
    },
    "gui.settings.default_app.status.other": {
        "en": "Not default",
        "zh": "未设置",
        "zh-TW": "未設定",
        "ja": "未設定",
        "ko": "미설정",
    },
    "gui.settings.default_app.select_all": {
        "en": "Select all",
        "zh": "全选",
        "zh-TW": "全選",
        "ja": "すべて選択",
        "ko": "모두 선택",
    },
    "gui.settings.default_app.clear_selection": {
        "en": "Clear selection",
        "zh": "取消全选",
        "zh-TW": "取消全選",
        "ja": "選択を解除",
        "ko": "선택 해제",
    },
    "gui.settings.default_app.set": {
        "en": "Set as default",
        "zh": "设为默认",
        "zh-TW": "設為預設",
        "ja": "既定に設定",
        "ko": "기본으로 설정",
    },
    "gui.settings.default_app.unset": {
        "en": "Unset default",
        "zh": "取消默认",
        "zh-TW": "取消預設",
        "ja": "既定を解除",
        "ko": "기본 설정 해제",
    },
    "gui.settings.default_app.refresh": {
        "en": "Refresh",
        "zh": "刷新状态",
        "zh-TW": "重新整理",
        "ja": "更新",
        "ko": "새로 고침",
    },
    "gui.settings.default_app.open_windows": {
        "en": "Windows Default Apps",
        "zh": "打开 Windows 默认应用",
        "zh-TW": "開啟 Windows 預設應用程式",
        "ja": "Windows の既定のアプリ",
        "ko": "Windows 기본 앱 설정",
    },
    "gui.settings.default_app.done_set": {
        "en": "Set DeepUnzip as default for {count} formats.",
        "en_one": "Set DeepUnzip as default for 1 format.",
        "zh": "已将 {count} 种格式设为默认由 DeepUnzip 打开。",
        "zh-TW": "已將 {count} 種格式設為預設由 DeepUnzip 開啟。",
        "ja": "{count} 形式の既定のアプリを DeepUnzip に設定しました。",
        "ko": "{count}개 형식의 기본 앱을 DeepUnzip으로 설정했습니다.",
    },
    "gui.settings.default_app.done_unset": {
        "en": "Restored the previous default for {count} formats.",
        "en_one": "Restored the previous default for 1 format.",
        "zh": "已取消并恢复 {count} 种格式的默认程序。",
        "zh-TW": "已取消並還原 {count} 種格式的預設程式。",
        "ja": "{count} 形式の既定のアプリを元に戻しました。",
        "ko": "{count}개 형식의 이전 기본 앱을 복원했습니다.",
    },
    "gui.settings.default_app.windows_confirm": {
        "en": "Registered in Windows. Confirm types already owned by another "
        "app (such as .zip) in Windows Default Apps, then refresh.",
        "zh": "已在 Windows 注册。对于已被其他程序占用的格式（如 .zip），"
        "请在“Windows 默认应用”中确认，完成后点“刷新状态”。",
        "zh-TW": "已在 Windows 註冊。對於已被其他程式佔用的格式（如 .zip），"
        "請在「Windows 預設應用程式」中確認，完成後點「重新整理」。",
        "ja": "Windows に登録しました。別のアプリに割り当て済みの形式（.zip など）は、"
        "Windows の「既定のアプリ」で確認したあと「更新」を押してください。",
        "ko": "Windows에 등록되었습니다. 다른 앱에 이미 연결된 형식(.zip 등)은 "
        "Windows 기본 앱 설정에서 확인한 뒤 새로 고침을 누르세요.",
    },
    "gui.settings.default_app.windows_unset_confirm": {
        "en": "Removed DeepUnzip's registration. If Windows still opens a "
        "format with DeepUnzip, pick another app in Windows Default Apps.",
        "zh": "已移除 DeepUnzip 的注册。若 Windows 仍将某些格式指向 DeepUnzip，"
        "请在“Windows 默认应用”中选择其他程序。",
        "zh-TW": "已移除 DeepUnzip 的註冊。若 Windows 仍將某些格式指向 DeepUnzip，"
        "請在「Windows 預設應用程式」中選擇其他程式。",
        "ja": "DeepUnzip の登録を削除しました。Windows がまだ DeepUnzip で開く形式がある場合は、"
        "Windows の「既定のアプリ」で別のアプリを選んでください。",
        "ko": "DeepUnzip 등록을 제거했습니다. Windows가 일부 형식을 계속 DeepUnzip으로 "
        "연다면 Windows 기본 앱 설정에서 다른 앱을 선택하세요.",
    },
    "gui.settings.default_app.macos_unrestored": {
        "en": "No other installed app handles {formats}, so macOS kept DeepUnzip.",
        "zh": "系统里没有其他可处理 {formats} 的应用，macOS 仍保留了 DeepUnzip。",
        "zh-TW": "系統裡沒有其他可處理 {formats} 的應用程式，macOS 仍保留了 DeepUnzip。",
        "ja": "{formats} を開ける他のアプリが見つからないため、macOS は DeepUnzip を維持しました。",
        "ko": "{formats} 형식을 처리할 다른 앱이 없어 macOS가 DeepUnzip을 유지했습니다.",
    },
    "gui.settings.default_app.failed": {
        "en": "Could not update default archiver ({error}).",
        "zh": "无法更新默认解压缩软件（{error}）。",
        "zh-TW": "無法更新預設解壓縮軟體（{error}）。",
        "ja": "既定の展開アプリを更新できませんでした（{error}）。",
        "ko": "기본 압축 해제 앱을 업데이트하지 못했습니다 ({error}).",
    },
    "gui.settings.default_app.note.macos": {
        "en": "Updates macOS Launch Services for the current user without "
        "administrator privileges. Unsetting restores the previous app.",
        "zh": "仅修改当前用户的 macOS 启动服务（无需管理员权限）；取消默认时会恢复原先的默认应用。",
        "zh-TW": "僅修改目前使用者的 macOS 啟動服務（無需管理員權限）；取消預設時會還原原本的預設應用程式。",
        "ja": "管理者権限なしで現在のユーザーの macOS Launch Services を更新します。"
        "解除すると以前の既定アプリに戻ります。",
        "ko": "관리자 권한 없이 현재 사용자의 macOS Launch Services를 업데이트합니다. "
        "해제하면 이전 기본 앱으로 복원됩니다.",
    },
    "gui.settings.default_app.note.windows": {
        "en": "Registers per-user file associations (no administrator rights "
        "needed). Unclaimed types switch immediately; types already owned by "
        "another app open Windows Default Apps for confirmation.",
        "zh": "写入当前用户注册表（无需管理员权限）。未关联的格式立即生效；"
        "已被其他程序占用的格式会打开 Windows 默认应用供确认。",
        "zh-TW": "寫入目前使用者登錄檔（無需管理員權限）。未關聯的格式立即生效；"
        "已被其他程式佔用的格式會開啟 Windows 預設應用程式供確認。",
        "ja": "管理者権限なしで現在のユーザー用に登録します。未割り当ての形式はすぐに切り替わり、"
        "別のアプリに割り当て済みの形式は Windows の「既定のアプリ」で確認します。",
        "ko": "관리자 권한 없이 현재 사용자용으로 등록합니다. 연결되지 않은 형식은 바로 바뀌며, "
        "이미 다른 앱에 연결된 형식은 Windows 기본 앱 설정에서 확인합니다.",
    },
    "gui.settings.default_app.note.linux": {
        "en": "Installs a user desktop entry and updates mimeapps.list "
        "(no root required). Unsetting restores previous defaults and removes "
        "the desktop entry when no format remains.",
        "zh": "在当前用户目录写入 .desktop 并更新 mimeapps.list（无需 root 权限）；"
        "取消全部格式时恢复原默认并清理 .desktop 文件。",
        "zh-TW": "在目前使用者目錄寫入 .desktop 並更新 mimeapps.list（無需 root 權限）；"
        "取消全部格式時還原原預設並清理 .desktop 檔案。",
        "ja": "root 権限なしでユーザー用 .desktop を作成し mimeapps.list を更新します。"
        "すべて解除すると元の既定に戻し .desktop を削除します。",
        "ko": "root 권한 없이 사용자용 .desktop 항목을 만들고 mimeapps.list를 업데이트합니다. "
        "모두 해제하면 이전 기본값을 복원하고 .desktop 파일을 삭제합니다.",
    },
    "gui.settings.default_app.note.unavailable": {
        "en": "Run the packaged DeepUnzip app (DeepUnzip.app, deepunzip-gui.exe, "
        "or deepunzip-gui) to register it as your system default archiver.",
        "zh": "请运行打包后的程序（DeepUnzip.app、deepunzip-gui.exe 或 deepunzip-gui）"
        "来设置系统默认解压缩软件。",
        "zh-TW": "請執行打包後的程式（DeepUnzip.app、deepunzip-gui.exe 或 deepunzip-gui）"
        "來設定系統預設解壓縮軟體。",
        "ja": "システムの既定の展開アプリに設定するには、パッケージ版"
        "（DeepUnzip.app / deepunzip-gui.exe / deepunzip-gui）から起動してください。",
        "ko": "시스템 기본 압축 해제 앱으로 등록하려면 패키지된 앱"
        "(DeepUnzip.app, deepunzip-gui.exe 또는 deepunzip-gui)으로 실행하세요.",
    },
    "gui.settings.about": {
        "en": "About",
        "zh": "关于",
        "zh-TW": "關於",
        "ja": "このプログラムについて",
        "ko": "정보",
    },
    "gui.settings.about.seven_zip": {
        "en": "Bundled 7-Zip {version}",
        "zh": "内置 7-Zip {version}",
        "zh-TW": "內建 7-Zip {version}",
        "ja": "同梱の 7-Zip {version}",
        "ko": "내장 7-Zip {version}",
    },
    "gui.settings.about.folder": {
        "en": "Data folder",
        "zh": "数据文件夹",
        "zh-TW": "設定檔資料夾",
        "ja": "データフォルダー",
        "ko": "데이터 폴더",
    },
    "gui.settings.about.folder_note": {
        "en": "{passwords}, {rules} and {settings} are kept in this folder.",
        "zh": "{passwords}、{rules} 和 {settings} 保存在这个文件夹里。",
        "zh-TW": "{passwords}、{rules} 和 {settings} 存放在這個資料夾裡。",
        "ja": "{passwords}、{rules}、{settings} はこのフォルダーに保存されます。",
        "ko": "{passwords}, {rules}, {settings} 파일은 이 폴더에 보관됩니다.",
    },
    "gui.settings.about.open_folder": {
        "en": "Open folder",
        "zh": "打开文件夹",
        "zh-TW": "開啟資料夾",
        "ja": "フォルダーを開く",
        "ko": "폴더 열기",
    },
    "gui.settings.about.releases": {
        "en": "Release notes",
        "zh": "发布说明",
        "zh-TW": "發布說明",
        "ja": "リリースノート",
        "ko": "릴리스 노트",
    },
    "gui.settings.about.license": {
        "en": "License",
        "zh": "许可证",
        "zh-TW": "授權條款",
        "ja": "ライセンス",
        "ko": "라이선스",
    },
    # ---------- gui: rule editor ----------
    "gui.nav.rules": {
        "en": "Rename rules",
        "zh": "改名规则",
        "zh-TW": "改名規則",
        "ja": "名前変更ルール",
        "ko": "이름 변경 규칙",
    },
    "gui.rules.intro": {
        "en": "Rules restore disguised file names. They are tried from top to "
        "bottom, and the first one that fits decides.",
        "zh": "规则用来还原被伪装的文件名。从上到下依次尝试，第一条符合的规则说了算。",
        "zh-TW": "規則用來還原被偽裝的檔名。從上到下依序嘗試，第一條符合的規則說了算。",
        "ja": "ルールは偽装されたファイル名を元に戻します。上から順に試し、最初に当てはまったルールで決まります。",
        "ko": "규칙은 위장된 파일 이름을 되돌립니다. 위에서부터 차례로 시도하며, 처음 맞는 규칙이 결정합니다.",
    },
    "gui.rules.source.builtin": {
        "en": "The built-in rules are in effect.",
        "zh": "当前使用内置规则。",
        "zh-TW": "目前使用內建規則。",
        "ja": "内蔵のルールを使っています。",
        "ko": "기본 규칙을 사용하고 있습니다.",
    },
    "gui.rules.source.user": {
        "en": "Your rules file is in effect: {path}",
        "zh": "当前使用你的规则文件：{path}",
        "zh-TW": "目前使用你的規則檔：{path}",
        "ja": "あなたのルールファイルを使っています: {path}",
        "ko": "사용자 규칙 파일을 사용하고 있습니다: {path}",
    },
    "gui.rules.source.invalid": {
        "en": "Your rules file {path} is not valid and is not used: {problem}. "
        "It stays as it is until you save or restore.",
        "zh": "你的规则文件 {path} 无效，没有被使用：{problem}。在你保存或恢复之前，这个文件不会被改动。",
        "zh-TW": "你的規則檔 {path} 無效，沒有被使用：{problem}。在你儲存或還原之前，這個檔案不會被更動。",
        "ja": "あなたのルールファイル {path} は正しくないため使われていません: {problem}。"
        "保存するか元に戻すまで、このファイルはそのままです。",
        "ko": "사용자 규칙 파일 {path}이(가) 올바르지 않아 사용되지 않습니다: {problem}. "
        "저장하거나 복원하기 전에는 이 파일을 그대로 둡니다.",
    },
    "gui.rules.source.builtin_failed": {
        "en": "The built-in rules could not be loaded: {problem}",
        "zh": "无法加载内置规则：{problem}",
        "zh-TW": "無法載入內建規則：{problem}",
        "ja": "内蔵のルールを読み込めません: {problem}",
        "ko": "기본 규칙을 불러오지 못했습니다: {problem}",
    },
    "gui.rules.builtin_changed": {
        "en": "The built-in rules have changed since this list was saved. "
        "Keep your list, or restore the built-in rules.",
        "zh": "这份列表保存之后，内置规则有了更新。可以保留你的列表，也可以恢复内置规则。",
        "zh-TW": "這份清單儲存之後，內建規則有了更新。可以保留你的清單，也可以還原內建規則。",
        "ja": "この一覧を保存した後に内蔵のルールが変更されました。あなたの一覧をそのまま使うか、内蔵のルールに戻せます。",
        "ko": "이 목록을 저장한 뒤 기본 규칙이 바뀌었습니다. 내 목록을 유지하거나 기본 규칙으로 복원할 수 있습니다.",
    },
    "gui.rules.keep": {
        "en": "Keep my list",
        "zh": "保留我的列表",
        "zh-TW": "保留我的清單",
        "ja": "自分の一覧を使う",
        "ko": "내 목록 유지",
    },
    "gui.rules.applies": {
        "en": "Saved rules apply to folders started from now on. A folder that "
        "is running keeps the rules it started with.",
        "zh": "保存后的规则只对之后开始的文件夹生效，正在运行的文件夹仍使用它开始时的规则。",
        "zh-TW": "儲存後的規則只對之後開始的資料夾生效，正在執行的資料夾仍使用它開始時的規則。",
        "ja": "保存したルールは、これから開始するフォルダーに適用されます。実行中のフォルダーは開始時のルールのままです。",
        "ko": "저장한 규칙은 이후에 시작하는 폴더에 적용됩니다. 실행 중인 폴더는 시작할 때의 규칙을 그대로 씁니다.",
    },
    "gui.rules.list.title": {
        "en": "Rules, in the order they are tried",
        "zh": "规则（按尝试顺序）",
        "zh-TW": "規則（依嘗試順序）",
        "ja": "ルール（試す順）",
        "ko": "규칙 (시도하는 순서)",
    },
    "gui.rules.row.detail": {
        "en": "{type} · priority {priority}",
        "zh": "{type} · 优先级 {priority}",
        "zh-TW": "{type} · 優先順序 {priority}",
        "ja": "{type} · 優先度 {priority}",
        "ko": "{type} · 우선순위 {priority}",
    },
    "gui.rules.empty": {
        "en": "This list has no rule. Create one, or restore the built-in rules.",
        "zh": "列表里没有规则。可以新建一条，或恢复内置规则。",
        "zh-TW": "清單裡沒有規則。可以新增一條，或還原內建規則。",
        "ja": "この一覧にルールはありません。新しく作るか、内蔵のルールに戻してください。",
        "ko": "이 목록에는 규칙이 없습니다. 새로 만들거나 기본 규칙으로 복원하세요.",
    },
    "gui.rules.new": {
        "en": "New rule",
        "zh": "新建规则",
        "zh-TW": "新增規則",
        "ja": "新しいルール",
        "ko": "새 규칙",
    },
    "gui.rules.delete": {
        "en": "Delete rule",
        "zh": "删除规则",
        "zh-TW": "刪除規則",
        "ja": "ルールを削除",
        "ko": "규칙 삭제",
    },
    "gui.rules.save": {
        "en": "Save",
        "zh": "保存",
        "zh-TW": "儲存",
        "ja": "保存",
        "ko": "저장",
    },
    "gui.rules.restore": {
        "en": "Restore built-in rules",
        "zh": "恢复内置规则",
        "zh-TW": "還原內建規則",
        "ja": "内蔵のルールに戻す",
        "ko": "기본 규칙으로 복원",
    },
    "gui.rules.unsaved": {
        "en": "Not saved yet",
        "zh": "尚未保存",
        "zh-TW": "尚未儲存",
        "ja": "未保存",
        "ko": "저장되지 않음",
    },
    "gui.rules.problem_count": {
        "en": "{count} rules have problems. Fix them to save.",
        "en_one": "1 rule has a problem. Fix it to save.",
        "zh": "有 {count} 条规则存在问题，改好后才能保存。",
        "zh-TW": "有 {count} 條規則有問題，改好後才能儲存。",
        "ja": "{count} 個のルールに問題があります。直すと保存できます。",
        "ko": "규칙 {count}개에 문제가 있습니다. 고쳐야 저장할 수 있습니다.",
    },
    "gui.rules.field.enabled": {
        "en": "Use this rule",
        "zh": "启用这条规则",
        "zh-TW": "啟用這條規則",
        "ja": "このルールを使う",
        "ko": "이 규칙 사용",
    },
    "gui.rules.field.name": {
        "en": "Name",
        "zh": "名称",
        "zh-TW": "名稱",
        "ja": "名前",
        "ko": "이름",
    },
    "gui.rules.field.name.help": {
        "en": "Shown when the rule decides a rename. Each rule needs a name of "
        "its own.",
        "zh": "规则决定改名时会显示这个名称。每条规则的名称不能重复。",
        "zh-TW": "規則決定改名時會顯示這個名稱。每條規則的名稱不能重複。",
        "ja": "このルールで名前が決まったときに表示されます。ルールごとに別の名前が必要です。",
        "ko": "이 규칙이 이름을 결정할 때 표시됩니다. 규칙마다 다른 이름이 필요합니다.",
    },
    "gui.rules.field.priority": {
        "en": "Priority",
        "zh": "优先级",
        "zh-TW": "優先順序",
        "ja": "優先度",
        "ko": "우선순위",
    },
    "gui.rules.field.priority.help": {
        "en": "A whole number. Rules with a higher number are tried first; "
        "rules with the same number keep their order.",
        "zh": "整数。数字大的规则先尝试；数字相同的规则保持原有顺序。",
        "zh-TW": "整數。數字大的規則先嘗試；數字相同的規則維持原有順序。",
        "ja": "整数です。数が大きいルールから試します。同じ数のルールは元の順のままです。",
        "ko": "정수입니다. 숫자가 큰 규칙을 먼저 시도하고, 숫자가 같으면 원래 순서를 따릅니다.",
    },
    "gui.rules.field.type": {
        "en": "Archive type",
        "zh": "压缩包类型",
        "zh-TW": "壓縮檔類型",
        "ja": "アーカイブの種類",
        "ko": "압축 형식",
    },
    "gui.rules.field.type.help": {
        "en": "Becomes part of the new name: 7z, rar, zip and so on. With auto "
        "the type comes from the file name or from the file's content.",
        "zh": "会成为新文件名的一部分：7z、rar、zip 等。填 auto 时，类型取自文件名或文件内容。",
        "zh-TW": "會成為新檔名的一部分：7z、rar、zip 等。填 auto 時，類型取自檔名或檔案內容。",
        "ja": "新しい名前の一部になります（7z、rar、zip など）。auto にすると、種類はファイル名かファイルの内容から決まります。",
        "ko": "새 이름의 일부가 됩니다 (7z, rar, zip 등). auto로 하면 형식을 파일 이름이나 파일 내용에서 가져옵니다.",
    },
    "gui.rules.field.matching_type": {
        "en": "Way of matching",
        "zh": "匹配方式",
        "zh-TW": "比對方式",
        "ja": "照合方法",
        "ko": "일치 방식",
    },
    "gui.rules.match.both": {
        "en": "Name and extension, separately",
        "zh": "文件名和扩展名分开匹配",
        "zh-TW": "檔名和副檔名分開比對",
        "ja": "名前と拡張子を別々に",
        "ko": "이름과 확장자를 따로",
    },
    "gui.rules.match.filename": {
        "en": "The whole file name",
        "zh": "整个文件名",
        "zh-TW": "整個檔名",
        "ja": "ファイル名全体",
        "ko": "파일 이름 전체",
    },
    "gui.rules.match.ext": {
        "en": "The extension only",
        "zh": "只看扩展名",
        "zh-TW": "只看副檔名",
        "ja": "拡張子だけ",
        "ko": "확장자만",
    },
    "gui.rules.field.filename_pattern": {
        "en": "File name pattern",
        "zh": "文件名模式",
        "zh-TW": "檔名模式",
        "ja": "ファイル名のパターン",
        "ko": "파일 이름 패턴",
    },
    "gui.rules.field.ext_pattern": {
        "en": "Extension pattern",
        "zh": "扩展名模式",
        "zh-TW": "副檔名模式",
        "ja": "拡張子のパターン",
        "ko": "확장자 패턴",
    },
    "gui.rules.help.filename.both": {
        "en": "A regular expression, matched against the part before the last "
        "dot. Group 1 is the name of the restored file; group 2, if there is "
        "one, is its archive type.",
        "zh": "正则表达式，匹配最后一个点之前的部分。第 1 个捕获组是还原后的文件名；如果有第 2 个捕获组，它是压缩包类型。",
        "zh-TW": "規則運算式，比對最後一個點之前的部分。第 1 個擷取群組是還原後的檔名；如果有第 2 個擷取群組，它是壓縮檔類型。",
        "ja": "正規表現です。最後のドットより前の部分と照合します。グループ 1 が復元後のファイル名、"
        "グループ 2 があればアーカイブの種類です。",
        "ko": "정규식입니다. 마지막 점 앞부분과 맞춰 봅니다. 그룹 1은 복원된 파일 이름이고, "
        "그룹 2가 있으면 압축 형식입니다.",
    },
    "gui.rules.help.filename.both_no_ext": {
        "en": "A regular expression, matched against the whole file name. The "
        "extension pattern is empty, so the rule applies only to names without "
        "a dot. Group 1 is the name of the restored file; group 2, if there is "
        "one, is the volume number.",
        "zh": "正则表达式，匹配整个文件名。扩展名模式为空，所以这条规则只用于不带点的文件名。"
        "第 1 个捕获组是还原后的文件名；如果有第 2 个捕获组，它是分卷号。",
        "zh-TW": "規則運算式，比對整個檔名。副檔名模式是空的，所以這條規則只用於不帶點的檔名。"
        "第 1 個擷取群組是還原後的檔名；如果有第 2 個擷取群組，它是分卷號。",
        "ja": "正規表現です。ファイル名全体と照合します。拡張子のパターンが空なので、ドットのない名前だけが対象です。"
        "グループ 1 が復元後のファイル名、グループ 2 があれば分割番号です。",
        "ko": "정규식입니다. 파일 이름 전체와 맞춰 봅니다. 확장자 패턴이 비어 있으므로 점이 없는 이름에만 적용됩니다. "
        "그룹 1은 복원된 파일 이름이고, 그룹 2가 있으면 분할 번호입니다.",
    },
    "gui.rules.help.filename.filename": {
        "en": "A regular expression, matched against the whole file name. "
        "Group 1 is the name of the restored file; a second group is the "
        "volume number. With the archive type auto and three groups, group 2 "
        "is the archive type and group 3 the volume number.",
        "zh": "正则表达式，匹配整个文件名。第 1 个捕获组是还原后的文件名；第 2 个捕获组是分卷号。"
        "压缩包类型为 auto 且有三个捕获组时，第 2 个是压缩包类型，第 3 个是分卷号。",
        "zh-TW": "規則運算式，比對整個檔名。第 1 個擷取群組是還原後的檔名；第 2 個擷取群組是分卷號。"
        "壓縮檔類型為 auto 且有三個擷取群組時，第 2 個是壓縮檔類型，第 3 個是分卷號。",
        "ja": "正規表現です。ファイル名全体と照合します。グループ 1 が復元後のファイル名、2 つ目のグループが分割番号です。"
        "アーカイブの種類が auto でグループが 3 つあるときは、グループ 2 が種類、グループ 3 が分割番号です。",
        "ko": "정규식입니다. 파일 이름 전체와 맞춰 봅니다. 그룹 1은 복원된 파일 이름이고, 두 번째 그룹은 분할 번호입니다. "
        "압축 형식이 auto이고 그룹이 세 개이면 그룹 2가 압축 형식, 그룹 3이 분할 번호입니다.",
    },
    "gui.rules.help.ext.both": {
        "en": "A regular expression, matched against the part after the last "
        "dot. Group 1, if there is one, is the volume number. Leave the field "
        "empty for names without a dot.",
        "zh": "正则表达式，匹配最后一个点之后的部分。如果有第 1 个捕获组，它是分卷号。留空表示只用于不带点的文件名。",
        "zh-TW": "規則運算式，比對最後一個點之後的部分。如果有第 1 個擷取群組，它是分卷號。留空表示只用於不帶點的檔名。",
        "ja": "正規表現です。最後のドットより後の部分と照合します。グループ 1 があれば分割番号です。"
        "空にすると、ドットのない名前だけが対象になります。",
        "ko": "정규식입니다. 마지막 점 뒷부분과 맞춰 봅니다. 그룹 1이 있으면 분할 번호입니다. "
        "비워 두면 점이 없는 이름에만 적용됩니다.",
    },
    "gui.rules.help.ext.both_no_ext": {
        "en": "Empty: the rule applies only to names without a dot. Fill it in "
        "to match the part after the last dot.",
        "zh": "为空：这条规则只用于不带点的文件名。填写后，它匹配最后一个点之后的部分。",
        "zh-TW": "空白：這條規則只用於不帶點的檔名。填寫後，它比對最後一個點之後的部分。",
        "ja": "空: このルールはドットのない名前だけが対象です。入力すると、最後のドットより後の部分と照合します。",
        "ko": "비어 있음: 이 규칙은 점이 없는 이름에만 적용됩니다. 입력하면 마지막 점 뒷부분과 맞춰 봅니다.",
    },
    "gui.rules.help.ext.ext": {
        "en": "A regular expression, matched against the part after the last "
        "dot. Everything before that dot is the name of the restored file. "
        "Group 1, if there is one, is the volume number.",
        "zh": "正则表达式，匹配最后一个点之后的部分。这个点之前的全部内容就是还原后的文件名。如果有第 1 个捕获组，它是分卷号。",
        "zh-TW": "規則運算式，比對最後一個點之後的部分。這個點之前的全部內容就是還原後的檔名。如果有第 1 個擷取群組，它是分卷號。",
        "ja": "正規表現です。最後のドットより後の部分と照合します。そのドットより前の全体が復元後のファイル名です。"
        "グループ 1 があれば分割番号です。",
        "ko": "정규식입니다. 마지막 점 뒷부분과 맞춰 봅니다. 그 점 앞의 전체가 복원된 파일 이름입니다. "
        "그룹 1이 있으면 분할 번호입니다.",
    },
    "gui.rules.help.unused": {
        "en": "Not used with this way of matching.",
        "zh": "这种匹配方式不使用它。",
        "zh-TW": "這種比對方式不使用它。",
        "ja": "この照合方法では使いません。",
        "ko": "이 일치 방식에서는 쓰지 않습니다.",
    },
    "gui.rules.hint.broad": {
        "en": "No pattern of this rule names 7z, rar or zip. A rule this broad "
        "also renames files that come out of archives, and those renames are "
        "not undone.",
        "zh": "这条规则的模式里没有 7z、rar 或 zip。这样宽泛的规则也会给从压缩包里解出来的文件改名，而这些改名不会被撤销。",
        "zh-TW": "這條規則的模式裡沒有 7z、rar 或 zip。這樣寬鬆的規則也會替從壓縮檔裡解出來的檔案改名，而這些改名不會被還原。",
        "ja": "このルールのパターンには 7z、rar、zip のどれもありません。これほど広いルールは、"
        "アーカイブから出てきたファイルの名前も変え、その変更は元に戻されません。",
        "ko": "이 규칙의 패턴에는 7z, rar, zip이 없습니다. 이렇게 넓은 규칙은 압축 파일에서 나온 파일의 이름도 바꾸며, "
        "그 변경은 되돌려지지 않습니다.",
    },
    "gui.rules.try.title": {
        "en": "Try a file",
        "zh": "用文件试一试",
        "zh-TW": "用檔案試一試",
        "ja": "ファイルで試す",
        "ko": "파일로 시험하기",
    },
    "gui.rules.try.explain": {
        "en": "Choose a real file to see what the rules on this page, saved or "
        "not, would do with it. A real file is needed because a name without "
        ".7z, .rar or .zip is renamed only when the file's content is an "
        "archive. Nothing is renamed.",
        "zh": "选一个真实的文件，看看本页的规则（无论是否已保存）会怎么处理它。之所以需要真实文件，"
        "是因为文件名里没有 .7z、.rar 或 .zip 时，只有内容确实是压缩包才会改名。这里不会真的改名。",
        "zh-TW": "選一個真實的檔案，看看本頁的規則（無論是否已儲存）會怎麼處理它。之所以需要真實檔案，"
        "是因為檔名裡沒有 .7z、.rar 或 .zip 時，只有內容確實是壓縮檔才會改名。這裡不會真的改名。",
        "ja": "実際のファイルを選ぶと、このページのルール（保存前でも）がそのファイルをどう扱うかを確認できます。"
        "名前に .7z、.rar、.zip がない場合は、内容がアーカイブのときだけ名前が変わるため、実際のファイルが必要です。"
        "名前は変更されません。",
        "ko": "실제 파일을 고르면 이 페이지의 규칙(저장 전이라도)이 그 파일을 어떻게 처리할지 볼 수 있습니다. "
        "이름에 .7z, .rar, .zip이 없으면 내용이 압축 파일일 때만 이름이 바뀌므로 실제 파일이 필요합니다. "
        "이름은 바뀌지 않습니다.",
    },
    "gui.rules.try.choose": {
        "en": "Choose a file…",
        "zh": "选择文件…",
        "zh-TW": "選擇檔案…",
        "ja": "ファイルを選ぶ…",
        "ko": "파일 선택…",
    },
    "gui.rules.try.choose_title": {
        "en": "Choose a file to try the rules on",
        "zh": "选择用来试规则的文件",
        "zh-TW": "選擇用來試規則的檔案",
        "ja": "ルールを試すファイルを選ぶ",
        "ko": "규칙을 시험할 파일 선택",
    },
    "gui.rules.try.again": {
        "en": "Try again",
        "zh": "再试一次",
        "zh-TW": "再試一次",
        "ja": "もう一度試す",
        "ko": "다시 시험",
    },
    "gui.rules.try.running": {
        "en": "Trying {name} …",
        "zh": "正在试 {name} …",
        "zh-TW": "正在試 {name} …",
        "ja": "{name} を試しています …",
        "ko": "{name} 시험 중 …",
    },
    "gui.rules.try.renamed": {
        "en": "{name} would be renamed to {new_name}",
        "zh": "{name} 会被改名为 {new_name}",
        "zh-TW": "{name} 會被改名為 {new_name}",
        "ja": "{name} は {new_name} に変わります",
        "ko": "{name}은(는) {new_name}(으)로 바뀝니다",
    },
    "gui.rules.try.by_rule": {
        "en": "The rule {rule} decides it.",
        "zh": "由规则 {rule} 决定。",
        "zh-TW": "由規則 {rule} 決定。",
        "ja": "ルール {rule} で決まります。",
        "ko": "규칙 {rule}이(가) 결정합니다.",
    },
    "gui.rules.try.by_repair": {
        "en": "The built-in name repair decides it, not a rule.",
        "zh": "由内置的文件名修复决定，不是由规则决定。",
        "zh-TW": "由內建的檔名修復決定，不是由規則決定。",
        "ja": "ルールではなく、内蔵の名前修復で決まります。",
        "ko": "규칙이 아니라 내장된 이름 복구가 결정합니다.",
    },
    "gui.rules.try.unchanged": {
        "en": "{name} would not be renamed.",
        "zh": "{name} 不会被改名。",
        "zh-TW": "{name} 不會被改名。",
        "ja": "{name} の名前は変わりません。",
        "ko": "{name}의 이름은 바뀌지 않습니다.",
    },
    "gui.rules.try.invalid": {
        "en": "The rules have problems, so {name} was not tried:",
        "zh": "规则存在问题，所以没有试 {name}：",
        "zh-TW": "規則有問題，所以沒有試 {name}：",
        "ja": "ルールに問題があるため、{name} は試していません:",
        "ko": "규칙에 문제가 있어 {name}을(를) 시험하지 않았습니다:",
    },
    "gui.rules.try.failed": {
        "en": "Could not try {name}: {error}",
        "zh": "无法试 {name}：{error}",
        "zh-TW": "無法試 {name}：{error}",
        "ja": "{name} を試せません: {error}",
        "ko": "{name}을(를) 시험하지 못했습니다: {error}",
    },
    "gui.rules.try.not_a_file": {
        "en": "Not a file: {path}",
        "zh": "不是文件：{path}",
        "zh-TW": "不是檔案：{path}",
        "ja": "ファイルではありません: {path}",
        "ko": "파일이 아닙니다: {path}",
    },
    "gui.rules.restore.title": {
        "en": "Restore the built-in rules?",
        "zh": "恢复内置规则？",
        "zh-TW": "還原內建規則？",
        "ja": "内蔵のルールに戻しますか？",
        "ko": "기본 규칙으로 복원할까요?",
    },
    "gui.rules.restore.text_file": {
        "en": "Your rules file is moved to the recycle bin and the built-in "
        "rules are used again. Changes on this page that are not saved are "
        "lost.",
        "zh": "你的规则文件会被移到回收站，之后重新使用内置规则。本页尚未保存的修改会丢失。",
        "zh-TW": "你的規則檔會被移到資源回收筒，之後重新使用內建規則。本頁尚未儲存的修改會遺失。",
        "ja": "あなたのルールファイルをごみ箱に移し、内蔵のルールをまた使います。このページの未保存の変更は失われます。",
        "ko": "사용자 규칙 파일을 휴지통으로 옮기고 기본 규칙을 다시 사용합니다. 이 페이지에서 저장하지 않은 변경은 사라집니다.",
    },
    "gui.rules.restore.text_edits": {
        "en": "The changes on this page that are not saved are lost.",
        "zh": "本页尚未保存的修改会丢失。",
        "zh-TW": "本頁尚未儲存的修改會遺失。",
        "ja": "このページの未保存の変更は失われます。",
        "ko": "이 페이지에서 저장하지 않은 변경은 사라집니다.",
    },
    "gui.rules.restore.confirm": {
        "en": "Restore",
        "zh": "恢复",
        "zh-TW": "還原",
        "ja": "戻す",
        "ko": "복원",
    },
    "gui.rules.leave.window": {
        "en": "Unsaved rules",
        "zh": "规则尚未保存",
        "zh-TW": "規則尚未儲存",
        "ja": "未保存のルール",
        "ko": "저장하지 않은 규칙",
    },
    "gui.rules.leave.title": {
        "en": "Save the changes to the rules?",
        "zh": "要保存对规则的修改吗？",
        "zh-TW": "要儲存對規則的修改嗎？",
        "ja": "ルールの変更を保存しますか？",
        "ko": "규칙의 변경을 저장할까요?",
    },
    "gui.rules.leave.text": {
        "en": "The rules were changed and have not been saved.",
        "zh": "规则已修改，但还没有保存。",
        "zh-TW": "規則已修改，但還沒有儲存。",
        "ja": "ルールが変更されていますが、まだ保存されていません。",
        "ko": "규칙이 바뀌었지만 아직 저장되지 않았습니다.",
    },
    "gui.rules.leave.text_invalid": {
        "en": "The rules were changed and have not been saved. They have "
        "problems and cannot be saved as they are.",
        "zh": "规则已修改，但还没有保存。规则存在问题，现在这样无法保存。",
        "zh-TW": "規則已修改，但還沒有儲存。規則有問題，現在這樣無法儲存。",
        "ja": "ルールが変更されていますが、まだ保存されていません。問題があるため、このままでは保存できません。",
        "ko": "규칙이 바뀌었지만 아직 저장되지 않았습니다. 문제가 있어 이대로는 저장할 수 없습니다.",
    },
    "gui.rules.leave.discard": {
        "en": "Discard changes",
        "zh": "放弃修改",
        "zh-TW": "捨棄修改",
        "ja": "変更を破棄",
        "ko": "변경 버리기",
    },
    "gui.rules.leave.stay": {
        "en": "Keep editing",
        "zh": "继续编辑",
        "zh-TW": "繼續編輯",
        "ja": "編集を続ける",
        "ko": "계속 편집",
    },
    # ---------- gui: self-check and start-up errors ----------
    "gui.self_check.installation_unknown": {
        "en": "The program cannot tell where it is installed ({executable}), so "
        "it could extract its own files.",
        "zh": "程序无法确定自己的安装位置（{executable}），可能会解压到自己的文件。",
        "zh-TW": "程式無法確定自己的安裝位置（{executable}），可能會解壓縮到自己的檔案。",
        "ja": "プログラムが自身のインストール先（{executable}）を特定できないため、"
        "自分のファイルを展開してしまうおそれがあります。",
        "ko": "프로그램이 설치된 위치({executable})를 알 수 없어 자기 파일을 "
        "압축 해제할 수 있습니다.",
    },
    "gui.start.python_too_old": {
        "en": "The graphical program needs Python {minimum} or later; this is "
        "Python {version}. Set up the environment with a newer Python, for "
        "example: poetry env use python3.13, then poetry install --with gui",
        "zh": "图形界面需要 Python {minimum} 或更高版本，当前是 Python {version}。"
        "请用更新的 Python 建立环境，例如：poetry env use python3.13，"
        "然后 poetry install --with gui",
        "zh-TW": "圖形介面需要 Python {minimum} 或更新版本，目前是 Python {version}。"
        "請用較新的 Python 建立環境，例如：poetry env use python3.13，"
        "然後 poetry install --with gui",
        "ja": "グラフィカル版には Python {minimum} 以降が必要です（現在は Python "
        "{version}）。新しい Python で環境を作り直してください。例: poetry env "
        "use python3.13 のあと poetry install --with gui",
        "ko": "그래픽 버전에는 Python {minimum} 이상이 필요합니다. 현재는 Python "
        "{version}입니다. 더 새로운 Python으로 환경을 만드세요. 예: poetry env "
        "use python3.13 실행 후 poetry install --with gui",
    },
    "gui.start.toolkit_failed": {
        "en": "The graphical toolkit (PySide6) could not be loaded: {detail}",
        "zh": "无法加载图形界面库（PySide6）：{detail}",
        "zh-TW": "無法載入圖形介面程式庫（PySide6）：{detail}",
        "ja": "グラフィカルツールキット（PySide6）を読み込めませんでした: {detail}",
        "ko": "그래픽 툴킷(PySide6)을 불러올 수 없습니다: {detail}",
    },
    "gui.start.window_failed": {
        "en": "The window could not be opened: {detail}",
        "zh": "无法打开窗口：{detail}",
        "zh-TW": "無法開啟視窗：{detail}",
        "ja": "ウィンドウを開けませんでした: {detail}",
        "ko": "창을 열 수 없습니다: {detail}",
    },
    "gui.self_check.unfinished": {
        "en": "The self-check did not finish: the program ended while it "
        "loaded the graphical toolkit or built its window.",
        "zh": "自检没有完成：程序在加载图形界面库或创建窗口时结束了。",
        "zh-TW": "自我檢查沒有完成：程式在載入圖形介面程式庫或建立視窗時結束了。",
        "ja": "セルフチェックは完了しませんでした。グラフィカルツールキットの読み込み中、"
        "またはウィンドウの作成中にプログラムが終了しました。",
        "ko": "자체 점검이 끝나지 않았습니다. 그래픽 툴킷을 불러오거나 창을 만드는 동안 "
        "프로그램이 종료되었습니다.",
    },
    "gui.self_check.report_missing": {
        "en": "--self-check-report needs the name of a file.",
        "zh": "--self-check-report 需要一个文件名。",
        "zh-TW": "--self-check-report 需要一個檔案名稱。",
        "ja": "--self-check-report にはファイル名が必要です。",
        "ko": "--self-check-report에는 파일 이름이 필요합니다.",
    },
    "gui.self_check.report_failed": {
        "en": "The self-check report could not be written to {path}: {detail}",
        "zh": "无法把自检报告写入 {path}：{detail}",
        "zh-TW": "無法把自我檢查報告寫入 {path}：{detail}",
        "ja": "セルフチェックのレポートを {path} に書き込めませんでした: {detail}",
        "ko": "자체 점검 보고서를 {path}에 쓸 수 없습니다: {detail}",
    },
}

# Chinese regions and scripts written in Traditional characters.
_TRADITIONAL_CHINESE = {"tw", "hk", "mo", "hant"}
# Windows LANGIDs: primary language IDs, and the Chinese sublanguages for
# Taiwan, Hong Kong, Macau and the zh-Hant neutral.
_WINDOWS_PRIMARY = {0x11: "ja", 0x12: "ko"}
_WINDOWS_CHINESE = 0x04
_WINDOWS_TRADITIONAL_SUBLANGUAGES = {0x01, 0x03, 0x05, 0x1F}

_language: Optional[str] = None


def normalize_language(value: str) -> Optional[str]:
    """Map a language name ("zh_TW.UTF-8", "ja-JP", "zh-Hant") to LANGUAGES."""
    name = value.split(".")[0].split("@")[0].strip().lower().replace("_", "-")
    parts = [part for part in name.split("-") if part]
    if not parts:
        return None
    if parts[0] == "zh":
        regions = set(parts[1:])
        if "hans" not in regions and regions & _TRADITIONAL_CHINESE:
            return "zh-TW"
        return "zh"
    return parts[0] if parts[0] in ("en", "ja", "ko") else None


def language_from_langid(langid: int) -> str:
    """Map a Windows LANGID to a catalog language."""
    primary, sublanguage = langid & 0x3FF, langid >> 10
    if primary == _WINDOWS_CHINESE:
        traditional = sublanguage in _WINDOWS_TRADITIONAL_SUBLANGUAGES
        return "zh-TW" if traditional else "zh"
    return _WINDOWS_PRIMARY.get(primary, "en")


def posix_language(env: Mapping[str, str]) -> Optional[str]:
    """Language from the first set of LC_ALL, LC_MESSAGES and LANG, or None."""
    for name in ("LC_ALL", "LC_MESSAGES", "LANG"):
        value = env.get(name)
        if value:
            return normalize_language(value) or "en"
    return None


# Where macOS keeps the user's preferred languages (key AppleLanguages).
MACOS_PREFERENCES = "~/Library/Preferences/.GlobalPreferences.plist"


def macos_preferred_languages(path: Optional[str] = None) -> list[str]:
    """The user's preferred languages on macOS, most preferred first.

    Read from the user's global preferences file; empty when it cannot be
    read. No program is started for this, so it is safe at import time.
    """
    import plistlib

    try:
        with open(os.path.expanduser(path or MACOS_PREFERENCES), "rb") as handle:
            languages = plistlib.load(handle).get("AppleLanguages")
    except Exception:  # unreadable or not a property list: no language
        return []
    if not isinstance(languages, list):
        return []
    return [name for name in languages if isinstance(name, str)]


def system_language(
    platform: Optional[str] = None,
    env: Optional[Mapping[str, str]] = None,
    preferred_languages: Callable[[], Sequence[str]] = macos_preferred_languages,
) -> Optional[str]:
    """The operating system's UI language, or None when it cannot be read.

    On macOS a program started by double click has no locale variables; the
    first of the user's preferred languages that the catalog has is used
    then, which is how the system picks an app's language.
    """
    platform = sys.platform if platform is None else platform
    if platform == "win32":
        try:
            import ctypes

            windll = getattr(ctypes, "windll")
            return language_from_langid(int(windll.kernel32.GetUserDefaultUILanguage()))
        except (AttributeError, OSError):
            return None
    language = posix_language(os.environ if env is None else env)
    if language is not None or platform != "darwin":
        return language
    for name in preferred_languages():
        language = normalize_language(name)
        if language is not None:
            return language
    return None


def resolve_language(
    env: Optional[Mapping[str, str]] = None,
    system_language: Callable[[], Optional[str]] = system_language,
    saved: Optional[str] = None,
) -> str:
    """DEEPUNZIP_LANG first, then `saved`, then the system UI language, then
    English.

    `saved` is the language chosen in the settings of the graphical program,
    the only caller that gives one; a value that names no supported language
    ("system", for "follow the system") is like none.
    """
    env = os.environ if env is None else env
    override = normalize_language(env.get("DEEPUNZIP_LANG", ""))
    if override is not None:
        return override
    chosen = normalize_language(saved or "")
    if chosen is not None:
        return chosen
    return system_language() or "en"


def set_language(language: str) -> None:
    global _language
    _language = normalize_language(language) or "en"


def get_language() -> str:
    if _language is None:
        set_language(resolve_language())
    assert _language is not None
    return _language


def t(key: str, **params: object) -> str:
    """The text of `key` in the run's language (English when missing)."""
    entry = CATALOG.get(key)
    if entry is None:
        return key
    language = get_language()
    if language not in entry:
        language = "en"
    text = entry[language]
    if params.get("count") == 1:
        text = entry.get(f"{language}_one", text)
    return text.format(**params) if params else text
