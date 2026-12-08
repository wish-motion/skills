<h1 align="center">real-music</h1>

<p align="center">
  <em>用公共领域（CC0）真乐器实录采样为视频精准编曲，或把现成配乐按拍点无缝接长到任意时长</em>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/license-MIT-111111?style=flat-square" alt="MIT">
  <img src="https://img.shields.io/badge/samples-CC0%20Public%20Domain-111111?style=flat-square" alt="CC0">
  <img src="https://img.shields.io/badge/instruments-40%2B%20Calibrated-111111?style=flat-square" alt="40+ Instruments">
</p>

<p align="center"><img src="assets/demo.gif" alt="real-music CC0 acoustic sampler and cliff-drop workflow" width="520"></p>

- **告别塑料电子音与音频抽卡**：不靠代码正弦波模仿钢琴，也不用音频大模型盲抽赌节奏——由 Agent 用 Python 按精确时间轴写乐谱，引擎把每个音符换成 **CC0 真乐器实录录音**（含多力度层与 Round-Robin 轮播），再经活动响度配平、厅堂卷积混响与限幅输出 `-15 LUFS` 商用级成品。
- **三大核心能力**：
  1. **原创主题配乐**：40+ 件实测校准八度与起音延迟的 CC0 乐器（三角钢琴、竖琴、八音盒、钟琴、马林巴、颤音琴、全套弦乐拨奏/跳弓/长音、长笛、铜管、原声卡洪与打击组），完整分段编配；
  2. **宣传片悬崖骤停配乐**：内置 `finish_promo_drop()`，在片名切点毫秒级切断干声节奏与低音，自动保留 `> 520 Hz` 宽声场厅堂空气余韵悬停 1.5–2 秒，再温和回归无缝循环；
  3. **现成曲目无缝接长**：内置 `extend_track.py`，按拍点特征与动态规划寻找最自然的小节跳转点 + 波形对齐交叉淡化，把 1 分钟短配乐无缝拉长到 5 分钟长视频所需时长（无需下载采样库）。
- **6 项客观音频体检**：解决 Agent 无法听声音的痛点，自动量化音高校准、起音网格偏差、主旋律确认、分段响度、频段分布与手机单声道兼容。

## 快速上手

```bash
# 1. 安装依赖并检查环境
pip install -r requirements.txt
python3 tools/check_env.py

# 2. 按需下载 CC0 公共领域真乐器采样（仅编曲时需要，无缝接长无需下载）
python3 tools/fetch.py

# 3. 跑一首 32 秒原创原声示范曲，或 20 秒宣传片悬崖骤停示范曲
python3 examples/acoustic_theme.py out/acoustic_demo --stems
python3 examples/promo_cliff_drop.py out/promo_drop

# 4. 客观音频自检
python3 tools/checks.py melody out/acoustic_demo.wav --notes out/acoustic_demo.notes.json --lo 60 --span 24
python3 tools/checks.py mono out/acoustic_demo.wav

# 5. 把现成曲子无缝接长到 180 秒（先看规划再输出）
python3 tools/extend_track.py your_bgm.wav out/bgm_180s.wav --target 180 --plan-only
python3 tools/extend_track.py your_bgm.wav out/bgm_180s.wav --target 180 --report out/seams.json
```

不会写代码或不想装 Skill？直接打开 [教程.md](教程.md) 复制提示词给你的 Agent。
