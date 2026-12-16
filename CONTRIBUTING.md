# Contributing

Thank you for helping. A change is ready when its checks pass on exactly the code you hand in, and your report says what is still open.

## Work in your own worktree

Make each change in its own git worktree, started from today's `main`:

```sh
git worktree add ../oe-my-change -b my-change main
cd ../oe-my-change
```

Run `git merge main` before you start and again before you hand the change in, and keep main's behaviour in every conflict.

## The checks

**Python checks of the builder** (each on its own scratch data):

```sh
python3 v10/study/check_builder.py            # every builder check; --jobs 4 runs four at once
python3 v10/study/check_<name>.py             # one of them
```

**Browser checks** (Node 22 or newer, Chrome or Chromium, and `lsof`):

```sh
UI_PORT=8899 bash v10/study/ui_checks_all.sh <your worktree>
```

It starts scratch dashboards on `UI_PORT` and the three ports below it, on a copy of your data folder, with nothing sent out (no
agents, no quote uploads, a mock stress server), and runs every browser check against your code. About 25 minutes. It never touches a
dashboard on port 8765. The checks come from `main`, not from your branch: they hold the decisions already made, and your code is tested
against them. A check you add runs from your branch. Some checks open five sample projects (their ids are in `v10/study/ux_cdp.mjs`,
`UX_<NAME>` overrides them); without those projects in your data folder these checks fail.

**The example board** has its own check round: `bash v10/study/check_all.sh` (CAD environment and the vendor file first, see README;
it ends with `FAILED CHECKS:` and their number).

## Merging

```sh
bash v10/study/merge_gate.sh <branch>
```

It refuses a branch that does not contain `main` or that has uncommitted changes, lists the checks the branch changes, and runs the
browser checks on the branch's code. A branch is merged only when it passes.

## Decisions are tests

The owner's decisions about the builder are written in [AGENTS.md](AGENTS.md) and held by the checks. Change a check only when that
decision has changed, and say so, with the decision's new words, when you hand the change in. If a decision is in your way, say so instead
of working round it.

## Keep your own setup out

Your printers, addresses, keys, accounts and servers never go into the repository. They belong in the data folder (`v10/work/data`, which
git ignores) or in your local settings file (`~/Own-Everything-local/config.env`, see `config.example.env`). Read [SECURITY.md](SECURITY.md).

## Writing

Plain words, short sentences, no jargon. A commit message says what changed and how it was checked.
