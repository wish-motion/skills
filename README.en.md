<p align="right">
  <a href="./README.md">简体中文</a> | English
</p>

<h1 align="center">wish-motion / skills</h1>

<p align="center">
  <em>Imagination is the studio — reusable AI Agent skills combining code-driven motion, Blender 3D, multi-model AI video, and CC0 real-instrument audio.</em>
</p>

<p align="center">
  <a href="https://wish-motion.github.io"><img src="https://img.shields.io/badge/website-wish--motion.github.io-D95D39?style=flat-square" alt="Website"></a>
  <img src="https://img.shields.io/badge/license-MIT-111111?style=flat-square" alt="MIT">
  <img src="https://img.shields.io/badge/works%20with-Claude%20Code%20%7C%20Codex%20%7C%20Cursor%20%7C%20Antigravity-111111?style=flat-square" alt="Agents">
  <img src="https://img.shields.io/badge/dual--mode-Agent%20Skill%20%2B%20Playbook-111111?style=flat-square" alt="Dual Mode">
</p>

Every skill in this repository works in **dual mode**: install it for your coding agent to execute the full automated pipeline with objective QA checks, or follow the human-friendly step-by-step playbook (`教程.md`) with copy-ready prompts.

---

## Install

Install interactively with the [skills CLI](https://github.com/vercel-labs/skills) (use Space to select skills and choose your target agent such as Claude Code, Codex, Cursor, or Antigravity):

```bash
npx skills add wish-motion/skills
```

Or simply ask any `SKILL.md`-compatible agent:

```text
Install skills from https://github.com/wish-motion/skills
```

---

## Available Skills

### `claude-promo` — Claude-Style Horizon Arc & Concentric Circle Promos

Build Claude-style 20-second geometric match-cut promo videos in 5 structured steps *(independent open-source style recreation; not affiliated with Anthropic)*. Supports both **Horizon Arc** (co-tangent osculating arcs in flat / mid / steep presets) and **Concentric Circle** (center-locked varying-diameter circles with centered push-pull dolly zoom and lossless horizontal flip for unified clockwise momentum). Splits production across **AI locked-tripod video + Blender 3D + Code-to-Video**, and ships with 6 reference guides, a one-cut cliff-drop BGM processor, a config-driven 60fps assembler, and automated QA checks.

- Agent protocol: [`claude-promo/SKILL.md`](claude-promo/SKILL.md) | Playbook & prompts (ZH): [`claude-promo/教程.md`](claude-promo/教程.md)

```text
Use $claude-promo to build a 20-second 16:9 60fps horizon-arc (or concentric-circle) promo video
about "human curiosity and discovery" with cliff-drop music and seamless loop QA.
```

<table>
<tr>
<td align="center" width="50%"><img src="claude-promo/assets/arc-demo.gif" alt="claude-promo horizon arc showcase" width="100%"><br><sub><b>Horizon Arc Mode (arc)</b>: co-tangent horizon, 3-route motion, cliff-drop Earth loop</sub></td>
<td align="center" width="50%"><img src="claude-promo/assets/circle-demo.gif" alt="claude-promo concentric circle showcase" width="100%"><br><sub><b>Concentric Circle Mode (circle)</b>: centered push-pull zoom, unified CW spin, droplet drop</sub></td>
</tr>
</table>

---

### `real-music` — CC0 Acoustic Sampler & Beat-Synced Track Extender

Compose commercial-safe soundtracks by writing exact Python scores rendered with **40+ calibrated CC0 real-instrument recordings** (Kawai grand piano, harp, music box, glockenspiel, marimba, vibraphone, pizzicato/spiccato/sustained strings, flute, brass, acoustic cajon & orchestral percussion) — no tinny sine-wave imitation and no uncontrollable audio-model timing drift. Includes a dedicated **cliff-drop air-bridge mixdown** for short promos, a **beat-grid dynamic-programming track extender** to lengthen existing BGM tracks seamlessly (no sample download required), and a **6-metric objective audio QA suite**.

- Agent protocol: [`real-music/SKILL.md`](real-music/SKILL.md) | Playbook (ZH): [`real-music/教程.md`](real-music/教程.md)

```text
Use $real-music to compose a 20-second 120 BPM acoustic promo soundtrack with a clean cliff drop at 15.75s,
or seamlessly extend bgm.wav to 240 seconds and verify every seam.
```

<p align="center">
  <img src="real-music/assets/demo.gif" alt="real-music CC0 acoustic sampler and cliff-drop workflow" width="480">
</p>

---

### `music-mv` — 10-Style Pure-Code Animated Music Video Engine

Turn any song into a fully animated music video where **every single frame is drawn by code** — no generative video flicker and no rigid clip stitching. The entire MV lives inside a single deterministic HTML/Canvas/p5.brush page choreographed to exact beats, downbeats, section drops, and word-level lyrics, rendered frame-by-frame via headless Chrome and muxed back to the original audio with automated rhythm & contact-sheet QA. Ships with **10 native visual style reference pages** (pixel RPG, paper collage, crayon/watercolor, papercraft diorama, Chinese ink-wash, shadow puppet, ukiyo-e woodblock, risograph, 1930s rubber-hose cartoon, and continuous one-line drawing).

- Agent protocol: [`music-mv/SKILL.md`](music-mv/SKILL.md) | 6-step playbook (ZH): [`music-mv/教程.md`](music-mv/教程.md) | All 10 styles gallery: [`music-mv/README.md`](music-mv/README.md)

```text
Use $music-mv to turn song.mp3 into a 16:9 beat-synced animated music video:
analyze BPM, sections, and lyrics first, then render 3 native style previews for me to pick from.
```

<table>
<tr>
<td align="center" width="50%"><img src="music-mv/docs/style-pixel.gif" alt="music-mv pixel art style" width="100%"><br><sub><b>Pixel Art RPG</b>: 320×180 sprite animation & dialogue-box lyrics</sub></td>
<td align="center" width="50%"><img src="music-mv/docs/style-collage.gif" alt="music-mv paper collage style" width="100%"><br><sub><b>Paper Collage</b>: torn-paper layers & eye-zoom ocean reveal</sub></td>
</tr>
<tr>
<td align="center" width="50%"><img src="music-mv/docs/style-ink-wash.gif" alt="music-mv Chinese ink-wash style" width="100%"><br><sub><b>Chinese Ink-Wash</b>: xuan paper washes, dry-brush & stroke lyrics</sub></td>
<td align="center" width="50%"><img src="music-mv/docs/style-diorama.gif" alt="music-mv papercraft diorama style" width="100%"><br><sub><b>Papercraft Diorama</b>: layered shadow-casting paper pop-up book</sub></td>
</tr>
</table>

---

## Contributing

PRs are welcome! Please check [CONTRIBUTING.md](CONTRIBUTING.md) before opening a pull request:
- Place each skill in a single top-level kebab-case directory with `SKILL.md`, `agents/openai.yaml`, and a compressed preview GIF (`< 1 MB`, ideally `< 400 KB`).
- Never commit local absolute paths, API keys, copyrighted reference clips, or non-free assets.

## Community (WeChat Group)

Scan the QR code on WeChat and mention **`wish-motion`** to join our creator community group for AI video workflows, skill co-creation, and Q&A:

<p align="left">
  <img src="https://raw.githubusercontent.com/wish-motion/.github/main/profile/wechat-qr.jpg" alt="WeChat Community QR Code" width="200">
</p>

## License

Code is licensed under the [MIT License](LICENSE). See each skill's `NOTICE.md` for third-party libraries and CC0 sample attributions.

## Star History

[![Star History Chart](https://api.star-history.com/svg?repos=wish-motion/skills&type=Date)](https://www.star-history.com/#wish-motion/skills&Date)
