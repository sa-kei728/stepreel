# Agent Instructions

<!-- Keep this file short. Add a rule only when the agent gets something wrong without it. -->

## Project

stepreel turns footage of a dance rhythm game into a video that shows one song in full, with casual talk. It is a command line tool in Python 3.12 that uses ffmpeg, numpy, Pillow, and Claude Code. The code is in `stepreel/`, and the guide for users in `site/`. `docs/requirements.md` says what it must do, and `docs/decisions/` why it is made this way.

## Development is frozen

Since 2026-12-28, development is frozen, because the target and the concept were not understood correctly. `docs/decisions/D-63.md` says why, and [#63](https://github.com/sa-kei728/stepreel/issues/63) what to decide before it goes on.

- Do not start on an issue, build a prototype, take in rules from the template, or set `agent:ready`. Do not propose the next feature either. Tell the user that development is frozen.
- Only the user ends the freeze, by asking for it in the conversation. Then take in the rules of the template first, settle the seven points in `docs/decisions/D-63.md` with the user, and show one whole sample made by hand, before you write any code. After that, remove this section and the notices in `README.md`, `docs/requirements.md`, `site/`, and their translations.
- An update that fixes a known vulnerability is still possible when the user agrees.

## Commands

Run them on Linux or WSL2. On Windows, Smart App Control can block Python.

- Setup: `python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"`
- Test: `.venv/bin/python -m pytest`
- Lint: `.venv/bin/ruff check .`
- Build the guide: `.venv/bin/python scripts/build_site.py _site`

## Working rules

- Keep each change small and limited to the request.
- Before you add or change a requirement, and when you review the requirements, follow `.claude/skills/refine-requirements/SKILL.md`. Keep the nine indicators in `docs/requirements.md` up to date.
- When all open work waits for something outside the project, such as hardware or an answer, do not only report the wait. Review the requirements and propose what to do next, as step 7 of `.claude/skills/refine-requirements/SKILL.md` says.
- Record each bug, feature, and piece of work that you leave for later as a GitHub issue with the type `Bug`, `Feature`, or `Task`, as `.claude/skills/track-work/SKILL.md` says.
- Leave an issue with the label `agent:ready`, and the pull request from its branch `agent/issue-<number>`, to the Agent Dispatcher. It starts an agent of its own for them, so your work would be done twice. Look at the labels before you start on an issue. You may comment, review, and merge as the other rules say, but do not commit to that branch, except to bring `main` in right before the merge, or open a second pull request. Take such an issue over only when the user asks for it, and remove the label first. This rule is not for the agent that the Dispatcher started for the issue.
- Show who works on what. Before you start on an issue, read its labels and newest comments, and leave it alone when another agent has it. Put the label `agent:chat` on it, with a comment that names your session and the branch. Without an issue, do so on a draft pull request. Put `needs:user` on what waits for an answer of the user, and take it off when the answer is there. Put `user:todo` on an issue that only the user can do and that can wait, with a comment that starts with `人の作業:` and says what to do first and when it becomes possible. Do not start on such an issue. When you merge, say in a comment which session merged it and what the user agreed to. `docs/rules.md` says more under "Who works on what". This rule is not for the agent that the Dispatcher started for the issue.
- Several changes are often open at the same time, so do not make each of them add to the same place of a file. Write each decision in a file of its own, `docs/decisions/D-<number>.md`, with the number of its issue and not the next free number. Do not add a line to a work log for work that has an issue. `docs/rules.md` says more under "Records of changes".
- Use the sections of `.github/pull_request_template.md` for every pull request.
- Merge a pull request when the user agreed to it in the conversation, such as by answering "OK" to your question. Its checks must have passed. Without that agreement, ask, and go on with work that does not need the merge.
- In the hours when the user has said that they are away, do not wait for an answer. Go on with the work that you would recommend, and merge its pull requests when their checks have passed. Leave for their return whatever would change a requirement or the overall specification, and also releases, tags, settings, and the use of administrator rights. When they are back, report what you did, what you decided, and what waits. The hours are personal: keep them in the private instructions of the user, not in the repository.
- Administrators can force push to `main`, push to it directly, and merge without the checks. When you work with such rights, GitHub does not stop you. Never do any of these unless the user explicitly asks for it in the conversation.
- Rulesets protect `main`. Never switch off, loosen, or bypass one to get a change merged, and change one only when the user agreed to it in the conversation. When a check of the CI is added, renamed, or removed, tell the user that the ruleset has to change too. `docs/rules.md` says more under "Protection of `main`".
- Run the relevant checks before reporting that work is done. If something was not checked, say so.
- When the user has to fill in a web page, such as the one that creates a token, give a link that fills in as much as the site supports. Look the parameters up in the documentation of the site, and do not guess them. Say what is left to enter by hand. Never put a secret or personal data in a link.
- Never commit secrets, credentials, or personal data. Footage, stills of it, and projects count as personal data. Tests and the guide use only the invented game of `stepreel demo`.
- A test passes on the invented game, but real footage differs. After a change to the analysis, the layout, or the prompt, also try a real recording when the user has one, and say so when you could not.
- `docs/rules.md` lists every rule, and holds the ones for versions, releases, updates, and the settings on GitHub. Read it before you do such work. When a rule or a setting changes, update it in the same change.
- When you start work, look for an open issue `定期点検` (monthly inspection), and tell the user when there is one.
- Never move or delete a tag of a release. If something fails after the tag, fix it and use the next version.
- When the user asks for a new rule of work, or changes one, also open a pull request with it in the template repository `sa-kei728/AgentDevelopment`, in words that fit every project. If a rule makes sense only in this project, say so instead. Do not bring it to other projects yourself: each one takes it in from the template.
- When you start work, and before each new task, look for new rules in the template, and take them in as `docs/rules.md` says under "Rules from the template". Tell the user what you took in and what you left out.

## Documentation

- `docs/requirements.md` and `docs/decisions/` are in Japanese only.
- For everything else, English is the source of truth: `README.md` and `docs/*.md`.
- `site/ja/index.html` and `site/en/index.html` have the same sections with the same IDs. Change both together.
- Japanese translations are `README.ja.md` and `docs/ja/*.md`, with the same file names as the English documents.
- When you change a document, update its translation in the same change.
- For Japanese readers, start from `README.ja.md` and `docs/ja/`.
- This file is English only.
