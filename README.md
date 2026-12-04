# S5 LUT 格调转换器 v2

Windows 工具，将 3D `.cube` LUT 转为 Panasonic LUMIX DC-S5 上 Luminol 使用的 `.S5L`。转换时可以指定 LUT 对应的基础照片格调。

![S5 LUT 格调转换器 v2 界面，包含原始 CUBE、输出文件名和机内显示名三列](docs/converter-v2.png)

## 使用教程

1. 从 [v2 下载页](https://github.com/xibaibaibai/S5-LUT-Tag-Converter/releases/tag/v2) 下载 Windows x64 ZIP，解压后双击 `S5_LUT_Tag_Converter.exe`。
2. 点击「添加 CUBE 文件」。列表会为每行生成一个输出短文件名。点击可改名，主文件名支持 1–8 个英文字母、数字、下划线或连字符，例如 `FJ_CC.S5L`。同批文件名须互不相同，比较时忽略大小写。
3. 如有需要，编辑「机内显示名」。默认使用 CUBE 的 `TITLE`，无标题时用原文件名（去掉后缀）。清空会恢复默认。为便于机内显示，请用最多 23 个英文字符。
4. 在「基础格调」里选择 LUT 所需的输入格调，例如 `VLOG`、`STD`、`CNED2` 或 `LCLASN`。手动选择应用于整批文件，格调不同的 LUT 可以分批转换。有 `#LUMIXPHOTOSTYLE` 标签的 CUBE 可用「自动读取源文件标签」，无标签则保持未标注。
5. 选择 17³ 或 33³ 以及电脑本地磁盘上的输出目录，点击「开始转换」。每批生成独立结果目录，`MAP.TXT` 记录原文件名、输出文件名、基础格调、输出精度和机内显示名。
6. 将需要的 `.S5L` 复制到相机 SD 卡根目录的 `LUT` 文件夹。在支持标签匹配的 Luminol 中启用「生效格调 → 匹配当前格调」，再切换到相应的照片格调并打开 LUT 快捷列表。

格调标签只声明 LUT 所需的输入格调，转换过程会重采样颜色网格。请按 LUT 作者提供的输入规格选择格调。

## 示例 LUT

- [`examples/raw_lut`](examples/raw_lut) 里是按基础格调整理的源文件。`.cube` 可用于测试转换，原目录里的 `.vlt` 一并保留。
- [`examples/re_lut`](examples/re_lut) 里是对应的 33³ `.S5L`。每个格调目录的 `MAP.TXT` 都列出了源 CUBE 和当前的 S5L 文件名。

## 来源与新增功能

- **S5 助手 2.0.4**。参考其 `app/lut_converter.py` 的批量转换流程，并改编 CUBE 解析、输入检查、输出校验及超范围颜色兼容逻辑。
- **LumiMod/Luminol**。S5L 采样和编码复用 S5 助手随附的 `app/bake_s5l.py`，该文件与 Luminol `050b66a` 的转换脚本逐字节一致。照片格调标签沿用上游定义。Luminol 的 MIT 版权和许可声明见本仓库的 [APP-LICENSES.txt](APP-LICENSES.txt)。[上游转换脚本](https://github.com/LumiMod/Luminol/blob/050b66a564b71d6c003666acfb37ce252dbc2fec/tools/bake_s5l.py) · [格调标签与筛选 PR #45](https://github.com/LumiMod/Luminol/pull/45)

在此基础上，本工具增加独立 Windows 界面、转换时选择或读取格调标签、在列表中逐个编辑输出短文件名和机内显示名，以及在 `MAP.TXT` 中记录实际写入的格调和显示名。17³、33³ 和超范围颜色兼容沿用原有转换流程。

## 从源码构建

在 Windows 上使用带 PyInstaller 的 Python 环境，并确保已安装 .NET Framework 4.x 的 C# 编译器。在仓库目录运行以下命令。

```powershell
python -m pip install pyinstaller
powershell -ExecutionPolicy Bypass -File .\build.ps1
```

输出为仓库根目录的 `S5_LUT_Tag_Converter.exe`，构建中间文件保存在 `.build`。
