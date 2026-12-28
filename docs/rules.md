# Rules of Development and Maintenance

[日本語](ja/rules.md)

A list of the rules of this project, from the first change to the time after a release. Sections 1 to 3 sum up rules whose details are somewhere else. If they disagree, the other document is right. Sections 4 to 8 are the source of their rules. Change them to fit the project.

Agents read [AGENTS.md](../AGENTS.md) every time, so a rule that they must follow is there too, in short.

## 1. Work

| Rule | Details |
|---|---|
| Keep each change small. Run the checks before you call it done, and say what was not checked | [AGENTS.md](../AGENTS.md) |
| Write requirements that can be judged, with a reason, and count the nine indicators | [`refine-requirements`](../.claude/skills/refine-requirements/SKILL.md) |
| When all open work waits for something outside the project, review the requirements and propose what to do next | [`refine-requirements`](../.claude/skills/refine-requirements/SKILL.md) |
| When the user has to fill in a web page, give a link that fills in what the site supports, and say what is left to enter by hand | [AGENTS.md](../AGENTS.md) |
| Record bugs, features, and later work as issues with a type | [`track-work`](../.claude/skills/track-work/SKILL.md) |
| Leave issues with the label `agent:ready`, and their pull requests, to the Agent Dispatcher | [Issues of the Agent Dispatcher](#issues-of-the-agent-dispatcher) |
| Show with labels and comments which agent works on what, what waits for the user, and what only the user can do | [Who works on what](#who-works-on-what) |
| Write each decision in a file of its own, named after its issue, and keep work that has an issue out of the work log | [Records of changes](#records-of-changes) |

### Issues of the Agent Dispatcher

The Agent Dispatcher is a program that starts an agent for each issue that the user approved with the label `agent:ready`. When another session works on the same issue, the work is done twice, and one of the two results is thrown away. A project without this label needs nothing from this section.

- Look at the labels before you start on an issue. Leave it alone when it has the label, also while its pull request waits for a review. The branch of that pull request is `agent/issue-<number>`.
- You may comment and review, and merge when the user agreed. Do not commit to the branch, and do not open a second pull request for the issue. You may only bring `main` into the branch, right before the merge and when no rework is to follow: the push of a rework fails when the branch has moved on GitHub.
- When the pull request needs a correction, write it as a review comment, and ask the user whether to approve the rework. The Dispatcher starts it when the label is taken off and put on again.
- Take the issue over only when the user asks for it. Remove the label first, so that the Dispatcher stops.
- The agent that the Dispatcher started for an issue works on that issue as usual.

### Who works on what

Several agents can work in one repository at the same time, and on GitHub all of them act with the account of the user. So GitHub alone does not show who does what, and two agents can change the same code, or merge something without the others knowing. Labels show it:

| Label | Meaning | Put it on | Take it off |
|---|---|---|---|
| `agent:ready` | The Agent Dispatcher has the issue | Only when the user approved it | See [above](#issues-of-the-agent-dispatcher) |
| `agent:chat` | An agent in a chat session works on it | Before the work starts | After the merge, or when the work stops |
| `needs:user` | It waits for an answer of the user | When you ask | When the answer is there |
| `user:todo` | Only the user can do it, and it can wait | When you see that it needs a person | When the user has done it |

- Before you start, read the labels and the newest comments of the issue, and the list of open pull requests. When another agent has the issue, leave it alone and tell the user. When a pull request changes the same functions, agree with its agent on the order, or ask the user.
- With `agent:chat`, write a comment: which session it is, what it will do, and the name of the branch. Then read the comments again. If another session was faster, it keeps the issue.
- Work without an issue gets a draft pull request with the label, as soon as there is a first commit.
- `needs:user` belongs on the pull request if there is one, and otherwise on the issue. Write the question there in one line.
- `user:todo` belongs on issues with work that only a person can do, such as a purchase, a test with real hardware, or a decision that stops nobody now. When work waits for the answer, use `needs:user` instead. When only a part needs a person, make that part an issue of its own.
- With `user:todo`, write a comment that starts with `人の作業:`. Say in its first line what to do first, and when it becomes possible. When that changes, write a new comment. Agents leave these issues alone, and they never get `agent:ready`.
- When you merge a pull request, write a comment in it: which session merged it, and what the user agreed to. Do not copy the conversation.
- The repository can be public. In these comments, do not write personal data, or names of private projects, also when they are part of the name of the session.
- A label can stay behind when a session ends. When nothing has happened for 24 hours, ask the user before you take the issue over.
- The agent that the Dispatcher started for an issue does not need these labels.

The user sees everything that is in progress or waits for an answer, in all repositories, with these searches on [GitHub](https://github.com/issues). Replace `OWNER`:

```text
is:open user:OWNER label:"needs:user"
is:open user:OWNER label:"user:todo"
is:open user:OWNER label:"agent:chat","agent:ready"
```

Create the labels once in each repository:

```sh
gh label create "agent:chat" --color 1D76DB --description "An agent in a chat session works on it"
gh label create "needs:user" --color D93F0B --description "Waits for an answer of the user"
gh label create "user:todo" --color FBCA04 --description "Only the user can do it, and it can wait"
```

Every Friday at about 18:23 in Japan, GitHub Actions writes the open issues with `user:todo` into a comment of the issue `人の作業の一覧`, with the first line of each `人の作業:` comment. It writes nothing when there are none. The owner of the repository is assigned to that issue, so GitHub notifies them, also on a phone with the GitHub app. If an organization owns the repository, put the name of a person into `.github/workflows/user-todo.yml`. The schedule can stop like that of the [monthly inspection](#7-monthly-inspection).

### Records of changes

When several changes are open at the same time and each one adds to the end of the same list, every merge makes the others conflict. Two of them also take the same next number. So give each change a place of its own.

- **Decisions:** one file for each, `docs/decisions/D-<number>.md`. The number is that of the issue. Without an issue, or when that number is taken, use the number of the pull request. Several decisions of one issue go into the same file.
- Do not keep a list of these files in another document. The folder is the list.
- **Work log:** a project that has one does not add work that has an issue. The issue and its pull request say what was done. Correct the current state and the next step only when they changed.
- Decisions that a project already has in one document keep their place and their numbers. Only new ones go into the folder.

## 2. Pull requests

- `main` changes only through pull requests, and only when the checks have passed.
- Administrators are exempt on GitHub, so that they can repair `main`. An agent with their rights uses the exemption only when the user explicitly asks for it.
- Use the sections of the [template](../.github/pull_request_template.md).
- A person agrees to the content before the merge. After that, GitHub may merge it by itself when the checks pass.
- An agent merges it when the user agreed in the conversation. The user does not have to do it by hand.
- In the hours when the user has said that they are away, an agent goes on with the work that it would recommend, and merges its pull requests when the checks have passed. It leaves for later whatever would change a requirement or the overall specification, and also releases, tags, settings, and the use of administrator rights. It reports afterwards. The hours are personal, so they are in the private instructions of the user, not here.

### Protection of `main`

The rulesets in the table of [settings](#8-settings-on-github) make GitHub enforce the first of these rules. The rules hold also where GitHub does not enforce them.

- Make the rulesets when the repository is new, before its first pull request is merged. Require a check of the CI as soon as there is one.
- A ruleset knows a check only by its name. When a pull request renames or removes a required check, GitHub waits for the old name forever. Let the new check pass there first, then change the ruleset, and then merge. A check that is added is not required until you add it to the ruleset.
- Never switch off or loosen a ruleset, and never add an exemption, to get a change merged. Repair what fails instead.
- An agent changes a ruleset only when the user agreed to it in the conversation. Correct the table at the same time.
- Where the plan has no rulesets, such as for a private repository on the free plan, write that next to the table.
- The checks run on pull requests, and again on `main` after each merge. That second run finds two changes that pass alone and fail together, so look at its result after a merge. If it is ever left out to save time, a branch must contain the newest `main` before it is merged. Let the ruleset require it, or look before each merge: `gh api "repos/{owner}/{repo}/compare/main...<branch>" --jq .behind_by` must print `0`. If it does not, run `gh pr update-branch <number>`, and wait for the checks.
- When a slow check cannot find anything in a change, leave out the steps of the job, and let the job pass. Do not leave out the whole workflow with a path filter: GitHub then waits for the required check forever. List the files that the check may ignore, and not the ones that it needs, so that a forgotten file runs the check. The tests here also read `README.md`, `README.ja.md`, `docs/requirements.md`, and the guide in `site/`, so a change of documents is not such a case by itself.

Compare the rulesets with the table after each change, and in the [monthly inspection](#7-monthly-inspection):

```sh
gh api 'repos/{owner}/{repo}/rulesets' --jq '.[].id' | while read -r id; do
  gh api "repos/{owner}/{repo}/rulesets/$id" --jq '{name, enforcement, target, exempt: [.bypass_actors[]?.actor_type],
    rules: [.rules[].type], checks: [.rules[].parameters.required_status_checks[]?.context]}'
done
```

## 3. What must not become public

Never write passwords, keys, personal data, or internal addresses into a commit or an issue. They stay in the history after you delete them.

## 4. Releases

- Versions look like `v1.2.3`. Until 1.0, a new feature or an incompatible change raises the middle number, and only corrections raise the last one. Before 1.0, three different songs must have become finished videos without a change to the code, with VOICEVOX as the voice.
- A person agrees before a version is tagged, and again before it is published.
- Never move or delete the tag of a release. If something fails after the tag, correct it and use the next version. One name must not stand for two contents.
- When a release has a serious problem, do not delete it. Write the problem, the versions that have it, and what to do instead at the top of its notes. Publish a corrected version, and link to it. If it is a vulnerability, publish the corrected version first.

## 5. Support

Only the newest release gets fixes. [SECURITY.md](../SECURITY.md) says how to report a vulnerability in private.

## 6. Updates

**Stopped while development is [frozen](decisions/D-63.md):** Dependabot opens no pull requests. Its alerts stay on.

- [Dependabot](../.github/dependabot.yml) proposes updates of dependencies and GitHub Actions once a month, in groups. Nothing is merged without a person. If a check fails, leave out only the part that causes it.
- An update that fixes a known vulnerability comes at once. Look at it first.
- Support one version of a large base, such as a framework or an operating system, at a time. Raise it in a change of its own, with an issue: read its migration guide, run every test, and record the decision.

## 7. Monthly inspection

**Stopped while development is [frozen](decisions/D-63.md):** the workflow is switched off. The commands below start it again.

On the 1st of each month, GitHub Actions creates an issue `定期点検` from [this list](../.github/inspection.md), unless the last one is still open. Tick only what is done. What takes longer becomes its own issue.

In a public repository, GitHub [stops scheduled workflows](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule) after 60 days without activity. After a long break, start it again:

```sh
gh workflow enable inspection.yml
gh workflow run inspection.yml
```

## 8. Settings on GitHub

No file holds these settings, so this table does. Update it when you change one.

| Setting | Value | Reason |
|---|---|---|
| Ruleset for `main` | Pull request and checks required, no force push. Administrators are exempt: they can force push, push directly, and merge without the checks | No untested change by mistake, while an administrator can still repair the history |
| Ruleset for the deletion of `main` | Nobody can delete it, administrators included | The history stays |
| Ruleset for tags `v*` | No change, no deletion | See [Releases](#4-releases) |
| Auto-merge, and deletion of merged branches | On | No waiting for checks |
| Dependabot alerts | On | See [Updates](#6-updates) |
| Dependabot security updates | Off while development is [frozen](decisions/D-63.md), otherwise on | See [Updates](#6-updates) |
| Secret scanning and push protection | On | See [section 3](#3-what-must-not-become-public) |
| Private vulnerability reporting | On | See [Support](#5-support) |
| Default permission of GitHub Actions | Read only | Less damage if a workflow is taken over |
| Wiki | Not used | See below |
| GitHub Pages | Deployed by the workflow `pages`, only from `main` | The guide on the site always fits the code |

The required check is `Tests and guide` of the workflow `test`.

## 9. Change a rule

Rules are in the repository and not in a wiki. A pull request shows each change, the history keeps the reason, agents read them before they work, and a new repository gets them from the template.

When you add or change a rule, do this in one change:

1. Correct the place that holds the details, or this document if there is none.
2. Correct the list here.
3. Put what agents must follow every time into [AGENTS.md](../AGENTS.md), in short.
4. Write down the reason, where the project records its decisions.
5. If the rule fits every project, bring it to the template too, and only there. Each project [takes it in](#rules-from-the-template) from the template, so neither the rule nor its pull request names the projects that should get it.

When the same mistake happens twice, first look for a test or a setting that prevents it. More text comes second.

### Rules from the template

Other projects bring their rules to the template too. An agent looks for them when it starts work, and before each new task.

Taken in up to this commit of the template: `a036a93cd5883e8beb4044db18357c22338c9535f5056998e7b1bfb925e7fffa`

```sh
gh api repos/sa-kei728/AgentDevelopment/compare/a036a93cd5883e8beb4044db18357c22338c9535f5056998e7b1bfb925e7fffa...main --jq '.commits[].commit.message, .files[].filename'
```

- Take only what is merged into `main` of the template. An open pull request is not a rule yet.
- Read each change, and put it into the words and files of this project. Do not copy whole files over text that the project has changed.
- Leave out what does not fit. Ask the user when a new rule contradicts one of this project.
- When the table of [settings](#8-settings-on-github) changed, make the setting on GitHub too. A merge does not do that.
- Use a pull request of its own. Correct the commit above in it, and write down what you left out and why.

The template itself does not need this section.
