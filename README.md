# minimum-headroom

<p>
  <img width="49%" alt="Image" src="https://github.com/user-attachments/assets/b3b0a1dd-ef19-49d0-bdaf-5068ee1a376c" />
  <img width="49%" alt="Image" src="https://github.com/user-attachments/assets/60905c13-7c4b-4321-bfe3-f343a85c974f" />
</p>
<p>
  <img width="49%" alt="Image" src="https://github.com/user-attachments/assets/fa7f65d5-f314-4118-90c7-3853fddd6668" />
  <img width="49%" alt="Image" src="https://github.com/user-attachments/assets/404988d5-6a26-4bf5-a5a0-867ef4317305" />
</p>

[English](README.md) | [日本語](README.ja.md)

A face and operator companion app for coding agents.

## Contents

- [At a Glance](#en-at-a-glance)
- [Features](#en-features)
- [Quick Start](#en-quick-start)
- [Generic Browser Media Integration](doc/guides/generic-browser-media.md#english)
- [Agent Setup](#en-agent-setup)
- [Detailed Guides](#en-detailed-guides)
- [Documentation Index](doc/README.md#english)

<a id="en-at-a-glance"></a>
## At a Glance

- **Control your PC coding agent from your phone** — approve, type, or speak commands via mobile browser.
- **Cardputer Zero voice terminal (optional)** — install from the PC, then open the handheld’s CLI and run `mh`. Hold Space to dictate a Japanese draft and listen to spoken replies on the handheld. [Cardputer setup guide](examples/cardputer-voice-mode/README.md)
- **Separate adaptive interpreter stack** — one mobile hold-to-talk control learns the conversation pair, follows spoken language-change requests, and starts only the selected ASR/translation/TTS providers. See the [Interpreter Stack Guide](doc/guides/interpreter-stack.md#english).
- **Works with Claude Code, Codex CLI, and Antigravity CLI** — any agent that runs in a terminal.
- **tmux operator bridge** relays input/output between the browser UI and the agent pane.
- **3D face + TTS + MCP signaling** give your agent a voice and expressions that reflect its state.
- **Optional AtomS3R desk devices** — two similarly-named M5Stack boards you can add: **AtomS3R** (face + voice I/O — the physical desk face you talk to) and **AtomS3R-M12** (camera + voice output — ambient scene awareness, no microphone). See [AtomS3R Devices](doc/guides/atom-devices.md#english).
- **M12 vision subsystem** adds AtomS3R-M12 camera awareness: diffusiongemma (vLLM) captions, hierarchical situation memory, `GET /situation` agent-context injection, and spoken alerts through the M12 Echo Base. See [M12 Vision Guide](doc/guides/m12-vision.md#english) and [vision-worker README](vision-worker/README.md#english).
- **Generic browser media** carries one trusted local 128-kbit/s MP3 source to the authenticated desktop or mobile browser without exposing the source URL. See [Generic Browser Media Integration](doc/guides/generic-browser-media.md#english).
- **Multi-agent support** (experimental) — spawn helper agents in isolated worktrees with permission presets and durable mission tracking. See [Multi-Agent Guide](doc/guides/multi-agent.md).
- **Tailscale Serve** for secure remote access from phone or tablet.

<a id="en-features"></a>
## Features

- **Operator input** — terminal direct prompt, browser PTT (JA/EN ASR), text fallback, desktop `Space`/`Shift+Space` hold-to-talk safety, key controls (`Esc`, `↑`, `Select`, `↓`)
- **Interpreter stack** — an independent English-labelled mobile page with one WAV PTT, automatic source-language detection, a server-owned two-language session, spoken target overrides, Atom VAD turns, and four local startup presets
- **Terminal mirror** — tmux Control Mode output batched for up to 200ms, rendered by xterm.js with 5000 lines of local scrollback and visibility-based subscription. Drag, wheel and page controls also reach fullscreen programs requesting terminal mouse scrolling, so earlier output remains reachable while a header stays fixed. Keyboard input remains disabled; pinch-to-zoom and contextual long-press selection/copy remain available.
- **Multi-agent** (experimental) — delegate work to helpers and keep their questions, approval waits, and results in the owner inbox. A CLI response ending alone does not mark a task complete. See the [Multi-Agent Guide](doc/guides/multi-agent.md#english).
- **M12 vision** — AtomS3R-M12 camera + diffusiongemma (vLLM) captioner, change-gated SQLite memory with tiered summaries, `GET /situation` digest injection, corrections, keyword watches, and Echo Base spoken alerts. See [M12 Vision Guide](doc/guides/m12-vision.md#english).
- **MCP signaling** — `face.event` / `face.say` / `face.ping`, generic `media.play` / `media.stop` / `media.status` ([integration guide](doc/guides/generic-browser-media.md#english)), plus agent lifecycle tools (`agent.list`, `agent.spawn`, `agent.focus`, `agent.delete`, `agent.assign`, `agent.assignment.list`, `agent.inject`, `agent.report`, `agent.pane_snapshot`, `agent.pane_send_key`, `owner.inbox.*`)
- **3D face** — eyebrow/eye/mouth/head animation, state modes (`confused`, `frustration`, `confidence`, `urgency`, `stuckness`, `neutral`), drag control, panel toggles
- **TTS** — Kokoro ONNX + Misaki default, optional CPU Supertonic 3 and GPU Qwen3-TTS backends with per-utterance language selection, freshness-first speech policy. See [TTS and Speech Guide](doc/guides/tts-and-speech.md).
- **ASR** — Parakeet batch, optional Voxtral realtime. See [Operator Stack and ASR Guide](doc/guides/operator-stack.md).
- **Looking Glass** WebXR support path

## System Flow Diagrams

Static exports: [High-Level Flow PNG](doc/diagrams/high-level-flow.png), [Sequence Timeline PNG](doc/diagrams/sequence-timeline.png), [High-Level Flow SVG](doc/diagrams/high-level-flow.svg), [Sequence Timeline SVG](doc/diagrams/sequence-timeline.svg)

### High-Level Flow

```mermaid
flowchart LR
  U[User]
  TMUX[tmux Terminal<br/>Agent pane]
  C[Coding Agent]
  MCP[MCP Server<br/>face_event / face_say / face_ping]
  WS[face-app<br/>WebSocket + HTTP :8765]
  FE[Frontend UI<br/>Browser]
  ATOM[AtomS3R Device<br/>2D face LCD + Echo speaker + PTT mic]
  ATOMBR[atoms3r-http-bridge]
  BR[operator-bridge]
  ASRP[/POST /api/operator/asr/]
  ASR[asr-worker<br/>Parakeet ASR<br/>JA/EN]
  TTS[tts-worker<br/>Kokoro TTS]
  TS[Tailscale VPN / serve]

  U -- Direct prompt --> TMUX
  U -- PTT recording --> FE
  U -- Text input --> FE
  U -- PTT button + voice --> ATOM
  ATOM -- 2D face + Echo audio --> U

  FE -- Audio binary --> ASRP
  ATOM -- Mic WAV (POST /api/operator/asr) --> ASRP
  ASRP -- JSON (audioBase64,mimeType,lang) --> ASR
  ASR -- JSON transcript --> ASRP
  ASRP -- Transcript --> FE
  ASRP -- Transcript --> ATOM

  FE -- operator_response JSON --> WS
  ATOM -- operator_response (POST /api/operator/response) --> WS
  WS -- relay --> BR
  BR -- tmux send-keys --> TMUX
  TMUX --> C
  C -- Work logs / results --> TMUX

  TMUX -- Control Mode output bytes --> BR
  BR -- sequenced terminal reset/data --> WS
  WS -- subscribed browser only --> FE

  C -- stdio tool calls --> MCP
  MCP -- WebSocket JSON --> WS
  WS --> FE

  WS -- say payload --> TTS
  TTS -- audio + tts state --> FE

  WS -- face/tts payloads (WS) --> ATOMBR
  ATOMBR -- POST /api/headroom/payload --> ATOM
  ATOMBR -- POST /api/headroom/audio --> ATOM

  FE <-- HTTPS/WS --> TS
  TS <---> WS
```

### Sequence Timeline

```mermaid
sequenceDiagram
  autonumber
  participant U as User
  participant TS as Tailscale (optional)
  participant FE as Frontend UI
  participant ATOM as AtomS3R Device
  participant ATOMBR as atoms3r-http-bridge
  participant FA as face-app (:8765, /ws, /api/operator/asr)
  participant ASR as asr-worker (Parakeet)
  participant BR as operator-bridge
  participant TM as tmux (Agent pane)
  participant CX as Coding Agent
  participant MCP as mcp-server
  participant TTS as tts-worker (Kokoro)

  opt Remote access
    U->>TS: Open Face UI URL
    TS->>FE: Serve forwarded UI
  end

  FE->>FA: Connect WebSocket /ws
  BR->>FA: Connect WebSocket /ws
  ATOMBR->>FA: Connect WebSocket /ws

  alt Input path A: direct terminal prompt
    U->>TM: Type prompt
    TM->>CX: Prompt arrives
  else Input path B: frontend PTT
    U->>FE: Hold PTT JA/EN
    FE->>FA: POST /api/operator/asr?lang=ja|en (audio)
    FA->>ASR: /v1/asr/ja|en (audioBase64,mimeType)
    ASR-->>FA: Transcript JSON
    FA-->>FE: Transcript response
    U->>FE: Tap Send
    FE->>FA: operator_response{text}
    FA-->>BR: Relay payload
    BR->>TM: tmux send-keys(text + Enter)
    TM->>CX: Prompt arrives
  else Input path C: frontend text
    U->>FE: Enter text + Send Text
    FE->>FA: operator_response{text}
    FA-->>BR: Relay payload
    BR->>TM: tmux send-keys(text + Enter)
    TM->>CX: Prompt arrives
  else Input path D: AtomS3R PTT
    U->>ATOM: Hold PTT button
    ATOM->>FA: POST /api/operator/asr?lang=ja|en (WAV)
    FA->>ASR: /v1/asr/ja|en (audioBase64,mimeType)
    ASR-->>FA: Transcript JSON
    FA-->>ATOM: Transcript response
    ATOM->>FA: POST /api/operator/response (text)
    FA-->>BR: Relay payload
    BR->>TM: tmux send-keys(text + Enter)
    TM->>CX: Prompt arrives
  end

  loop During work
    CX-->>TM: Progress/result logs
    TM-->>BR: Control Mode %output bytes
    BR-->>FA: sequenced operator_terminal_data
    FA-->>FE: subscribed xterm update
  end

  CX->>MCP: face_event / face_say / face_ping
  MCP->>FA: Forward WebSocket JSON
  FA-->>FE: event/say/state payloads
  FA-->>ATOMBR: event/say/state payloads (WS)
  ATOMBR->>ATOM: POST /api/headroom/payload

  FA->>TTS: TTS request
  TTS-->>FA: tts_audio / tts_mouth / say_result
  FA-->>FE: Realtime status + audio
  FA-->>ATOMBR: tts_audio / tts_mouth (WS)
  ATOMBR->>ATOM: POST /api/headroom/audio + /payload
  ATOM-->>U: 2D face on LCD + Echo speaker
  FE-->>U: Voice, facial state, and status updates
```

## Requirements

- Node.js 22.x >=22.23.5, 24.x >=24.22.3 (recommended), or 26.x >=26.13.1
- `uv` (for Python worker dependencies)
- Python 3.10+
- `ffmpeg` (recommended; used by ASR worker fallback decode for webm/ogg/mp4)
- Optional for audible TTS on Linux:
  - either PortAudio (`libportaudio2`) for `sounddevice`
  - or ALSA `aplay` fallback

### Hardware Tiers

You do not need the full hardware set. Each tier adds capability on top of the previous one — the core experience works on a plain PC:

| Tier | Hardware | What you get |
|------|----------|--------------|
| 0 | A Linux PC, **no GPU** | Browser 3D face, Kokoro TTS (CPU), Parakeet batch ASR (`MH_ASR_DEVICE=cpu`), mobile operator UI — the core experience |
| 1 | + AtomS3R + Atomic Echo Base | A physical desk face with voice, push-to-talk, and hands-free mic (the RMH experience) |
| 2 | + a mid-range NVIDIA GPU | Realtime ASR (Voxtral) and faster local inference |
| 3 | + 32 GB VRAM GPU + AtomS3R-M12 (+ its own Atomic Echo Base) | Always-on camera perception with diffusiongemma, hierarchical situation memory, and spoken scene alerts |

The 32 GB figure is the default configuration, not an architectural requirement: the vision worker talks to any OpenAI-compatible endpoint (`VISION_MODEL_URL`), so a smaller local VLM or a hosted model can serve tier 3 on lighter hardware.

<a id="en-quick-start"></a>
## Quick Start

<a id="en-language-mh-lang"></a>
### Language: Japanese / English (MH_LANG)

Set the deployment language in `~/.config/minimum-headroom.env`:

```bash
MH_LANG=en
# or
MH_LANG=ja
```

The vision stack and operator stack read this file as defaults on the next start or restart; an already exported specific variable still wins. `MH_LANG` switches the diffusiongemma scene-description language, the default Kokoro voice (`en` → `af_heart`, `ja` → `jf_alpha`; explicit `MH_KOKORO_VOICE` wins), and the ASR fallback language.

The **face AtomS3R** keeps its own ASR language on-device (this is the language it captures your voice in). Re-provision it once when changing languages. This applies **only to the face AtomS3R** — the AtomS3R-M12 camera has no microphone, so `--asr-lang` does not apply to it. See [AtomS3R Devices](doc/guides/atom-devices.md#english) for the two-device distinction.

```bash
node scripts/atoms3r-provision.mjs --asr-lang en
```

Kokoro voices are accent-bound: `jf_alpha` speaking English sounds heavily Japanese-accented, and `af_heart` speaking Japanese is similarly unnatural. Mixed-language sessions must pick one Kokoro voice. TTS auto-detects the text language per chunk, and the agent replies in the language you speak.

<a id="en-japanese-ptt-dialogue"></a>
### Optional Japanese push-to-talk model

To use [DeNA's dialogue-tuned Japanese Parakeet](https://huggingface.co/dena-ai/parakeet-tdt_ctc-0.6b-ja-dialogue), first prepare the model from the repository root:

```bash
uv run --locked --project asr-worker python -m asr_worker.dialogue_model
```

Then add this to `~/.config/minimum-headroom.env` and restart the existing Operator stack in place, keeping your current profile:

```bash
MH_OPERATOR_ASR_JA_PRESET=dialogue
```

This preset applies to Japanese push-to-talk in the browser and on a Face AtomS3R configured for Japanese, when using the built-in NeMo worker over loopback HTTP (`127.0.0.1` or `[::1]`), not a custom ASR endpoint or path. No firmware update is required for this model change. English PTT still uses Parakeet v2 by default. Hands-free VAD, realtime ASR, and Interpreter mode are not changed by this preset.

The original NVIDIA Japanese model remains the default. Remove the preset to revert, or set `MH_OPERATOR_ASR_MODEL_JA=nvidia/parakeet-tdt_ctc-0.6b-ja` to select it explicitly. Any explicit `MH_OPERATOR_ASR_MODEL_JA` takes precedence; an empty value disables the preset.

DeNA fine-tuned NVIDIA's base checkpoint. The model is licensed under CC BY 4.0 and is not bundled. The preparation command downloads the pinned public checkpoint (about 2.49 GB) without using a Hugging Face login and checks its SHA-256. Recognition uses the prepared cache offline. If the file is missing or fails verification, run the preparation command again; the preset does not silently switch models. With the built-in local ASR worker, the audio is transcribed on your PC, not sent to the model download host. The resulting text is passed to your selected agent, which may use a cloud service. If you configure a remote ASR endpoint, audio goes to that endpoint instead; do not assume it stays on your PC.

If you are only changing the model on an existing setup, you do not need to repeat the general setup below.

### General startup preparation

Choose one startup path depending on your goal.
Before starting, configure your coding agent for MCP (see [Agent Setup](#en-agent-setup)), set up the agent-specific `AGENTS.md`, and reflect `doc/examples/AGENT_RULES.md` in the agent instructions. If you want a ready-to-paste starting point, use `doc/examples/AGENTS.sample.md` as the template for your project-local `AGENTS.md`.

If anything misbehaves, run `./scripts/doctor.sh` to check your environment before digging deeper.

If you plan to use the mobile UI remotely, it is convenient to start Tailscale Serve in advance:

```bash
tailscale serve --bg 8765
```

Optional M12 vision backend:

```bash
./scripts/run-vision-stack.sh
# or: examples/rmh-voice-mode/start-rmh.sh --agent codex --with-vision
```

### Codex bubblewrap warning on Ubuntu 24.04+

If Codex prints a startup warning about bubblewrap or user namespaces, it is usually a host AppArmor restriction on Ubuntu 24.04+. Run `./scripts/doctor.sh` to get a tailored AppArmor profile for Codex's bundled `bwrap`; without that fix, Codex sandboxed modes cannot execute commands. Helpers can still be launched unsandboxed with `-s danger-full-access` while you apply the fix.

### Binding to 0.0.0.0 for docker / remote agents

If an MCP client runs in docker or another network namespace, face-app must bind to a non-loopback address. Set `FACE_WS_HOST=0.0.0.0` in your shell environment.

When binding outside loopback, `MH_FACE_AUTH_TOKEN` is required. Use a long random token and keep the OS firewall/Tailscale boundary in place:

```bash
export FACE_WS_HOST=0.0.0.0
export MH_FACE_AUTH_TOKEN="$(openssl rand -base64 32)"
```

Without `MH_FACE_AUTH_TOKEN`, face-app refuses to start on `0.0.0.0`. The token protects the HTTP API and WebSocket endpoint; static UI files remain public so the browser can bootstrap and then attach the token to API/WS calls.

When bound to `0.0.0.0`, port 8765 is reachable from the LAN unless blocked. If you do not want LAN devices to reach it, deny the LAN interface explicitly at the OS firewall (leave `lo`, `tailscale0`, and `docker0` untouched so tailscale and containers still work):

```bash
sudo ufw deny in on <lan-interface> to any port 8765 proto tcp
```

Replace `<lan-interface>` with your actual Ethernet/Wi-Fi name (for example `enp129s0`, `eth0`, `wlan0`; check with `ip -brief addr`).

For Tailscale Serve, open the UI with the token once:

```text
https://<tailscale-host>:8443/?auth_token=<token>
```

The browser stores it in `sessionStorage`, and face-app also sets an `mh_face_auth` cookie for the same origin. The visible URL is then cleaned so mobile home-screen shortcuts do not need to keep the token in the URL.

Local browser access works the same way: open `http://127.0.0.1:8765/?auth_token=<token>` once and bookmark the resulting page. Without `?auth_token=...`, the static UI loads but `/api/agents/state` returns 401 and the dashboard shows `agent state error`.

If UFW (or another host firewall) is set to default deny incoming, Docker bridges from non-loopback containers to host ports `8765` / `8081` are also blocked. Allow the Docker default address pool explicitly. UFW is disabled on most distros until `sudo ufw enable`; check with `sudo ufw status`. If you are configuring UFW for the first time on a remote machine, run `sudo ufw allow OpenSSH` **before** `sudo ufw enable` to avoid locking yourself out.

```bash
sudo ufw allow from 172.16.0.0/12 to any port 8765 proto tcp comment 'docker → face-app'
sudo ufw allow from 172.16.0.0/12 to any port 8081 proto tcp comment 'docker → llm backend'
sudo ufw reload
```

`172.16.0.0/12` covers the stock Docker default address pool on Linux. Verify your actual bridges first:

```bash
docker network ls -q | xargs -I{} docker network inspect {} --format '{{.Name}} {{range .IPAM.Config}}{{.Subnet}}{{end}}'
```

If Docker has been reconfigured to a different pool (for example `10.200.0.0/16` via `daemon.json`), or if your LAN itself sits in `172.16/12` (some corporate networks do — check `ip -brief addr`), narrow the rule to the specific Docker network subnet (for example `172.20.0.0/16`) and pin that subnet in the compose / `docker network create` so it does not drift on recreation. With a typical home LAN (`192.168/16` or `10/8`) and stock Docker, the `172.16/12` rule keeps LAN and Tailnet (`100.64/10`) blocked.

The token must be present in face-app, the operator bridge, and any agent CLI
whose MCP server forwards to face-app. `run-operator-once.sh` and
`run-interpreter-once.sh` read `~/.config/minimum-headroom.env` automatically
and export its defaults to their panes, so those normal paths do not require
`set -a`. Independently launched GUI or low-level processes must still inherit
the token, for example from `~/.profile` or an explicit launcher wrapper.

### Path A: Face + MCP (minimal)

From repository root:

```bash
./scripts/setup.sh
./scripts/run-face-app.sh
```

Then, in another terminal:

```bash
./scripts/run-mcp-server.sh
```

Use this path when you want the simple face UI and signaling, without the full operator panel workflow. `run-face-app.sh` hides the operator panel by default.

- If your coding agent already starts this repository's MCP server from its own MCP client config, do not also run `./scripts/run-mcp-server.sh`.
- By default, `face-app` starts `tts-worker` for you unless `FACE_TTS_ENABLED=0` is set. The default backend is Kokoro; launch `face-app` with `TTS_ENGINE=supertonic` or `TTS_ENGINE=qwen3` only after installing that optional backend. For Kokoro, the default voice follows `MH_LANG` (`af_heart` for English, `jf_alpha` otherwise); set `MH_KOKORO_VOICE` to override it.

### Path B: Full Mobile Operator Stack (recommended)

The core setup installs Kokoro only. Add Supertonic or Qwen3-TTS explicitly:

```bash
./scripts/setup.sh
./scripts/setup.sh --with-supertonic
./scripts/setup.sh --with-qwen3-tts
```

Then use the recommended one-shot startup:

```bash
./scripts/run-operator-once.sh --profile realtime
```

Use this when you want the full tmux-backed operator workflow, browser PTT, terminal mirror, hidden mobile recovery, and the safest default bridge wiring. Start with `--profile default` or `--profile realtime` unless you specifically want Supertonic or Qwen3 TTS.

- `run-operator-once.sh` / `run-operator-stack.sh` launch `face-app`, and `face-app` starts `tts-worker` by default unless `FACE_TTS_ENABLED=0` is set. The `supertonic*` and `qwen3*` profiles pass the selected `TTS_ENGINE` into that spawned worker path. Ordinary `face_say` requests to that Operator then use the selected worker; the engine is chosen per stack start or restart, not per utterance. For Kokoro profiles, set `MH_LANG=en` or `MH_LANG=ja` for the deployment default, or set `MH_KOKORO_VOICE` when you need an explicit shared voice for English and Japanese.
- `run-operator-once.sh` exports `MH_FACE_AGENT_ID=__operator__` / `MH_FACE_AGENT_LABEL=Operator` for the operator pane, and the integrated operator stack binds its optional MCP server to the same identity. Helper panes get their assigned helper id at spawn time; Docker-based helper commands receive it through `docker exec -e`.
- The MCP face tools auto-fill `agent_id` from `MH_FACE_AGENT_ID` when their MCP server process has that binding, and reject mismatched explicit ids with remediation guidance. If your MCP client runs a separate unbound server, pass `agent_id` explicitly on every `face_ping`, `face_event`, and `face_say` call, using `MH_FACE_AGENT_ID` as the source of truth.
- `--agent-cmd` controls only the primary operator pane. `MH_AGENT_DEFAULT_CMD` is the helper-agent launch template used by `face-app` when you add helpers later. If that helper template starts with `docker exec`, Minimum Headroom inserts the per-helper `MH_FACE_AGENT_ID` / `MH_FACE_AGENT_LABEL` with `docker exec -e`; otherwise it prefixes the helper command with `env ...`. See [Operator Stack Guide](doc/guides/operator-stack.md#docker-and-helper-agent-commands) for Docker examples.
- Profile shorthand:
  - `--profile default`: Kokoro TTS + batch ASR only
  - `--profile realtime`: Kokoro TTS + Voxtral realtime ASR + Parakeet fallback
  - `--profile supertonic`: Supertonic 3 CPU TTS + batch ASR only
  - `--profile supertonic-realtime`: Supertonic 3 CPU TTS + Voxtral realtime ASR + Parakeet fallback
  - `--profile qwen3`: Qwen3 TTS + batch ASR only
  - `--profile qwen3-realtime`: Qwen3 TTS + Voxtral realtime ASR + Parakeet fallback
- When you use this app to work on another repository, put a project-local `AGENTS.md` in that target repository too. Start from `doc/examples/AGENTS.sample.md`, then customize the repo-specific build/test/run rules there.
- For another repository, you can start the operator in either of these equivalent styles:
  - run from this repository and pass `--repo /path/to/target-repo`
  - or `cd` into the target repository and launch `/path/to/MinimumHeadroom/scripts/run-operator-once.sh ...`

After startup, multi-agent helpers can be spawned and managed from the browser UI or MCP tools. See the [Multi-Agent Guide](doc/guides/multi-agent.md) for the full workflow.

Useful variants:

```bash
# work on another repository while keeping minimum-headroom as the operator shell
./scripts/run-operator-once.sh --profile realtime --repo /path/to/target-repo

# work from the target repository itself and call the script by absolute path
cd /path/to/target-repo
/path/to/MinimumHeadroom/scripts/run-operator-once.sh --profile realtime

# start with a shell in the agent pane first
./scripts/run-operator-once.sh --profile realtime --agent-shell

# resume an existing Codex conversation
./scripts/run-operator-once.sh --agent-cmd 'codex resume --last'

# keep the current shell instead of attaching to tmux
./scripts/run-operator-once.sh --profile realtime --no-attach

# choose CPU Supertonic only when that optional environment is installed
./scripts/run-operator-once.sh --profile supertonic

# choose Qwen3 TTS only when you want that path explicitly
./scripts/run-operator-once.sh --profile qwen3-realtime

# remote-only audio (recommended for PC browser tab, mobile, and AtomS3R)
# turns on the TTS worker's remote prefetch and the browser/Atom FIFO queues,
# which shorten the inter-chunk gaps on long multi-sentence answers
./scripts/run-operator-once.sh --profile realtime --audio-target browser
```

See [Audio target and UI mode](doc/guides/operator-stack.md#audio-target-and-ui-mode) for when to pick `browser`, `local`, or `both`.

### Path C: Separate Interpreter Stack

The interpreter remains a separate runtime stack and page, not an Operator
profile. Preview one of the four local provider combinations, install only
that combination, then start its dedicated two-pane tmux window. The left pane
is Bash and the right pane shows interpreter backend logs:

```bash
./scripts/setup-interpreter-stack.sh --preset gemma4-supertonic --dry-run
./scripts/setup-interpreter-stack.sh --preset gemma4-supertonic
./scripts/interpreter-doctor.sh --preset gemma4-supertonic
./scripts/run-interpreter-once.sh --preset gemma4-supertonic
```

The launcher automatically reads per-user defaults from
`~/.config/minimum-headroom.env` (or `MH_ENV_FILE`) without requiring
`set -a`; explicit command options and environment values win.
After either current two-pane launcher starts, tap the `Operator` title or the
Interpreter provider label to open the authenticated `Switch mode` dialog.
It can change an Operator backend profile, an Interpreter preset, or hand the
same right pane and port 8765 between the two applications. The left
shell/Codex pane remains running, and an unsuccessful target gets one bounded
rollback attempt. See the guide for setup and recovery limits.
The switch owns only the shared right-pane stack. A local model started in the
left pane, another tmux session, a service, or Docker—including the M12
diffusiongemma backend—keeps running; checking free VRAM or stopping that known
external process remains the user's responsibility.
If you stop an external model before switching, returning to Operator does not
restart it; start it again manually when needed.
Use `gemma4-supertonic` or `gemma4-qwen3` for Gemma audio recognition. Use
`nemotron-gemma4-supertonic` or `nemotron-gemma4-qwen3` when you want a
separate ASR with recognition, language-coverage, latency, and failure
characteristics that differ from Gemma, and accept loading both models.
Neither ASR is declared universally more accurate; compare them with your
speakers and noise conditions. Gemma handles intent and translation in every
preset; the interpreter no longer requires `agy`.
In the current one-sentence host measurement, `gemma4-supertonic` made encoded
speech ready in about 2.1 seconds and was the lightest path; the Qwen paths
needed about 4.3–4.5 seconds but can speak Chinese. A separate synthetic
Mandarin check favored Nemotron ASR, so `nemotron-gemma4-qwen3` is the first
path to try for bidirectional Mandarin—not a universal accuracy claim.
On a Nemotron unusable-transcript 422, the hybrid presets try the same WAV once
with their already-loaded Gemma audio provider; other provider failures are not
silently retried.
`light-cloud` remains only as a deprecated alias for
`nemotron-gemma4-supertonic`. See the
[Interpreter Stack Guide](doc/guides/interpreter-stack.md#english) before model
downloads or a non-loopback phone bind. It includes the measured comparison,
face Atom/mobile controls, and third-party model-license inventory. Phone TTS uses the same
FFmpeg/libmp3lame 128-kbit/s MP3 policy as the working generic Music Player
path; the doctor reports a larger PCM fallback when that encoder is absent.

<a id="en-generic-browser-media"></a>
### Generic browser media channel

The Face App can carry one trusted external MP3 source through the same authenticated browser origin without learning anything about the source application. The control surface is limited to play, stop, and status; catalogs, queues, and source startup remain the external application's responsibility.

For the complete third-party contract—including producer-service preparation, an optional searchable/local-file catalog profile, architecture and sequence diagrams, source response headers, HTTP and MCP schemas, authentication, iPhone/iPad behavior, optional TTS focus, security, and acceptance checks—see [Generic Browser Media Integration](doc/guides/generic-browser-media.md#english).

Allow each trusted source endpoint by exact scheme, host, port, and path:

```bash
export MH_MEDIA_ALLOWED_ENDPOINTS=http://127.0.0.1:9000/audio.mp3
./scripts/run-operator-once.sh --profile realtime
```

Comma-separate multiple endpoints. Matching uses the exact scheme, hostname, effective port, and pathname; the requested URL may add a query. The source must directly return `audio/mpeg` and declare `X-Media-Nominal-Bitrate: 128000`. Minimum Headroom verifies that trusted-producer declaration and forwards bytes unchanged; it does not inspect MP3 frames, transcode, or fall back to PCM.

<a id="en-agent-setup"></a>
## Agent Setup

Do not commit your personal local config files.

Follow four separate steps: **install MH → connect MCP → configure/review hooks → verify delivery**.

1. Finish [Quick Start](#en-quick-start) and start the MH app.
2. Connect your CLI to the MH MCP server using its setup below. MCP makes tools available; ask the agent to call `face_ping` to check the connection.
3. Configure lifecycle hooks for questions, approvals, and response state. With the [RMH launcher](examples/rmh-voice-mode/README.md), Claude/Codex receive per-launch MCP and hook settings; agy installs/synchronizes its MH plugin. Other launch paths need the documented registration. Codex also requires your review of the actual hook commands in `/hooks`.
4. Check that the intended hooks are active, then try a harmless helper question, answer, and explicit completion report. Verify the correct inbox receives them and the matching wait clears. Saved configuration or a successful MCP ping alone does not prove hook execution and delivery.

Merge only the relevant entries into existing configuration; preserve model, login, and permission settings. After an update or checkout move, check paths and hook review again. Trust applies to an exact definition/source, so reuse is possible when it stays unchanged. See the [hook setup and migration steps](doc/hook-bridge/README.md#english).

### Claude Code

Add the MCP server via CLI:

```bash
claude mcp add --transport stdio \
  --env FACE_WS_URL=ws://127.0.0.1:8765/ws \
  minimum_headroom -- /ABS/PATH/minimum-headroom/scripts/run-bound-mcp-server.sh
```

See [Claude Code setup details](doc/examples/claude-code/README.md) for permission presets and security hardening.

### Codex CLI

For a manual setup, Codex can add the MCP entry without replacing the whole config (installed CLI 0.163.0). Use this when `minimum_headroom` is not already registered; otherwise inspect and update that entry instead:

```bash
codex mcp add --env FACE_WS_URL=ws://127.0.0.1:8765/ws \
  --env MCP_TOOL_NAME_STYLE=underscore minimum_headroom -- \
  /ABS/PATH/minimum-headroom/scripts/run-bound-mcp-server.sh
```

This registers MCP only. Configure/review hooks separately as described below and in the [hook guide](doc/hook-bridge/README.md#english).

For a manual launch, merge the needed entries from [the Codex template](doc/examples/codex/config.toml) into `~/.codex/config.toml`, or one trusted project config. Replace placeholder paths. Do not replace an existing config or register the same hooks in both places; sources are additive.

```toml
[mcp_servers.minimum_headroom]
command = "/ABS/PATH/minimum-headroom/scripts/run-bound-mcp-server.sh"
args = []
env = { "FACE_WS_URL" = "ws://127.0.0.1:8765/ws", "MCP_TOOL_NAME_STYLE" = "underscore" }
```

`run-bound-mcp-server.sh` starts the MCP server and preserves `MH_FACE_AGENT_ID` / `MH_FACE_AGENT_LABEL` from the current agent process or its parent process when available. This lets `face_ping`, `face_event`, and `face_say` omit `agent_id` in operator/helper panes that were launched by Minimum Headroom.

When face-app is bound outside loopback and requires `MH_FACE_AUTH_TOKEN`, the
same wrapper forwards `MH_FACE_AUTH_TOKEN` from the current environment, from a
parent process, or from `MH_FACE_ENV_FILE`. The default env file is
`~/.config/minimum-headroom.env`. Keep real tokens out of checked-in Codex
config files.

### Antigravity (CLI and GUI)

The `agy` CLI and the desktop app use version-dependent configuration locations. For a manual CLI install, replace `/ABS/PATH/minimum-headroom` in the [setup examples](doc/examples/antigravity/README.md) with your checkout path, then run:

```bash
agy plugin install doc/examples/antigravity
agy plugin list --json
```

Use the listed `minimum-headroom` path when validating or updating its hooks and skills; current builds can use `~/.gemini/config/plugins/`, while older ones use `~/.gemini/antigravity-cli/plugins/`. The [RMH launcher](examples/rmh-voice-mode/README.md) installs the CLI plugin automatically. Desktop MCP registration and optional skill-copy steps are in the [existing setup guide](doc/examples/antigravity/README.md); preserve unrelated shared settings.

Restart the CLI or fully quit/relaunch the desktop app after setup. Check `/mcp` in the CLI, or ask the desktop chat to list its available MCP tools. Confirm `minimum_headroom` provides `face_ping`, `face_event`, `face_say` and the agent lifecycle tools. Check `/hooks` and a harmless question/answer separately to verify hook delivery.

With agy 1.1.1, RMH and managed helpers remain on the interactive TUI path and
do not depend on print mode. The launcher now accepts `--model '<name>'` using a
name returned by `agy models`, and prefers canonical skill content from
`~/.agents/skills` when available. For separate automation, never use
`agy -p -`; omit the prompt flag when piping stdin. See the detailed
[1.1.1 compatibility notes](doc/examples/antigravity/README.md#print-mode-on-agy-111).

### Agent Instructions

- Place an `AGENTS.md` in your target repository root (use `doc/examples/AGENTS.sample.md` as the starting template).
- Include signaling rules from `doc/examples/AGENT_RULES.md` in the agent instructions.
- For Claude Code, use `CLAUDE.md`; for Antigravity CLI (`agy`), use `GEMINI.md`; Codex CLI reads `AGENTS.md`.

### Real Minimum Headroom (RMH) voice-first launcher

If you have an AtomS3R running the firmware in `firmware/atoms3r-headroom/`, `examples/rmh-voice-mode/` is a turnkey workspace that makes any of Claude Code, Codex, or Antigravity CLI talk to you through the device. From there:

    examples/rmh-voice-mode/start-rmh.sh --agent {claude|codex|agy} [--model <id>]

RMH is the recommended everyday way to converse with the LLM hands-free; use the mobile operator stack (Path B) when you need screen-based work, terminal mirror, or approval controls. Add `--with-vision` to start `scripts/run-vision-stack.sh` before the CLI so M12 situation context and alerts are available.

The script auto-detects the repo root (no hard-coded paths), exports `MH_FACE_AGENT_ID=__operator__`, renders per-CLI runtime config, and launches the chosen CLI in this folder so it reads the voice-first rules in `CLAUDE.md` / `AGENTS.md` / `GEMINI.md`. Claude receives generated `--mcp-config` and `--settings` files; Codex keeps the user's normal `~/.codex` auth/state and receives MCP + hooks through `codex -c`; agy gets an installed/synced plugin with MCP, hooks, and RMH skills. With `--with-vision`, Claude and Codex receive passive M12 situation/companion context injection, while agy uses the MCP `vision_situation` / `vision_look` pull tools. Conservative light-model defaults (`haiku` for Claude, `gpt-5.4-mini` for Codex) keep RMH conversations responsive. See `examples/rmh-voice-mode/README.md` for details.

For agy, omitting `--model` inherits the CLI model setting. Select `--model 'Gemini 4 Hydrogen (Low)'` when it appears in `agy models`. Existing conversations are not switched automatically.

### Tool name style

If your MCP client rejects tool names with dots (for example `face.event` or `media.play`), set env `MCP_TOOL_NAME_STYLE=underscore`. Tools are then published with names such as `face_event`, `face_say`, `face_ping`, and `media_play`.

<a id="en-detailed-guides"></a>
## Detailed Guides

- [Documentation Index](doc/README.md#english) — full map of repository docs, guides, examples, specs, firmware, and vision-worker references
- [Generic Browser Media Integration](doc/guides/generic-browser-media.md#english) — prepare a third-party MP3 producer/controller, including optional catalog and local-file safety, HTTP/MCP contracts, mobile playback, security, and optional TTS focus
- [AtomS3R Devices](doc/guides/atom-devices.md#english) — the two physical Atom devices (face vs M12 camera), which docs belong to which, and the `--asr-lang` gotcha
- [Operator Stack and ASR Guide](doc/guides/operator-stack.md#english) — launcher choice, tmux bridge, operator UI, keyboard shortcuts, hidden mobile recovery, batch/realtime ASR, Tailscale remote operation
- [Interpreter Stack Guide](doc/guides/interpreter-stack.md#english) — the four local presets, measured comparison, setup/doctor/start/stop, language-pair rules, phone/Atom routing, and third-party model-license inventory
- [Gemma 4 and llama.cpp Guide](doc/guides/gemma4-llama-cpp.md#english) — pinned official GGUFs, the converted MTP assistant, llama.cpp compatibility, and reproducible conversion
- [TTS and Speech Guide](doc/guides/tts-and-speech.md#english) — Kokoro, Supertonic, and Qwen3 setup, supported languages, speech gate, long-speech behavior, and pre-synthesis text normalization
- [M12 Vision Guide](doc/guides/m12-vision.md#english) — M12 perception flow, hierarchical memory and forgetting, corrections, keyword watches, and spoken alerts
- [Multi-Agent Guide](doc/guides/multi-agent.md#english) — spawning helpers, permission presets, mission assignment, owner inbox, worktree isolation, security hardening
- [AtomS3R Voice Guide](doc/guides/atoms3r-voice.md#english) — **the face AtomS3R:** hands-free VAD pipeline, flashing + USB provisioning, RMS vs Silero backends, ADPCM, every tuning knob (endSilence / threshold / tail / maxUtterance), PTT, troubleshooting
- [Tailscale Travel-Router Guide](doc/guides/tailscale-travel-router-setup.md#english) — reach a Tailscale-incapable device (e.g. AtomS3R) from the PC over a Tailscale-capable travel router via subnet routing. Covers the **bidirectional ACL**: PC→device, and device→PC (the face WebSocket port). For the device→PC direction the ACL `src` must be the travel router's **LAN CIDR** — the router relays the device's original source IP, so a node/group grant alone will not match.

## Hook Bridge

Hooks report questions, approval waits, and response state when the agent does not call MH tools itself. Helper completion still requires an explicit `done` or `review_findings` report. The bridge observes state and does not approve commands. Automatic speech distinguishes approval, answer and choice waits, and cancels resolved notices while preserving other waits.

For Codex, launch through the same path you will use day to day, open `/hooks`, inspect the source and command, and approve only the intended MH definitions. Confirm they are active. Recheck after definition/path changes; a version update alone does not imply that every hook needs trusting again. Existing global hooks also load, so check for old duplicate registrations before migration.

Per-CLI steps, current compatibility limits, safe migration and verification: [Hook Bridge setup](doc/hook-bridge/README.md#english).

## Optional Agent Skills

This repository includes reusable skill packages under `doc/examples/skills/`:

- `release-ci-flow`
- `minimum-headroom-ops`
- `looking-glass-webxr-setup`

Each folder contains a `SKILL.md` and can be copied into your local skills directory (for example `$CODEX_HOME/skills/`) if your agent supports local skill loading.

If you are using the minimum-headroom operator/helper runtime, install `minimum-headroom-ops`. It covers the expected MCP lifecycle flow (`agent.list`, `agent.spawn`, `agent.assign`, `agent.inject`, `agent.assignment.list`, `owner.inbox.*`, `agent.delete`), the stuck-helper recovery flow (`agent.pane_snapshot`, `agent.pane_send_key`), and the helper reporting contract.

## Release Checklist

- Run tests:

```bash
npm test
```

- Verify MCP startup:

```bash
./scripts/run-mcp-server.sh
```

- Verify face app startup and browser rendering:

```bash
./scripts/run-face-app.sh
```

- Verify TTS worker smoke:

```bash
npm run tts-worker:smoke
```

- Verify ASR worker smoke:

```bash
npm run asr-worker:smoke
```

- Verify operator stack startup (inside tmux or with `MH_BRIDGE_TMUX_PANE` set):

```bash
./scripts/run-operator-stack.sh
```

## Repository Notes

- Runtime/local files (models, local MCP config, caches, venv) are excluded via `.gitignore`.
- Three.js assets are served locally instead of from the unpkg CDN (PR #65), so the face UI does not depend on third-party CDN availability.
- Noise-like TTS output can be diagnosed with opt-in capture-only logging (PR #66). It is off by default; when enabled it writes a speech-containing WAV plus metrics JSON under `~/.cache/minimum-headroom/tts-captures`. Text and request identifiers require separate opt-in flags. Treat captures as sensitive and remove them after diagnosis.

## Acknowledgements

- The AtomS3R firmware (`firmware/atoms3r-headroom/`) was implemented independently for this project; **no code is derived from other firmware**. We thank [**StackChan_Minimal** by A-Uta](https://github.com/A-Uta/StackChan_Minimal) (Apache-2.0) for serving as a helpful reference on AtomS3R voice-assistant design.
- The firmware builds on [M5Unified](https://github.com/m5stack/M5Unified) (MIT) and the ESP32 Arduino core.
