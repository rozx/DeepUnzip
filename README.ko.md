<p align="center">
  <img src="icons/app_icon.svg" width="128" height="128" alt="DeepUnzip">
</p>

<h1 align="center">DeepUnzip</h1>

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

[简体中文](README.md) | [English](README.en.md) | [繁體中文](README.zh-TW.md) | [日本語](README.ja.md) | **한국어**

DeepUnzip은 중첩되고, 암호가 걸리고, 분할되고, 이름이 위장된 압축 파일을 한 번에 풉니다.

## 실행 화면

![DeepUnzip 창](docs/images/window-ko.png)

그래픽 프로그램: 폴더를 창에 끌어다 놓아 대기열에 넣습니다. "시작"을 누르기 전에 폴더마다 무엇이 들어 있고 어떻게 처리될지 볼 수 있습니다.

![DeepUnzip 실행 결과](docs/images/terminal-ko.svg)

명령줄 프로그램: 실제로 실행한 결과입니다. 폴더에는 이름이 바뀐 볼륨이 하나 있고, 나머지 두 볼륨은 각각 다른 압축 파일 안에 들어 있으며 그중 하나에는 비밀번호가 걸려 있습니다. DeepUnzip은 바깥 압축 파일을 열어 세 볼륨을 모으고, 비밀번호 목록의 두 번째 비밀번호로 푼 다음, 각 볼륨이 어디서 왔는지 보여 줍니다.

## 무엇을 해결하나

압축 파일을 자주 다루다 보면 이런 일을 겪게 됩니다.

- 다운로드 폴더에 게임 모드, 에셋 팩, Google Takeout이 여러 개로 나눠 내보낸 사진 zip 같은 압축 파일이 수십 개 쌓여 있습니다. 폴더째 DeepUnzip에 넘기면 한 번에 모두 풉니다. 푼 압축 파일은 휴지통으로 옮기고, 풀지 못한 파일은 그대로 둡니다.
- 같은 포럼이나 그룹, 작성자가 올린 파일은 늘 같은 비밀번호 몇 개를 씁니다. 이 비밀번호를 `passwords.txt`에 적어 두면 순서대로 시도하므로 매번 입력할 필요가 없습니다. 실행 중에 새로 입력한 비밀번호도 자동으로 추가됩니다.
- 포럼, Discord, Telegram에서 받은 `.part1.rar`부터 `.part8.rar`까지의 파일, 또는 메일 첨부 용량 제한 때문에 `.zip`, `.z01`, `.z02`로 나뉜 파일. 입력한 폴더 안에만 있으면 서로 다른 하위 폴더에 흩어져 있어도 DeepUnzip이 알아서 모은 다음 풉니다.
- 압축 파일 안에 또 압축 파일이 있는 경우. 예를 들어 모음집의 작품마다 따로 압축되어 있을 때입니다. DeepUnzip은 더 풀 압축 파일이 없을 때까지 한 단계씩 계속 풉니다.
- 메일이나 메신저의 첨부 파일 필터를 통과하려고 `.zip`의 이름을 `.zip.txt`처럼 바꾼 경우. DeepUnzip은 확장자가 아니라 파일 내용으로 압축 파일을 알아봅니다.

이런 일을 손으로 처리하려면 하나씩 열어 비밀번호를 시도하고, 볼륨을 옮기고, 마지막으로 어떤 원본을 지워도 되는지 직접 판단해야 합니다. DeepUnzip은 이 과정을 한 번에 처리하며, 원본을 지우기 전에 거기서 풀어낸 내용이 모두 처리되었는지 확인합니다.

## 기능

- 압축을 푸는 방식이 같은 두 프로그램: 그래픽 프로그램(`deepunzip-gui`)은 대기열이 있고, 시작하기 전에 폴더마다 내용을 미리 보여 주며, 실행 중에 일시 중지하거나 취소할 수 있고, 비밀번호 목록과 이름 변경 규칙을 창에서 편집할 수 있습니다. 명령줄 프로그램(`deepunzip`)은 터미널과 스크립트용이며, JSON 출력과 명확한 종료 코드를 제공합니다.
- 더 풀 것이 없을 때까지 중첩된 압축 파일을 한 단계씩 엽니다.
- `.7z.001`, `.part1.rar`, `.rar` + `.r00`, `.zip` + `.z01` 등의 분할 형식을 지원합니다. 볼륨이 여러 폴더에 흩어져 있거나 다른 압축 파일 안에 들어 있어도 됩니다.
- 비밀번호 목록의 비밀번호를 순서대로 시도합니다. 실행 중에 입력한 비밀번호는 파일을 여는 데 성공하면 바로 저장합니다.
- 규칙에 따라 망가진 파일 이름을 되돌리며, 규칙은 직접 추가하고 바꿀 수 있습니다. 끝내 풀지 못한 파일은 원래 이름으로 되돌립니다.
- 원본 파일은 거기서 풀어낸 내용이 모두 성공했을 때만 지우며, 기본적으로 휴지통으로 옮깁니다. 풀지 못한 것은 그대로 남겨 두고, 마지막에 이유와 위치를 알려 줍니다.
- 릴리스 패키지에 Python과 7-Zip 26.03이 들어 있어 따로 설치할 것이 없습니다.

