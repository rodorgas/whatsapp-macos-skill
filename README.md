# whatsapp-macos-skill

[Português](README.pt-BR.md)

Read and send WhatsApp messages from your Mac, as yourself, from the command line or through an AI agent such as Claude Code. No WhatsApp Business API, no third-party gateway, no browser automation.

- **Reading** queries the local database of WhatsApp Desktop, read-only. Nothing is marked as read.
- **Sending** goes through a macOS Shortcut that calls WhatsApp's own Siri "send message" action, the same one Siri uses when you dictate a message.
- Every send is checked against the local database, so you know whether the message really landed in the right chat.

> [!WARNING]
> **Not affiliated with WhatsApp or Meta. Use at your own risk.**
> This project probably conflicts with [WhatsApp's Terms of Service](https://www.whatsapp.com/legal/terms-of-service), which forbid accessing the service through automated or unauthorized means and reverse engineering it, and WhatsApp [says it does not allow](https://faq.whatsapp.com/361005896189245/) bulk or automated messaging. WhatsApp can ban accounts it considers in breach. The software comes with no warranty (see [LICENSE](LICENSE)). You are responsible for how you use it and for following the law where you live.

## Why

Many people need WhatsApp for ordinary life: booking a doctor, talking to a landlord, disputing a fine. In some places it is the only channel a company offers. Yet the only official way to message from software is the WhatsApp Business Platform, built and priced for companies.

This project is for a person using their own account:

- **Assistive technology.** Someone who cannot use a keyboard or touchscreen can dictate to an assistant, review the text, and have it sent.
- **A personal assistant.** An AI agent drafts replies and follows up with a clinic or a support bot; you approve each message before it goes out.
- **Hands busy.** You are on the subway or cooking, and want an answer sent or a chat summarized.

It is **not** a tool for bulk messaging, marketing or spam. The included agent instructions require your approval before each send, and that is the intended way to use it.

## Requirements

- macOS 12 or later (it relies on the `shortcuts` command).
- The native **WhatsApp app for Mac** (from the App Store or whatsapp.com), signed in. WhatsApp Web in a browser does not work.
- Python 3 (the one from Xcode Command Line Tools is enough). No extra packages for reading and sending.

## Install

### With the `skills` CLI

```sh
npx skills add rodorgas/whatsapp-macos-skill -g
```

This works with Claude Code, Codex, Cursor and the other agents the [`skills` CLI](https://github.com/vercel-labs/skills) supports. It copies only the skill. The first time you ask for a send, the agent builds the Shortcut and opens it, and you click **"Add Shortcut"**.

### With the installer

```sh
git clone https://github.com/rodorgas/whatsapp-macos-skill.git
cd whatsapp-macos-skill
./install.sh            # installs the skill into ~/.claude/skills/whatsapp
```

To install somewhere else, pass the skills folder: `./install.sh ~/my-agent/skills`.

The installer:

1. Copies the skill (`SKILL.md` plus scripts) into place.
2. Builds the Shortcut "WhatsApp Send (zap)" and opens it. **Click "Add Shortcut".**
3. Tests read access. macOS may ask whether your terminal may access data from other apps: allow it. If reading still fails, give your terminal app Full Disk Access (System Settings > Privacy & Security).

The first time a send runs, macOS may ask you to allow Shortcuts to use WhatsApp. Allow it.

## Use

### With an AI agent

With Claude Code, the skill loads on its own when you ask things like "what did Ana say on WhatsApp?" or "reply to the clinic that Tuesday works". [`SKILL.md`](skills/whatsapp/SKILL.md) tells the agent how to find the right recipient, ask for your approval, send, and verify. Other agents can use the same file as instructions.

### From the terminal

```sh
WA="python3 -I $HOME/.claude/skills/whatsapp/scripts/wa.py"

$WA chats                       # recent chats
$WA chats ana                   # chats whose name contains "ana"
$WA read "Ana Silva" --limit 20 # last messages of one chat
$WA search "invoice"            # messages containing a text

$WA resolve "Ana Silva"         # a contact -> send_to + expect
$WA lookup 5511987654321        # a number not in your contacts -> send_to + expect
$WA send --to <send_to> --expect <expect> --text "Hi! Running 10 min late."
$WA status --text "Hi! Running 10 min late."   # where did it land?
```

Every command prints JSON.

**Always run `resolve` or `lookup` before sending.** A contact's WhatsApp account number often differs from the number saved in the contact (in Brazil, older accounts lack the extra 9), and many numbers have moved to a new kind of account (`@lid`). Sent to the wrong form, the message shows as sent, then stays pending forever. `lookup` opens a `whatsapp://send?phone=…` link with no text, which makes WhatsApp fetch the live account. Nothing is sent. `send` reports `verified: true` only when exactly one copy landed in the expected chat and stayed sent.

### Voice messages (optional)

`transcribe.py` transcribes a chat's voice messages on your Mac with [faster-whisper](https://github.com/SYSTRAN/faster-whisper). Nothing is uploaded.

```sh
brew install ffmpeg
pip3 install faster-whisper
python3 -c "from faster_whisper import WhisperModel; WhisperModel('medium')"   # downloads the model once
python3 -I ~/.claude/skills/whatsapp/scripts/transcribe.py "Ana Silva" --lang en
```

## Limits

- Text only. No photos, files or voice notes.
- No group sends: the WhatsApp action only takes a phone number.
- Cannot tap bot buttons; send the button's label as text instead.
- Depends on WhatsApp Desktop's internal database layout, which can change in any update.

## Configuration

`ZAP_SHORTCUT` changes the Shortcut's name, for both the installer and the scripts.

## How it works

- `wa.py` opens the SQLite files in `~/Library/Group Containers/group.net.whatsapp.WhatsApp.shared/` in read-only mode.
- `build_shortcut.py` writes a Shortcut that takes `{"phone", "text"}` as input and runs **Send Message** with WhatsApp as the app (WhatsApp's `INSendMessageIntent`), then signs it with `shortcuts sign`.
- `wa.py send` runs that Shortcut with `shortcuts run`, then watches the database for up to about a minute to confirm the message.

## License

[MIT](LICENSE)
