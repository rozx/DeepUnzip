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

图形界面程序：把文件夹拖进窗口排队。按下「开始」之前，就能看到每个文件夹里有什么、会怎么处理。

![深度解压的运行结果](docs/images/terminal-zh.svg)

命令行程序：一次真实运行的结果。文件夹里有一个改了名的分卷，另外两个分卷分别装在两个压缩包里，其中一个还加了密码。深度解压先打开外层压缩包，找齐三个分卷，用密码本里的第二个密码解开，最后列出每个分卷的来历。

## 解决什么问题

压缩包用得多了，总会遇到下面这些情况：

- 下载目录里攒了几十个压缩包，比如游戏 Mod、素材包，或者 Google Takeout 拆成的一串照片导出包。把整个文件夹交给深度解压，一次全部解开；解开了的压缩包移到回收站，解不开的原样留下。
- 同一个论坛、群组或作者发的资源，密码来来回回就那几个。把它们写进 `passwords.txt`，程序会按顺序逐个尝试，不用每次手动输入；运行中新输入的密码也会自动记进去。
- 从论坛、Discord 或 Telegram 下载的 `.part1.rar` 到 `.part8.rar`，或者因为邮件附件大小限制被拆成 `.zip`、`.z01`、`.z02` 的文件。只要都在同一个输入文件夹里，哪怕分散在不同的子文件夹，程序也会自己找齐再解压。
- 压缩包里还有压缩包，比如合集里的每个作品又单独打了包。程序会一层层解开，直到没有压缩包为止。
- 为了通过邮件或聊天软件的附件过滤，`.zip` 被改成了 `.zip.txt` 这样的名字。程序按文件内容而不是扩展名识别压缩包。
- 网盘上的资源为了躲避审查，文件名被故意改坏，`movie.7z.001` 变成 `movie.7z.001删除`，分卷还被拆开，各自装进别的压缩包。程序会还原文件名，再从各个压缩包里把分卷找齐。

手动处理这些情况，要一个个打开、试密码、挪分卷，最后还得自己判断哪些原文件可以删。交给深度解压，这些一步完成，而且删除原文件之前，它会先确认解出的东西都处理好了。

## 功能

- 两个程序，解压方式完全一样：图形界面程序（`deepunzip-gui`）带任务队列，开始前可以预览每个文件夹，运行中可以暂停和取消，密码本和改名规则都能在窗口里编辑；命令行程序（`deepunzip`）用在终端和脚本里，支持 JSON 输出和明确的退出码。
- 逐层解开嵌套的压缩包，直到没有新东西可解。
- 支持 `.7z.001`、`.part1.rar`、`.rar` + `.r00`、`.zip` + `.z01` 等分卷格式。分卷可以散落在不同文件夹，也可以藏在别的压缩包里。
- 按顺序试密码本里的密码。运行中输入的密码一解开文件就保存下来。
- 按规则还原被改坏的文件名，规则可以自己增改。最后没能解开的文件，名字会改回原样。
- 原文件只有在它解出的内容全部处理成功后才会删除，默认移到回收站。解不开的东西保留原样，并在结尾写明原因和位置。
- 发布包自带 Python 和 7-Zip 26.03，下载后直接运行。

## 快速开始

每种系统有两个发布包（见「发布包」），选一个用即可。

### 图形界面程序

