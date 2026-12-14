# Cardputer Zero voice mode

Use a Cardputer Zero to talk to a coding agent on your Linux PC. You can dictate in Japanese, hear spoken replies, and use the handheld camera to add a photo to your question. Press Enter on the handheld when the draft is ready.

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

- **Linux PC** — Install Node.js 22.x (22.23.5+), 24.x (24.22.3+) or 26.x (26.13.1+), Python 3, `tmux`, `socat`, `flock`, `ffmpeg` with Opus support, and OpenSSH. Start Face with browser audio enabled and the Japanese ASR service. Install the [Minimum Headroom CLI plugin](../../doc/examples/antigravity/README.md) for spoken replies from agy. For `mh`, have the operator running in the target tmux pane. To use `mh codex`, `mh claude`, or `mh agy`, install and sign in to that CLI on the PC. [Operator stack and ASR guide](../../doc/guides/operator-stack.md#english)
- **Cardputer Zero** — Use Raspberry Pi OS with working ES8389 audio and a readable `tca8418c` keyboard input device. Install `python3-av` with Opus support, `ffmpeg`, PulseAudio or PipeWire with PulseAudio compatibility (`parec`, `paplay`), and OpenSSH. On Raspberry Pi OS the audio client utilities are in `pulseaudio-utils`. Run the installer against the handheld account that owns the audio session and the systemd user manager.
- **Optional camera** — Photos use the Cardputer Zero’s IMX219 and 320×170 RGB565 LCD. Install `rpicam-vid`, `rpicam-still` and `python3-pil` on the handheld. The handheld account needs read/write access to the internal framebuffer.
- **Both** — Connect both machines to the same tailnet and enable SSH login on both. Use the same Tailscale names or addresses for verifying host keys and for installing.

### Choose the two SSH logins

Run these on **each machine**, signed in as the account you will use with Minimum Headroom.

```sh
whoami
tailscale ip -4
```

| Installer argument | Linux login and Tailscale IPv4 address | Used for |
| --- | --- | --- |
| `HANDHELD_USER@CARDPUTER` | Values from the Cardputer | The PC copies the launcher and audio services to the handheld. |
| `--pc PC_USER@PC` | Values from the PC | The handheld connects to the PC when you run `mh`. |

The two accounts can have different usernames. You can also use Tailscale hostnames. The installer saves the PC login on the handheld. If you omit `--pc`, the installer uses the current PC account and the PC’s Tailscale IPv4 address.

### Check SSH in both directions

For OpenSSH, read the destination’s host key fingerprint on the destination itself (`ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub` for an Ed25519 key). Compare it with the fingerprint shown at first login before accepting it. Use the same destinations for these checks and for installation.

1. **On the PC**, run `ssh HANDHELD_USER@CARDPUTER true`. You can enter the handheld account’s password here.
2. **On the Cardputer**, run `ssh PC_USER@PC true` for first login, then check that `mh` will be able to connect unattended:

   ```sh
   ssh -o BatchMode=yes -o StrictHostKeyChecking=yes PC_USER@PC true
   ```

   A successful check returns to the prompt silently. From the handheld, run `ssh PC_USER@PC 'node --version && tmux -V'` to check that the non-interactive SSH session sees the required Node.js version and the PC’s tmux installation. If OpenSSH still requires the PC account’s password, authorize the handheld’s SSH public key on the PC and repeat the check.

## Install from the PC

Open a regular terminal on the **PC** in the Minimum Headroom checkout. Replace the two logins below. The first command checks SSH, the keyboard and audio devices, and reports camera availability. After it prints the detected devices, run the second command to install. To update an existing installation, detach the handheld with your tmux prefix and `d`, then run the same installer from the updated PC checkout.

```sh
./examples/cardputer-voice-mode/install.sh HANDHELD_USER@CARDPUTER --pc PC_USER@PC --check
./examples/cardputer-voice-mode/install.sh HANDHELD_USER@CARDPUTER --pc PC_USER@PC
```

The installer accepts these options. Brackets below mark optional arguments.

```text
examples/cardputer-voice-mode/install.sh HANDHELD_USER@CARDPUTER [--pc PC_USER@PC] [--mh-root PATH]
    [--target SESSION:WINDOW.PANE] [--keyboard PATH] [--microphone NAME] [--speaker NAME]
    [--face-url URL] [--asr-url URL]
```

- `--mh-root` selects the Minimum Headroom checkout on the PC. Keep it at a stable path for the MCP server used by `mh codex` and `mh claude`. `--target` selects the running operator's tmux pane (default `agent:operator.0`). Use `tmux list-panes -a -F '#{session_name}:#{window_name}.#{pane_index}'` on the PC to list the names.
- `--keyboard` selects the handheld's keyboard event device. For `--microphone` and `--speaker`, use the source and sink names from `pactl list short sources` and `pactl list short sinks` on the handheld.
- `--face-url` and `--asr-url` select the Face origin (default `http://127.0.0.1:8765`) and the full ASR endpoint (default `http://127.0.0.1:8091/v1/asr/ja`) as reached from the PC.

Each PC user can link one handheld. The installer puts PC helpers in `~/.local/share/minimum-headroom/cardputer` and installs the handheld command and systemd user services under the handheld user's home directory.

## Use it from the handheld

Open **CLI on the Cardputer’s own display**. Run `mh doctor` once with the PC operator and Japanese ASR running. Then run `mh` from any directory. The handheld displays the configured agent pane. Other tmux panes stay visible in their existing layout on the PC. If the shell says `mh: command not found`, use `~/.local/bin/mh`.

| Command | What it does |
| --- | --- |
| `mh` | Attach to the configured PC operator pane without launching an agent. |
| `mh codex` | Open or reconnect to a dedicated Codex session on the PC. |
| `mh claude` | Open or reconnect to a dedicated Claude Code session on the PC. |
| `mh agy` | Open or reconnect to a dedicated Antigravity CLI session on the PC. |
| `mh status` | Show whether handheld voice mode is active. |
| `mh doctor` | Check the installation and diagnose connection or device problems. |

In any mode, voice input requires a supported Codex, Claude Code, or agy prompt in the foreground. If using `mh` with an existing pane, that agent needs its usual Minimum Headroom setup for spoken replies.

At the agent prompt, tap Space for a space, or hold it while speaking and release to transcribe. Your words appear in the PC agent’s prompt. Edit the draft, press Enter to send it, and listen on the handheld when the agent uses `face_say`. Detach using your tmux prefix followed by `d` (default `Ctrl-b`, then `d`) to end handheld audio for this session. Browser and Atom clients keep their usual routing. The handheld plays a copy of browser-directed replies while voice mode is active.

### Take a photo for the agent

1. At the agent prompt, press **Fn+2 (F2)**. To open the camera by voice, hold Space, say **「カメラを起動して」** (“open the camera”) or **「写真を撮って」** (“take a photo”), then release.
2. Wait for the live preview on the handheld. Frame the subject, tap **Space** and release to take the photo. Keep the camera steady until the terminal returns. **Esc** cancels, and an idle preview closes after 90 seconds.
3. The PC saves a JPEG and pastes its absolute path into the original agent prompt. Add a question by typing or dictating, review the draft, then press **Enter**. The selected agent needs access to the file on the PC.

The handheld streams the JPEG from memory over SSH. The PC keeps the latest 20 captures in `~/.local/share/minimum-headroom/cardputer/captures/`, with file mode `0600`. If the input switches to another pane or agent during capture, the JPEG is still saved and the new prompt receives no path.

If the preview does not appear, run `mh doctor` on the handheld and check the camera entry. Use `rpicam-still --list-cameras` to check sensor detection and `journalctl --user -u cardputer-ptt.service -n 20 --no-pager` to inspect the latest preview session.

### Uninstall

To unlink the handheld, run the installer on the **PC** again.

```sh
examples/cardputer-voice-mode/install.sh HANDHELD_USER@CARDPUTER --uninstall
```

<a id="japanese"></a>
## 日本語の手順

### 初回の準備

PC と Cardputer を同じ Tailscale ネットワークに接続し、双方で SSH ログインを有効にします。外出時は Cardputer を Wi-Fi かスマートフォンのテザリングにつなぎ、PC はオンラインにしておきます。USB 接続は不要です。

- **Linux PC** に Python 3、プロジェクト対応版の Node.js、`tmux`、`socat`、`flock`、Opus 対応の `ffmpeg` を用意します。いつものオペレーターを起動し、Face のブラウザ向け音声出力と日本語 ASR を使える状態にします。[オペレータースタックの起動手順](../../doc/guides/operator-stack.md#japanese)
- **Cardputer** は Raspberry Pi OS で内蔵キーボードと ES8389 の音声入出力が使える状態にします。`python3-av`、`ffmpeg`、`pulseaudio-utils` が必要です。導入には、本体の CLI とオーディオを使う Linux アカウントを指定します。
- **カメラ（任意）** は、内蔵 IMX219 と 320×170 RGB565 液晶を使います。本体に `rpicam-vid`、`rpicam-still`、`python3-pil` を用意し、利用するアカウントが液晶のフレームバッファを読み書きできることを確認してください。

### 1. 両方のログイン先を調べる

PC と Cardputer で、それぞれ `whoami` と `tailscale ip -4` を実行します。下の例の大文字の部分を、その結果に置き換えてください。IP の代わりに Tailscale 上の端末名も使えます。

| コマンドに書く値 | どちらの情報か | 用途 |
| --- | --- | --- |
| `HANDHELD_USER@CARDPUTER` | Cardputer の Linux ユーザー名とアドレス | PC から本体にインストールする |
| `--pc PC_USER@PC` | PC の Linux ユーザー名とアドレス | 本体で `mh` を起動したときに PC に接続する |

2 台のユーザー名は別々に指定できます。`--pc` を省略すると、インストーラーを実行した PC のユーザー名と Tailscale IPv4 アドレスが使われます。

### 2. SSH を往復で確認する

OpenSSH の初回接続では、相手の端末で確認したホスト鍵の指紋と、接続時に表示される指紋を照合して登録します。Ed25519 の指紋は相手側で `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub` と打つと確認できます。

1. **PC で** `ssh HANDHELD_USER@CARDPUTER true` を実行します。ここでは Cardputer のパスワードを入力して構いません。
2. **Cardputer で** `ssh PC_USER@PC true` を一度実行し、続けて下のコマンドを試します。何も聞かれずにプロンプトに戻れば SSH 接続は成功です。続けて本体から `ssh PC_USER@PC 'node --version && tmux -V'` を実行し、非対話の SSH でも PC の対応版 Node.js と tmux を呼び出せることを確認してください。OpenSSH でパスワードが必要な場合は、本体の SSH 公開鍵を PC に登録してから再確認します。

   ```sh
   ssh -o BatchMode=yes -o StrictHostKeyChecking=yes PC_USER@PC true
   ```

### 3. PC からインストールする

**PC のターミナル**で Minimum Headroom のリポジトリに移動し、次の 2 行を順に実行します。1 行目で SSH、キーボード、マイク、スピーカーとカメラの検出結果を確認します。2 行目でインストールします。既存の環境を更新するときも同じコマンドを使います。本体の tmux からプレフィックス（標準は `Ctrl-b`）に続けて `d` で抜け、更新後の PC のリポジトリから実行してください。

```sh
./examples/cardputer-voice-mode/install.sh HANDHELD_USER@CARDPUTER --pc PC_USER@PC --check
./examples/cardputer-voice-mode/install.sh HANDHELD_USER@CARDPUTER --pc PC_USER@PC
```

接続先の既定値は `agent:operator.0` です。別のペインを使う場合は、インストール時に `--target SESSION:WINDOW.PANE` を指定します。PC の `tmux list-panes -a -F '#{session_name}:#{window_name}.#{pane_index}'` で候補を確認できます。

### 4. Cardputer 本体で話す

**Cardputer の画面で CLI を開きます。** どのフォルダからでも、初回は `mh doctor` で確認し、同じ画面で `mh` と入力します。本体には指定したエージェントのペインが表示されます。PC ではほかの tmux ペインも引き続き元の配置で使えます。`command not found` と出たら `~/.local/bin/mh` を実行してください。

Space を押したまま日本語で一言話し、離すと入力欄に下書きが入ります。確認して Enter で送信すると、エージェントが `face_say` で読み上げた返事を本体で聞けます。Space の短押しは通常の空白です。終了は `Ctrl-b` に続けて `d` です。Cardputer の音声はここで止まり、PC の会話は続きます。

`mh` は指定した既存ペインに接続するだけで、エージェントは起動しません。Codex は `mh codex`、 `mh claude`、Antigravity CLI を使う日は `mh agy` で、PC 上の各 CLI 専用セッションを新規に開くか、開いていれば再接続します。いずれも対応 CLI の入力欄が前面にあるときだけ長押し音声入力が下書きに入ります。既存ペインへの `mh` 接続で返事を聞くには、そのエージェントに通常の Minimum Headroom 設定が必要です。対応する CLI は PC でログインを済ませておきます。agy の読み上げにはプラグインも設定します。[Antigravity の設定](../../doc/examples/antigravity/README.md)

### 5. 写真をエージェントに見せる

1. エージェントの入力欄で **Fn+2（F2）** を押します。音声で起動する場合は、Space を押したまま **「カメラを起動して」** または **「写真を撮って」** と話し、キーを離します。
2. 本体の液晶に映像が出たら、被写体に向けて **Space を短く押して離す** と撮影できます。端末の表示に戻るまでカメラを動かさずに待ちます。**Esc** で中止できます。操作がなければ 90 秒でプレビューが閉じます。
3. PC に JPEG が保存され、元の入力欄に写真の絶対パスが入ります。キー入力か Space 長押しで質問を足し、下書きを確認して **Enter** で送信します。エージェントには PC 上の画像ファイルを読み取る権限が必要です。

本体はメモリ上の JPEG を SSH で転送します。保存先は PC の `~/.local/share/minimum-headroom/cardputer/captures/` です。最新の 20 枚をファイル権限 `0600` で保存します。撮影中にペインやエージェントを切り替えた場合も写真は保存され、切り替え先への貼り付けは見送られます。

プレビューが出ないときは、本体で `mh doctor` の `camera` 欄を確認してください。`rpicam-still --list-cameras` でセンサーの検出結果を、`journalctl --user -u cardputer-ptt.service -n 20 --no-pager` で直近の動作ログを確認できます。

### アンインストール

登録を解除する場合は、Cardputer のセッションから抜けたあと、**PC で**次を実行します。

```sh
./examples/cardputer-voice-mode/install.sh HANDHELD_USER@CARDPUTER --uninstall
```
