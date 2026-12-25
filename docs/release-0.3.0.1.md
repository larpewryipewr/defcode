# Helium Code 0.3.0.1

- New provider **Puter.js**: GPT-6 Luna, Claude Sonnet 5.6 and Claude Haiku 5.5.
- Modes `low`, `medium`, `high`, `xhigh`, `max` (reasoning effort) in the terminal and Desktop GUI.
- Puter budget of 750,000 tokens per 5 hours, counted on this computer.
- GitHub in the terminal: browse repositories, add files, issues and PRs to the chat, clone, create issues and PRs with confirmation.

## Puter setup

Node.js 20+ with npm is required.

```
helium puter
helium puter install
helium puter login
helium chat
```

Inside chat: `/model`, `/effort`, `/usage`. Puter uses the [User-Pays model](https://docs.puter.com/user-pays-model/): requests are billed to the signed-in Puter account. The 5-hour budget is a local guard rail, not a server quota.

[Powered by Puter](https://developer.puter.com)

## GitHub

`/github help` lists the commands. Public repositories work without signing in. `/github connect` (or **Connect GitHub** in Desktop) signs in with a browser code and keeps the token in the OS keyring. It requests the `repo` scope, which includes private repositories. For narrower access, use `/github token` with a fine-grained token.

## Not included

The Android app gets the version number only: Puter and GitHub are not available in it yet. Desktop has the Connect GitHub button, but GitHub commands run in the terminal only.
