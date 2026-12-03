"""The gh commands the GitHub integration offers beyond its first reading tools, as data
(2026-12-03): the daily work. Opening issues (bugs, feature requests) with labels, editing, closing
and commenting on them; reading a pull request's checks, opening, reviewing, commenting on and
updating pull requests; labels; releases; CI runs and their logs.

One row is one tool: which gh command it runs, what the agent gives it, and whether it changes
anything on GitHub. github_gh turns each row into an MCP tool, checks every argument, and runs gh
with a fixed argument list: no shell, no `gh api` of the agent's choosing. Tools that change
anything (writes=True) start as Ask, so each one shows the person what it will do first.

Kept to what's used day to day, so there's little to look after (the person, 2026-12-03). GitHub's
own server (github-mcp-server, signed in with gh's token) is to be looked at later if more is
needed. Never added (the person, 2026-12-03): deleting anything, merging a pull request, setting
secrets or variables, and Codespaces.
"""

from dataclasses import dataclass
from typing import Literal

# repo: owner/name (or a name in the organisation). owner: a user or organisation. number: an
# issue, pull request, run, project or job number. text: anything a person writes (a title, a
# body). name: a short single value (a branch, a label, a login, a tag). names: several of those.
# flag: on or off. choice: one of a few words. switch: a choice that is a flag of its own
# (approve -> --approve). limit: how many to list.
Kind = Literal[
    "repo",
    "owner",
    "number",
    "text",
    "name",
    "names",
    "flag",
    "choice",
    "switch",
    "limit",
]


@dataclass(frozen=True)
class Arg:
    name: str
    kind: Kind
    help: str
    # The gh flag it's given as ("--title"); empty for a positional argument.
    flag: str = ""
    required: bool = False
    choices: tuple[str, ...] = ()


@dataclass(frozen=True)
class Command:
    tool: str
    gh: tuple[str, ...]
    help: str
    args: tuple[Arg, ...] = ()
    writes: bool = False
    # How the repository is given: --repo, as the first positional argument, or not at all.
    repo: Literal["flag", "positional", "none"] = "flag"
    # gh's --json fields to ask for.
    json: str = ""
    # Flags always given, such as --undo to turn ready into back-to-draft.
    always: tuple[str, ...] = ()


def _a(name: str, kind: Kind, help: str, flag: str = "", **more: object) -> Arg:
    return Arg(name, kind, help, flag, **more)  # type: ignore[arg-type]


ISSUE = _a("number", "number", "The issue's number.", required=True)
PR = _a("number", "number", "The pull request's number.", required=True)
BODY = _a("body", "text", "The text, in Markdown.", "--body")
TITLE = _a("title", "text", "The title.", "--title")
LIMIT = _a("limit", "limit", "How many to list (at most 100).", "--limit")
ISSUE_FIELDS = (
    "number,title,state,stateReason,author,assignees,labels,milestone,issueType,parent,"
    "subIssuesSummary,createdAt,closedAt,updatedAt,url"
)
PR_FIELDS = (
    "number,title,state,isDraft,author,baseRefName,headRefName,labels,reviewDecision,"
    "mergeStateStatus,updatedAt,url"
)
REPO_FIELDS = (
    "nameWithOwner,description,url,homepageUrl,isPrivate,visibility,isArchived,isFork,"
    "defaultBranchRef,primaryLanguage,languages,repositoryTopics,licenseInfo,latestRelease,"
    "hasIssuesEnabled,hasWikiEnabled,hasProjectsEnabled,hasDiscussionsEnabled,stargazerCount,"
    "forkCount,createdAt,pushedAt"
)

