# Blender 3D 与 Code-to-Video 工程手册

这一节汇总了 3D 物理渲染与程序化 60fps 代码动画的精确数学参数、Blender 4.x/5.x 避坑清单与动画质感准则。

---

## 一、精确几何坐标映射（0 像素误差对齐底图）

所有脚本统一以 `1920×1080`（16:9）、`60 fps` 为默认基准（4K 成片可等比乘以 2）。

### 1. 2D 像素空间（左上角为原点 `(0, 0)`）
- **圆弧模式（弧顶恒在 `(960.0, 540.0)`）**：
  - 已知左右边缘出画高度 `edge_y = H * edge_y_frac`，拱高 `sagitta = edge_y - 540.0`，半径与圆心：
    $$R = \frac{960^2 + \text{sagitta}^2}{2 \cdot \text{sagitta}},\quad cx = 960.0,\quad cy = 540.0 + R$$
  - 三档精确值（`1920×1080`）：
    | 档位 | `edge_y_frac` | 拱高 `sagitta` | 半径 `R` (px) | 圆心 `(cx, cy)` | 直径/屏宽 |
    | --- | --- | --- | --- | --- | --- |
    | `flat` | `0.56` (`604.8 px`) | `64.8 px` | `7143.51 px` | `(960.0, 7683.51)` | `7.44 W` |
    | `mid` | `0.65` (`702.0 px`) | `162.0 px` | `2925.44 px` | `(960.0, 3465.44)` | `3.05 W` |
    | `steep` | `0.78` (`842.4 px`) | `302.4 px` | `1675.01 px` | `(960.0, 2215.01)` | `1.74 W` |
- **同心圆模式**：圆心恒在 `(960.0, 540.0)`，`small` 半径 `206.3 px`（`38.2% H`），`mid` 半径 `313.2 px`（`58.0% H`）。

### 2. Blender 3D 正交相机世界坐标（`scripts/blender_common.py` 内置）
- 正交相机置于 `Location = (0, -10, 0)`、`Rotation = (90°, 0°, 0°)`（朝 `+Y` 正视）、`Type = ORTHO`、`Orthographic Scale = 16.0`（`sensor_fit = HORIZONTAL`）。
- 16:9 视口范围严格对应 `X ∈ [-8.0, +8.0]`、`Z ∈ [-4.5, +4.5]`，**世界原点 `(0, 0, 0)` 即屏幕正中 `(50%, 50%)`**。
- 三档圆弧的精确世界坐标（通过 `blender_common.get_arc_world_params(profile)` 自动计算）：
  - `flat`：`Center = (0, 0, -59.5293)`，`R = 59.5293`，出画点 `(±8, 0, -0.54)`；
  - `mid`：`Center = (0, 0, -24.3787)`，`R = 24.3787`，出画点 `(±8, 0, -1.35)`；
  - `steep`：`Center = (0, 0, -13.9584)`，`R = 13.9584`，出画点 `(±8, 0, -2.52)`。
- 若因特殊微距需要改用透视相机，必须先渲染第 0 帧调用 `make_verify_overlay()` 叠加参考线核对透视视差，补偿后再渲染序列。

---

## 二、Blender 4.x / 5.x 必避工程坑（均已封装在 `scripts/blender_common.py`）

1. **Blender 5.3+ Cycles Metal 旋转物体消失 Bug**：
   - 开启 `scene.render.use_persistent_data = True` 时，高速旋转的网格（如怀表齿轮组）可能在渲染中途突然消失。**必须保持 `use_persistent_data = False`**。
2. **Blender 5.x Slotted Actions 关键帧 API 变更**：
   - `action.fcurves` 在 Blender 5.x 下可能为空，需要遍历 `action.layers -> strips -> channelbags -> fcurves`。直接调用 `blender_common.set_all_keyframes_interpolation(obj, "LINEAR")`。
3. **着色器节点与接口查找不依赖本地化名称**：
   - 中文版 Blender 下节点名不是 `"Principled BSDF"`。务必按 `node.type == "BSDF_PRINCIPLED"` 查找节点，按 `identifier` 或多别名列表查找 Socket（如 `blender_common.set_input()`）。
4. **纯色天空与环境光解耦（Camera-only Background）**：
   - 使用 `ShaderNodeLightPath -> Is Camera Ray` 切换 `MixShader`，让相机看到精确 Hex 纯色背景（保护上方文字净空与亮暗节奏），而给物体照明的 GI 环境光强度独立调低至 `0.10–0.20`，配合可控区域光拉出锐利轮廓光。
5. **色彩管理与发光控制**：
   - 统一采用 `AgX` + `AgX - Medium High Contrast`（低版本自动回退 `Standard`）；
   - 发光材质（爱迪生钨丝、生物电脉冲）严格控制 Bloom/Glare 扩散半径，**禁止辉光溢出污染上半屏文字区**。
6. **分块渲染防超时（特别是通过 Blender MCP 远程执行时）**：
   - 先调用 `render_check_frame()` + `make_verify_overlay()` 确认几何、材质和净空全部达标；
   - 重场景按每 15–20 帧调用 `render_frames_chunk()` 分批出 PNG，全部出完再调 `encode_frames_to_mp4()` 封装。

---

## 三、物理质感与动画 12 原则速查（告别廉价 CG 感）

写 3D 或 Code-to-Video 动画时，刻意融入以下 6 条高性价比动效原则，质感立刻翻倍：

1. **切入即在运动中（No Static Start）**：因为单镜只有 `0.3–1.0 秒`，**第 0 帧绝不能从速度 0 慢慢起步**，切入瞬间物体必须已经处于顺畅旋转或运动状态，且末尾额外多渲染 `0.20 秒（12 帧）` 余量防止切点露馅。
2. **过冲回弹与锁止（Overshoot & Follow-through）**：机械擒纵轮、高频频率刻度盘、光学对焦环跳格时，卡音乐十六分音符（120 BPM @ 60fps = `7.5 帧/跳`），每跳加 1–2 帧微小过冲（`+1° ~ +1.5°`）后清脆回弹锁定，比匀速旋转逼真十倍。
3. **次级动作（Secondary Action）**：主轮顺时针旋转时，叠加副游标慢速差动、唱针尖端高频微颤、圆规画墨线带微量石墨粉尘、剪纸云层带视差错动、神经元脉冲经过突触点亮次级分支。
4. **抽帧定格质感（Stepped Timing）**：多层立体剪纸（纸艺）镜头故意将关键帧插值设为 `CONSTANT` 或每 4 帧跳一次（`15fps` 定格动画感），与前后 `60fps` 丝滑金属镜头形成极强材质节奏反差。
5. **真实微质感（Surface Imperfection）**：
   - 3D 金属加径向各向异性拉丝（`Anisotropic 0.65–0.90`）+ AO 凹槽旧化；陶瓷加 `Coat Weight 1.0 / Coat Roughness 0.04` 湿润水膜；硅晶圆启用 Blender 4.2+/5.x 原生 `Thin Film` 薄膜干涉（`380–660nm`）；
   - 2D 代码画布叠加多尺度程序化纸张纤维纹理、微弱胶片颗粒（半分辨率噪声双线性上采样，不加刺眼数码噪点）与柔和光学暗角。
6. **首帧校验先行**：每个 3D 或代码镜头正式渲染完整 MP4 前，先只出 1 张校验帧叠加参考线肉眼检查，确认零误差再跑全帧。
