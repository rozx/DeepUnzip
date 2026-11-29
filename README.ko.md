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

그래픽 프로그램: "시작"을 누르기 전에 폴더마다 압축 파일이 몇 개인지, 분할 압축이 몇 묶음인지, 위장된 것 같은 파일 이름, 시도할 비밀번호 수를 보여 줍니다.

![DeepUnzip 실행 결과](docs/images/terminal-ko.svg)

위 그림은 실제 실행 결과입니다. 폴더에는 이름이 바뀐 분할 볼륨 하나가 있고, 나머지 두 볼륨은 각각 다른 압축 파일 안에 들어 있으며 그중 하나에는 비밀번호가 걸려 있습니다. DeepUnzip은 바깥 압축 파일을 열어 세 볼륨을 모으고, 비밀번호 목록의 두 번째 비밀번호로 푼 다음, 각 볼륨이 어디에서 왔는지 보여 줍니다.

## 무엇을 해결하나

압축 파일을 자주 다루다 보면 이런 일을 겪게 됩니다.

- 다운로드 폴더에 게임 모드, 에셋 팩, Google Takeout이 여러 개로 나눠 내보낸 사진 zip 같은 압축 파일이 수십 개 쌓여 있습니다. 폴더째 DeepUnzip에 넘기면 한 번에 모두 풉니다. 푼 압축 파일은 휴지통으로 옮기고, 풀지 못한 파일은 그대로 둡니다.
- 같은 포럼이나 그룹, 작성자가 올린 파일은 늘 같은 비밀번호 몇 개를 씁니다. 이 비밀번호를 `passwords.txt`에 적어 두면 순서대로 시도하므로 매번 입력할 필요가 없습니다. 실행 중에 새로 입력한 비밀번호도 자동으로 추가됩니다.
- 포럼, Discord, Telegram에서 받은 `.part1.rar`부터 `.part8.rar`까지의 파일, 또는 메일 첨부 용량 제한 때문에 `.zip`, `.z01`, `.z02`로 나뉜 파일. 입력한 폴더 안에만 있으면 서로 다른 하위 폴더에 흩어져 있어도 DeepUnzip이 알아서 모은 다음 풉니다.
- 압축 파일 안에 또 압축 파일이 있는 경우. 예를 들어 모음집의 작품마다 따로 압축되어 있을 때입니다. DeepUnzip은 더 풀 압축 파일이 없을 때까지 한 단계씩 계속 풉니다.
- 메일이나 메신저의 첨부 파일 필터를 통과하려고 `.zip`의 이름을 `.zip.txt`처럼 바꾼 경우. DeepUnzip은 확장자가 아니라 파일 내용으로 압축 파일을 알아봅니다.

이런 일을 손으로 처리하려면 하나씩 열어 비밀번호를 시도하고, 볼륨을 옮기고, 마지막으로 어떤 원본을 지워도 되는지 직접 판단해야 합니다. DeepUnzip은 이 과정을 명령 하나로 처리하며, 원본을 지우기 전에 거기서 풀어낸 내용이 모두 처리되었는지 확인합니다.

## 기능

- 규칙에 따라 망가진 파일 이름을 되돌립니다. 규칙은 직접 바꿀 수 있습니다. 내 파일이 있는 폴더('비밀번호' 참고)에 `cloaked_file_rules.json`을 두면 기본 규칙 전체를 대신합니다. 끝내 풀지 못한 파일은 원래 이름으로 되돌립니다.
- `.7z.001`, `.part1.rar`, `.rar` + `.r00`, `.zip` + `.z01` 등의 분할 형식을 지원합니다. 볼륨이 여러 폴더에 흩어져 있거나 다른 압축 파일 안에 들어 있어도 됩니다.
- `passwords.txt`의 비밀번호를 순서대로 시도합니다. 실행 중에 입력한 비밀번호는 이후 압축 파일에도 쓰고, 파일을 여는 데 성공하면 바로 저장합니다.
- 더 풀 것이 없을 때까지 중첩된 압축 파일을 한 단계씩 엽니다.
- 원본 파일은 거기서 풀어낸 내용이 모두 성공했을 때만 지우며, 기본적으로 휴지통으로 옮깁니다. 풀지 못한 것은 남겨 두고, 마지막에 이유와 위치를 알려 줍니다.
- 스크립트용으로 `--json` 출력과 명확한 종료 코드를 제공합니다.
- 두 가지 형태로 제공합니다. 터미널과 스크립트에서 쓰는 명령줄 프로그램, 그리고 대기열과 비밀번호 목록, 규칙 편집 페이지를 갖춘 그래픽 프로그램(`deepunzip-gui`)입니다.
- 릴리스 패키지에 Python과 7-Zip 26.03이 들어 있어 따로 설치할 것이 없습니다.

