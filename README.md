<p align="center">
  <img src="icons/app_icon.svg" width="128" height="128" alt="DeepUnzip">
</p>

<h1 align="center">深度解压 DeepUnzip</h1>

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

**简体中文** | [English](README.en.md) | [繁體中文](README.zh-TW.md) | [日本語](README.ja.md) | [한국어](README.ko.md)

深度解压：一次解开套娃、加密、分卷和伪装的压缩包。

## 运行效果

![深度解压的图形界面](docs/images/window-zh.png)

图形界面：按下「开始」之前，就能看到每个文件夹里有多少压缩包、几组分卷、哪些文件名像是被伪装过，以及会依次尝试几个密码。

![深度解压的运行结果](docs/images/terminal-zh.svg)

上图是一次真实运行的结果：文件夹里有一个改了名的分卷，另外两个分卷分别装在两个压缩包里，其中一个还加了密码。深度解压先打开外层压缩包，找齐三个分卷，用密码本里的第二个密码解开，最后列出每个分卷的来历。

## 解决什么问题

压缩包用得多了，总会遇到下面这些情况：

- 下载目录里攒了几十个压缩包，比如游戏 Mod、素材包，或者 Google Takeout 拆成的一串照片导出包。把整个文件夹交给深度解压，一次全部解开；解开了的压缩包移到回收站，解不开的原样留下。
- 同一个论坛、群组或作者发的资源，密码来来回回就那几个。把它们写进 `passwords.txt`，程序会按顺序逐个尝试，不用每次手动输入；运行中新输入的密码也会自动记进去。
- 从论坛、Discord 或 Telegram 下载的 `.part1.rar` 到 `.part8.rar`，或者因为邮件附件大小限制被拆成 `.zip`、`.z01`、`.z02` 的文件。只要都在同一个输入文件夹里，哪怕分散在不同的子文件夹，程序也会自己找齐再解压。
- 压缩包里还有压缩包，比如合集里的每个作品又单独打了包。程序会一层层解开，直到没有压缩包为止。
- 为了通过邮件或聊天软件的附件过滤，`.zip` 被改成了 `.zip.txt` 这样的名字。程序按文件内容而不是扩展名识别压缩包。
- 网盘上的资源为了躲避审查，文件名被故意改坏，`movie.7z.001` 变成 `movie.7z.001删除`，分卷还被拆开，各自装进别的压缩包。程序会还原文件名，再从各个压缩包里把分卷找齐。

手动处理这些情况，要一个个打开、试密码、挪分卷，最后还得自己判断哪些原文件可以删。深度解压把这些合成一条命令，删除原文件前会确认它解出的东西都处理好了。

## 功能

- 按规则还原被改坏的文件名。规则可以自己改：在你的文件所在的文件夹（见「密码」）放一个 `cloaked_file_rules.json`，它会整个替换内置规则。如果文件最后没能解开，原文件名会被改回来。
- 支持 `.7z.001`、`.part1.rar`、`.rar` + `.r00`、`.zip` + `.z01` 等分卷格式。分卷可以散落在不同文件夹，也可以藏在别的压缩包里。
- 从 `passwords.txt` 里按顺序试密码。运行中手动输入的密码会用于后面的压缩包，确认能解开文件后立即保存下来。
- 逐层解开嵌套的压缩包，直到没有新东西可解。
- 原文件只有在解出的内容全部处理成功后才会删除，默认移到回收站。解不开的东西会保留，并在结尾写明原因和位置。
- 提供 `--json` 输出和明确的退出码，方便写进脚本。
- 有两种形式：命令行程序，用在终端和脚本里；图形界面程序（`deepunzip-gui`），带任务队列、密码本和改名规则编辑页。
- 发布包自带 Python 和 7-Zip 26.03，下载后直接运行。

## 快速开始

每个版本为每种系统提供两个发布包（见下方「发布包」）：图形界面程序，打开就是一个窗口；命令行程序，用在终端和脚本里。两者解压的方式完全一样。

### 图形界面程序

