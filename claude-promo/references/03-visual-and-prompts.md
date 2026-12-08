# 画面设计与提示词工程（三路分工 + 垫图生图 + 锁机位视频）

---

## 一、三路分工决策树（如何给每个镜头分配最稳的通道）

不要把 20 多个镜头全部丢给视频大模型硬抽。按物理特性分配通道，综合质量、几何精度与返工率最优：

| 镜头物理属性 | 推荐通道 | 典型题材示例 | 核心优势 |
| --- | --- | --- | --- |
| 有机流体、火焰、云雾、水花、活物、人群剪影 | **`ai_video`** | 举火把行者、洞穴岩画、陶窑烈火、蒸汽机车白雾、沙丘行者、火箭尾焰、极光、树冠微风、向日葵蜜蜂、蜂巢、沙丁鱼风暴、蒲公英飘絮、猫头鹰瞳孔、台风眼、水滴实拍 | 真实烟火气与有机随机动态，代码和普通建模难以仿自然 |
| 刚体精密旋转器物、物理金属/玻璃/陶瓷/纸艺层叠 | **`blender_3d`** | 湿润瓷坯拉坯、黄铜航海星盘、怀表镂空陀飞轮齿轮、爱迪生钨丝灯泡、35mm 胶片卷盘、黑胶密纹唱针、多层立体剪纸、神经元荧光网、硅晶圆彩虹衍射、古树年轮、荷叶露珠、鹦鹉螺剖面、金琥仙人掌 | 齿轮不糊、弧线 0 像素误差、物理光影质感极高、可帧级卡拍 |
| 2D 精密线条手稿、蓝图、科学波谱、数字刻度盘、天体光环 | **`code_2d`** | 羊皮纸圆规一笔画弧、普鲁士蓝星轨蓝图、坐标纸电磁脉冲波谱、十六分音符跳格金属频率刻度盘、对焦环锁定、植物图鉴墨线、晨露蛛网、北极星轨、日全食日冕、深空地球大气日出闭环 | 文字与刻度绝对清晰锐利、毫秒级咬死节拍、零抽卡成本 |
| 0.25–0.51s 纯对称纹理快切（仅 `circle` 模式） | **`align_shots --spin-out`** | 血橙横切、碧绿莲蓬、冷银满月、车轮/切面静物 | 基于对正高清静图绕精确圆心 60fps 顺旋，0 像素跳动且省视频抽卡 |

> **若无 Blender 环境**：把 `blender_3d` 镜头按材质拆分——机械刻度/剪纸/几何类移入 `code_2d`，写实器物类移入 `ai_video`（提高锁定约束描述）。

---

## 二、垫图生图提示词模板（首选对参考图最听话的 GPT Image）

每次生图必须上传 `guides/` 中对应档位的 `2048×1152`（16:9，宽高均为 16 的倍数）灰白参考底图。

### A. 圆弧模式（`arc-flat` / `arc-mid` / `arc-steep`）

- **模式 1 · 物体顶部外轮廓（下物上景）**：
  ```text
  Use the input image strictly as a layout guide: keep the exact curved horizon boundary in the exact same position and curvature.
  Replace the dark gray lower region with [主体与材质，如：an extreme macro close-up of the top curved edge of a fresh crimson lychee shell, cropped so close that only the top curved rim forms the horizon].
  Replace the light gray upper region with a clean, solid [背景色，如：warm matte parchment cream background / deep twilight navy sky].
  Natural studio or cinematic lighting, crisp surface texture along the arc, zero text, zero numbers, zero logos, zero watermarks.
  ```
- **模式 2 · 满屏大物体的内部结构弧（无需换底图）**：
  ```text
  Use the input image strictly as a layout guide: keep the exact curved boundary unchanged.
  Extreme close-up of a single large subject filling the entire 16:9 frame: render the upper light gray region as the outer layer [如：soot-blackened ancient kiln brick arch / emerald-gold outer human iris fibers / brushed silver camera lens barrel], and render the lower dark gray region as the inner layer [如：roaring amber-orange kiln flames / deep brown inner iris and pupil rim / dark metallic focus ring], so the central arc naturally forms an internal structural boundary inside the object.
  Photorealistic macro cinematography, no text, no logos.
  ```

### B. 同心圆模式（`circle-small-38pct` / `circle-mid-58pct` / `circle-full-ripples`）

- **模式 1 · 独立完整正圆（A 类）**：
  ```text
  Use the input image strictly as a geometric layout mask.
  Fill the dark gray central circle with a dead-center orthographic straight-on close-up of [主体，如：a freshly sliced crimson blood orange cross-section showing glistening radial pulp segments / a pebbled orange leather basketball], and fill the outer light gray region with a clean, solid [背景色，如：soft pale sky-blue matte paper / pitch-black deep space].
  Keep the circular silhouette locked exactly on the mask boundary with zero perspective distortion, no cast drop shadow outside the circle, no text, no logos.
  ```