1. 在 [Releases](https://github.com/rozx/DeepUnzip/releases) 下载对应系统的 `deepunzip-gui-…` 并解开。Windows 和 Linux 上程序就是一个文件，可以放到任何地方。
2. 启动：
   - Windows：双击 `deepunzip-gui.exe`。
   - macOS：第一次打开前先去掉隔离属性（见「常见问题」），然后打开 `DeepUnzip.app`。
   - Linux：运行 `./deepunzip-gui`。
3. 把文件夹或压缩包拖进窗口，点「开始」。

### 命令行程序

1. 在 [Releases](https://github.com/rozx/DeepUnzip/releases) 下载对应系统的 `deepunzip-…` 并解开。
2. Windows：把要处理的文件夹或压缩包拖到 `deepunzip.exe` 上。
3. macOS / Linux：在终端运行（macOS 上第一次运行前同样要去掉隔离属性）：

   ```bash
   tar -xzf deepunzip-v3.2.0-macos-arm64.tar.gz
   ./deepunzip ~/Downloads/资源
   ```

解出的文件默认放在输入文件夹里的 `unzipped/`。

## 用法

### 图形界面程序

- **排队**：点「添加文件夹…」「添加文件…」，或者把文件夹和文件拖到窗口的任意位置。每个文件夹是队列里的一个条目；内容有重叠的路径（比如一个文件夹和它里面的文件）会合并成一个条目，窗口会提示。
- **预览**：选中一个等待中的条目，「概览」会列出文件夹里有多少压缩包、几组分卷、哪些文件名疑似被伪装、会依次尝试几个密码，以及结果放到哪里。按下「开始」之前，不会改动任何文件。
- **运行**：「开始」依次处理等待中的条目。「暂停」在当前压缩包解完后生效，「继续」接着处理。「取消」立即停止：已经解好的文件照常放进输出文件夹，没做完的部分对应的原文件保留，下次可以重新处理。窗口标题显示进度；需要输入密码或一批任务结束时，任务栏按钮会闪烁（macOS 上程序坞图标跳动）。
- **密码**：所有密码都不对时，窗口会弹出对话框。可以输入密码，并选择「保存到全局密码本」或「保存到此文件夹的密码本」；也可以跳过这个压缩包，或者在这批任务结束前不再询问。
- **结果**：条目结束后显示结果，可以「打开输出文件夹」，或者「重新加入队列」。
- **输出位置**：默认是每个输入文件夹里的 `unzipped`。在「设置」页可以改成统一放到一个文件夹，每个输入文件夹在里面各有一个子文件夹；单个条目在开始前也可以点「更改…」另选。
- **移除**：条目上的「×」、「从队列移除」和队列上方的「清空」只是把条目移出队列，不会改动任何文件。
- **默认解压与双击直解**：在「设置」页可按常见压缩格式（`.zip`、`.7z`、`.rar`、`.tar`、`.gz`/`.tgz`、`.bz2`/`.tbz2`、`.xz`/`.txz`）将打包版程序设为或取消系统默认解压缩软件（支持 macOS、Windows、Linux，无需管理员权限），也可开启「双击或通过系统打开文件时自动开始解压」与「自动解压全部成功后自动关闭窗口」（有未解决项、失败或取消时会保持窗口打开）。
- **其他页面**：「全局密码」编辑全局密码本；「改名规则」编辑还原文件名的规则（见「常见问题」）；「设置」选择语言、原文件移到回收站还是永久删除、默认输出位置，以及打开压缩包与默认解压软件设置。

### 命令行程序

```text
deepunzip [选项] <文件或文件夹>...
```

传入文件夹时处理其中的所有文件。只传入一个分卷时，同一文件夹里同组的其余分卷会自动带上，包括改过名的。

| 选项 | 作用 |
| --- | --- |
| `--output 文件夹` | 把解出的文件写到这个文件夹，而不是 `unzipped/`；一次只能用于一个输入文件夹 |
| `--permanent-delete`, `-pd` | 直接删除已解开的原文件，不移到回收站 |
| `--json` | 输出供程序读取的 JSON 行，不询问任何问题 |
| `--version`, `-v` | 显示版本 |
| `--help` | 显示帮助 |

所有密码都不对时，程序会询问：输入密码、跳过这个压缩包，或者跳过之后所有的密码询问。输入的密码解开文件后，会存进全局密码本。

`--output` 指定的文件夹可以在输入文件夹里面，也可以在另一个盘上。它不能是输入文件夹本身或包含输入文件夹，也必须能写入；不合适时，程序在动任何文件之前就以退出码 2 结束。文件总是先解到输入文件夹里的工作文件夹，所以输入文件夹所在的盘仍要有足够的空间。放在输入文件夹里面的输出文件夹，以后不带 `--output` 再运行时，会被当成普通文件夹处理。

#### 退出码

| 退出码 | 含义 |
| --- | --- |
| `0` | 全部解开，或者没有需要处理的东西 |
| `1` | 运行完成，但有解不开的项目，对应的原文件已保留 |
| `2` | 无法运行：找不到 7-Zip、给出的路径都不存在、输出文件夹不能用，或程序出错 |

#### 在脚本里使用

加上 `--json` 后，标准输出每行是一个 JSON 对象，最后一行总是 `summary`：

```json
{"event": "summary", "schema_version": 1, "status": "partial", "files": 12, "output_dirs": ["D:\\Downloads\\unzipped"], "sources": {"deleted": 3, "kept": 1}, "duplicates_skipped": 0, "unresolved": [{"root": 1, "path": "locked.7z", "reason": "password"}], "exit": 1}
```

`--json` 模式下不会询问密码，也不会在结束时等待回车。标准输入不是终端时（例如计划任务）同样不会询问。

### 密码本

在 `passwords.txt` 里每行写一个密码。密码本有两种：

- **全局密码本**：数据文件夹（见下一节）里的 `passwords.txt`，用于所有输入文件夹。
- **文件夹密码本**：输入文件夹（或输入文件所在的文件夹）里的 `passwords.txt`，只用于这个文件夹。

程序先试空密码，再按顺序试全局密码，最后试这个文件夹自己的密码。一次处理多个文件夹时，别的文件夹的密码本不会拿来试。以 `#` 开头的行是注释，以 `#` 开头的密码写成 `\#abc`。文件可以是 UTF-8、GBK、Big5 或 UTF-16 编码。

在图形界面程序里，「全局密码」页编辑全局密码本；选中队列里的条目，「文件夹密码」标签页编辑这个文件夹的密码本，还可以把密码移到全局密码本。密码以明文显示，每次修改立即保存，运行中加进去的密码会用在之后打开或重试的压缩包上。

输出里不会出现密码本身，只会写「密码 #2」这样的序号。

### 数据文件夹

全局密码本、自己的改名规则（`cloaked_file_rules.json`）和图形界面程序的设置（`deepunzip-gui-settings.json`）都放在数据文件夹里。两个程序的数据文件夹不同，所以各有各的全局密码本：

| 程序 | 数据文件夹 |
| --- | --- |
| 命令行程序 | 程序自己所在的文件夹（从源码运行时是项目根目录） |
| 图形界面程序，Windows | `%APPDATA%\DeepUnzip` |
| 图形界面程序，macOS | `~/Library/Application Support/DeepUnzip` |
| 图形界面程序，Linux | `~/.config/deepunzip`（设置了 `XDG_CONFIG_HOME` 时是 `$XDG_CONFIG_HOME/deepunzip`） |

图形界面程序的数据文件夹在第一次保存时才创建，「设置」页的「关于」里可以直接打开它。想让图形界面程序也用上命令行程序的密码，把那份 `passwords.txt` 复制过去即可。

### 语言

程序的文字支持简体中文、繁体中文、英文、日文和韩文，默认跟随系统语言，其他语言的系统显示英文。环境变量 `DEEPUNZIP_LANG` 可以指定语言，可选值为 `zh`、`zh-TW`、`en`、`ja`、`ko`。图形界面程序也可以在「设置」页选择语言，下次启动时生效；设置了环境变量时，以环境变量为准。

## 工作原理

1. 扫描输入文件夹，按规则还原被改坏的文件名。
2. 一轮一轮地处理：每轮把能打开的压缩包解开一层，解出来的文件进入下一轮。
3. 外层都解开以后再拼分卷：先在主卷所在的文件夹里找同组的分卷，找不齐再逐级扩大范围，最远到输入文件夹。每种组合先用文件大小和 7z 文件头筛一遍，再交给 7-Zip 验证。
4. 运行中新加的密码会用于后面的压缩包，之前因为密码失败的分卷组也会用它再试一次。
5. 某一轮没有任何进展时结束。解出的文件移到输出文件夹；解出来但处理不了的东西（打不开的内层压缩包、凑不齐的分卷）也放到那里。输入文件夹里原有的文件留在原处。
6. 一个原文件只有在它解出的所有内容都处理成功后才会被删除。

运行中途被打断（例如按了 Ctrl+C，或程序意外退出）时，对同一个文件夹再运行一次即可：程序会把挪走的分卷放回原处，询问是否撤销上次的改名，然后重新解压。输出文件夹里已有的相同文件不会重复保存，上次留下的工作文件夹会在这次运行结束后清理掉。

## 发布包

| 平台 | 命令行程序 | 图形界面程序 |
| --- | --- | --- |
| Windows x64 | `deepunzip-v3.2.0-windows-x64.zip` | `deepunzip-gui-v3.2.0-windows-x64.zip` |
| macOS Intel | `deepunzip-v3.2.0-macos-x64.tar.gz` | `deepunzip-gui-v3.2.0-macos-x64.tar.gz` |
| macOS Apple Silicon | `deepunzip-v3.2.0-macos-arm64.tar.gz` | `deepunzip-gui-v3.2.0-macos-arm64.tar.gz` |
| Linux x64 | `deepunzip-v3.2.0-linux-x64.tar.gz` | `deepunzip-gui-v3.2.0-linux-x64.tar.gz` |
| Linux ARM64 | `deepunzip-v3.2.0-linux-arm64.tar.gz` | `deepunzip-gui-v3.2.0-linux-arm64.tar.gz` |

每个包都带有自己的 7-Zip 和许可证文件，图形界面包另外带有 Qt for Python 的许可证文本（`licenses/pyside6/`）。Windows 和 Linux 的图形界面程序是单个文件，每次启动时先把自带的库解到临时文件夹，所以启动比直接运行慢一两秒；macOS 版是 `DeepUnzip.app`。Release 页面的 `SHA256SUMS` 列出全部十个包的校验值。Linux 版在 Ubuntu 24.04 上构建。7-Zip 的来源和校验值见 [7z/README.md](7z/README.md)。

这一版的变化见[发布说明](docs/releaseNotes/v3.2.0.md)。

## 常见问题

### 为什么有些原文件没被删除？

它解出的内容里有东西没处理成功，比如密码不对或分卷不全。运行结束时的列表会写明每一项的原因和位置。补上密码或分卷后再运行一次即可。

### Windows 提示「Windows 已保护你的电脑」

程序没有代码签名，第一次运行时可能出现这个提示。点「更多信息」，再点「仍要运行」。

### macOS 提示无法验证开发者

程序没有经过公证。第一次运行前，在终端里去掉解开的程序的隔离属性：

```bash
xattr -d com.apple.quarantine ./deepunzip        # 命令行程序
xattr -dr com.apple.quarantine DeepUnzip.app     # 图形界面程序：-r 处理整个 .app
```

### 图形界面程序对系统有什么要求？

需要桌面环境。图形界面程序用 Qt for Python（PySide6 6.12.0）构建，下表是这个库公布的最低要求，不是对发布包实测的结果。命令行程序不受这些限制。

| 系统 | 最低要求 |
| --- | --- |
| macOS | macOS 14 或更高版本，Intel 和 Apple Silicon 均可 |
| Linux x64 | glibc 2.34 或更高版本 |
| Linux ARM64 | glibc 2.39 或更高版本 |

Linux 版在 Ubuntu 24.04 上构建，更旧的发行版即使满足上表，也可能缺少需要的系统库。

### 文件名被改成了规则里没有的样子

用图形界面程序的「改名规则」页最方便：新建一条规则，点「选择文件…」用一个真实的文件试一试，结果对了再保存。保存的规则对之后开始的文件夹生效，「恢复内置规则」可以随时回到默认。

只用命令行程序时，把内置规则 [`deepunzip/config/cloaked_file_rules.json`](deepunzip/config/cloaked_file_rules.json) 复制到数据文件夹（见「用法」），在里面加一条规则，格式见 [AGENTS.md](AGENTS.md) 的「Renaming/Uncloaking rules」一节。这个文件会整个替换内置规则，升级程序也不会丢；写错时，程序会给出警告并改用内置规则。

为了不误改普通文件，文件名里没有 `.7z`、`.rar` 或 `.zip` 的文件，只有内容确实是压缩包时才会被改名。欢迎把新规则提交回来。

### 文件夹里出现了 `temp.deepunzip-` 开头的文件夹

这是上次运行中断后留下的工作文件夹。对同一个文件夹再运行一次，结束时它会被移到回收站（选择了永久删除时直接删除）。如果里面还有没能放回原处的分卷，或者另一次运行正在用它，它会被保留，程序会提示它的位置。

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
