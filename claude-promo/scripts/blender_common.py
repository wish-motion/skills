"""通用 Blender 4.x / 5.x 辅助库：用于圆弧地平线（arc）与同心圆（circle）3D 器物建模渲染。

内置经过实测验证的关键避坑机制：
1. 精确正交相机世界坐标映射（16:9，Orthographic Scale = 16.0 -> X ∈ [-8, +8], Z ∈ [-4.5, +4.5]）：
   - 圆弧模式支持 flat / mid / steep 三档，顶点严格锁在世界原点 (0, 0, 0) = 屏幕正中 (50%, 50%)；
   - 同心圆模式圆心严格锁在世界原点 (0, 0, 0) = 屏幕正中 (50%, 50%)。
2. Blender 5.3+ Cycles Metal 避坑：强制关闭 `use_persistent_data`，避免高速旋转网格（如齿轮）中途消失。
3. Blender 4.x / 5.x Slotted Actions 兼容：统一提供安全关键帧插值设置函数。
4. 节点查找按 `type` / `identifier`，绝不依赖中英文界面本地化名称。
5. Camera-only 纯色背景：相机看到绝对干净的纯色天空/文字净空区，同时与环境 GI 照明强度解耦。
6. 跨平台自动查找 GPU（Metal / OptiX / CUDA）与 ffmpeg，零私有路径硬编码。
"""
from __future__ import annotations

import math
import os
import re
import shutil
import subprocess
import tempfile
import time

import bpy
from mathutils import Euler, Vector

CAM_ORTHO_SCALE = 16.0

ARC_EDGE_Y_FRAC = {
    "flat": 0.56,
    "mid": 0.65,
    "steep": 0.78,
}


def get_arc_world_params(profile: str = "mid", ortho_scale: float = CAM_ORTHO_SCALE, aspect: float = 16.0 / 9.0):
    """返回指定档位圆弧在 Blender 世界空间中的精确圆心、半径与半角（弧顶恒在 (0, 0, 0)）。"""
    edge_y = ARC_EDGE_Y_FRAC[profile]
    half_w = ortho_scale / 2.0
    world_h = ortho_scale / aspect
    sagitta = (edge_y - 0.50) * world_h
    radius = (half_w * half_w + sagitta * sagitta) / (2.0 * sagitta)
    return {
        "center": Vector((0.0, 0.0, -radius)),
        "radius": radius,
        "apex": Vector((0.0, 0.0, 0.0)),
        "edge_z": -sagitta,
        "half_w": half_w,
        "half_h": world_h / 2.0,
        "half_angle": math.asin(min(1.0, half_w / radius)),
    }


# Default mid-arc constants (apex (0,0,0), edges (+/-8, 0, -1.35))
_MID = get_arc_world_params("mid")
ARC_R = _MID["radius"]        # 24.378704
ARC_CENTER = _MID["center"]   # Vector((0, 0, -24.378704))
HALF_ANGLE = _MID["half_angle"]


def default_out_base() -> str:
    return os.path.join(tempfile.gettempdir(), "claude_promo_blender")


