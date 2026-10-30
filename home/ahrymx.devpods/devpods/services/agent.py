"""The agent session: starting one, and reading what it left behind.

`core/agent.py` is what the agent environment *is*; this is what devpods *does*
about it. Three acts and a seam:

* **`ensure_environment`** makes the reserved environment, through
  `DiscoveryService` like every other write, so one answer to "how does an
  environment get made" covers devpods' own.
* **`prepare`** writes the brief into the drop and makes the directories the
  session is allowed to write into. The drop is `<AGENT_ENV_NAME>/out/`, inside
  the agent environment's own directory beside its `workspaces/`, and these
  writes never touch a recipe or a `devpods.toml` -- the same kind of write as
  a persistent home's seed, which is why they need no `DiscoveryService`.
* **`apply`** takes a revision the other way -- through `applied_recipe`, a
  backup, and `write_recipe`. So a session proposes and a person applies, which
  is the whole shape of the feature.

Beside the contract, the drop is also a folder of files a person can browse:
`files` lists all of it, `make_file` starts a new one, and `trash_file` takes
one away recoverably. Those are the Dropped files table's three acts.

`run_session` is the seam, and it is a module-level function for the same
reason `editor.run_editor` is: `tests/conftest.py` patches it autouse, and it
has to be *patched* rather than merely avoided, because suspending is not
supported under the headless driver -- a test that reached it would get
`SuspendNotSupported` if it was lucky and a real `podman run` under the test
runner if it was not. `check.sh` checks that the patch is still there.

Every read answers `(value, reason)` or a model, never an exception, and the
refusals are resolved as **named reasons before they are acts**, the way
`editor_command` does it: a page with no agent image draws a button that says
so rather than one that fails when pressed.
"""

from __future__ import annotations

import logging
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Any

from devpods.core.agent import (
    AGENT_ENV_NAME,
    BRIEF_NAME,
    CLAUDE_DIR,
    DROP_RECIPE,
    AgentReadiness,
    Drop,
    DropFile,
    SessionBrief,
    agent_recipe,
    agent_spec,
    applied_recipe,
    brief_text,
    drop_dir,
)
from devpods.core.models import Environment, Outcome
from devpods.core.naming import image_name, workspace_dirname
from devpods.core.paths import drop_root
from devpods.core.plan import build_argv, session_argv
from devpods.services.discovery import DiscoveryService
from devpods.services.engine import PodmanService
from devpods.services.trash import trash

logger = logging.getLogger(__name__)


def run_session(app: Any, argv: list[str]) -> Outcome:
    """Suspend the interface and hand the terminal to the container.

    THE SEAM. Patched autouse by the suite; see the module docstring.

    A non-zero exit is **reported and not treated as nothing having happened**,
    which is `run_editor`'s own reasoning: the file may well have been written
    before the exit went bad, and a drop that is on disk should be offered
    whatever the container's last word was.
    """
    try:
        with app.suspend():
            completed = subprocess.run(argv, check=False)
    except Exception as error:  # a driver that cannot suspend, an argv that will not run
        logger.exception("could not run the agent session")
        return Outcome(ok=False, message=f"the session could not be started: {error}")
    if completed.returncode != 0:
        return Outcome(
            ok=False,
            message=f"the session exited {completed.returncode}; the drop was read anyway.",
        )
    return Outcome(ok=True, message="the session ended; the drop was read.")