## 빠른 시작

시스템마다 패키지가 두 개 있습니다("릴리스 패키지" 참고). 편한 쪽을 고르세요.

### 그래픽 프로그램

1. [Releases](https://github.com/rozx/DeepUnzip/releases)에서 사용 중인 시스템용 `deepunzip-gui-…`를 내려받아 풉니다. Windows와 Linux에서는 프로그램이 파일 하나이므로 어디에 두어도 됩니다.
2. 실행합니다.
   - Windows: `deepunzip-gui.exe`를 두 번 클릭합니다.
   - macOS: 처음 열기 전에 격리 속성을 지운 다음("자주 묻는 질문" 참고) `DeepUnzip.app`을 엽니다.
   - Linux: `./deepunzip-gui`를 실행합니다.
3. 폴더나 압축 파일을 창에 끌어다 놓고 "시작"을 누릅니다.

### 명령줄 프로그램

1. [Releases](https://github.com/rozx/DeepUnzip/releases)에서 사용 중인 시스템용 `deepunzip-…`를 내려받아 풉니다.
2. Windows: 처리할 폴더나 압축 파일을 `deepunzip.exe` 위로 끌어다 놓습니다.
3. macOS / Linux: 터미널에서 실행합니다(macOS에서는 처음 실행하기 전에 마찬가지로 격리 속성을 지우세요).

   ```bash
   tar -xzf deepunzip-v3.3.0-macos-arm64.tar.gz
   ./deepunzip ~/Downloads/archives
   ```

풀린 파일은 기본적으로 입력 폴더 안의 `unzipped/`에 들어갑니다.

## 사용법

### 그래픽 프로그램

- **대기열에 넣기**: "폴더 추가…", "파일 추가…"를 누르거나 폴더와 파일을 창의 아무 곳에나 끌어다 놓습니다. 폴더 하나가 대기열의 항목 하나입니다. 내용이 겹치는 경로(폴더와 그 안의 파일 등)는 한 항목으로 합치고, 창에서 그 사실을 알려 줍니다.
- **미리 보기**: 대기 중인 항목을 선택하면 "개요"에 압축 파일 수, 분할 세트 수, 위장된 것 같은 파일 이름, 시도할 비밀번호 수, 결과를 둘 위치가 나옵니다. "시작"을 누르기 전에는 폴더의 파일을 전혀 건드리지 않습니다.
- **실행**: "시작"은 대기 중인 항목을 차례로 처리합니다. "일시 중지"는 지금 푸는 압축 파일이 끝난 뒤에 적용되고, "계속"으로 이어서 처리합니다. "취소"는 바로 멈춥니다. 이미 풀어낸 파일은 평소처럼 출력 폴더로 옮기고, 끝나지 않은 부분의 원본 파일은 남겨 두므로 나중에 다시 처리할 수 있습니다. 창 제목에 진행 상황이 표시되고, 비밀번호가 필요하거나 일괄 작업이 끝나면 작업 표시줄 버튼이 깜박입니다(macOS에서는 Dock 아이콘이 튀어 오릅니다).
- **비밀번호**: 맞는 비밀번호가 없으면 창에 대화 상자가 열립니다. 비밀번호를 입력하고 "전역 비밀번호 목록에 저장"과 "이 폴더의 비밀번호 목록에 저장" 중 하나를 고르거나, 이 압축 파일을 건너뛰거나, 이번 작업이 끝날 때까지 더 묻지 않게 할 수 있습니다.
- **결과**: 항목이 끝나면 결과가 표시되며, "출력 폴더 열기"나 "다시 대기열에 추가"를 쓸 수 있습니다.
- **출력 위치**: 기본값은 각 입력 폴더 안의 `unzipped`입니다. "설정" 페이지에서 한 폴더에 모으도록 바꿀 수 있으며, 그러면 입력 폴더마다 그 안에 폴더가 하나씩 생깁니다. 항목마다 시작하기 전에 "변경…"으로 다른 폴더를 고를 수도 있습니다.
- **제거**: 항목의 "×", "대기열에서 제거", 대기열 위의 "비우기"는 항목을 대기열에서 빼기만 하고 파일은 건드리지 않습니다.
- **기본 압축 해제 앱과 바로 풀기**: "설정" 페이지에서 패키지 버전을 주요 압축 형식(`.zip`, `.7z`, `.rar`, `.tar`, `.gz`/`.tgz`, `.bz2`/`.tbz2`, `.xz`/`.txz`)별로 시스템 기본 압축 해제 앱으로 설정하거나 해제할 수 있습니다(macOS, Windows, Linux 지원, 관리자 권한 불필요). 시스템에서 파일을 열 때 자동으로 압축 해제를 시작하고 문제없이 끝나면 창을 자동으로 닫는 옵션도 켤 수 있습니다(미해결 항목, 실패, 취소가 있으면 창이 열려 있습니다).
- **다른 페이지**: "전역 비밀번호"에서 전역 목록을 편집하고, "이름 변경 규칙"에서 파일 이름을 되돌리는 규칙을 편집합니다("자주 묻는 질문" 참고). "설정"에서는 언어, 원본 파일을 휴지통으로 옮길지 영구 삭제할지, 기본 출력 위치, 압축 파일 열기 및 기본 앱 옵션을 고릅니다.

### 명령줄 프로그램

```text
deepunzip [옵션] <파일 또는 폴더>...
```

폴더를 넘기면 그 안의 모든 파일을 처리합니다. 분할 볼륨 하나만 넘기면 같은 폴더에 있는 같은 세트의 나머지 볼륨도, 이름이 바뀐 것까지 함께 처리합니다.

| 옵션 | 동작 |
| --- | --- |
| `--output 폴더` | 풀어낸 파일을 `unzipped/` 대신 이 폴더에 씀 (한 번 실행에 입력 폴더 하나만) |
| `--permanent-delete`, `-pd` | 풀어낸 원본 파일을 휴지통으로 옮기지 않고 삭제 |
| `--json` | 프로그램용 JSON 줄을 출력하고 아무것도 묻지 않음 |
| `--version`, `-v` | 버전 표시 |
| `--help` | 도움말 표시 |

맞는 비밀번호가 없으면 비밀번호를 입력할지, 이 압축 파일을 건너뛸지, 이후의 비밀번호 질문을 모두 건너뛸지 묻습니다. 입력한 비밀번호로 파일을 열었다면 전역 목록에 저장합니다.

`--output`으로 지정하는 폴더는 입력 폴더 안이어도 되고 다른 드라이브여도 됩니다. 입력 폴더 자체나 입력 폴더를 포함하는 폴더는 쓸 수 없고, 쓰기가 가능해야 합니다. 쓸 수 없는 폴더라면 아무것도 건드리기 전에 종료 코드 2로 끝납니다. 파일은 항상 먼저 입력 폴더 안의 작업 폴더에 풀리므로, 입력 폴더가 있는 드라이브에도 여유 공간이 충분해야 합니다. 입력 폴더 안에 둔 출력 폴더는 나중에 `--output` 없이 실행하면 보통 폴더로 처리됩니다.

#### 종료 코드

| 종료 코드 | 의미 |
| --- | --- |
| `0` | 모두 풀었거나 처리할 것이 없음 |
| `1` | 실행은 끝났지만 풀지 못한 항목이 있으며, 해당 원본 파일은 남겨 둠 |
| `2` | 실행할 수 없음: 7-Zip이 없거나, 지정한 경로가 모두 없거나, 출력 폴더를 쓸 수 없거나, 오류가 발생함 |

#### 스크립트에서 사용하기

`--json`을 붙이면 표준 출력의 각 줄이 JSON 객체 하나가 되며, 마지막 줄은 항상 `summary`입니다.

```json
{"event": "summary", "schema_version": 1, "status": "partial", "files": 12, "output_dirs": ["D:\\Downloads\\unzipped"], "sources": {"deleted": 3, "kept": 1}, "duplicates_skipped": 0, "unresolved": [{"root": 1, "path": "locked.7z", "reason": "password"}], "exit": 1}
```

`--json` 모드에서는 비밀번호를 묻지 않고, 끝날 때 Enter를 기다리지도 않습니다. 표준 입력이 터미널이 아닐 때(예: 작업 스케줄러)도 묻지 않습니다.

### 비밀번호 목록

`passwords.txt`에 한 줄에 하나씩 비밀번호를 적습니다. 비밀번호 목록은 두 종류입니다.

- **전역 목록**: 데이터 폴더(다음 절 참고)의 `passwords.txt`. 모든 입력 폴더에 사용합니다.
- **폴더 목록**: 입력 폴더(또는 입력 파일이 있는 폴더)의 `passwords.txt`. 그 폴더에만 사용합니다.

먼저 빈 비밀번호를 시도하고, 그다음 전역 비밀번호를 순서대로, 마지막으로 그 폴더 자신의 비밀번호를 시도합니다. 여러 폴더를 한 번에 처리해도 다른 폴더의 목록은 사용하지 않습니다. `#`으로 시작하는 줄은 주석이며, `#`으로 시작하는 비밀번호는 `\#abc`처럼 씁니다. 파일 인코딩은 UTF-8, GBK, Big5, UTF-16 중 무엇이든 됩니다.

그래픽 프로그램에서는 "전역 비밀번호" 페이지에서 전역 목록을 편집합니다. 대기열의 항목을 선택하면 "폴더 비밀번호" 탭에서 그 폴더의 목록을 편집할 수 있고, 비밀번호를 전역 목록으로 옮길 수도 있습니다. 비밀번호는 그대로 표시되고, 바꿀 때마다 바로 저장되며, 실행 중에 추가한 비밀번호는 그 뒤에 열거나 다시 시도하는 압축 파일에 사용합니다.

출력에는 비밀번호 자체가 나오지 않고 "비밀번호 #2" 같은 번호만 표시합니다.

### 데이터 폴더

전역 목록, 직접 만든 이름 변경 규칙(`cloaked_file_rules.json`), 그래픽 프로그램의 설정(`deepunzip-gui-settings.json`)은 데이터 폴더에 있습니다. 두 프로그램의 데이터 폴더가 다르므로 전역 목록도 따로입니다.

| 프로그램 | 데이터 폴더 |
| --- | --- |
| 명령줄 프로그램 | 프로그램 자신의 폴더(소스에서 실행할 때는 프로젝트 루트) |
| 그래픽 프로그램, Windows | `%APPDATA%\DeepUnzip` |
| 그래픽 프로그램, macOS | `~/Library/Application Support/DeepUnzip` |
| 그래픽 프로그램, Linux | `~/.config/deepunzip`(`XDG_CONFIG_HOME`을 설정했다면 `$XDG_CONFIG_HOME/deepunzip`) |

그래픽 프로그램의 데이터 폴더는 처음 저장할 때 만들어지며, "설정" 페이지의 "정보"에서 바로 열 수 있습니다. 명령줄 프로그램의 비밀번호를 그래픽 프로그램에서도 쓰려면 그 `passwords.txt`를 복사해 두세요.

### 언어

한국어, 영어, 중국어 간체, 중국어 번체, 일본어를 지원합니다. 기본적으로 시스템 언어를 따르며, 그 밖의 언어를 쓰는 시스템에서는 영어로 표시합니다. 환경 변수 `DEEPUNZIP_LANG`를 `ko`, `en`, `zh`, `zh-TW`, `ja` 중 하나로 설정하면 언어를 지정할 수 있습니다. 그래픽 프로그램은 "설정" 페이지에서도 언어를 고를 수 있으며, 다음에 시작할 때 적용됩니다. 환경 변수를 설정했다면 환경 변수가 우선합니다.

## 동작 방식

1. 입력 폴더를 살펴보고 규칙에 따라 망가진 파일 이름을 되돌립니다.
2. 라운드 단위로 처리합니다. 라운드마다 열 수 있는 압축 파일을 한 단계씩 풀고, 꺼낸 파일은 다음 라운드로 넘깁니다.
3. 바깥 압축 파일이 모두 열리면 분할 볼륨을 조립합니다. 먼저 첫 번째 볼륨이 있는 폴더에서 같은 세트의 볼륨을 찾고, 다 모이지 않으면 범위를 단계적으로 넓혀 최대 입력 폴더까지 찾습니다. 각 조합은 파일 크기와 7z 헤더로 먼저 걸러 낸 뒤 7-Zip으로 확인합니다.
4. 실행 중에 추가한 비밀번호는 이후 압축 파일에 쓰이고, 비밀번호 때문에 실패했던 분할 세트도 그 비밀번호로 다시 시도합니다.
5. 어떤 라운드에서 아무 진전이 없으면 끝납니다. 풀어낸 파일은 출력 폴더로 옮기고, 꺼냈지만 처리하지 못한 것(열리지 않는 안쪽 압축 파일, 다 모이지 않은 분할 볼륨)도 그곳에 둡니다. 입력 폴더에 원래 있던 파일은 그 자리에 남습니다.
6. 원본 파일은 거기서 풀어낸 내용이 모두 성공했을 때만 지웁니다.

실행이 도중에 중단되었다면(Ctrl+C를 눌렀거나 프로그램이 비정상 종료된 경우 등) 같은 폴더로 한 번 더 실행하면 됩니다. 옮겨 둔 볼륨을 원래 자리로 되돌리고, 지난번의 이름 변경을 되돌릴지 물은 뒤 압축을 다시 풉니다. 출력 폴더에 이미 있는 같은 파일은 중복으로 저장하지 않고, 남은 작업 폴더는 이번 실행이 끝날 때 정리합니다.

## 릴리스 패키지

| 플랫폼 | 명령줄 프로그램 | 그래픽 프로그램 |
| --- | --- | --- |
| Windows x64 | `deepunzip-v3.3.0-windows-x64.zip` | `deepunzip-gui-v3.3.0-windows-x64.zip` |
| macOS Intel | `deepunzip-v3.3.0-macos-x64.tar.gz` | `deepunzip-gui-v3.3.0-macos-x64.tar.gz` |
| macOS Apple Silicon | `deepunzip-v3.3.0-macos-arm64.tar.gz` | `deepunzip-gui-v3.3.0-macos-arm64.tar.gz` |
| Linux x64 | `deepunzip-v3.3.0-linux-x64.tar.gz` | `deepunzip-gui-v3.3.0-linux-x64.tar.gz` |
| Linux ARM64 | `deepunzip-v3.3.0-linux-arm64.tar.gz` | `deepunzip-gui-v3.3.0-linux-arm64.tar.gz` |

모든 패키지에는 자체 7-Zip과 라이선스 파일이 들어 있고, 그래픽 프로그램 패키지에는 Qt for Python의 라이선스 전문(`licenses/pyside6/`)도 들어 있습니다. Windows와 Linux의 그래픽 프로그램은 파일 하나로, 시작할 때마다 함께 든 라이브러리를 임시 폴더에 먼저 풀기 때문에 시작이 1~2초 더 걸립니다. macOS 버전은 `DeepUnzip.app`입니다. 릴리스 페이지의 `SHA256SUMS`에 열 개 모두의 체크섬이 있습니다. Linux 버전은 Ubuntu 24.04에서 빌드합니다. 7-Zip의 출처와 체크섬은 [7z/README.md](7z/README.md)를 참고하세요.

이번 버전의 변경 사항은 [릴리스 노트](docs/releaseNotes/v3.3.0.md)를 참고하세요.

## 자주 묻는 질문

### 일부 원본 파일이 지워지지 않은 이유는?

거기서 풀어낸 것 중에 비밀번호가 틀리거나 볼륨이 모자라는 등 처리하지 못한 것이 있기 때문입니다. 실행이 끝날 때 나오는 목록에 항목마다 이유와 위치가 적혀 있습니다. 비밀번호나 볼륨을 채운 뒤 다시 실행하세요.

### Windows에 "Windows의 PC 보호" 창이 뜹니다

프로그램에 코드 서명이 없어서 처음 실행할 때 이 창이 뜰 수 있습니다. "추가 정보"를 누른 다음 "실행"을 누르세요.

### macOS에서 개발자를 확인할 수 없다고 나옵니다

프로그램이 공증을 받지 않았기 때문입니다. 처음 실행하기 전에 터미널에서 풀어낸 프로그램의 격리 속성을 지우세요.

```bash
xattr -d com.apple.quarantine ./deepunzip        # 명령줄 프로그램
xattr -dr com.apple.quarantine DeepUnzip.app     # 그래픽 프로그램: -r로 .app 전체에 적용
```

### 그래픽 프로그램을 쓰려면 무엇이 필요한가요?

데스크톱 환경이 필요합니다. 그래픽 프로그램은 Qt for Python(PySide6 6.12.0)으로 만들었으며, 아래 표는 이 라이브러리가 공개한 최소 요구 사항이고 릴리스 패키지로 실제 측정한 값이 아닙니다. 명령줄 프로그램에는 이런 제한이 없습니다.

| 시스템 | 최소 요구 사항 |
| --- | --- |
| macOS | macOS 14 이상(Intel, Apple Silicon) |
| Linux x64 | glibc 2.34 이상 |
| Linux ARM64 | glibc 2.39 이상 |

Linux 버전은 Ubuntu 24.04에서 빌드하므로, 그보다 오래된 배포판에서는 위 표를 충족해도 필요한 시스템 라이브러리가 빠져 있을 수 있습니다.

### 규칙에 없는 방식으로 파일 이름이 망가져 있습니다

그래픽 프로그램의 "이름 변경 규칙" 페이지가 가장 쉽습니다. 규칙을 새로 만들고 "파일 선택…"으로 실제 파일에 시험해 본 뒤, 결과가 맞으면 저장하세요. 저장한 규칙은 그 뒤에 시작하는 폴더에 적용되며, "기본 규칙으로 복원"으로 언제든 기본값으로 돌아갈 수 있습니다.

명령줄 프로그램만 쓴다면 기본 규칙 [`deepunzip/config/cloaked_file_rules.json`](deepunzip/config/cloaked_file_rules.json)을 데이터 폴더("사용법" 참고)에 복사하고 거기에 규칙을 추가하세요. 형식은 [AGENTS.md](AGENTS.md)의 "Renaming/Uncloaking rules" 절에 있습니다. 이 파일은 기본 규칙 전체를 대신하며 프로그램을 업그레이드해도 남습니다. 내용에 오류가 있으면 경고를 표시하고 기본 규칙을 사용합니다.

보통 파일을 잘못 바꾸지 않도록, 이름에 `.7z`, `.rar`, `.zip`이 없는 파일은 내용이 실제로 압축 파일일 때만 이름을 바꿉니다. 새 규칙 기여도 환영합니다.

### `temp.deepunzip-`로 시작하는 폴더가 생겼습니다

이전 실행이 중단되면서 남은 작업 폴더입니다. 같은 폴더로 한 번 더 실행하면, 실행이 끝날 때 휴지통으로 옮깁니다(영구 삭제를 골랐다면 바로 지웁니다). 원래 자리로 되돌리지 못한 볼륨이 안에 남아 있거나 다른 실행이 아직 쓰고 있다면 지우지 않고 위치를 알려 줍니다.

## 개발

Python 3.13 이상과 [Poetry](https://python-poetry.org/)가 필요합니다.

```bash
git clone https://github.com/rozx/DeepUnzip.git
cd DeepUnzip
poetry install

poetry run deepunzip <파일 또는 폴더>   # 소스에서 실행(dz도 가능)
poetry run pytest -q                     # 테스트 실행
poetry run build                         # 현재 플랫폼용 단독 실행 명령줄 프로그램을 dist/에 빌드

poetry install --with gui                # 그래픽 프로그램에는 선택 그룹 gui가 필요
poetry run deepunzip-gui                 # 그래픽 프로그램을 소스에서 실행
poetry run build --gui                   # 현재 플랫폼용 그래픽 프로그램을 dist/에 빌드
```

빌드는 대상 시스템과 아키텍처에서 해야 합니다. 구조, 개발 규칙, 릴리스 절차는 [AGENTS.md](AGENTS.md)와 [CLAUDE.md](CLAUDE.md)에 정리되어 있습니다.

터미널 출력을 바꿨다면 `poetry run python -m scripts.generate_screenshots`로 위의 터미널 스크린샷을, 창을 바꿨다면 `poetry run python -m scripts.generate_screenshots window`로 창 스크린샷을 다시 만드세요(창 스크린샷에는 gui 그룹이 필요합니다).

## 라이선스와 감사의 말

DeepUnzip은 MIT 라이선스로 공개합니다. [LICENSE](LICENSE)를 참고하세요. 압축 해제 엔진은 [7-Zip](https://www.7-zip.org/)으로, 모든 패키지에 함께 들어 있으며 7-Zip 자체의 라이선스(GNU LGPL과 unRAR 제한)를 따릅니다. 그래픽 프로그램은 [Qt for Python](https://doc.qt.io/qtforpython-6/)(PySide6)을 GNU LGPL v3에 따라 사용하며, 그 라이선스 전문은 모든 그래픽 프로그램 패키지에 함께 들어 있습니다.

만든 사람: [Rozx](https://github.com/rozx)
