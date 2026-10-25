"""What is on disk: the environments under the root, and their workspaces.

The convention is the bash devpods': an environment is a directory holding a
`Containerfile` or a `Dockerfile`, and its workspaces are the directories under
`workspaces/`. A directory with neither recipe is not an environment -- that is
what keeps a stray `notes/` folder out of the list.

Reading is deferred: `LazyState` means building this service costs nothing, and
`forget_state` before a view rebuilds is what makes a workspace you created in
another terminal show up when you come back to the page.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from pydantic import BaseModel, Field

from devpods.core.agent import is_agent_env
from devpods.core.config import read_spec, spec_to_toml
from devpods.core.containerfile import new_file
from devpods.core.models import Environment, EnvironmentSpec, Outcome
from devpods.core.naming import workspace_dirname
from devpods.core.paths import (
    CONFIG_NAME,
    HOME_DIR,
    LEGACY_CONFIG_NAME,
    WORKSPACES_DIR,
    containerfile_in,
    home_dir,
)
from devpods.core.settings import resolve_root
from devpods.services.lazy import LazyState, forget_state


class DiscoveryState(BaseModel):
    root: Path = Path()
    environments: list[Environment] = Field(default_factory=list)
    unavailable_reason: str | None = None


class DiscoveryService:
    """The environments under one root."""

    _state = LazyState()

    def __init__(self, root: Path | None = None) -> None:
        self._root = root
        self._state = DiscoveryState(root=root or Path())

    @property
    def root(self) -> Path:
        return self._root if self._root is not None else resolve_root()

    def _load_state(self) -> None:
        root = self.root
        environments, reason = self._read_environments(root)
        self._state = DiscoveryState(
            root=root, environments=environments, unavailable_reason=reason
        )

    # -- the probe -----------------------------------------------------------

    def _read_environments(self, root: Path) -> tuple[list[Environment], str | None]:
        if not root.exists():
            return [], f"{root} does not exist yet"
        if not root.is_dir():
            return [], f"{root} is not a directory"

        found: list[Environment] = []
        try:
            children = sorted(root.iterdir(), key=lambda p: p.name.lower())
        except OSError as error:
            return [], f"{root} could not be read: {error}"

        for child in children:
            if not child.is_dir():
                continue
            recipe = containerfile_in(child)
            if recipe is None:
                continue
            spec, source = read_spec(child)
            found.append(
                Environment(
                    name=child.name,
                    path=child,
                    containerfile=recipe,
                    spec=spec,
                    has_toml=source == "toml",
                    has_legacy_conf=(child / LEGACY_CONFIG_NAME).is_file(),
                    workspaces=self._read_workspaces(child),
                    reserved=is_agent_env(child.name),
                )
            )

        if not found:
            return [], (
                f"no environments in {root}: one is a directory holding a "
                "Containerfile or a Dockerfile"
            )
        return found, None

    @staticmethod
    def _read_workspaces(env_dir: Path) -> list[str]:
        ws_dir = env_dir / WORKSPACES_DIR
        if not ws_dir.is_dir():
            return []
        try:
            return sorted(
                (p.name for p in ws_dir.iterdir() if p.is_dir()), key=str.lower
            )
        except OSError:
            return []

    # -- reads ---------------------------------------------------------------

    def get_state(self) -> DiscoveryState:
        return self._state

    def environments(self) -> list[Environment]:
        return list(self._state.environments)

    def resolve(self, name: str) -> Environment | None:
        """An environment by name, falling back to a case-insensitive match.

        The bash devpods did the same, and for the same reason: the name is
        typed, the directory may be `TUI-dev`, and refusing it would be a
        refusal the user cannot see the cause of.
        """
        for env in self._state.environments:
            if env.name == name:
                return env
        lowered = name.lower()
        for env in self._state.environments:
            if env.name.lower() == lowered:
                return env
        return None

    def workspace_path(self, env: Environment, workspace: str) -> Path:
        """Where a workspace lives, by the name the listing gave for it.

        The name is NOT sanitised here, and that is the whole point.
        `_read_workspaces` reads real directory names, so a workspace called
        `my project` is a directory called `my project`; passing it through
        `workspace_dirname` would return a path to `my_project`, which does not
        exist. `podman run -v` then *creates* a missing source directory, so the
        launch would succeed into an empty `/workspace` and the person's files
        would appear to be gone.

        Sanitising belongs to `create_workspace`, which is choosing a name
        rather than repeating one. The container name is sanitised separately
        and must be: `devpod-env-a-my_project` is a legal container name and
        `devpod-env-a-my project` is not.
        """
        return env.path / WORKSPACES_DIR / workspace

    def home_entries(self, env: Environment) -> tuple[int, bool]:
        """How many entries are in `<env>/home`, and whether it is there at all.

        A count rather than a listing because that is all the page says, and
        dotfiles are counted: a seeded home is `.bashrc` and `.profile` and
        nothing else, so a count that skipped them would read as empty.

        Not a `(value, reason)` read, because there is no failure to name --
        a directory that is not there is not an error, it is the state before
        the first seed, and the page says a different sentence for it. An
        unreadable directory counts as zero entries and still says it exists,
        which is the honest answer to "what is in it": nothing devpods can see.
        """
        target = home_dir(env.path)
        if not target.is_dir():
            return 0, False
        try:
            return len(list(target.iterdir())), True
        except OSError:
            return 0, True

    def home_files(self, env: Environment) -> int:
        """How many entries in `<env>/home` a seed could write over.

        Every entry except an empty directory, and that exception is not a
        nicety. The OCI runtime creates a missing bind **destination** before
        it mounts it, and the credential mounts' destinations are inside this
        directory -- so the first launch of an environment with a persistent
        home leaves `.claude/` and `.gemini/` here, empty, as mountpoints,
        and `--rm` does not take them away again. Counting those would refuse
        the seed on a home that holds nothing, after exactly one launch, which
        is the first thing anybody does after turning the home on.

        An empty directory also has nothing to lose: `cp -a src/. dest/`
        merges into one without touching it. So this is the question the seed
        asks, and `home_entries` above stays the question the card displays --
        a count that quietly skipped entries would read as wrong to anyone
        who had just looked in the directory.
        """
        target = home_dir(env.path)
        if not target.is_dir():
            return 0
        try:
            entries = list(target.iterdir())
        except OSError:
            return 0
        count = 0
        for entry in entries:
            try:
                if entry.is_dir() and not any(entry.iterdir()):
                    continue
            except OSError:
                # Unreadable: it is something, and the seed has no business
                # copying into a directory it cannot see the inside of.
                pass
            count += 1
        return count

    def recipe_text(self, env: Environment) -> str:
        """The environment's Containerfile, verbatim. Empty when there is none.

        Read on demand rather than carried on `Environment`: this is the one
        thing on the page that the person may be editing in another window, and
        a copy taken when the root was walked would be the version from before
        they saved.
        """
        if env.containerfile is None:
            return ""
        try:
            return env.containerfile.read_text(encoding="utf-8")
        except OSError:
            return ""

    # -- acts ----------------------------------------------------------------

    def backup_recipe(self, env: Environment) -> Path | None:
        """Copy the Containerfile to `Containerfile.bak.<stamp>`.

        The repo's installers do this before overwriting anything, with the same
        suffix, and for the same reason: the first write devpods makes to a file
        somebody else wrote has to be undoable without devpods.
        """
        if env.containerfile is None or not env.containerfile.is_file():
            return None
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        target = env.containerfile.with_name(f"{env.containerfile.name}.bak.{stamp}")
        try:
            target.write_text(env.containerfile.read_text(encoding="utf-8"), encoding="utf-8")
        except OSError:
            return None
        return target

    def write_recipe(self, env: Environment, text: str) -> Outcome:
        """Write the Containerfile. The only writer of an existing one.

        Writes `Containerfile` by the name the environment already uses, so an
        environment built from a `Dockerfile` does not silently acquire a second
        recipe that podman would prefer.
        """
        target = env.containerfile or (env.path / "Containerfile")
        body = text if text.endswith("\n") else f"{text}\n"
        try:
            target.write_text(body, encoding="utf-8")
        except OSError as error:
            return Outcome(
                ok=False, message=f"could not write {target.name}", detail=str(error)
            )
        return Outcome(ok=True, message=f"wrote {target.name}", detail=str(target))

    def create_workspace(self, env: Environment, name: str) -> Outcome:
        """Make a workspace directory. The one place devpods creates one."""
        clean = workspace_dirname(name)
        if not clean or clean.strip("._-") == "":
            return Outcome(
                ok=False,
                message="that is not a usable workspace name",
                detail="a name needs at least one letter or digit",
            )
        target = env.path / WORKSPACES_DIR / clean
        if target.is_dir():
            return Outcome(ok=False, message=f"{clean} already exists")
        try:
            target.mkdir(parents=True)
        except OSError as error:
            return Outcome(ok=False, message=f"could not create {clean}", detail=str(error))
        return Outcome(ok=True, message=f"created {clean}", detail=str(target))

    def create_home(self, env: Environment) -> Outcome:
        """Make `<env>/home`, the directory an environment's container home is.

        Here rather than in the Mounts page or the engine because this service
        is the only thing that writes under the root, and idempotent because
        both its callers may find it already there: the toggle that turns
        `persist_home` on, and the seed, which needs somewhere to copy into
        and may be the first to ask.

        Making it is NOT what turns the home on -- `persist_home` in
        `devpods.toml` is, and it is the only answer. A directory somebody
        created by hand changes nothing until the key is set, which is the
        difference between this and `workspaces/`, where the directory IS the
        definition.
        """
        target = home_dir(env.path)
        if target.is_dir():
            return Outcome(ok=True, message=f"{HOME_DIR}/ is already there", detail=str(target))
        try:
            target.mkdir(parents=True)
        except OSError as error:
            return Outcome(
                ok=False, message=f"could not create {HOME_DIR}/", detail=str(error)
            )
        return Outcome(ok=True, message=f"created {HOME_DIR}/", detail=str(target))

    def create_environment(self, name: str, recipe: str, spec_toml: str) -> Outcome:
        """Make an environment directory with a recipe and a config beside it.

        Both files are written here rather than by the Containerfile view,
        because an environment that exists without a recipe is not an
        environment -- discovery would not list it, and the page you were sent
        to would be empty.
        """
        clean = workspace_dirname(name)
        if not clean:
            return Outcome(ok=False, message="that is not a usable environment name")
        target = self.root / clean
        if target.exists():
            return Outcome(ok=False, message=f"{clean} already exists")
        try:
            (target / WORKSPACES_DIR).mkdir(parents=True)
            (target / "Containerfile").write_text(recipe, encoding="utf-8")
            (target / CONFIG_NAME).write_text(spec_toml, encoding="utf-8")
        except OSError as error:
            return Outcome(ok=False, message=f"could not create {clean}", detail=str(error))
        return Outcome(ok=True, message=f"created {clean}", detail=str(target))

    def set_up_environment(
        self,
        name: str,
        spec: EnvironmentSpec,
        workspace: str = "",
        *,
        recipe: str | None = None,
    ) -> tuple[Outcome, Environment | None]:
        """Everything it takes for a new environment to be ready to build.

        The whole sequence in one place because it has several doors -- the
        Containerfile page, the empty state of three other pages, a key
        binding -- and a door that did half of it would leave a directory that
        discovery lists but no page can act on.

        Returns the outcome to show AND the environment it made, because the
        caller has to select it and land on it, and the directory is not
        necessarily named what was typed: `workspace_dirname` decides that, and
        re-deriving it at the call site would be a second copy of the rule.

        **A first workspace that could not be made is not a failure of this.**
        The environment is there and it builds, and the Launch page creates
        workspaces as its day job -- so the reason is carried in `detail` and
        the outcome stays ok. Failing here would send the reader looking for an
        environment that exists.

        **`recipe` is for a recipe somebody else wrote.** Left out, the file is
        rendered from `spec` as it always was. Passed, it is written verbatim,
        which is how an agent session's revision and devpods' own agent recipe
        both get here -- and the caller owns making it safe first:
        `core.agent.applied_recipe` is what puts a session's text through
        `rerendered`, so devpods' block is the one that ships.
        """
        text = new_file(spec) if recipe is None else recipe
        if not text.strip():
            # Caught here rather than written: an empty Containerfile makes a
            # directory discovery lists and no page can build.
            return Outcome(ok=False, message="that recipe has nothing in it"), None
        created = self.create_environment(name, text, spec_to_toml(spec))
        if not created.ok:
            return created, None

        # The vault changed under a state that was read before it did, so
        # `resolve` would answer from the list as it was.
        forget_state(self)
        environment = self.resolve(workspace_dirname(name))
        if environment is None:
            return (
                Outcome(
                    ok=False,
                    message=f"wrote {name}, but it does not read back as an environment",
                    detail=created.detail,
                ),
                None,
            )

        wanted = workspace.strip()
        if not wanted:
            return created, environment

        made = self.create_workspace(environment, wanted)
        if not made.ok:
            return (
                Outcome(ok=True, message=created.message, detail=f"no first workspace: {made.message}"),
                environment,
            )

        # Read again: the environment handed back has to carry the workspace,
        # because the page it lands on fills a table from exactly that list.
        forget_state(self)
        return (
            Outcome(
                ok=True,
                message=created.message,
                detail=f"holding one workspace, {Path(made.detail).name if made.detail else wanted}",
            ),
            self.resolve(environment.name) or environment,
        )
