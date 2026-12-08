<h1 align="center">claude-promo</h1>

<p align="center">
  <em>多模型 + Blender 3D + Code-to-Video：5 步做出 Claude 宣传片同款「圆弧地平线 / 同心圆」全动态匹配剪辑短片</em>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/license-MIT-111111?style=flat-square" alt="MIT">
  <img src="https://img.shields.io/badge/works%20with-any%20SKILL.md%20agent-111111?style=flat-square" alt="Agents">
  <img src="https://img.shields.io/badge/modes-Horizon%20Arc%20%2B%20Concentric%20Circle-111111?style=flat-square" alt="Modes">
  <img src="https://img.shields.io/badge/pipeline-AI%20Video%20%2B%20Blender%203D%20%2B%20Code-111111?style=flat-square" alt="Pipeline">
</p>

<p align="center"><sub>A reusable agent skill and step-by-step playbook for making Claude-style horizon-arc & concentric-circle geometric match-cut promo videos. Independent open-source recreation — not affiliated with Anthropic. Docs are in Chinese.</sub></p>

<table>
<tr>
<td align="center" width="50%"><img src="assets/arc-demo.gif" alt="Horizon Arc Mode Showcase" width="100%"><br><sub><b>圆弧地平线模式（arc）</b>：共水平顶切线 · 三路全动态 · 15.75s 骤停地球闭环</sub></td>
<td align="center" width="50%"><img src="assets/circle-demo.gif" alt="Concentric Circle Mode Showcase" width="100%"><br><sub><b>同心圆拓展模式（circle）</b>：同圆心变直径 · 中心推拉加速 · 15.5s 水滴骤停波纹</sub></td>
</tr>
</table>

一个可以直接装给 AI Agent 用的 **Skill**，也是一份零门槛的 **保姆级实操文档**：

- **当 Skill 用**：装进 Claude Code、Antigravity、Codex、Cursor、Gemini CLI 等支持 `SKILL.md` 的 Agent 后，说一句「用 claude-promo 帮我做一条 20 秒的圆弧（或同心圆）宣传片，主题是……」，它会按 **定音乐 → 排分镜 → 垫图校准 → 三路激活 → 踩点组装与 QA 验收** 五步带你走完全流程，在每个关键节点停下来等你点头。
- **当教程用**：不想装 Skill，直接打开 [教程.md](教程.md)，按步骤把里面的提示词复制给你的 Agent 或生图/生视频/音乐工具，配合 `guides/` 里的 6 张现成几何底图一样能做出来。

---

## 为什么大多数人模仿出来像「硬邦邦的幻灯片」？

把四支代表性圆弧宣传片逐帧拆解并经过两条全动态实测样片（圆弧地平线版 + 同心圆拓展版）打磨后，这套管线把真正决定高级感的底层机关全部工程化了：

1. **先音乐，后画面（悬崖式骤停 + 空气留白）**
   - 第 0 秒零前奏进脉冲，核心用简短的三音动机（如 `F# → E → A`）在四拍里错位循环、底下垫一颗持续低音根音 `D`，同一时刻只留一条在动的线；
   - 高潮片名那一帧不是「轰」一声爆炸，而是干脆切断全部节奏与低音，只留一缕宽声场高频空气余韵悬停 1.5–2.2 秒，再落一声低沉根音温柔接回开头循环；
   - **内置两条可落地路径**：用 CC0 公共领域真乐器录音按谱毫秒级编排，或者拿 Suno / 现成渐强纯音乐跑 `scripts/slice_drop_bgm.py` 一键切出同款悬崖骤停与无缝循环。
