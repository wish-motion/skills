# 第三方工具、采样与商标说明

本 skill 不打包第三方二进制软件、专有模型、商业字体或官方原片，所有外部依赖均由用户在本地自行安装或按需拉取，并遵循各自的开源许可协议。

## 依赖库与工具

- **FFmpeg / FFprobe**（LGPL / GPL，视安装发行版而定）：<https://ffmpeg.org>
- **NumPy**（BSD-3-Clause）：<https://numpy.org>
- **SciPy**（BSD-3-Clause）：<https://scipy.org>
- **Pillow**（MIT-CMU）：<https://python-pillow.org>
- **OpenCV (`opencv-python-headless`)**（Apache-2.0）：<https://opencv.org>
- **soundfile**（BSD-3-Clause）：<https://github.com/bastibe/python-soundfile>
- **pyloudnorm**（MIT）：<https://github.com/csteinmetz1/pyloudnorm>
- **librosa**（ISC，音频拍点与响度分析）：<https://librosa.org>
- **Blender**（GPL-3.0，可选，用于 3D 器物建模与物理渲染）：<https://www.blender.org>

## 可选公共领域（CC0）真乐器采样源

`scripts/music_engine.py --fetch` 仅按需从以下公开 CC0 仓库稀疏检出所需乐器文件夹（公共领域，可商用、可修改、无需署名）：

- **Versilian Community Sample Library (VCSL)**（CC0-1.0）：<https://github.com/sgossner/VCSL>
- **Versilian Studios Chamber Orchestra 2 Community Edition (VSCO-2-CE)**（CC0-1.0）：<https://github.com/sgossner/VSCO-2-CE>

## 推荐开源免费商用字体（OFL-1.1）

脚本默认自动寻找本机已安装的衬线字体，或读取项目 `fonts/` 目录下的字体文件。推荐自行下载以下免费商用开源字体放入 `fonts/`：

- **思源宋体 Noto Serif SC**（中文编辑感衬线体，OFL-1.1）：<https://fonts.google.com/noto/specimen/Noto+Serif+SC>
- **Cormorant Garamond Italic**（英文高对比艺术斜体衬线，OFL-1.1）：<https://fonts.google.com/specimen/Cormorant+Garamond>

## 商标与版权声明

- 本项目所总结的「共水平切线圆弧匹配剪辑」「同心圆匹配剪辑」「高潮骤停留白」属于通用视听剪辑与声学设计技法。
- 文中提及的 Claude、Anthropic、GPT Image、Seedance、Veo、Kling、Suno、Blender 等产品名称与商标均归各自权利人所有，本项目与上述公司无任何隶属、授权或背书关系。
- 本项目不包含任何官方宣传片原片；用户创作时使用的画面素材、配乐、音效与字体，请自行确认授权范围并遵守发布平台的「内容由 AI 生成」自主声明规范。