1. 在 [Releases](https://github.com/rozx/DeepUnzip/releases) 下载对应系统的 `deepunzip-gui-…` 并解开。解出的文件要放在一起：程序离不开随它一起的那些文件夹。
2. 启动：
   - Windows：双击 `deepunzip-gui` 文件夹里的 `deepunzip-gui.exe`。
   - macOS：先去掉隔离属性（见「常见问题」），再打开 `DeepUnzip.app`。
   - Linux：运行 `deepunzip-gui/deepunzip-gui`。
3. 把文件夹或压缩包拖进窗口，或者点「添加文件夹…」「添加文件…」，然后点「开始」。

解压结果默认放在每个输入文件夹里的 `unzipped` 文件夹。想放到别处：在按「开始」之前选中队列里的文件夹，点「更改…」；或者在「设置」页选一个文件夹统一存放，每个输入文件夹会在里面有自己的子文件夹。条目上的「×」或队列上方的「清空」可以移除不在运行的条目，不会改动任何文件。

### 命令行程序

1. 在 [Releases](https://github.com/rozx/DeepUnzip/releases) 下载对应系统的 `deepunzip-…`。
2. Windows：解开 `.zip`，把要处理的文件夹或压缩包拖到 `deepunzip.exe` 上。
3. macOS / Linux：解开 `.tar.gz`，在终端运行：

   ```bash
   tar -xzf deepunzip-v3.0.0-macos-arm64.tar.gz
   ./deepunzip ~/Downloads/资源
   ```

不论用哪个程序，解出的文件默认都在输入文件夹里的 `unzipped/` 下。

## 用法

```text
deepunzip [选项] <文件或文件夹>...
```

传入文件夹时处理其中的所有文件；只传入一个分卷时，同一文件夹里同组的其余分卷会自动带上，包括名字被改过的。输出写到输入文件夹（或文件所在文件夹）下的 `unzipped/`，也可以用 `--output` 另选文件夹。

| 选项 | 作用 |
| --- | --- |
| `--permanent-delete`, `-pd` | 直接删除已解开的原文件，不移到回收站 |
| `--json` | 输出供程序读取的 JSON 行，不询问任何问题 |
| `--output 文件夹` | 把解出的文件写到指定文件夹，而不是 `unzipped/`；只能用于一个输入文件夹 |
| `--version`, `-v` | 显示版本 |
| `--help` | 显示帮助 |

### 输出文件夹

默认情况下，解出的文件写到输入文件夹下的 `unzipped/`。用 `--output 文件夹` 可以改写到别的文件夹，可以在输入文件夹里面，也可以在别处，比如另一个盘。这个文件夹在写入第一个文件时才创建。

- `--output` 一次只能用于一个输入文件夹。传入多个输入文件夹时，程序以退出码 2 结束，因为它们的文件会混在同一个文件夹里。
- 下列情况会在动任何文件之前拒绝这个文件夹，并以退出码 2 结束：它就是输入文件夹，或包含输入文件夹；它就是某个传入的路径，或包含它；它在 `temp.deepunzip-` 开头的工作文件夹里；它无法写入。同一个文件夹的不同写法、大小写和符号链接都算同一个文件夹。
- 解压仍然需要输入文件夹所在的盘有足够的空间：文件先解到输入文件夹里的工作文件夹，最后才移到输出文件夹。把输出放到另一个盘，并不能缓解输入盘空间不足。
- 输入文件夹里面的输出文件夹，只在用 `--output` 指定它的那次运行里不会被当作输入。之后不带这个选项运行时，它就是一个普通文件夹，里面的压缩包会被解开。

### 密码

在 `passwords.txt` 里每行写一个密码。密码本有两种：

- 全局密码本：你的文件所在的文件夹里的 `passwords.txt`，对所有输入文件夹都生效。命令行程序用程序自己所在的文件夹（从源码运行时是项目根目录）；图形界面程序不管装在哪里，都用你自己的文件夹：macOS 是 `~/Library/Application Support/DeepUnzip`，Windows 是 `%APPDATA%\DeepUnzip`，Linux 是 `~/.config/deepunzip`，「设置」页会显示这个文件夹并可以打开它。所以两个程序的全局密码本是分开的；
- 文件夹密码本：输入文件夹（或输入文件所在文件夹）里的 `passwords.txt`，只对这个文件夹生效。

一次处理多个文件夹时，每个文件夹只用全局密码本和它自己的密码本，别的文件夹的密码本不会拿来试。先试全局密码，再试文件夹密码。

空密码总是最先尝试。以 `#` 开头的行是注释，以 `#` 开头的密码写成 `\#abc`。文件可以是 UTF-8、GBK、Big5 或 UTF-16 编码。

所有密码都不对时，程序会询问：输入密码、跳过这个压缩包，或者跳过之后所有的密码询问。输入的密码如果解开了文件，会追加到全局密码本。输出里不会出现密码本身，只会写「密码 #2」这样的序号。

在图形界面（`deepunzip-gui`）里，两种密码本都可以直接编辑。在「任务」页面选中一个文件夹，它的「文件夹密码」标签页显示这个文件夹的密码本，可以添加密码、移除密码，或者把密码移到全局密码本；「全局密码」页面显示全局密码本，可以添加和移除密码，移除前会先确认。密码以明文显示，每次修改都会立即保存。解压过程中添加的密码，会用在这之后打开或重试的压缩包上。解压中需要输入密码时，窗口会弹出对话框，可以选择「保存到全局密码本」或「保存到此文件夹的密码本」。每个密码前面的序号是它现在的位置；密码列表改动之后，已完成的文件夹的结果里的序号可能与它对不上。

### 语言

输出支持简体中文、繁体中文、英文、日文和韩文，默认跟随系统界面语言，其他语言的系统输出英文。设置环境变量 `DEEPUNZIP_LANG` 可以指定语言，可选值为 `zh`、`zh-TW`、`en`、`ja`、`ko`。

图形界面程序（`deepunzip-gui`）可以在「设置」页选择语言：跟随系统，或上面五种语言之一。它的顺序是：环境变量 `DEEPUNZIP_LANG`，然后是「设置」页保存的语言，然后是系统界面语言，最后是英文。更改后下次启动时生效。选择保存在你的文件所在的文件夹（见「密码」）里的 `deepunzip-gui-settings.json`，命令行程序不读取这个文件。

### 退出码

| 退出码 | 含义 |
| --- | --- |
| `0` | 全部解开，或者没有需要处理的东西 |
| `1` | 运行完成，但有解不开的项目，对应的原文件已保留 |
| `2` | 无法运行：找不到 7-Zip、给出的路径都不存在、输出文件夹不能用，或程序出错 |

### 在脚本里使用

加上 `--json` 后，标准输出每行是一个 JSON 对象，最后一行总是 `summary`：

```json
{"event": "summary", "schema_version": 1, "status": "partial", "files": 12, "output_dirs": ["D:\\Downloads\\unzipped"], "sources": {"deleted": 3, "kept": 1}, "duplicates_skipped": 0, "unresolved": [{"root": 1, "path": "locked.7z", "reason": "password"}], "exit": 1}
```

`--json` 模式下不会询问密码，也不会在结束时等待回车。标准输入不是终端时（例如计划任务）同样不会询问。

## 工作原理

1. 扫描输入文件夹，按规则还原被改坏的文件名。
2. 一轮一轮地处理。每轮把能打开的压缩包解开一层，解出来的文件进入下一轮。
3. 外层都解开以后，开始拼分卷。程序先在主卷所在的文件夹里找同组的分卷，找不齐再往外层文件夹扩大范围，最远到输入文件夹。每种组合先用文件大小和 7z 文件头筛一遍，再交给 7-Zip 验证。
4. 运行中输入的新密码会用于后面的压缩包，之前因为密码失败的分卷组也会用它再试一次。
5. 某一轮没有任何进展时结束。解出的文件移到 `unzipped/`（或 `--output` 指定的文件夹）。从压缩包里解出、但处理不了的东西（打不开的内层压缩包、凑不齐的分卷）也放到那里；输入文件夹里原有的文件留在原处。
6. 一个原文件只有在它解出的所有内容都处理成功后才会被删除。

运行中途被打断时，下次运行会把挪走的分卷放回原处，询问是否撤销上次的改名，然后重新解压。已经放进 `unzipped/` 的相同文件不会重复复制，上次留下的工作文件夹会在这次运行结束后清理掉。

## 发布包

| 平台 | 命令行程序 | 图形界面程序 |
| --- | --- | --- |
| Windows x64 | `deepunzip-v3.0.0-windows-x64.zip` | `deepunzip-gui-v3.0.0-windows-x64.zip` |
| macOS Intel | `deepunzip-v3.0.0-macos-x64.tar.gz` | `deepunzip-gui-v3.0.0-macos-x64.tar.gz` |
| macOS Apple Silicon | `deepunzip-v3.0.0-macos-arm64.tar.gz` | `deepunzip-gui-v3.0.0-macos-arm64.tar.gz` |
| Linux x64 | `deepunzip-v3.0.0-linux-x64.tar.gz` | `deepunzip-gui-v3.0.0-linux-x64.tar.gz` |
| Linux ARM64 | `deepunzip-v3.0.0-linux-arm64.tar.gz` | `deepunzip-gui-v3.0.0-linux-arm64.tar.gz` |

每个包含有程序、自带的 7-Zip 和许可证文件，Release 页面另有 `SHA256SUMS`，列出全部十个包的校验值。图形界面包解开后是一个 `deepunzip-gui` 文件夹（macOS 上是 `DeepUnzip.app`），另外带有图形界面库 Qt for Python 的许可证文本，放在 `licenses/pyside6/` 里。Linux 版在 Ubuntu 24.04 上构建。程序没有做代码签名，macOS 版也没有公证。7-Zip 的来源和校验值见 [7z/README.md](7z/README.md)。

这一版的变化见[发布说明](docs/releaseNotes/v3.0.0.md)。

## 常见问题

### 为什么有些原文件没被删除？

它解出的内容里有东西没处理成功，比如密码不对或分卷不全。运行结束时的列表会写明每一项的原因和位置。补上密码或分卷后再运行一次即可。

### Windows 提示「Windows 已保护你的电脑」

程序没有代码签名，第一次运行时可能出现这个提示。点「更多信息」，再点「仍要运行」。

### macOS 提示无法验证开发者

程序没有经过公证。在终端执行下面的命令后再运行：命令行程序用 `xattr -d com.apple.quarantine ./deepunzip`，图形界面程序用 `xattr -dr com.apple.quarantine DeepUnzip.app`。

图形界面程序请在第一次打开之前就执行这条命令。

### 图形界面程序对系统有什么要求？

需要桌面环境，以及下表中的系统。这些要求只针对图形界面包，命令行包里没有图形界面库。图形界面程序用 Qt for Python（PySide6 6.12.0）构建，下面是这个库为该版本公布的最低要求，不是对深度解压发布包实测的结果：

| 系统 | 图形界面库公布的最低要求 |
| --- | --- |
| Windows | x64 |
| macOS | macOS 14 或更高版本，Intel 和 Apple Silicon 均可 |
| Linux x64 | glibc 2.34 或更高版本 |
| Linux ARM64 | glibc 2.39 或更高版本 |

Linux 版在 Ubuntu 24.04 上构建，比它旧的系统即使达到上面的最低要求，也可能缺少程序需要的东西。

macOS 上第一次打开前要先去掉隔离属性（见上面的「macOS 提示无法验证开发者」）。Windows 上第一次运行时，可能出现和命令行程序一样的「Windows 已保护你的电脑」提示。

### 文件名被改成了规则里没有的样子

最方便的办法是用图形界面程序（`deepunzip-gui`）的「改名规则」页：新建一条规则，用一个真实的文件试一试，确认结果后保存。保存的规则对之后开始的文件夹生效。不用图形界面时，也可以按下面的方法直接改文件。

把内置规则 [`deepunzip/config/cloaked_file_rules.json`](deepunzip/config/cloaked_file_rules.json) 复制到你的文件所在的文件夹（见「密码」），文件名仍叫 `cloaked_file_rules.json`，再在里面加一条规则，格式见 [AGENTS.md](AGENTS.md) 的「Renaming/Uncloaking rules」一节。这个文件会整个替换内置规则，升级程序也不会丢；如果写错了，程序会给出警告并改用内置规则。文件名里没有 `.7z`、`.rar` 或 `.zip` 的文件，只有内容确实是压缩包时才会被改名。欢迎把新规则提交回来。

### 文件夹里出现了 `temp.deepunzip-` 开头的文件夹

这是上次运行中断后留下的工作文件夹。对同一个文件夹再运行一次即可：运行结束时会把它移到回收站（使用 `--permanent-delete` 时直接删除）。如果里面还有没能放回原处的原始分卷，或者另一次运行还在使用它，或者这次运行也不得不保留自己的工作文件夹，它会被保留，程序会提示它的位置。

## 开发

需要 Python 3.13+ 和 [Poetry](https://python-poetry.org/)。

```bash
git clone https://github.com/rozx/DeepUnzip.git
cd DeepUnzip
poetry install

poetry run deepunzip <文件或文件夹>   # 从源码运行，也可以用 dz
poetry run pytest -q                   # 运行测试
poetry run build                       # 构建当前平台的独立命令行程序到 dist/

poetry install --with gui              # 图形界面程序需要可选的 gui 依赖组
poetry run deepunzip-gui               # 从源码运行图形界面程序
poetry run build --gui                 # 构建当前平台的图形界面程序到 dist/
```

构建要在目标系统和架构上进行。架构、开发约定和发布流程见 [AGENTS.md](AGENTS.md) 和 [CLAUDE.md](CLAUDE.md)。

修改终端输出后，用 `poetry run python -m scripts.generate_screenshots` 重新生成上面的终端截图；修改窗口后，用 `poetry run python -m scripts.generate_screenshots window` 重新生成窗口截图（需要 gui 依赖组）。

## 许可证与致谢

深度解压以 MIT 许可证发布，见 [LICENSE](LICENSE)。解压引擎是 [7-Zip](https://www.7-zip.org/)，随每个发布包附带，遵循它自己的许可证（GNU LGPL 和 unRAR 限制）。图形界面程序使用 [Qt for Python](https://doc.qt.io/qtforpython-6/)（PySide6），遵循 GNU LGPL v3，它的许可证文本随每个图形界面包附带。

作者：[Rozx](https://github.com/rozx)
