# 组装、调优与客观 QA 验收手册

---

## 一、`project.json` 核心配置说明

`scripts/assemble.py` 完全由 `project.json` 驱动（参见 `templates/project-arc.json` 与 `templates/project-circle.json`）：

```json
{
  "mode": "arc",
  "arc_profile": "mid",
  "width": 1920,
  "height": 1080,
  "fps": 60,
  "duration": 20.0,
  "drop_time": 15.75,
  "return_time": 17.5,
  "bgm": "bgm/promo_bgm.wav",
  "shots_dir": "shots",
  "aligned_dir": "aligned",
  "output": "review/promo_final.mp4",
  "drop_sfx": {
    "path": "bgm/water_drop.mp3",
    "time": 15.5,
    "volume": 0.85
  },
  "hflip_shots": ["s05", "s14", "s15"],
  "ink_override": {
    "s07": "light"
  },
  "typography": {
    "font_en": "fonts/CormorantGaramond-Italic.ttf",
    "font_cjk": "fonts/NotoSerifSC-VF.ttf"
  },
  "finale": {
    "title": "stay curious",
    "title_px": 146,
    "signature": "@Creator",
    "signature_px": 88,
    "return_time": 17.5,
    "fade_out_start": 18.92,
    "fade_out_end": 19.47,
    "loop_blend_start": 19.5
  },
  "shots": [
    {
      "id": "s01",
      "route": "ai_video",
      "guide": "arc-mid",
      "start": 0.0,
      "end": 1.0,
      "label": "黎明山脊与举火行者",
      "prep": { "start": 0.0, "window": 2.0 },
      "word": null,
      "font_px": 0,
      "ph_sky": "#0B1426",
      "ph_ground": "#162442",
      "relay_x0": 0.10,
      "relay_x1": 0.24
    }
  ]
}
```

### 字段要点
- **`mode`**：`"arc"`（圆弧共切线 + 沿弧弯排衬线字）或 `"circle"`（同心圆 + 居中衬线字 + 中心推拉运镜）。
- **`shots[*].cam_zoom`**（推荐用于 `circle` 模式）：`[start_scale, end_scale, ease_mode]`，其中 `ease_mode` 支持 `"smooth"`、`"lin"`、`"in1.3"`–`"in1.7"`（加速吸入）、`"out1.6"`–`"out2.2"`（先快后慢呼吸拉远）。
- **`hflip_shots`**：仅推荐在 `circle` 模式下对逆时针旋转镜头使用（对称圆心在中轴 `x = W/2`，水平镜像 0 像素偏移，且在叠字前执行，不会把字幕镜像反掉）。
- **`ink_override`**：自动 WCAG 对比度在极端中灰或繁杂花蕊底色上判断不够理想时，手动锁定 `"light"`（暖白）或 `"dark"`（深墨）。
- **`shots[*].prep`**：供 `scripts/prep_clips.py` 使用，定义从外部 4–5s 原始视频的哪一秒开始截、截多长压缩进当前槽位。

---

## 二、渐进式预览策略（极省返工）

`assemble.py` 对每个镜头采用三级自动回退：
1. `shots/sXX.mp4` 存在 → 直接解码 60fps 成片素材；
2. 否则若 `aligned/sXX.png` 存在 → 自动使用对正静态图（叠加 `cam_zoom`）做预览；
3. 两者都不存在 → 自动绘制精确对齐圆弧/圆心且带视线接力光点的动态占位卡。

因此**刚定完音乐和分镜表（0 张生图、0 条视频）就能立刻跑一遍 `assemble.py` 审看完整 20 秒节奏、骤停落点和文字递增感**；之后每做好几镜扔进 `shots/` 重跑一次，逐步把整片替换成 100% 实动态。

---

## 三、交付前自动化 QA 过线标准

每版成片必须执行：
```bash
python3 scripts/qa_check.py review/promo_r1.mp4 --project project.json --sheet review/qa_r1.jpg [--check-spin]
```

| 检查项 | 合格线 | 不达标时的修法 |
| --- | --- | --- |
| 规格与色彩 | `1920×1080`、`60fps`、`yuv420p`、`bt709`、`aac 320k 48kHz` | 由 `assemble.py` 自动保证 |
| 首尾无缝循环 PSNR | **≥ 38 dB**（理想 `≥ 42 dB`） | 检查 `finale.loop_blend_start` 是否留足最后 `0.5s`，且 `fade_out_end <= loop_blend_start` 防止文字残影混进第 0 帧 |
| 高潮骤停响度落差 | **≥ 15 dB**（理想 `18–28 dB`） | 用 `slice_drop_bgm.py` 调低 `--air-gain` 或加大骤停前渐强；检查 `drop_time` 是否精准对齐尾镜起点 |
| 综合响度 | **`-14.5 ± 2.0 LUFS`** | 在配乐脚本或 `slice_drop_bgm.py` 中重设 `--lufs -14.5` |
| 非预期静帧 | **0 个**（所有 `≥ 0.35s` 镜头帧差 `MAE ≥ 0.35`） | 检查对应镜头是否漏做了内部动态，或在 `prep_clips.py` 中加大变速倍数 |
| 旋转方向一致性（`circle` 模式） | 开启 `--check-spin` 后 **0 个显著逆时针（`score < -0.35`）** | 把报出的镜头 ID 加入 `project.json` 的 `hflip_shots` 并重跑 `assemble.py` |
| 接触表人工目检 | 文字清晰无压主体、弧顶/圆心连贯无跳动、明暗交替均衡 | 单镜对比度不足写进 `ink_override`；字号换句缩回立即拉平为单调递增 |

---

## 四、常见观感毛病速查修复表

| 看到的毛病 | 根因 | 立即修法 |
| --- | --- | --- |
| 切起来像 PPT 幻灯片 | 切点前几镜画面内部几乎不动，或镜头前 0.3s 从静止起步 | `prep_clips.py` 将原始 1.8–2.2s 加速 2–3 倍压入槽位；3D/代码镜头确保第 0 帧已处于高速运动中 |
| 弧线忽高忽低或歪斜 | 生图没垫底图，或视频模型自己加了推拉摇镜 | 重新垫 `guides/arc-*.png` 生图并跑 `align_shots.py`；视频提示词首行锁死三脚架，只截前 1.5s |
| 物体看起来被压扁或拉长 | 校准阶段做了非等比例纵向拉伸 | 严格只用 `align_shots.py` 的等比平移逻辑，保留平/中/陡自然弯度差 |
| 文字看上去「上下跳了一下」 | 单镜临时抬高了字，或英文单词下沉字母未锁基线 | 禁用单镜抬字，用 `assemble.py` 默认锁死基线；若火焰穿字，改截早一点的视频区间 |
| 高潮骤停像「音频断电坏掉了」 | 直接把音频裁成绝对数字零，没留混响余韵 | 用 `slice_drop_bgm.py` 或 `music_engine.py` 保留 `>520Hz` 高通宽声场空气尾韵 |
| 观众看完问「这片子想表达什么」 | 只顾着堆砌酷炫画面，没有贯通全片的一句话 | 先定 5 拍核心短句，让骤停尾镜的画面直接回答前 3 拍文字 |