## 빠른 시작

릴리스마다 시스템별로 패키지가 두 개씩 있습니다(아래 "릴리스 패키지" 참고). 창을 띄워 쓰는 그래픽 프로그램과, 터미널과 스크립트에서 쓰는 명령줄 프로그램입니다. 압축을 푸는 방식은 둘 다 같습니다.

### 그래픽 프로그램

1. [Releases](https://github.com/rozx/DeepUnzip/releases)에서 사용 중인 시스템용 `deepunzip-gui-…`를 내려받아 풉니다. 풀린 파일은 한곳에 그대로 두세요. 함께 들어 있는 폴더가 없으면 프로그램이 실행되지 않습니다.
2. 실행합니다.
   - Windows: `deepunzip-gui` 폴더의 `deepunzip-gui.exe`를 두 번 클릭합니다.
   - macOS: 먼저 격리 속성을 지운 다음("자주 묻는 질문" 참고) `DeepUnzip.app`을 엽니다.
   - Linux: `deepunzip-gui/deepunzip-gui`를 실행합니다.
3. 폴더나 압축 파일을 창에 끌어다 놓거나 "폴더 추가…", "파일 추가…"로 넣은 다음 "시작"을 누릅니다.

압축 해제한 파일은 기본적으로 각 입력 폴더 안의 `unzipped` 폴더에 들어갑니다. 다른 곳에 두려면 "시작"을 누르기 전에 대기열에서 폴더를 골라 "변경…"을 누르거나, "설정" 페이지에서 한 폴더를 골라 모아 두세요(입력 폴더마다 그 안에 폴더가 생깁니다). 항목의 "×"나 대기열 위의 "비우기"로 실행 중이 아닌 항목을 지울 수 있으며, 파일은 바뀌지 않습니다.

### 명령줄 프로그램

1. [Releases](https://github.com/rozx/DeepUnzip/releases)에서 사용 중인 시스템용 `deepunzip-…`를 내려받습니다.
2. Windows: `.zip`을 풀고, 처리할 폴더나 압축 파일을 `deepunzip.exe` 위로 끌어다 놓습니다.
3. macOS / Linux: `.tar.gz`를 풀고 터미널에서 실행합니다.

   ```bash
   tar -xzf deepunzip-v3.0.0-macos-arm64.tar.gz
   ./deepunzip ~/Downloads/archives
   ```

어느 프로그램을 쓰든 풀린 파일은 기본적으로 입력한 폴더 안의 `unzipped/`에 들어갑니다.

## 사용법

```text
deepunzip [옵션] <파일 또는 폴더>...
```

폴더를 넘기면 그 안의 모든 파일을 처리합니다. 분할 볼륨 하나만 넘기면 같은 폴더에 있는 같은 세트의 나머지 볼륨도, 이름이 바뀐 것까지 함께 처리합니다. 출력은 입력 폴더(또는 입력 파일이 있는 폴더)의 `unzipped/`에 씁니다. `--output`으로 다른 폴더를 고를 수도 있습니다.

| 옵션 | 동작 |
| --- | --- |
| `--permanent-delete`, `-pd` | 풀어낸 원본 파일을 휴지통으로 옮기지 않고 삭제 |
| `--json` | 프로그램용 JSON 줄을 출력하고 아무것도 묻지 않음 |
| `--output 폴더` | 풀어낸 파일을 `unzipped/` 대신 지정한 폴더에 씀 (입력 폴더가 하나일 때만) |
| `--version`, `-v` | 버전 표시 |
| `--help` | 도움말 표시 |

### 출력 폴더

기본적으로 풀어낸 파일은 입력 폴더의 `unzipped/`에 씁니다. `--output 폴더`를 주면 다른 폴더에 씁니다. 입력 폴더 안이어도 되고, 다른 드라이브 같은 바깥 위치여도 됩니다. 이 폴더는 첫 파일을 쓸 때 만들어집니다.

- `--output`은 한 번 실행할 때 입력 폴더 하나에만 쓸 수 있습니다. 입력 폴더가 여러 개면 파일이 한 폴더에 섞이므로 종료 코드 2로 끝납니다.
- 다음 경우에는 아무것도 건드리기 전에 이 폴더를 거부하고 종료 코드 2로 끝납니다: 입력 폴더 자체이거나 입력 폴더를 포함하는 폴더일 때, 넘긴 경로 자체이거나 그 경로를 포함하는 폴더일 때, 이름이 `temp.deepunzip-`로 시작하는 작업 폴더 안에 있을 때, 쓸 수 없을 때. 표기, 대소문자, 심볼릭 링크가 달라도 같은 폴더는 같은 폴더로 봅니다.
- 압축을 풀려면 여전히 입력 폴더가 있는 드라이브에 여유 공간이 필요합니다. 파일을 먼저 입력 폴더 안의 작업 폴더에 풀고, 마지막에 출력 폴더로 옮기기 때문입니다. 출력 폴더를 다른 드라이브에 두어도 입력 드라이브의 공간 부족은 해결되지 않습니다.
- 입력 폴더 안에 있는 출력 폴더는 `--output`으로 그 폴더를 지정한 실행에서만 입력에서 빠집니다. 나중에 이 옵션 없이 실행하면 보통 폴더로 취급해서 그 안의 압축 파일을 풉니다.

### 비밀번호

`passwords.txt`에 한 줄에 하나씩 비밀번호를 적습니다. 비밀번호 목록은 두 종류입니다.

- 전역 목록: 내 파일이 있는 폴더의 `passwords.txt`. 모든 입력 폴더에 사용합니다. 명령줄 프로그램은 프로그램 자신의 폴더(소스에서 실행할 때는 프로젝트 루트)를 씁니다. 그래픽 프로그램은 어디에 설치하든 사용자 자신의 폴더를 씁니다. macOS는 `~/Library/Application Support/DeepUnzip`, Windows는 `%APPDATA%\DeepUnzip`, Linux는 `~/.config/deepunzip`이며, '설정' 페이지에서 확인하고 열 수 있습니다. 그래서 두 프로그램의 전역 목록은 따로입니다.
- 폴더 목록: 입력 폴더(또는 입력 파일이 있는 폴더)의 `passwords.txt`. 그 폴더에만 사용합니다.

여러 폴더를 한 번에 처리할 때 각 폴더에는 전역 목록과 그 폴더 자신의 목록만 사용하며, 다른 폴더의 목록은 사용하지 않습니다. 전역 비밀번호를 먼저, 폴더 비밀번호를 그다음에 시도합니다.

빈 비밀번호를 항상 가장 먼저 시도합니다. `#`으로 시작하는 줄은 주석이며, `#`으로 시작하는 비밀번호는 `\#abc`처럼 씁니다. 파일 인코딩은 UTF-8, GBK, Big5, UTF-16 중 무엇이든 됩니다.

맞는 비밀번호가 없으면 비밀번호를 입력할지, 이 압축 파일을 건너뛸지, 이후의 비밀번호 질문을 모두 건너뛸지 묻습니다. 입력한 비밀번호로 파일을 열었다면 전역 목록에 추가합니다. 출력에는 비밀번호 자체가 나오지 않고 "비밀번호 #2" 같은 번호만 표시합니다.

그래픽 프로그램(`deepunzip-gui`)에서는 두 목록을 모두 바로 편집할 수 있습니다. '작업' 페이지에서 폴더를 선택하면 '폴더 비밀번호' 탭에 그 폴더의 목록이 표시되며, 비밀번호를 추가하거나 삭제하거나 전역 목록으로 옮길 수 있습니다. '전역 비밀번호' 페이지에는 전역 목록이 표시되며, 비밀번호를 추가하고 삭제할 수 있습니다(삭제 전에 확인합니다). 비밀번호는 그대로 표시되고, 변경할 때마다 바로 저장합니다. 압축을 푸는 동안 추가한 비밀번호는 그 뒤에 열거나 다시 시도하는 압축 파일에 사용합니다. 압축을 푸는 중에 비밀번호를 입력해야 하면 창에 대화 상자가 열리고, '전역 비밀번호 목록에 저장'과 '이 폴더의 비밀번호 목록에 저장' 중에서 고를 수 있습니다. 비밀번호 앞의 번호는 현재 위치입니다. 목록이 바뀐 뒤에는 이미 끝난 폴더의 결과에 표시된 번호와 맞지 않을 수 있습니다.

### 언어

출력은 한국어, 영어, 중국어 간체, 중국어 번체, 일본어를 지원합니다. 기본적으로 시스템 표시 언어를 따르며, 그 밖의 언어를 쓰는 시스템에서는 영어로 표시합니다. 환경 변수 `DEEPUNZIP_LANG`를 `ko`, `en`, `zh`, `zh-TW`, `ja` 중 하나로 설정하면 언어를 지정할 수 있습니다.

그래픽 프로그램(`deepunzip-gui`)에서는 '설정' 페이지에서 언어를 고를 수 있습니다. 시스템 언어를 따르거나 위의 다섯 언어 중 하나를 선택합니다. 우선순위는 환경 변수 `DEEPUNZIP_LANG`, '설정' 페이지에 저장한 언어, 시스템 표시 언어, 영어 순입니다. 바꾼 언어는 다음에 프로그램을 시작할 때 적용됩니다. 선택은 내 파일이 있는 폴더('비밀번호' 참고)의 `deepunzip-gui-settings.json`에 저장되며, 명령줄 프로그램은 이 파일을 읽지 않습니다.

### 종료 코드

| 종료 코드 | 의미 |
| --- | --- |
| `0` | 모두 풀었거나 처리할 것이 없음 |
| `1` | 실행은 끝났지만 풀지 못한 항목이 있으며, 해당 원본 파일은 남겨 둠 |
| `2` | 실행할 수 없음: 7-Zip이 없거나, 지정한 경로가 모두 없거나, 출력 폴더를 쓸 수 없거나, 오류가 발생함 |

### 스크립트에서 사용하기

`--json`을 붙이면 표준 출력의 각 줄이 JSON 객체 하나가 되며, 마지막 줄은 항상 `summary`입니다.

```json
{"event": "summary", "schema_version": 1, "status": "partial", "files": 12, "output_dirs": ["D:\\Downloads\\unzipped"], "sources": {"deleted": 3, "kept": 1}, "duplicates_skipped": 0, "unresolved": [{"root": 1, "path": "locked.7z", "reason": "password"}], "exit": 1}
```

`--json` 모드에서는 비밀번호를 묻지 않고, 끝날 때 Enter를 기다리지도 않습니다. 표준 입력이 터미널이 아닐 때(예: 작업 스케줄러)도 묻지 않습니다.

## 동작 방식

1. 입력 폴더를 살펴보고 규칙에 따라 망가진 파일 이름을 되돌립니다.
2. 라운드 단위로 처리합니다. 라운드마다 열 수 있는 압축 파일을 한 단계씩 풀고, 꺼낸 파일은 다음 라운드로 넘깁니다.
3. 바깥 압축 파일이 모두 열리면 분할 볼륨을 조립합니다. 먼저 첫 번째 볼륨이 있는 폴더에서 같은 세트의 볼륨을 찾고, 다 모이지 않으면 바깥 폴더로 범위를 넓혀 최대 입력 폴더까지 찾습니다. 각 조합은 파일 크기와 7z 헤더로 먼저 걸러 낸 뒤 7-Zip으로 확인합니다.
4. 실행 중에 입력한 새 비밀번호는 이후 압축 파일에 쓰이고, 비밀번호 때문에 실패했던 분할 세트도 그 비밀번호로 다시 시도합니다.
5. 어떤 라운드에서 아무 진전이 없으면 끝납니다. 풀어낸 파일은 `unzipped/`(또는 `--output`으로 고른 폴더)로 옮깁니다. 압축 파일에서 꺼냈지만 처리하지 못한 것(열리지 않는 안쪽 압축 파일, 다 모이지 않은 분할 볼륨)도 그곳에 둡니다. 입력 폴더에 원래 있던 파일은 그 자리에 남습니다.
6. 원본 파일은 거기서 풀어낸 내용이 모두 성공했을 때만 지웁니다.

실행이 도중에 중단되면 다음 실행에서 옮겨 둔 볼륨을 원래 자리로 되돌리고, 지난번의 이름 변경을 되돌릴지 물은 뒤 압축을 다시 풉니다. 이미 `unzipped/`에 있는 같은 파일은 중복으로 복사하지 않고, 남은 작업 폴더는 이번 실행이 끝날 때 정리합니다.

## 릴리스 패키지

| 플랫폼 | 명령줄 프로그램 | 그래픽 프로그램 |
| --- | --- | --- |
| Windows x64 | `deepunzip-v3.0.0-windows-x64.zip` | `deepunzip-gui-v3.0.0-windows-x64.zip` |
| macOS Intel | `deepunzip-v3.0.0-macos-x64.tar.gz` | `deepunzip-gui-v3.0.0-macos-x64.tar.gz` |
| macOS Apple Silicon | `deepunzip-v3.0.0-macos-arm64.tar.gz` | `deepunzip-gui-v3.0.0-macos-arm64.tar.gz` |
| Linux x64 | `deepunzip-v3.0.0-linux-x64.tar.gz` | `deepunzip-gui-v3.0.0-linux-x64.tar.gz` |
| Linux ARM64 | `deepunzip-v3.0.0-linux-arm64.tar.gz` | `deepunzip-gui-v3.0.0-linux-arm64.tar.gz` |

각 패키지에는 프로그램, 함께 들어 있는 7-Zip, 라이선스 파일이 있으며, 릴리스 페이지에는 압축 파일 열 개를 모두 적은 `SHA256SUMS`도 있습니다. 그래픽 프로그램 패키지는 풀면 `deepunzip-gui` 폴더(macOS에서는 `DeepUnzip.app`)가 되며, 사용한 GUI 툴킷인 Qt for Python의 라이선스 전문도 `licenses/pyside6/`에 들어 있습니다. Linux 버전은 Ubuntu 24.04에서 빌드합니다. 프로그램에는 코드 서명이 없고, macOS 버전은 공증도 받지 않았습니다. 7-Zip의 출처와 체크섬은 [7z/README.md](7z/README.md)를 참고하세요.

이번 버전의 변경 사항은 [릴리스 노트](docs/releaseNotes/v3.0.0.md)를 참고하세요.

## 자주 묻는 질문

### 일부 원본 파일이 지워지지 않은 이유는?

거기서 풀어낸 것 중에 비밀번호가 틀리거나 볼륨이 모자라는 등 처리하지 못한 것이 있기 때문입니다. 실행이 끝날 때 나오는 목록에 항목마다 이유와 위치가 적혀 있습니다. 비밀번호나 볼륨을 채운 뒤 다시 실행하세요.

### Windows에 "Windows의 PC 보호" 창이 뜹니다

프로그램에 코드 서명이 없어서 처음 실행할 때 이 창이 뜰 수 있습니다. "추가 정보"를 누른 다음 "실행"을 누르세요.

### macOS에서 개발자를 확인할 수 없다고 나옵니다

프로그램이 공증을 받지 않았기 때문입니다. 터미널에서 명령줄 프로그램은 `xattr -d com.apple.quarantine ./deepunzip`을, 그래픽 프로그램은 `xattr -dr com.apple.quarantine DeepUnzip.app`을 실행한 뒤 다시 실행하세요.

그래픽 프로그램은 처음 열기 전에 이 명령을 실행하세요.

### 그래픽 프로그램을 쓰려면 무엇이 필요한가요?

데스크톱 환경과 아래 표의 시스템 중 하나가 필요합니다. 이 조건은 그래픽 프로그램 패키지에만 해당하며, 명령줄 프로그램 패키지에는 GUI 툴킷이 들어 있지 않습니다. 그래픽 프로그램은 Qt for Python(PySide6 6.12.0)으로 만들었습니다. 아래는 툴킷이 그 버전에 대해 직접 공개한 최소 요구 사항이며, DeepUnzip 패키지로 실제 측정한 값이 아닙니다.

| 시스템 | 툴킷이 공개한 최소 요구 사항 |
| --- | --- |
| Windows | x64 |
| macOS | macOS 14 이상(Intel, Apple Silicon) |
| Linux x64 | glibc 2.34 이상 |
| Linux ARM64 | glibc 2.39 이상 |

Linux 버전은 Ubuntu 24.04에서 빌드하므로, 그보다 오래된 시스템에서는 위의 최소 요구 사항을 충족해도 필요한 것이 빠져 있을 수 있습니다.

macOS에서는 처음 실행하기 전에 격리 속성을 지우세요(위의 "macOS에서 개발자를 확인할 수 없다고 나옵니다" 참고). Windows에서는 처음 실행할 때 명령줄 프로그램과 같은 "Windows의 PC 보호" 창이 뜰 수 있습니다.

### 규칙에 없는 방식으로 파일 이름이 망가져 있습니다

가장 쉬운 방법은 그래픽 프로그램(`deepunzip-gui`)의 "이름 변경 규칙" 페이지입니다. 규칙을 새로 만들고 실제 파일로 시험해 본 뒤, 결과를 확인하고 저장하세요. 저장한 규칙은 그 뒤에 시작하는 폴더에 적용됩니다. 그래픽 프로그램을 쓰지 않을 때는 아래 방법으로 파일을 직접 고칠 수 있습니다.

기본 규칙 [`deepunzip/config/cloaked_file_rules.json`](deepunzip/config/cloaked_file_rules.json)을 내 파일이 있는 폴더('비밀번호' 참고)에 `cloaked_file_rules.json`이라는 이름 그대로 복사하고 거기에 규칙을 추가하세요. 형식은 [AGENTS.md](AGENTS.md)의 "Renaming/Uncloaking rules" 절에 있습니다. 이 파일은 기본 규칙 전체를 대신하며 프로그램을 업그레이드해도 남습니다. 내용에 오류가 있으면 경고를 표시하고 기본 규칙을 사용합니다. 이름에 `.7z`, `.rar`, `.zip`이 없는 파일은 내용이 실제로 압축 파일일 때만 이름을 바꿉니다. 새 규칙 기여도 환영합니다.

### `temp.deepunzip-`로 시작하는 폴더가 생겼습니다

이전 실행이 중단되면서 남은 작업 폴더입니다. 같은 폴더로 한 번 더 실행하면, 실행이 끝날 때 휴지통으로 옮깁니다(`--permanent-delete`를 쓰면 바로 지웁니다). 원래 자리로 되돌리지 못한 원본 볼륨이 안에 남아 있거나, 다른 실행이 아직 쓰고 있거나, 이번 실행도 자기 작업 폴더를 남겨야 했다면 지우지 않고 위치를 알려 줍니다.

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