def clear_scene():
    """清空当前场景，不改用户偏好与已装插件（适合 Blender MCP 连续建多镜）。"""
    bpy.ops.wm.read_homefile(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0
    return scene


def get_valid_engines(scene):
    try:
        scene.render.engine = "__PROBE__"
    except TypeError as e:
        return re.findall(r"'([A-Z0-9_]+)'", str(e))
    return [scene.render.engine]


def configure_render(
    scene,
    shot_id: str,
    frame_end: int,
    out_base: str | None = None,
    prefer_cycles: bool = True,
    cycles_samples: int = 48,
    eevee_samples: int = 32,
    width: int = 1920,
    height: int = 1080,
    fps: int = 60,
    view_transform: str = "AgX",
    look: str = "AgX - Medium High Contrast",
):
    valid = get_valid_engines(scene)
    if prefer_cycles and "CYCLES" in valid:
        scene.render.engine = "CYCLES"
        scene.cycles.samples = cycles_samples
        scene.cycles.use_adaptive_sampling = True
        scene.cycles.adaptive_threshold = 0.02
        scene.cycles.use_denoising = True
        scene.cycles.max_bounces = 8
        scene.cycles.diffuse_bounces = 4
        scene.cycles.glossy_bounces = 4
        scene.cycles.transmission_bounces = 6
        scene.cycles.transparent_max_bounces = 8
        # Critical guard for Blender 5.3+ Cycles Metal rotating-mesh vanish bug
        scene.render.use_persistent_data = False
        if hasattr(scene.cycles, "denoising_use_gpu"):
            scene.cycles.denoising_use_gpu = True

        prefs = bpy.context.preferences.addons.get("cycles")
        if prefs:
            cp = prefs.preferences
            for backend in ("METAL", "OPTIX", "CUDA", "HIP"):
                try:
                    cp.compute_device_type = backend
                    cp.get_devices()
                    found_gpu = False
                    for d in cp.devices:
                        if d.type == backend:
                            d.use = True
                            found_gpu = True
                        elif d.type == "CPU":
                            d.use = False
                    if found_gpu:
                        scene.cycles.device = "GPU"
                        break
                except Exception:
                    pass
    else:
        for eng in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
            if eng in valid:
                scene.render.engine = eng
                break
        if hasattr(scene, "eevee"):
            if hasattr(scene.eevee, "taa_render_samples"):
                scene.eevee.taa_render_samples = eevee_samples
            if hasattr(scene.eevee, "use_raytracing"):
                scene.eevee.use_raytracing = True

    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = 100
    scene.render.fps = fps
    scene.render.fps_base = 1.0
    scene.frame_start = 0
    scene.frame_end = frame_end
    scene.frame_current = 0

    try:
        scene.view_settings.view_transform = view_transform
    except Exception:
        scene.view_settings.view_transform = "Standard"
    try:
        scene.view_settings.look = look
    except Exception:
        scene.view_settings.look = "None"
    scene.view_settings.exposure = 0.0

    base = out_base or default_out_base()
    out_dir = os.path.join(base, shot_id)
    frames_dir = os.path.join(out_dir, "frames")
    os.makedirs(frames_dir, exist_ok=True)
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.image_settings.color_depth = "8"
    scene.render.filepath = os.path.join(frames_dir, "frame_")
    return out_dir, frames_dir


def setup_ortho_camera(scene, distance: float = 10.0, ortho_scale: float = CAM_ORTHO_SCALE, dof_fstop=None, dof_focus_dist: float = 10.0):
    """创建锁死像素级几何坐标的正交相机，正对世界原点 (0, 0, 0)。"""
    cam_data = bpy.data.cameras.new("PromoCamera")
    cam_data.type = "ORTHO"
    cam_data.ortho_scale = ortho_scale
    cam_data.sensor_fit = "HORIZONTAL"
    cam_data.clip_start = 0.05
    cam_data.clip_end = 200.0
    if dof_fstop is not None:
        cam_data.dof.use_dof = True
        cam_data.dof.focus_distance = dof_focus_dist
        cam_data.dof.aperture_fstop = dof_fstop
    cam_obj = bpy.data.objects.new("PromoCamera", cam_data)
    scene.collection.objects.link(cam_obj)
    cam_obj.location = (0.0, -distance, 0.0)
    cam_obj.rotation_euler = Euler((math.pi / 2.0, 0.0, 0.0), "XYZ")
    scene.camera = cam_obj
    return cam_obj


def srgb_to_linear(hex_or_rgb):
    if isinstance(hex_or_rgb, str):
        h = hex_or_rgb.lstrip("#")
        rgb = tuple(int(h[i : i + 2], 16) / 255.0 for i in (0, 2, 4))
    else:
        rgb = tuple(hex_or_rgb[:3])
    lin = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
    return (lin[0], lin[1], lin[2], 1.0)


def setup_clean_world(scene, bg_hex: str, strength: float = 1.0, camera_only_bg: bool = True, lighting_strength: float = 0.15):
    """设置相机可见的纯色背景（保护文字净空），与 GI 环境光解耦。"""
    world = bpy.data.worlds.new("PromoWorld")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg_cam = nt.nodes.new("ShaderNodeBackground")
    bg_cam.inputs["Color"].default_value = srgb_to_linear(bg_hex)
    bg_cam.inputs["Strength"].default_value = strength

    if camera_only_bg:
        bg_env = nt.nodes.new("ShaderNodeBackground")
        bg_env.inputs["Color"].default_value = srgb_to_linear(bg_hex)
        bg_env.inputs["Strength"].default_value = lighting_strength
        lp = nt.nodes.new("ShaderNodeLightPath")
        mix = nt.nodes.new("ShaderNodeMixShader")
        nt.links.new(lp.outputs["Is Camera Ray"], mix.inputs["Fac"])
        nt.links.new(bg_env.outputs["Background"], mix.inputs[1])
        nt.links.new(bg_cam.outputs["Background"], mix.inputs[2])
        nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])
    else:
        nt.links.new(bg_cam.outputs["Background"], out.inputs["Surface"])
    return world


