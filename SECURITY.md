# Security

## Where your credentials live

Only on your own computer, never in the repository:

- **The dashboard's data folder** (`v10/work/data`, which git ignores): your projects, your paired devices (only hashes of their keys),
  the approvals queue, your servers in Compute (the path of an ssh key, never the key itself).
- **The system keychain** (macOS) holds a server's token from Settings > Compute; elsewhere a file in the data folder that only you can read
  (`compute_secrets.json`, mode 0600).
- **Your ssh keys** stay in `~/.ssh`. **Claude Code and Codex** keep their own sign-ins.
- **Your local settings file** (`~/Own-Everything-local/config.env`) holds paths and names, not secrets.

## What the dashboard allows

- It listens on 127.0.0.1 and only answers requests whose Host and Origin are its own (no other website can drive it). Every write
  needs a token the dashboard puts into its own page at each start.
- A phone on your Wi-Fi gets in only after you pair it with a one-time link (30 minutes, one use). Unpair it in Settings > Devices.
  `--no-lan` turns the Wi-Fi listener off.
- Anything an agent wants to send out of your computer (a quote upload, a form on a shop's website), and a decision only you may take,
  waits in the approvals queue until you approve it. A quote driver never signs in, never orders and never pays.
- In the dashboard's own chat, a shell command that changes something, and anything outside the repository, waits for your Allow in
  the page.
- CAD scripts written by an agent run with limits on processor time, memory, file size and open files. On macOS they also run in the
  system sandbox: no network, no other programs, writes only in their own folder, reads only of the system and the CAD libraries. On
  Linux and Windows there is no such sandbox yet: run the builder as a user that can reach nothing you would not hand to the agent.

## Reporting a problem

Please do not open a public issue for a security problem. Use GitHub's private vulnerability reporting on this repository
(https://github.com/makermate/own_everything/security/advisories/new, or Security > Report a vulnerability), with what you found, how to
reproduce it, and what it could let someone do.