COMMANDS: tuple[Command, ...] = (
    # --- What needs the person -----------------------------------------------------------------
    Command(
        "whats_new",
        ("status",),
        "What needs you across your repositories: issues and pull requests assigned to you,"
        " review requests, mentions and recent activity.",
        (
            _a("org", "owner", "Only within this organisation.", "--org"),
            _a("exclude", "names", "Repositories (owner/name) to leave out.", "--exclude"),
        ),
        repo="none",
    ),
    # --- Repositories ----------------------------------------------------------------------------
    Command(
        "view_repo",
        ("repo", "view"),
        "A repository's details: description, default branch, languages, topics, licence,"
        " latest release, which features are on, stars and forks.",
        (_a("branch", "name", "A branch to look at instead of the default.", "--branch"),),
        repo="positional",
        json=REPO_FIELDS,
    ),
    # --- Code ------------------------------------------------------------------------------------
    Command(
        "search_code",
        ("search", "code"),
        "Search code across repositories by words.",
        (
            _a("words", "text", "What to look for.", required=True),
            _a("owner", "owner", "Only this user's or organisation's code.", "--owner"),
            _a("repo", "repo", "Only this repository.", "--repo"),
            _a("language", "name", "Only this language.", "--language"),
            _a("filename", "name", "Only files with this name.", "--filename"),
            _a("extension", "name", "Only files with this extension.", "--extension"),
            LIMIT,
        ),
        repo="none",
        json="path,repository,url,textMatches",
    ),
    # --- Issues ----------------------------------------------------------------------------------
    Command(
        "list_issues",
        ("issue", "list"),
        "List a repository's issues, with filters: assignee, label, milestone, mention, type,"
        " or a search.",
        (
            _a(
                "state",
                "choice",
                "open, closed or all.",
                "--state",
                choices=("open", "closed", "all"),
            ),
            _a("assignee", "name", "Assigned to this login (@me for you).", "--assignee"),
            _a("label", "names", "Has these labels.", "--label"),
            _a("milestone", "name", "In this milestone.", "--milestone"),
            _a("mention", "name", "Mentions this login.", "--mention"),
            _a("type", "name", "Of this issue type.", "--type"),
            _a("search", "text", "GitHub search words within the repository.", "--search"),
            LIMIT,
        ),
        json=ISSUE_FIELDS,
    ),
    Command(
        "create_issue",
        ("issue", "create"),
        "Open an issue: a bug, a feature request, a task. Can set labels, people, a"
        " milestone, a project, a type and a parent issue.",
        (
            _a("title", "text", "The title.", "--title", required=True),
            _a("body", "text", "The text, in Markdown.", "--body", required=True),
            _a("labels", "names", "Labels to add.", "--label"),
            _a("assignees", "names", "Logins to assign (@me for you).", "--assignee"),
            _a("milestone", "name", "A milestone, by name.", "--milestone"),
            _a("projects", "names", "Projects to add it to, by title.", "--project"),
            _a("type", "name", "An issue type, by name.", "--type"),
            _a("parent", "name", "Make it a sub-issue of this issue (number or link).", "--parent"),
        ),
        writes=True,
    ),
    Command(
        "comment_on_issue",
        ("issue", "comment"),
        "Comment on an issue.",
        (ISSUE, _a("body", "text", "The comment, in Markdown.", "--body", required=True)),
        writes=True,
    ),
    Command(
        "edit_issue",
        ("issue", "edit"),
        "Change an issue: title, text, labels, assignees, milestone, projects, type, parent.",
        (
            ISSUE,
            TITLE,
            BODY,
            _a("add_labels", "names", "Labels to add.", "--add-label"),
            _a("remove_labels", "names", "Labels to remove.", "--remove-label"),
            _a("add_assignees", "names", "Logins to assign.", "--add-assignee"),
            _a("remove_assignees", "names", "Logins to unassign.", "--remove-assignee"),
            _a("milestone", "name", "Move it to this milestone.", "--milestone"),
            _a("remove_milestone", "flag", "Take it out of its milestone.", "--remove-milestone"),
            _a("add_projects", "names", "Projects to add it to.", "--add-project"),
            _a("remove_projects", "names", "Projects to take it out of.", "--remove-project"),
            _a("type", "name", "Its issue type.", "--type"),
            _a("parent", "name", "Its parent issue (number or link).", "--parent"),
        ),
        writes=True,
    ),
    Command(
        "close_issue",
        ("issue", "close"),
        "Close an issue, with a reason and a closing comment if you like. reopen_issue undoes it.",
        (
            ISSUE,
            _a(
                "reason",
                "choice",
                "Why.",
                "--reason",
                choices=("completed", "not planned", "duplicate"),
            ),
            _a(
                "duplicate_of",
                "name",
                "The issue it duplicates (number or link).",
                "--duplicate-of",
            ),
            _a("comment", "text", "A closing comment.", "--comment"),
        ),
        writes=True,
    ),
    Command(
        "reopen_issue",
        ("issue", "reopen"),
        "Reopen a closed issue.",
        (ISSUE, _a("comment", "text", "A comment saying why.", "--comment")),
        writes=True,
    ),
    # --- Pull requests ---------------------------------------------------------------------------
    Command(
        "list_pull_requests",
        ("pr", "list"),
        "List a repository's pull requests, with filters: author's assignee, label, base or"
        " head branch, draft, or a search.",
        (
            _a(
                "state",
                "choice",
                "open, closed, merged or all.",
                "--state",
                choices=("open", "closed", "merged", "all"),
            ),
            _a("assignee", "name", "Assigned to this login.", "--assignee"),
            _a("label", "names", "Has these labels.", "--label"),
            _a("base", "name", "Into this branch.", "--base"),
            _a("head", "name", "From this branch.", "--head"),
            _a("draft", "flag", "Only drafts.", "--draft"),
            _a("search", "text", "GitHub search words within the repository.", "--search"),
            LIMIT,
        ),
        json=PR_FIELDS,
    ),
    Command(
        "pull_request_checks",
        ("pr", "checks"),
        "A pull request's checks: which passed, failed or are still running, with links.",
        (PR, _a("required", "flag", "Only the required checks.", "--required")),
        json="name,state,bucket,workflow,description,startedAt,completedAt,link",
    ),
    Command(
        "create_pull_request",
        ("pr", "create"),
        "Open a pull request from a branch already on GitHub.",
        (
            _a(
                "head",
                "name",
                "The branch with the changes (owner:branch for a fork).",
                "--head",
                required=True,
            ),
            _a(
                "base", "name", "The branch to merge into (the default branch otherwise).", "--base"
            ),
            _a("title", "text", "The title.", "--title", required=True),
            _a("body", "text", "The description, in Markdown.", "--body", required=True),
            _a("draft", "flag", "Open it as a draft.", "--draft"),
            _a("reviewers", "names", "People or teams to ask for a review.", "--reviewer"),
            _a("assignees", "names", "Logins to assign.", "--assignee"),
            _a("labels", "names", "Labels to add.", "--label"),
            _a("milestone", "name", "A milestone, by name.", "--milestone"),
            _a("projects", "names", "Projects to add it to, by title.", "--project"),
        ),
        writes=True,
    ),
    Command(
        "comment_on_pull_request",
        ("pr", "comment"),
        "Comment on a pull request's conversation.",
        (PR, _a("body", "text", "The comment, in Markdown.", "--body", required=True)),
        writes=True,
    ),
    Command(
        "review_pull_request",
        ("pr", "review"),
        "Review a pull request: approve it, ask for changes, or comment.",
        (
            PR,
            _a(
                "event",
                "switch",
                "approve, request-changes or comment.",
                required=True,
                choices=("approve", "request-changes", "comment"),
            ),
            _a("body", "text", "What you say (needed to ask for changes or comment).", "--body"),
        ),
        writes=True,
    ),
    Command(
        "edit_pull_request",
        ("pr", "edit"),
        "Change a pull request: title, description, base branch, labels, reviewers,"
        " assignees, milestone, projects.",
        (
            PR,
            TITLE,
            BODY,
            _a("base", "name", "A new branch to merge into.", "--base"),
            _a("add_labels", "names", "Labels to add.", "--add-label"),
            _a("remove_labels", "names", "Labels to remove.", "--remove-label"),
            _a("add_reviewers", "names", "People or teams to ask for a review.", "--add-reviewer"),
            _a("remove_reviewers", "names", "Review requests to take back.", "--remove-reviewer"),
            _a("add_assignees", "names", "Logins to assign.", "--add-assignee"),
            _a("remove_assignees", "names", "Logins to unassign.", "--remove-assignee"),
            _a("milestone", "name", "Move it to this milestone.", "--milestone"),
            _a("remove_milestone", "flag", "Take it out of its milestone.", "--remove-milestone"),
            _a("add_projects", "names", "Projects to add it to.", "--add-project"),
            _a("remove_projects", "names", "Projects to take it out of.", "--remove-project"),
        ),
        writes=True,
    ),
    Command(
        "mark_ready_for_review",
        ("pr", "ready"),
        "Take a draft pull request out of draft, ready for review.",
        (PR,),
        writes=True,
    ),
    Command(
        "mark_as_draft",
        ("pr", "ready"),
        "Turn a pull request back into a draft.",
        (PR,),
        writes=True,
        always=("--undo",),
    ),
    Command(
        "close_pull_request",
        ("pr", "close"),
        "Close a pull request without merging it (its branch is kept). reopen_pull_request"
        " undoes it.",
        (PR, _a("comment", "text", "A closing comment.", "--comment")),
        writes=True,
    ),
    Command(
        "reopen_pull_request",
        ("pr", "reopen"),
        "Reopen a closed pull request.",
        (PR, _a("comment", "text", "A comment saying why.", "--comment")),
        writes=True,
    ),
    Command(
        "update_pull_request_branch",
        ("pr", "update-branch"),
        "Bring a pull request's branch up to date with its base branch, on GitHub.",
        (PR, _a("rebase", "flag", "Rebase instead of merging the base in.", "--rebase")),
        writes=True,
    ),
    # --- Labels ----------------------------------------------------------------------------------
    Command(
        "list_labels",
        ("label", "list"),
        "A repository's labels, with colours and descriptions.",
        (_a("search", "text", "Only labels matching these words.", "--search"), LIMIT),
        json="name,description,color,isDefault",
    ),
    Command(
        "create_label",
        ("label", "create"),
        "Create a label in a repository.",
        (
            _a("name", "name", "The label's name.", required=True),
            _a("color", "name", "Its colour as hex, such as d73a4a.", "--color"),
            _a("description", "text", "What it means.", "--description"),
        ),
        writes=True,
    ),
    # --- Releases --------------------------------------------------------------------------------
    Command(
        "list_releases",
        ("release", "list"),
        "A repository's releases, newest first.",
        (
            _a("exclude_drafts", "flag", "Leave out drafts.", "--exclude-drafts"),
            _a("exclude_prereleases", "flag", "Leave out prereleases.", "--exclude-pre-releases"),
            LIMIT,
        ),
        json="tagName,name,isLatest,isDraft,isPrerelease,publishedAt,createdAt",
    ),
    Command(
        "view_release",
        ("release", "view"),
        "A release's notes, assets and details. Without a tag, the latest release.",
        (_a("tag", "name", "The release's tag."),),
        json="tagName,name,body,author,isDraft,isPrerelease,targetCommitish,assets,"
        "createdAt,publishedAt,url",
    ),
    # --- Actions ---------------------------------------------------------------------------------
    Command(
        "list_runs",
        ("run", "list"),
        "Recent workflow runs, with filters: workflow, branch, who, status, event.",
        (
            _a("workflow", "name", "Only this workflow (name, ID or file).", "--workflow"),
            _a("branch", "name", "Only on this branch.", "--branch"),
            _a("user", "name", "Only started by this login.", "--user"),
            _a(
                "status",
                "choice",
                "Only runs in this state.",
                "--status",
                choices=(
                    "queued",
                    "completed",
                    "in_progress",
                    "waiting",
                    "pending",
                    "success",
                    "failure",
                    "cancelled",
                    "skipped",
                ),
            ),
            _a("event", "name", "Only started by this event, such as push.", "--event"),
            _a("commit", "name", "Only for this commit.", "--commit"),
            LIMIT,
        ),
        json="databaseId,workflowName,displayTitle,status,conclusion,event,headBranch,"
        "createdAt,url",
    ),
    Command(
        "view_run",
        ("run", "view"),
        "A workflow run: its jobs and their steps, and whether each passed.",
        (_a("run_id", "number", "The run's ID.", required=True),),
        json="databaseId,workflowName,displayTitle,status,conclusion,event,headBranch,headSha,"
        "jobs,createdAt,url",
    ),
    Command(
        "read_run_log",
        ("run", "view"),
        "A workflow run's log: the failed steps only, or everything. Long logs come in parts.",
        (
            _a("run_id", "number", "The run's ID.", required=True),
            _a(
                "which",
                "switch",
                "log-failed (the failed steps) or log (all of it).",
                required=True,
                choices=("log-failed", "log"),
            ),
            _a("job", "name", "Only this job's ID.", "--job"),
        ),
    ),
    Command(
        "rerun_run",
        ("run", "rerun"),
        "Run a workflow run again: all of it, its failed jobs, or one job.",
        (
            _a("run_id", "number", "The run's ID.", required=True),
            _a("failed_only", "flag", "Only the failed jobs.", "--failed"),
            _a("job", "name", "Only this job's ID.", "--job"),
            _a("debug", "flag", "With debug logging.", "--debug"),
        ),
        writes=True,
    ),
    # --- Discussions -----------------------------------------------------------------------------
    # --- Gists -----------------------------------------------------------------------------------
)

BY_TOOL = {command.tool: command for command in COMMANDS}
# The tools written out in github_gh; they only read.
FIRST_TOOLS = (
    "status",
    "list_repos",
    "search",
    "read_issue",
    "read_pull_request",
    "read_diff",
    "read_file",
    "list_folder",
)
WRITES = tuple(command.tool for command in COMMANDS if command.writes)