def set_input(node, names, value):
    if isinstance(names, str):
        names = [names]
    for name in names:
        if name in node.inputs:
            node.inputs[name].default_value = value
            return node.inputs[name]
    return None


def get_principled(mat):
    mat.use_nodes = True
    return next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")


def add_area_light(scene, name, location, target, energy, color_rgb=(1.0, 1.0, 1.0), size_x=4.0, size_y=4.0, spread=math.pi):
    ld = bpy.data.lights.new(name, type="AREA")
    ld.energy = energy
    ld.color = color_rgb
    ld.shape = "RECTANGLE"
    ld.size = size_x
    ld.size_y = size_y
    if hasattr(ld, "spread"):
        ld.spread = spread
    lo = bpy.data.objects.new(name, ld)
    scene.collection.objects.link(lo)
    lo.location = Vector(location)
    lo.rotation_euler = (Vector(target) - Vector(location)).to_track_quat("-Z", "Y").to_euler()
    return lo


def iter_action_fcurves(action):
    """兼容 Blender 4.x 与 Blender 5.x Slotted Actions。"""
    if action is None:
        return []
    if hasattr(action, "fcurves") and len(action.fcurves) > 0:
        return list(action.fcurves)
    fcs = []
    if hasattr(action, "layers"):
        for layer in action.layers:
            for strip in getattr(layer, "strips", []):
                for cb in getattr(strip, "channelbags", []):
                    fcs.extend(getattr(cb, "fcurves", []))
    return fcs


def set_all_keyframes_interpolation(obj, interp: str = "LINEAR"):
    if not obj.animation_data or not obj.animation_data.action:
        return
    for fc in iter_action_fcurves(obj.animation_data.action):
        for kp in fc.keyframe_points:
            kp.interpolation = interp


def render_check_frame(scene, shot_id: str, out_dir: str, frame: int = 0) -> str:
    check_path = os.path.join(out_dir, f"{shot_id}_check.png")
    prev_fp = scene.render.filepath
    scene.frame_set(frame)
    scene.render.filepath = check_path
    bpy.ops.render.render(write_still=True)
    scene.render.filepath = prev_fp
    return check_path


