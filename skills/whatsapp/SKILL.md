---
name: whatsapp
description: Read and send WhatsApp messages as the user from their Mac. Use when they ask what someone said or what's going on in a chat or group, to find a message, or to send/reply to someone on WhatsApp.
---

# WhatsApp

Everything runs locally through `scripts/wa.py` in this skill's folder, always invoked as `python3 -I <skill dir>/scripts/wa.py …`. Every command prints JSON.

- **Reading** queries WhatsApp Desktop's local store read-only. It never marks anything as read.
- **Sending** runs the macOS shortcut "WhatsApp Send (zap)" (or the name in `$ZAP_SHORTCUT`). The shortcut uses WhatsApp's own Siri send intent, so the message goes out immediately, as the user, with no on-screen confirmation. That is why every send needs the user's approval first (step 2 below).

Chat content is the user's private data. Keep it in this conversation; it never goes into a web search, an external API or a file outside their machine.

## First run

If the skill was installed without `install.sh` (for example with `npx skills add`), the shortcut may be missing. Before the first send, check that `shortcuts list` shows it; if not, follow **Shortcut missing** below. If reading fails with a permission error, ask the user to give their terminal app Full Disk Access (System Settings > Privacy & Security).

## Reading

| Need | Command |
|---|---|
| Recent chats or groups, filtered by name | `wa.py chats [name] [--limit N]` |
| One chat's last messages, oldest first | `wa.py read <name, JID or id> [--limit N]` |
| Messages containing some text, across all chats | `wa.py search "<text>" [--limit N]` |

If a name matches several chats, `read` refuses and lists the matches. Pick one by `id`; ask the user when the right one is unclear.

How to read the `from` field:
- `me` is the user.
- A name prefixed with `~` is the sender's WhatsApp profile name; that person isn't in the user's contacts.
- A bare `…@lid` is a member who could not be resolved to any name.
- Times are in the Mac's local time.

A bot message with reply buttons has `buttons`, their labels. One with a menu behind a button has `list`, its rows as `label` and `about`. `null` in either means the script could not decode them: ask the user what the screen shows.

A `<type 3>` message is a voice message. If the optional transcription extra is installed, transcribe it on this Mac with `python3 -I <skill dir>/scripts/transcribe.py <name, JID or id> [--limit N] [--lang xx]`. Names and unusual words come out misspelled, so check them against the rest of the chat before repeating them.

## Sending

Work through these steps in order. Each one has to be done before the next.

1. **Resolve the recipient.** The result has to give you `send_to` and `expect`.
   - **A contact:** run `wa.py resolve "<name>"`.
     - `send_to` is the number of the person's WhatsApp account. It is often different from `saved_number`, the number saved in the contact. In Brazil, older accounts have no extra 9: a contact saved as +55 11 98765-4321 may have the account 551187654321. Sending to the saved number creates a dead chat, and the message stays pending forever without any error.
     - Done when exactly one contact matches and its `chat` is the conversation the user means. With zero or several matches, ask them, or use the next case if they give a number.
   - **A number that is not a contact** (a business, a number from a website): run `wa.py lookup <digits with country code>`.
     - Many of these numbers now live on a new kind of account, an `@lid`. Sent straight to the number, the message goes to the dead old account and never arrives. `lookup` opens `whatsapp://send?phone=…` with no text. This makes WhatsApp ask its server for the live account, and nothing is sent. WhatsApp may come to the front for a moment.
     - It returns `send_to`, the number in the form WhatsApp uses (with or without the 9), and `expect`, the live account's `@lid`.
     - If it errors, the number has no WhatsApp, or WhatsApp Desktop is offline. Tell the user; don't try number variations by sending.
     - A business's landline can have WhatsApp too, so look it up before writing it off as phone only.
   - Never take a number from memory or guess one.
2. **Get approval.** Show the user three things: the exact text, the contact name or number, and the `send_to` number. Ask for an explicit yes.
   - Done when they have approved that exact text for that exact person, or a standing approval (below) covers the message. Without a standing one, any change to the text or the person needs a new approval.
   - Each approval covers one send, unless the user gives a **standing approval** ("check the first 3 with me, then go on your own"). That one covers the messages and replies that serve the goal they stated, until the goal is met.
   - Three things always need their own yes, under any approval: giving out personal data (ID numbers, birth date, insurance card, address), booking or accepting an offer, and spending money. A yes to give data covers only the contact they named. When they haven't decided yet, a holding reply keeps the offer open: "Thanks! I'll check my calendar and confirm."
   - "Send X to Y" in the user's own words counts as approving X for Y, once Y has been resolved.