2. **不是死板「同心同直径」，而是「共水平顶切线 / 同圆心呼吸变化」**
   - **圆弧模式（`arc`）**：内置「平缓 `flat` / 标准 `mid` / 陡峭 `steep`」3 张共切线底图，圆直径相差 4 倍多，但所有弧顶严丝合缝贴在屏幕正中 `(50%, 50%)` 同一条水平切线上；同时支持「下物上景」和「大物体内部局部圆弧（瞳孔内圈、砖窑内拱、表盘内环、双色织物拼缝）」混排；
   - **同心圆模式（`circle`）**：内置「小圆 38% / 中圆 58% / 满屏同心环」3 张同圆心底图，只锁圆心 `(50%, 50%)`、让直径自然呼吸变化，并支持绕圆心 0 像素漂移的**踩点中心推拉运镜**与**无损水平镜像统一顺时针旋向**。
3. **告别单一模型盲目抽卡：按物理属性「三路分工」**
   - **自然流体 / 活物 → AI 锁机位视频**（GPT Image 垫图 + Seedance / Veo / 可灵锁三脚架微动，脚本截最稳区间提速转 60fps）；
   - **精密旋转器物 → Blender 3D 物理渲染**（陶坯、星盘、怀表齿轮、黑胶、立体剪纸、年轮、鹦鹉螺等，正交相机零误差锁几何，绝不糊齿变歪）；
   - **平面手稿 / 蓝图 / 刻度 → Code-to-Video 代码直出**（圆规一笔画弧、天体蓝图、坐标波谱、十六分音符跳格刻度、星轨、日全食、大气晨昏线，帧级卡拍且 0 抽卡成本）。
4. **单帧硬切 + 阶梯跳大衬线字 + 首尾闭环 + 自动化 QA**
   - 全片 100% 单帧硬切零叠化；支持缺失镜头自动渲染动态分镜占位卡，**一分钱没花前就能先看整片 20 秒节奏**；
   - 中后段衬线字每切一刀跳大一档不缩回、WCAG 对比度自动反色、基线锁死不乱跳；片尾自动平滑回接第 0 帧完成循环，并用脚本客观量取循环 PSNR、骤停分贝差、静帧与旋转方向。

---

## 安装与准备

### 方式 1：作为 Agent Skill 使用

把本目录（`claude-promo/`）放进你所用 Agent 的项目级或用户级 skills 目录，例如：

- **Claude Code**：复制到 `~/.claude/skills/claude-promo` 或当前项目的 `.claude/skills/claude-promo`
- **Antigravity / Codex / Cursor / 其他支持 `SKILL.md` 的工具**：放到对应的 `skills/claude-promo` 目录，或直接在对话中让 Agent 先阅读本目录下的 `SKILL.md`
- **通过 `skills` 命令行一键安装**：
  ```bash
  npx skills add wish-motion/skills --skill claude-promo
  ```

### 方式 2：不装 Skill，直接照文档动手

直接打开 [教程.md](教程.md)，里面包含零术语的大白话原理解析与全部可直接复制的提示词模板。

### 本地软件与依赖（仅跑自动化脚本时需要）

运行 `python3 scripts/check_env.py` 可一键检查（只查不装）：