def make_verify_overlay(png_path: str, out_overlay_path: str, mode: str = "arc", arc_profile: str = "mid", circle_diam_frac: float = 0.58, show_text_safe: bool = False):
    """在首帧校验图上叠加精确参考圆弧/正圆 + 正中十字线 + 可选文字净空框。"""
    import numpy as np

    img = bpy.data.images.load(png_path, check_existing=False)
    w, h = img.size[0], img.size[1]
    pix = np.empty(w * h * 4, dtype=np.float32)
    img.pixels.foreach_get(pix)
    td = pix.reshape((h, w, 4))[::-1, :, :].copy()

    cx, cy = w / 2.0, h / 2.0
    if mode == "arc":
        edge_y = h * ARC_EDGE_Y_FRAC[arc_profile]
        sag = edge_y - cy
        rad = ((w / 2.0) ** 2 + sag ** 2) / (2.0 * sag)
        acy = cy + rad
        xs = np.arange(w, dtype=np.float64)
        ys_arc = acy - np.sqrt(np.maximum(0.0, rad * rad - (xs - cx) ** 2))
        for x in range(w):
            yc = int(round(ys_arc[x]))
            for dy in (-1, 0, 1):
                yy = yc + dy
                if 0 <= yy < h:
                    td[yy, x, :3] = td[yy, x, :3] * 0.25 + np.array([1.0, 0.0, 0.85]) * 0.75
    else:
        rad = (h * circle_diam_frac) / 2.0
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        dist = np.abs(np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2) - rad)
        ring = dist < 1.5
        td[ring, :3] = td[ring, :3] * 0.25 + np.array([1.0, 0.0, 0.85]) * 0.75

    ax, ay = int(round(cx)), int(round(cy))
    td[max(0, ay - 1) : min(h, ay + 2), max(0, ax - 30) : min(w, ax + 31), :3] = (0.0, 1.0, 1.0)
    td[max(0, ay - 30) : min(h, ay + 31), max(0, ax - 1) : min(w, ax + 2), :3] = (0.0, 1.0, 1.0)

    if show_text_safe:
        x0, x1 = int(w * 0.25), int(w * 0.75)
        y0, y1 = int(h * 0.18), int(h * 0.42)
        td[y0 : y0 + 2, x0:x1, :3] = (0.2, 1.0, 0.35)
        td[y1 - 2 : y1, x0:x1, :3] = (0.2, 1.0, 0.35)
        td[y0:y1, x0 : x0 + 2, :3] = (0.2, 1.0, 0.35)
        td[y0:y1, x1 - 2 : x1, :3] = (0.2, 1.0, 0.35)

    out_img = bpy.data.images.new("_OverlayTmp", width=w, height=h, alpha=False)
    out_img.pixels.foreach_set(td[::-1, :, :].ravel())
    out_img.filepath_raw = out_overlay_path
    out_img.file_format = "PNG"
    out_img.save()
    bpy.data.images.remove(img)
    bpy.data.images.remove(out_img)
    return out_overlay_path


def find_ffmpeg() -> str | None:
    if os.environ.get("FFMPEG_BIN") and os.path.exists(os.environ["FFMPEG_BIN"]):
        return os.environ["FFMPEG_BIN"]
    for cand in (shutil.which("ffmpeg"), "/opt/homebrew/bin/ffmpeg", "/usr/local/bin/ffmpeg"):
        if cand and os.path.exists(cand):
            return cand
    return None


def render_frames_chunk(scene, frames_dir: str, start_f: int, end_f: int) -> float:
    t0 = time.time()
    ps, pe = scene.frame_start, scene.frame_end
    scene.frame_start = start_f
    scene.frame_end = end_f
    scene.render.filepath = os.path.join(frames_dir, "frame_")
    bpy.ops.render.render(animation=True)
    scene.frame_start, scene.frame_end = ps, pe
    return time.time() - t0


def encode_frames_to_mp4(scene, shot_id: str, out_dir: str, frames_dir: str, crf: int = 16):
    f0 = os.path.join(frames_dir, "frame_0000.png")
    check_path = os.path.join(out_dir, f"{shot_id}_check.png")
    if os.path.exists(f0):
        shutil.copy2(f0, check_path)

    mp4_path = os.path.join(out_dir, f"{shot_id}.mp4")
    ff = find_ffmpeg()
    if not ff:
        raise RuntimeError("找不到 ffmpeg，请安装并加入 PATH，或设置 FFMPEG_BIN 环境变量")
    cmd = [
        ff, "-y", "-framerate", str(scene.render.fps), "-start_number", "0",
        "-i", os.path.join(frames_dir, "frame_%04d.png"),
        "-an", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", str(crf), "-preset", "medium",
        "-color_range", "tv", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
        "-movflags", "+faststart", mp4_path,
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"ffmpeg 封装失败：{res.stderr}")
    return mp4_path, check_path


def render_animation_and_encode(scene, shot_id: str, out_dir: str, frames_dir: str, crf: int = 16):
    blend_path = os.path.join(out_dir, f"{shot_id}.blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend_path)
    scene.render.filepath = os.path.join(frames_dir, "frame_")
    bpy.ops.render.render(animation=True)
    mp4_path, check_path = encode_frames_to_mp4(scene, shot_id, out_dir, frames_dir, crf=crf)
    return mp4_path, check_path, blend_path