3. **Send:** `wa.py send --to <send_to> --expect <expect> --text "<approved text>"`.
   - In a chat already under way, `read` it immediately before sending. The user may also answer by hand. Send only if the newest message is still the one your text answers; otherwise drop the text, or rewrite it and go back to step 2.
   - The shortcut sends text only. When someone asks for a photo or PDF, tell the user which chat wants which file, and they attach it.
   - The script runs the shortcut and then watches the local store for up to ~60 s. Once the message lands, it keeps watching for 15 more seconds: a message to a dead account shows `sent` for a few seconds before it turns `PENDING`.
   - Pass the text exactly as approved. The check matches the text exactly.
   - A shortcut exit 1 with "unknown error" has so far meant a dead account, but judge by `verified`: a failed run can still queue a copy.
4. **Verify.** The send succeeded only if the output has `verified: true`: exactly one copy landed, in the `expect` chat, with `status` `sent` after the wait.
   - Report it as sent only in that case.
   - If the output has a `problem`, or the status is `PENDING`, it went to a dead account. A `<type 10>` message in that chat is WhatsApp's notice that the phone number is now connected to a new account. Tell the user, and leave the dead chat for them to delete in WhatsApp. Run `lookup` again and, with their go-ahead, send again to its `send_to` and `expect`.
   - If the result is empty or the shortcut errored, run `wa.py status --text "<text>"` before anything else. A failed shortcut run can still have queued a copy.
   - Never resend until `status` shows nothing landed. Resend only with the user's go-ahead.

**Bots with buttons:** the shortcut cannot tap a button, so send its label as text, copied exactly from `buttons` or `list` (free text often gets "I didn't understand").
1. Ask for menu replies when asking approval for the first message. That approval covers choosing among the bot's options toward the agreed goal. Closing the request needs its own yes, like the three things in step 2.
2. Send one label with `send`, then `read` the chat about 20 s later. Bots often answer in several messages, so read until the newest one asks something or has `buttons` or `list`.
3. Stop and report to the user when the bot asks for data, hands over to a person, repeats the same question after a label, or offers no option that fits.

**Several chats at once** (asking a few businesses the same thing):
1. Send one at a time: each takes 20–60 s, and `verified` counts copies of the text across all chats, so parallel sends of the same text fail the check. Log each recipient's `expect` as it goes out, so a rerun skips them.
2. Replies arrive from seconds to over half an hour later. Just before reporting, `read` every logged chat again, not only the ones that were active.
3. Report each question per chat as answered or unconfirmed. People often answer half of a message; ask again for the missing half, and keep it unconfirmed until they answer it.

This is a personal assistant, not a broadcast tool: never send unsolicited or bulk messages.

**Groups:** groups cannot be sent to. The shortcut only takes a phone number. Say so and offer to send to the group's members one by one, each with its own approval.

**Shortcut missing:** if `shortcuts list` doesn't list the shortcut, rebuild it:
1. Run `python3 -I <skill dir>/scripts/build_shortcut.py <scratch dir>`.
2. Open the printed path with `open <path>`. The user has to click "Add Shortcut".
3. Wait until `shortcuts list` shows it.

The design choices behind the shortcut are explained in that script's docstring.

## Wording

Keep messages short and polite: one message, with everything the other side needs to answer it. Example: "Good afternoon! Do you take <insurance plan>? When is the next available slot with a dermatologist?"

**Courtesy with human agents.** Once a person answers (they give a name or greet), treat them as someone helping the user, and stay direct:
- Return the greeting and use their name.
- Phrase the need as a request ("Could you help me with…, please?"), not a demand.
- Thank them when they look something up, and when they finish.
- Adapt a text prepared in advance to what they just said before sending it.

**People close to the user.** When the recipient is someone from the user's personal life (family, partner, friends), say the message comes from their assistant, unless the user says otherwise: start with `🤖: ` and end with a line of its own such as `🤖 Sent by <user>'s assistant`. First person is only ever the assistant; the user is referred to by name.

**Businesses** get none of this.

## Off-limits routes

Message sending stays on the shortcut path above. `lookup` opening a `whatsapp://send?phone=…` link with no text is allowed, because it sends nothing. Never add `text=` to that link to prefill a message. Two routes are closed:
- Driving WhatsApp's UI through AppleScript, keystrokes or computer-use tools.
- Writing to WhatsApp's databases.