- **Python 3.9+**，安装依赖：`pip install -r requirements.txt`
- **FFmpeg / FFprobe**（加入系统 PATH，或设置环境变量 `FFMPEG_BIN` / `FFPROBE_BIN`）
- **可选**：
  - `git`：用于 `scripts/music_engine.py --fetch` 按需稀疏拉取公开 CC0 真乐器采样（VCSL + VSCO-2-CE）
  - **Blender 4.2+ / 5.x**（本机或通过 Blender MCP 连接）：用于 3D 器物渲染通道
  - **开源免费商用衬线字体**：推荐下载 [Noto Serif SC](https://fonts.google.com/noto/specimen/Noto+Serif+SC)（中文）和 [Cormorant Garamond Italic](https://fonts.google.com/specimen/Cormorant+Garamond)（英文艺术斜体）放入项目 `fonts/` 目录（不放也能自动回退系统自带衬线字体）

---

## 快速上手

### 对 Agent 说一句话

新建一个空文件夹，在里面打开 Agent：

> 用 claude-promo 帮我做一条 20 秒的圆弧地平线宣传片，主题是「探索未知与好奇心」，画幅 16:9 横屏 60fps。先出配乐方案和分镜表给我确认。

或者做同心圆拓展版：

> 用 claude-promo 的同心圆（circle）模式，帮我做一条 20 秒「自然界里的圆」主题宣传片，带中心推拉运镜和结尾水滴骤停。

### 独立运行核心命令行工具

Windows 上如没有 `python3`，把下面命令中的 `python3` 换成 `py -3`：

```bash
# 1. 环境体检
python3 scripts/check_env.py

# 2. 生成（或重建）全部 6 张 2048x1152 圆弧 & 同心圆标准底图
python3 scripts/make_guides.py --out guides/

# 3A. 配乐路线 A：拉取 CC0 真乐器采样并用示例乐谱编曲
python3 scripts/music_engine.py --fetch
python3 templates/score_template.py --out bgm/promo_bgm

# 3B. 配乐路线 B：把 Suno / 现成渐强纯音乐一键加工成带悬崖骤停 + 循环尾奏的配乐
python3 scripts/slice_drop_bgm.py raw_suno.mp3 -o bgm/promo_bgm --start 0 --drop 15.5 --return-time 17.5 --duration 20.0 --bpm 118

# 3C. 配乐路线 C：零采样先出一条 20s 节拍与骤停预演 WAV
python3 scripts/music_engine.py --sketch-demo bgm/promo_bgm --bpm 120 --drop 15.75 --return-time 17.50

# 4. 校准 AI 生图并输出核验接触表（arc 模式等比贴切线 / circle 模式锁圆心）
python3 scripts/align_shots.py raw_images/ --out aligned/ --mode arc --sheet review/aligned_qa.jpg
python3 scripts/align_shots.py raw_images/ --out aligned/ --mode circle --sheet review/aligned_qa.jpg

# 5. 将外部视频模型生成的 4-5s 原始视频截段、提速、转 60fps（支持水平镜像统一顺时针）
python3 scripts/prep_clips.py --project project.json --src raw_videos/ --out shots/

# 6. 帧级踩点组装（缺镜头自动生成动态占位卡，随时预览节奏与字幕）
python3 scripts/assemble.py project.json --out review/promo_v1.mp4 --qa-sheet review/promo_v1_qa.jpg

# 7. 成片自动化客观体检（循环 PSNR / 骤停分贝差 / LUFS / 静帧 / 同心圆旋向检查）
python3 scripts/qa_check.py review/promo_v1.mp4 --project project.json --sheet review/qa_v1.jpg --check-spin
```

---

## 目录结构

| 位置 | 内容 |
| --- | --- |
| `SKILL.md` | 给 AI Agent 执行的完整 5 步工作流与硬底线规范 |
| `教程.md` | 给创作者看的大白话保姆级教程 + 全套可直接复制的提示词 |
| `guides/` | 6 张开箱即用的 `2048×1152` 几何参考底图（圆弧平/中/陡 + 同心圆小/中/同心环） |
| `references/` | 5 份深度参考手册：设计语法、音乐设计、视觉提示词、Blender/代码规范、组装与 QA |
| `scripts/` | 11 个跨平台自动化脚本：环境检查、底图生成、音频分析、一刀骤停、CC0 真乐器引擎、自动校准、片段预处理、Blender 辅助库、配置驱动组装器、客观 QA 体检 |
| `templates/` | 开箱即用的圆弧/同心圆 `project.json`、真乐器乐谱模板、60fps Code-to-Video 镜头模板 |
| `LICENSE` / `NOTICE.md` | MIT 开源协议、第三方依赖、CC0 采样来源、推荐开源字体与商标说明 |

---

## 版权与合规提醒

代码采用 MIT 许可（见 [LICENSE](LICENSE)），本项目为独立开源的视觉剪辑与声学技法复刻工具，与 Anthropic / Claude 无隶属或背书关系；第三方依赖、CC0 采样源与商标声明见 [NOTICE.md](NOTICE.md)。成片发布至抖音、B 站、小红书、视频号等平台时，请按平台规范开启「内容由 AI 生成」声明，并自行确认所用图片、视频、音频与字体的授权范围。
