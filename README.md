<p align="right">
  简体中文 | <a href="./README.en.md">English</a>
</p>

<h1 align="center">wish-motion / skills</h1>

<p align="center">
  <em>想象力即片场 · 用 AI Agent 串联代码动画、Blender 3D、多模型视觉与 CC0 真乐器，做出电影级成片</em>
</p>

<p align="center">
  <a href="https://wish-motion.github.io"><img src="https://img.shields.io/badge/website-wish--motion.github.io-D95D39?style=flat-square" alt="Website"></a>
  <img src="https://img.shields.io/badge/license-MIT-111111?style=flat-square" alt="MIT">
  <img src="https://img.shields.io/badge/works%20with-Claude%20Code%20%7C%20Codex%20%7C%20Cursor%20%7C%20Antigravity-111111?style=flat-square" alt="Agents">
  <img src="https://img.shields.io/badge/dual--mode-Agent%20Skill%20%2B%20%E6%95%99%E7%A8%8B.md-111111?style=flat-square" alt="Dual Mode">
</p>

> **核心特色**：本仓库里的每一个 Skill 都是**双模式**的——装进 Agent 可以全自动跑完分镜、脚本、渲染与客观 QA；不想装 Skill，直接点进对应目录里的 **`教程.md`** 就能照着大白话步骤和现成提示词做出来。

---

## 一键安装

