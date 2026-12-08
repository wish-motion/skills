# 贡献指南（Contributing to wish-motion/skills）

欢迎向 `wish-motion/skills` 提交新的 AI 视频 / 动效 / 声音 Skill 或改进现有工具链！为确保所有 `SKILL.md` 生态工具（`npx skills add`、Claude Code、Codex、Cursor、Antigravity 等）开箱即用，请遵守以下规范。

## 1. 目录结构规范

每个 Skill 必须平铺放在仓库根目录的一级子文件夹下（全小写 `kebab-case`，不套多余分组目录）：

```text
<skill-name>/
├── SKILL.md            # 必填：YAML frontmatter 含 name + description，写清流程与硬底线
├── agents/
│   └── openai.yaml     # 必填：兼容 Codex / OpenAI Agents 接口元数据
├── assets/
│   └── demo.gif        # 必填：真实运行产出的视觉预览动图
├── 教程.md             # 强烈推荐：给不装 Skill 的用户看的大白话实操步骤与提示词
├── NOTICE.md           # 推荐：列出第三方开源库、字体、CC0 素材来源与协议
├── requirements.txt    # 如有 Python 脚本则提供
├── references/         # 深度细则（保持 SKILL.md 精炼）
├── scripts/ 或 tools/  # 跨平台自动化脚本（Windows / macOS / Linux 均可运行）
└── templates/ 或 examples/
```

## 2. 预览 GIF 压缩规范

提交 PR 前必须压缩全部预览 GIF：
- **硬上限**：单张 GIF 必须小于 **1 MB**（`1,000,000` 字节）；
- **推荐体积**：控制在 **250 KB – 600 KB**；
- 建议使用 FFmpeg 两阶段调色板压缩（`palettegen` + `paletteuse`），适当控制分辨率（340–480px）和帧率（8–12fps），同时确保主体动作、转场与关键文字清晰可读。

## 3. 代码与合规底线

1. **零私有路径硬编码**：绝不在代码或文档中出现本机绝对路径（如 Windows 盘符路径或 macOS/Linux 用户家目录路径），统一通过环境变量或 `shutil.which` 查找 `ffmpeg` 等依赖。
2. **零密钥与隐私泄露**：不提交任何 API Key、Token、账号隐私或个人调试聊天记录。
3. **版权与授权清晰**：不直接提交有版权的官方原片、商业付费字体或大体积采样库；外部采样/字体采用脚本按需拉取或在 `NOTICE.md` 标明开源/CC0 许可来源。
4. **客观可验证**：尽量为你的 Skill 提供脚本级自检或校验输出，让无法直接看视频、听声音的 Agent 也能把住成片质量关。
