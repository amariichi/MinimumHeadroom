# Cardputer Zero voice mode

Use a Cardputer Zero as a keyboard, microphone, and speaker for a coding agent on your Linux PC. Hold Space to dictate in Japanese, release it to insert an editable draft, then press Enter when you're ready to send. A quick tap types a space.

[日本語の手順](#japanese)

## How a voice turn works

USB is optional. For field use, give the handheld internet access over Wi-Fi or a phone hotspot and leave the PC online. The handheld opens SSH connections to the PC over Tailscale. The PC transcribes the recording and sends spoken replies back over SSH.

```mermaid
sequenceDiagram
    participant C as Cardputer Zero
    participant H as PC voice helpers
    participant A as Agent in tmux
    C->>H: Release Space and send Opus audio
    H->>H: Transcribe using Japanese ASR
    H->>A: Paste editable draft
    C->>A: Review in terminal and press Enter
    A->>H: Spoken reply via Face and TTS
    H-->>C: Stream Opus to speaker
```

## Prepare both machines

- **Linux PC** — Install Node.js 22.x (22.23.5+), 24.x (24.22.3+) or 26.x (26.13.1+), `tmux`, `socat`, `ffmpeg` with Opus support, and OpenSSH. Start Face with browser audio enabled and the Japanese ASR service. Install the [Minimum Headroom CLI plugin](../../doc/examples/antigravity/README.md) for spoken replies from agy. For `mh`, have the operator running in the target tmux pane. To use `mh claude` or `mh agy`, install and sign in to that CLI on the PC. [Operator stack and ASR guide](../../doc/guides/operator-stack.md#english)
- **Cardputer Zero** — Use Raspberry Pi OS with working ES8389 audio and a readable `tca8418c` keyboard input device. Install `python3-av` with Opus support, `ffmpeg`, PulseAudio or PipeWire with PulseAudio compatibility (`parec`, `paplay`), and OpenSSH. On Raspberry Pi OS the audio client utilities are in `pulseaudio-utils`. Run the installer against the handheld account that owns the audio session and the systemd user manager.
- **Both** — Connect both machines to the same tailnet and enable SSH login on both. Use the same Tailscale names or addresses for verifying host keys and for installing.

### Trust each SSH host key

On each machine, read the SSH host key fingerprint locally. For an Ed25519 host key, run `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub`. During each first login below, compare the displayed fingerprint with the one from the destination machine before accepting it. Replace the uppercase placeholders with your accounts and hosts.

1. **On the PC**, run `ssh -o StrictHostKeyChecking=ask HANDHELD_USER@CARDPUTER true`. This is the installer connection. A password prompt is fine.
2. **On the handheld**, run `ssh -o StrictHostKeyChecking=ask PC_USER@PC true`. Authorize the handheld account's SSH public key on the PC for unattended login. Run the following from the handheld before installing. It should exit successfully without prompting.

   ```sh
   ssh -o BatchMode=yes -o StrictHostKeyChecking=yes PC_USER@PC true
   ```

## Install from the PC

From the Minimum Headroom checkout, run the [PC installer](install.sh). Pass the PC login whose host key you just verified.

```sh
examples/cardputer-voice-mode/install.sh HANDHELD_USER@CARDPUTER --pc PC_USER@PC
```

The installer accepts these options. Brackets below mark optional arguments.

```text
examples/cardputer-voice-mode/install.sh HANDHELD_USER@CARDPUTER [--pc PC_USER@PC] [--mh-root PATH]
    [--target SESSION:WINDOW.PANE] [--keyboard PATH] [--microphone NAME] [--speaker NAME]
    [--face-url URL] [--asr-url URL]
```

- `--mh-root` selects the Minimum Headroom checkout on the PC. Keep it at a stable path for the MCP server used by `mh claude`. `--target` selects the running operator's tmux pane (default `agent:operator.0`). Use `tmux list-panes -a -F '#{session_name}:#{window_name}.#{pane_index}'` on the PC to list the names.
- `--keyboard` selects the handheld's keyboard event device. For `--microphone` and `--speaker`, use the source and sink names from `pactl list short sources` and `pactl list short sinks` on the handheld.
- `--face-url` and `--asr-url` select the Face origin (default `http://127.0.0.1:8765`) and the full ASR endpoint (default `http://127.0.0.1:8091/v1/asr/ja`) as reached from the PC.

Add `--check` to test SSH and hardware discovery before installing. If the current handheld shell cannot find `mh`, use `~/.local/bin/mh` or add `~/.local/bin` to its PATH.

The two login names can differ. For example, use `handheld@pocket` as the destination and `--pc operator@dev-pc` for the return connection. Omitting `--pc` uses the current PC account and its Tailscale IPv4 address.

Each PC user can link one handheld. The installer puts PC helpers in `~/.local/share/minimum-headroom/cardputer` and installs the handheld command and systemd user services under the handheld user's home directory.

## Use it from the handheld

| Command | What it does |
| --- | --- |
| `mh` | Attach to the configured PC operator pane. |
| `mh claude` | Open a dedicated Claude Code session on the PC. |
| `mh agy` | Open a dedicated Antigravity CLI session on the PC. |
| `mh status` | Show whether handheld voice mode is active. |
| `mh doctor` | Check the installation and diagnose connection or device problems. |

At the agent prompt, hold Space while speaking and release it to transcribe. Edit the text before sending it. Detach using your tmux prefix followed by `d` (default `Ctrl-b`, then `d`) to end handheld audio for this session. Browser and Atom clients keep their usual routing. The handheld plays a copy of browser-directed replies while voice mode is active.

To unlink the handheld, run the installer on the **PC** again.

```sh
examples/cardputer-voice-mode/install.sh HANDHELD_USER@CARDPUTER --uninstall
```

<a id="japanese"></a>
## 日本語の手順

1. Linux PC で Face のブラウザ向け音声出力と日本語 ASR を起動します。端末側では Raspberry Pi OS の ES8389 マイク・スピーカーと `tca8418c` キーボードが使えることを確認します。両方を同じ Tailscale ネットワークに接続します。
2. SSH の初回接続時に、相手側で確認したホスト鍵の指紋と照合してから登録します。PC から端末へのインストールはパスワード認証でも可能です。端末から PC へは公開鍵を設定し、上記の `BatchMode=yes` の接続確認が入力なしで成功することを確かめます。
3. PC のリポジトリ直下で `examples/cardputer-voice-mode/install.sh HANDHELD_USER@CARDPUTER --pc PC_USER@PC` を実行します。末尾に `--check` を付けると、書き換える前に往復の SSH 接続と機器の検出を確認できます。PC のユーザー 1 人につき端末 1 台を登録できます。
   端末とPCのログイン名は別々に指定できます。端末にはWi-Fiかスマホのテザリングがあれば使えます。USB接続は不要です。
4. 端末で `mh` を実行すると PC のオペレーターペインに接続します。`mh claude` と `mh agy` は各 CLI の専用セッションを開きます。Space を長押しして話し、離すと下書きが入ります。内容を確認して Enter で送信します。
5. 動作状態は端末の `mh status`、接続や機器の診断は `mh doctor` で確認できます。登録を解除するには、PC で `examples/cardputer-voice-mode/install.sh HANDHELD_USER@CARDPUTER --uninstall` を実行します。