使用 [skills 命令行](https://github.com/vercel-labs/skills)（交互式按空格勾选需要的技能，并选择你的目标 Agent，如 Claude Code、Codex、Cursor、Antigravity 等）：

```bash
npx skills add wish-motion/skills
```

也可以直接把仓库地址发给任意支持 `SKILL.md` 的 Agent：

```text
帮我安装这个仓库里的 skill：https://github.com/wish-motion/skills
```

---

## 可用技能

### `claude-promo` · Claude 同款圆弧地平线 & 同心圆宣传片

5 步做出 Claude 宣传片同款高节奏几何匹配剪辑短片（独立开源复刻，非官方出品），同时支持 **圆弧地平线（共水平顶切线平/中/陡三档）** 与 **同心圆（同圆心变直径 + 中心推拉运镜 + 无损水平镜像统一顺时针）** 两种构图模式。按物理属性分三路激活全动态：**AI 锁机位视频（自然流体）+ Blender 3D（精密器物）+ Code-to-Video（手稿/蓝图/刻度）**，内置 6 张标准底图、Suno 一刀骤停脚本、配置驱动 60fps 组装器与客观 QA 体检。

- 文档入口：[`claude-promo/SKILL.md`](claude-promo/SKILL.md) ｜ 大白话实操与全部提示词：[`claude-promo/教程.md`](claude-promo/教程.md)

安装后可直接这样调用：

```text
使用 $claude-promo，帮我做一条 20 秒、16:9、60fps 的圆弧地平线（或同心圆）宣传片，
主题是「探索未知与人类好奇心」。先定音乐骨架和分镜表，再分三路出片并做循环 QA。
```

<table>
<tr>
<td align="center" width="50%"><img src="claude-promo/assets/arc-demo.gif" alt="claude-promo horizon arc showcase" width="100%"><br><sub><b>圆弧地平线模式（arc）</b>：共水平顶切线 · 三路全动态 · 15.75s 骤停深空地球闭环</sub></td>
<td align="center" width="50%"><img src="claude-promo/assets/circle-demo.gif" alt="claude-promo concentric circle showcase" width="100%"><br><sub><b>同心圆拓展模式（circle）</b>：同圆心变直径 · 中心推拉加速 · 15.5s 水滴骤停波纹</sub></td>
</tr>
</table>

---

### `real-music` · CC0 真乐器采样编曲 & 现成配乐无缝接长

告别塑料感电子正弦波与音频大模型抽卡不可控。内置 **40+ 件经实测校准八度与起音延迟的公共领域（CC0）真乐器录音**（三角钢琴、竖琴、八音盒、钟琴、马林巴、颤音琴、全套弦乐拨奏/跳弓/长音、长笛、铜管、原声卡洪与打击组），支持 Python 按毫秒写乐谱、活动响度配平、卷积厅堂混响与 **宣传片悬崖骤停宽声场空气留白**；还内置 **拍点网格动态规划引擎**，可把手里 1 分钟的现成配乐按小节无缝接长到任意视频长度，并提供 6 项客观音频 QA 体检。

- 文档入口：[`real-music/SKILL.md`](real-music/SKILL.md) ｜ 大白话实操与提示词：[`real-music/教程.md`](real-music/教程.md)

安装后可直接这样调用：

```text
使用 $real-music，帮我用 CC0 真乐器编一首 20 秒、120 BPM、15.75 秒高潮骤停留白的宣传片配乐；
或者：使用 $real-music，把当前目录的 bgm.wav 无缝接长到 240 秒并检查每个接缝。
```

<p align="center">
  <img src="real-music/assets/demo.gif" alt="real-music CC0 acoustic sampler and cliff-drop workflow" width="480">
</p>

---

### `music-mv` · 十种原生画风纯代码音乐 MV 引擎

用代码给一首歌做出整支动画音乐 MV——**每一帧都由代码绘制，不是视频生成模型抽卡**。整支 MV 写在一个网页里，镜头运镜、7 套转场方案 / 45 种接法、逐字跟唱歌词全部按音乐拍点精准编排，无头 Chrome 逐帧渲染后无缝封装原曲，并自带接触表、节奏帧差、歌词同步等自动化体检脚本。内置 **10 种原生画风示范源码**（像素游戏、纸艺拼贴、蜡笔水彩、纸艺立体书、中国水墨、皮影戏、浮世绘、Risograph 孔版印刷、1930s 橡皮管卡通、一笔画），亦支持学一支参考视频的风格。

- 文档入口：[`music-mv/SKILL.md`](music-mv/SKILL.md) ｜ 大白话六步教程与全部提示词：[`music-mv/教程.md`](music-mv/教程.md) ｜ 10 种画风完整橱窗：[`music-mv/README.md`](music-mv/README.md)

安装后可直接这样调用：

```text
使用 $music-mv，给当前目录的 song.mp3 做一支 16:9 音乐 MV，
先听懂歌、测准 BPM 和歌词时间轴，再按歌的情绪出 3 种原生画风样图给我挑。
```

<table>
<tr>
<td align="center" width="50%"><img src="music-mv/docs/style-pixel.gif" alt="music-mv 像素游戏风" width="100%"><br><sub><b>像素游戏风</b>：320×180 逐格点阵 · 精灵换画 · RPG 对话框歌词</sub></td>
<td align="center" width="50%"><img src="music-mv/docs/style-collage.gif" alt="music-mv 纸艺拼贴" width="100%"><br><sub><b>纸艺拼贴绘本</b>：手工撕纸分层 · 镜头穿入眼眸揭开海面</sub></td>
</tr>
<tr>
<td align="center" width="50%"><img src="music-mv/docs/style-ink-wash.gif" alt="music-mv 中国水墨" width="100%"><br><sub><b>中国水墨</b>：宣纸墨分五色 · 飞白留白 · 逐笔写字</sub></td>
<td align="center" width="50%"><img src="music-mv/docs/style-diorama.gif" alt="music-mv 纸艺立体书" width="100%"><br><sub><b>纸艺立体书</b>：分层纸片互相投影 · 立体书页逐层翻开</sub></td>
</tr>
</table>

<p align="center"><sub>精选 4 种画风预览（无声 GIF），其余 6 种画风（蜡笔水彩、皮影戏、浮世绘、孔版印刷、橡皮管卡通、一笔画）与全部示例源码见 <a href="music-mv/README.md">music-mv/README.md</a>。</sub></p>

---

## 即将陆续上架（Roadmap）

- `beat-photo-reveal`：黑白照片跟着音乐鼓点按规则几何蒙版逐拍点亮彩色
- `xray-code-wipe`：实拍 / 3D 画面一刀光刃剖开露出工程蓝图与活体代码
- `spatial-motion`：亮场无硬切空间画布动效规范与标准动作词典

更多开源动态与社区共创见 [`github.com/wish-motion`](https://github.com/wish-motion)。

---

## 参与贡献

欢迎提交 PR 分享你的原创动效、视频工作流或声音 Skill！提交前请阅读 [CONTRIBUTING.md](CONTRIBUTING.md)：
- 每个 Skill 独立放在仓库根目录一级子文件夹，必须包含 `SKILL.md` 与 `agents/openai.yaml`；
- 预览 GIF 必须压缩至 **1 MB 以内**（建议 `≤ 400 KB`）；
- 严禁包含硬编码个人绝对路径、API 密钥、未经授权的商业素材或第三方原片。

---

## 微信交流群

使用过程中遇到问题、想交流 AI 视频 / 动效 / 编曲工作流或一起共创 Skill，欢迎扫码添加微信并备注 **`wish-motion`** 拉你进微信交流群：

<p align="left">
  <img src="https://raw.githubusercontent.com/wish-motion/.github/main/profile/wechat-qr.jpg" alt="Winhao 微信交流群二维码" width="200">
</p>

---

## 开源协议

仓库代码采用 [MIT License](LICENSE)。各 Skill 用到的第三方库与 CC0 采样源声明见各目录下的 `NOTICE.md`。

## Star History

[![Star History Chart](https://api.star-history.com/svg?repos=wish-motion/skills&type=Date)](https://www.star-history.com/#wish-motion/skills&Date)