class AgentService:
    """The reserved environment, the drop, and the session between them."""

    def __init__(
        self,
        engine: PodmanService | None = None,
        discovery: DiscoveryService | None = None,
        base: Path | None = None,
    ) -> None:
        # Argument order is `StatsService`'s, so the app's service registry
        # reads the same for both.
        self.engine = engine or PodmanService()
        self.discovery = discovery or DiscoveryService()
        self._base = base

    # -- where things are ----------------------------------------------------

    @property
    def base(self) -> Path:
        """The drop root, `<root>/<AGENT_ENV_NAME>/out`, beside its `workspaces/`.

        An argument only so the suite can put it in a tmp dir.
        """
        if self._base is not None:
            return self._base
        return drop_root(self.discovery.root / AGENT_ENV_NAME)

    def image(self) -> str:
        return image_name(AGENT_ENV_NAME)

    def environment(self) -> Environment | None:
        return self.discovery.resolve(AGENT_ENV_NAME)

    # -- reads ---------------------------------------------------------------

    def readiness(self) -> AgentReadiness:
        """How far this is from being able to run a session, and what is in the way.

        In the order the person has to fix them: podman, then the environment,
        then the image. Each reason is the next thing to do rather than a
        description of the state, because it is drawn next to the button that
        does it.
        """
        image = self.image()
        if not self.engine.available:
            return AgentReadiness(
                image=image, reason=self.engine.unavailable_reason or "podman is not available"
            )
        environment = self.environment()
        if environment is None:
            return AgentReadiness(
                image=image,
                reason=f"There is no {AGENT_ENV_NAME} environment yet; Create makes it.",
            )
        if not self.engine.image_exists(image):
            return AgentReadiness(
                has_env=True,
                image=image,
                reason=f"{image} is not built yet; build it before a session.",
            )
        return AgentReadiness(has_env=True, has_image=True, image=image)

    def build_argv(self) -> tuple[list[str] | None, str | None]:
        """`podman build` for the agent environment, or why there is none.

        **The recipe is written first whenever it differs from `agent_recipe`.**
        devpods owns the whole file, so a difference is an older tail or a hand
        edit, and either way the build that follows must be of devpods' recipe.
        That is what lets an existing environment pick up a newer tail without
        being removed and created again.
        """
        environment = self.environment()
        if environment is None:
            return None, f"There is no {AGENT_ENV_NAME} environment yet; Create makes it."
        if environment.containerfile is None:  # pragma: no cover -- discovery needs one
            return None, f"{environment.name} has no recipe to build."
        wanted = agent_recipe(environment.spec)
        if self.discovery.recipe_text(environment) != wanted:
            outcome = self.discovery.write_recipe(environment, wanted)
            if not outcome.ok:
                return None, outcome.message
        return build_argv(self.image(), environment.containerfile, environment.path), None

    def session_command(
        self, brief: SessionBrief, alias: str = ""
    ) -> tuple[list[str], str | None]:
        """The argv for a session, or the reason there is not one.

        The refusal is resolved here, before anything is written and before the
        interface is suspended, because a refusal discovered after the drop has
        been prepared is one the person reads with a directory already made for
        it.
        """
        ready = self.readiness()
        if ready.reason is not None:
            return [], ready.reason
        environment = self.environment()
        if environment is None:  # pragma: no cover -- readiness already answered
            return [], f"There is no {AGENT_ENV_NAME} environment yet; Create makes it."
        if not brief.target.strip():
            return [], "A session is about one environment; name it first."
        return (
            session_argv(
                ready.image,
                root=self.discovery.root,
                out_dir=self.base,
                container_user=environment.spec.container_user or "dev",
                stamp=datetime.now().strftime("%Y%m%d-%H%M%S"),
                alias=alias,
            ),
            None,
        )

    def drops(self) -> list[Drop]:
        """Every revision in the drop, newest directory name last.

        One level down, and only `<name>/Containerfile`: the contract is one
        filename in one place, so the brief beside them and anything else a
        session felt like leaving are not revisions and are not read. A
        directory whose name is not an environment here is **shown and not
        applied** -- the name is the agent's only way of saying who a revision
        is for, and a typo in it must not land somewhere.
        """
        base = self.base
        if not base.is_dir():
            return []
        found: list[Drop] = []
        try:
            children = sorted(base.iterdir(), key=lambda p: p.name.lower())
        except OSError as error:
            logger.warning("could not read the drop at %s: %s", base, error)
            return []
        for child in children:
            if not child.is_dir():
                continue
            recipe = child / DROP_RECIPE
            if not recipe.is_file():
                continue
            try:
                text = recipe.read_text(encoding="utf-8")
            except OSError as error:
                found.append(
                    Drop(
                        dev_env=child.name,
                        path=recipe,
                        reason=f"could not be read: {error}",
                    )
                )
                continue
            environment = self.discovery.resolve(child.name)
            reason: str | None
            if environment is None:
                reason = "there is no environment of that name here"
            elif environment.reserved:
                reason = "devpods writes this recipe itself; change its answers instead"
            else:
                _, reason = applied_recipe(text, environment.spec)
            found.append(
                Drop(
                    dev_env=child.name,
                    path=recipe,
                    text=text,
                    lines=len(text.splitlines()),
                    known=environment is not None,
                    reason=reason,
                )
            )
        return found

    def drop_for(self, dev_env: str) -> Drop | None:
        """One environment's revision, by the name its directory carries."""
        for drop in self.drops():
            if drop.dev_env == dev_env:
                return drop
        norm = workspace_dirname(dev_env)
        for drop in self.drops():
            if workspace_dirname(drop.dev_env) == norm or drop.dev_env.lower() == dev_env.lower():
                return drop
        return None

    def files(self) -> list[DropFile]:
        """Every file in the drop, at any depth, sorted by path.

        The Dropped files table. A link that leads out of the drop is skipped:
        Edit and Trash act on what a row names, and a row must not name
        something outside the one directory sessions are given.
        """
        base = self.base
        if not base.is_dir():
            return []
        revisions = {drop.path: drop for drop in self.drops()}
        try:
            resolved_base = base.resolve()
            found = []
            for path in base.rglob("*"):
                if not path.is_file():
                    continue
                if not path.resolve().is_relative_to(resolved_base):
                    continue
                found.append(path)
        except OSError as error:
            logger.warning("could not read the drop at %s: %s", base, error)
            return []
        rows: list[DropFile] = []
        for path in found:
            rel = path.relative_to(base).as_posix()
            try:
                stat = path.stat()
            except OSError:
                continue
            drop = revisions.get(path)
            kind = "recipe" if drop is not None else "brief" if rel == BRIEF_NAME else "file"
            rows.append(
                DropFile(
                    rel=rel,
                    path=path,
                    size=stat.st_size,
                    modified=stat.st_mtime,
                    kind=kind,
                    drop=drop,
                )
            )
        rows.sort(key=lambda row: row.rel.lower())
        return rows

    # -- acts ----------------------------------------------------------------

    def ensure_environment(self) -> tuple[Outcome, Environment | None]:
        """Make the reserved environment if it is not there. Idempotent.

        Through `DiscoveryService`, not by writing the two files here: the roots
        are the one thing this feature promises not to write to behind that
        service's back, and devpods' own environment is not an exception to a
        rule about who writes environments.
        """
        existing = self.environment()
        if existing is not None:
            return Outcome(ok=True, message=f"{AGENT_ENV_NAME} is already here"), existing
        spec = agent_spec()
        return self.discovery.set_up_environment(
            AGENT_ENV_NAME, spec, recipe=agent_recipe(spec)
        )

    def prepare(self, brief: SessionBrief) -> Outcome:
        """Write the brief, and make the directories a session may write into.

        Three things and no more: the drop root, an empty directory for the one
        environment this session is about, and `~/.claude` so the sign-in has
        somewhere to land. The brief is overwritten every time -- devpods owns
        that filename, and a brief left over from the last session is a session
        told to work on the wrong thing.
        """
        base = self.base
        try:
            drop_dir(base, brief.target).mkdir(parents=True, exist_ok=True)
            (base / BRIEF_NAME).write_text(brief_text(brief), encoding="utf-8")
        except OSError as error:
            return Outcome(
                ok=False, message=f"could not prepare the drop at {base}", detail=str(error)
            )
        # Made rather than mounted-if-present: the mount is unconditional
        # (see `plan.session_mounts`), and podman would otherwise create the
        # source itself, owned by whatever the rootless mapping says.
        try:
            (Path.home() / CLAUDE_DIR).mkdir(parents=True, exist_ok=True)
        except OSError as error:
            # Not a failure of the session: it will run, and a sign-in inside
            # it simply will not be kept.
            logger.warning("could not make ~/%s: %s", CLAUDE_DIR, error)
        return Outcome(ok=True, message=f"the session will write to {base}")

    def start(
        self, app: Any, brief: SessionBrief, alias: str = ""
    ) -> tuple[Outcome, list[Drop]]:
        """Resolve, prepare, hand over the terminal, and read the drop back.

        The one caller of the seam. The drop is read whatever the session's exit
        code was, for the reason `run_session` gives.
        """
        argv, reason = self.session_command(brief, alias=alias)
        if reason is not None:
            return Outcome(ok=False, message=reason), self.drops()
        prepared = self.prepare(brief)
        if not prepared.ok:
            return prepared, self.drops()
        outcome = run_session(app, argv)
        return outcome, self.drops()

    def apply(self, env: Environment, drop: Drop) -> Outcome:
        """Put a revision on disk: re-rendered, after a backup.

        `applied_recipe` then `backup_recipe` then `write_recipe`, in that
        order, so the renderer is the only one and the writer is the only one.
        **The drop file is kept**: it is the only copy of what the session said,
        and applying it twice does nothing a third time.
        """
        text, reason = applied_recipe(drop.text, env.spec)
        if reason is not None:
            return Outcome(ok=False, message=f"{drop.dev_env}: {reason}")
        backup = self.discovery.backup_recipe(env)
        outcome = self.discovery.write_recipe(env, text)
        if not outcome.ok or backup is None:
            return outcome
        return Outcome(
            ok=True,
            message=f"{outcome.message}; previous file kept as {backup.name}",
            detail=outcome.detail,
        )

    def make_file(self, rel: str) -> tuple[Outcome, Path | None]:
        """Make an empty file at `rel` inside the drop, or say why not.

        Each refusal is its own sentence, because the person typed the path and
        the reason is what they correct.
        """
        rel = rel.strip()
        if not rel:
            return Outcome(ok=False, message="Name the file first"), None
        candidate = Path(rel)
        if candidate.is_absolute():
            return Outcome(ok=False, message="The path is relative to the drop, not /"), None
        if ".." in candidate.parts:
            return Outcome(ok=False, message="The path cannot leave the drop (..)"), None
        base = self.base
        target = base / candidate
        try:
            base.mkdir(parents=True, exist_ok=True)
            if not target.resolve().is_relative_to(base.resolve()):
                return Outcome(ok=False, message="The path leads out of the drop"), None
            if target.exists() or target.is_symlink():
                return Outcome(ok=False, message=f"{rel} is already in the drop"), None
            target.parent.mkdir(parents=True, exist_ok=True)
            target.touch(exist_ok=False)
        except OSError as error:
            return (
                Outcome(ok=False, message=f"could not make {rel}", detail=str(error)),
                None,
            )
        return Outcome(ok=True, message=f"made {rel} in the drop"), target

    def trash_file(self, row: DropFile) -> Outcome:
        """Move one file of the drop to the desktop trash.

        Only a file inside the drop: `files()` never yields anything else, and
        this is the act that would make a wrong row cost something.
        """
        try:
            inside = row.path.resolve().is_relative_to(self.base.resolve())
        except OSError:
            inside = False
        if not inside or row.path.resolve() == self.base.resolve():
            return Outcome(ok=False, message=f"{row.rel} is not a file in the drop")
        return trash(row.path)