- **模式 2 · 满屏大物体内部圆结构（B 类）**：
  ```text
  Use the input image strictly as a concentric layout guide: keep the center of the circle locked strictly at exact frame center (50%, 50%).
  Fill the entire 16:9 frame with a continuous overhead or straight-on close-up of [大主体，如：a dense evergreen forest canopy looking straight up into a circular blue sky opening / a wild golden honeycomb filling the whole frame around a circular central brood ring / a close-up half-face portrait of a great horned owl showing facial disc feathers and beak with its large round amber right eye centered exactly on the dark gray circle].
  Authentic National Geographic documentary realism, natural lighting, no text, no logos.
  ```

### 生图 5 大必查避坑点
1. **防画出完整小圆球**：在 `arc` 模式画水果、地球、球类时，必须写明 `extreme macro close-up, cropped so close that only the top curved edge forms the horizon`。
2. **防圆外桌面黑影**：在 `circle` 模式画独立圆球/橙子/满月时，必须加 `dead-center orthographic straight-on view, no cast drop shadow outside the circle`。
3. **防动物眼裁得认不出来**：拍猫头鹰、猛禽等眼部圆心时，要求半脸构图保留脸盘羽毛和喙，把单眼钉在圆心。
4. **防自然植物扣在假黑棚里**：拍蒲公英等植物保留自然草地散景和竖直花茎，更有纪录片高级感。
5. **中后段压字镜头保护净空**：`arc` 模式从进字镜开始，上方中央（`x ∈ [25%, 75%], y ∈ [18%, 42%]`）保持干净纯色或平滑天空，不要堆杂乱树枝或刺眼炫光。

---

## 三、锁机位图生视频提示词模板（Seedance 2.0 / Veo / 可灵）

上传经过 `scripts/align_shots.py` 对正后的 `aligned/sXX.png` 作为首帧，时长选最短档（`4s` 或 `5s`），后期用 `prep_clips.py` 截最稳区间加速使用。

- **英文通用骨架（推荐用于 Veo / 国际端模型）**：
  ```text
  Fixed static camera locked on tripod, zero zoom, zero pan, zero camera rotation, zero camera shake.
  Keep the [curved horizon boundary / circular silhouette at frame center] strictly stationary at the exact same pixel position.
  Only [具体局部主体与单一方向动态，如：the glowing amber flames roll dynamically toward the right along the curved arch / the tiny silhouette walks smoothly right along the ridge / thousands of silver sardines swim smoothly clockwise around the dark central abyss].
  Keep the upper clean background untouched, no extra lens flares, no added fog, no text.
  ```
- **中文通用骨架（推荐用于 Seedance 2.0 / 可灵国内端）**：
  ```text
  摄影机完全锁死在三脚架上纹丝不动，零推拉、零摇移、零旋转、零晃动，保持画面正中的[圆弧边界 / 正圆圆心]一像素都不偏移。
  仅让局部主体沿单一方向运动：[如：橙红火舌顺着圆弧向右翻涌 / 蜜蜂沿花蕊边缘顺时针稳步爬行 / 瞳孔细微向内收缩、脸部细羽微颤]。
  背景保持干净纯粹，不新增多余光斑、雾气或文字。
  ```

### 视频生成 4 条实战避坑
1. **绝不把两张图塞进同一条 5 秒视频做中间切镜**：实测切点时间会随机漂移，后半段还容易凭空编造多余烟雾和光斑。每镜单独生成、只截最稳的 `1.2–2.2 秒` 加速压入槽位。
2. **模型选型分工**：常规锁机位流体/微距优先选对「固定机位」遵循最稳、出片快的模型（如 Seedance 2.0 / Veo）；需要极慢动作金属反光、水雾绒毛或火焰质感的 2–3 个门面特写可用可灵精雕。
3. **带真实旋臂的流体先顺原图真实方向生**：例如北半球台风眼、海面漩涡在图上呈逆时针旋臂，若强迫视频模型反着旋臂顺时针转，画面会扭曲撕裂。正确做法是**先按原图真实方向逆时针生成**，进 `project.json` 加入 `hflip_shots` 水平镜像即可无损变成完全真实的顺时针气旋！
4. **火箭/火焰/喷发镜头截段盯紧文字区**：抽帧看上升尾焰是否冲进了上方压字区；若第 2.5 秒后尾焰穿字，只截前 1.0–2.2 秒即可（不要为了躲它去单独抬高字幕）。
