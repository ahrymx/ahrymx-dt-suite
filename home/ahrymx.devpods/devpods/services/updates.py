"""The three update questions, and deliberately not a fourth.

An environment goes out of date in three ways, and they are three different
questions with three different answers:

* **The base image moved on.** `debian:trixie-slim` is a tag, and a tag points
  at whatever the registry last pushed to it. `freshness` compares the digest
  the registry serves now against the digest of the copy on this disk.
* **The environment image is older than its base.** The answer is a rebuild
  with `--pull=newer`, which is `rebuild_argv` -- the argv only, because the
  running of it belongs to the page that owns the log pane it streams into.
* **A container is on an image its tag has left behind.** A `podman run` pins
  the image *id* it started from, so a container that was running while the
  image was rebuilt keeps the old filesystem however many times the tag moves.
  `stale_containers` finds those.

**What this service will not do is upgrade anything inside a container.** No
`apt upgrade` in a running environment, no package list, no "update all". That
was settled before any of this was written, and the reason is that it produces
a container whose filesystem no longer matches the Containerfile that claims to
describe it -- the next rebuild silently undoes it, and the difference between
"the recipe says so" and "somebody ran apt in it once" is invisible. The recipe
is the only description of an environment, so the recipe is where a change
goes.

Every read returns `(answer, reason)` like the rest of the services here: a
page that cannot tell "nothing is out of date" from "I could not find out" is
the failure mode this whole package exists to avoid.
"""

from __future__ import annotations

import logging

from devpods.core.models import ContainerInfo, Environment, Freshness, StaleContainer
from devpods.core.naming import image_name
from devpods.core.plan import build_argv
from devpods.services.discovery import DiscoveryService
from devpods.services.engine import PodmanService

logger = logging.getLogger(__name__)


class UpdatesService:
    """Answers the three questions above, from the engine and the vault."""

    def __init__(
        self,
        engine: PodmanService | None = None,
        discovery: DiscoveryService | None = None,
    ) -> None:
        self.engine = engine or PodmanService()
        self.discovery = discovery or DiscoveryService()

    # -- the base image ------------------------------------------------------

    def freshness(self) -> tuple[list[Freshness], str | None]:
        """Whether each environment's base image has moved on without it.

        **One registry ask per distinct base, not one per environment.** Several
        environments sharing `debian:trixie-slim` is the normal shape of a
        vault, and `remote_digest` is a network round trip apiece: asking per
        environment would make the page slower in exact proportion to how
        conventional the vault is. The cache is local to the call, because the
        point of opening this page is to find out what is true now.

        A base with no local copy is `unknown` and not `behind`. Nothing is
        behind: there is no local digest to be behind with, and saying `behind`
        would turn "I have never pulled this" into "you are out of date", which
        are different sentences with different actions.

        **The base is `spec.base`, not a `FROM` line read back off the disk.**
        That is the declaration this package owns: `containerfile.render` puts
        it on the generated block's `FROM`, and the block is re-rendered whole,
        so for any file devpods wrote they are the same string. There is one
        case where they can differ, and it is already somebody else's warning:
        an adopted file with a `FROM` of its own surviving below the block is a
        two-stage build, podman takes the LAST stage, and the base that runs is
        not the block's. `containerfile.from_lines_outside_block` is that
        detector and the adopt dialog on the Containerfile page is where it is
        asked about -- fixing it there fixes it here, which is why this does not
        grow a second `FROM` parser to disagree with the first one.
        """
        # `DiscoveryService.unavailable_reason` covers four cases -- the root
        # does not exist, is not a directory, could not be read, or holds no
        # environments -- and its wording is better than anything this service
        # could invent for any of them. So it is passed through rather than
        # flattened to "no environments", and the page prints it where it would
        # otherwise have printed its own empty state.
        #
        # Every path that sets a reason returns no rows, which is what lets the
        # page treat "there is a reason" and "the table is empty" as one case.
        environments = self.discovery.environments()
        if not environments:
            return [], self.discovery.get_state().unavailable_reason

        local: dict[str, tuple[str, str | None]] = {}
        remote: dict[str, tuple[str, str | None]] = {}
        rows: list[Freshness] = []

        for env in environments:
            base = (env.spec.base or "").strip()
            if not base:
                rows.append(
                    Freshness(
                        dev_env=env.name,
                        base="",
                        state="unknown",
                        reason="no base image declared for this environment",
                    )
                )
                continue

            if base not in local:
                local[base] = self.engine.image_digest(base)
            if base not in remote:
                remote[base] = self.engine.remote_digest(base)

            local_digest, local_reason = local[base]
            remote_digest, remote_reason = remote[base]
            rows.append(
                self._compare(
                    env.name, base, local_digest, local_reason, remote_digest, remote_reason
                )
            )

        return rows, None

    @staticmethod
    def _compare(
        dev_env: str,
        base: str,
        local_digest: str,
        local_reason: str | None,
        remote_digest: str,
        remote_reason: str | None,
    ) -> Freshness:
        """One environment's verdict, with the reason it could not be given.

        The two digests are compared only when BOTH are known. An absent local
        copy and an unreachable registry are different reasons for the same
        `unknown`, so both are said -- "install skopeo" and "this base has
        never been pulled" send the reader to different places.
        """
        row = Freshness(
            dev_env=dev_env,
            base=base,
            local_digest=local_digest,
            remote_digest=remote_digest,
        )
        if not local_digest:
            row.state = "unknown"
            row.reason = local_reason or f"{base} is not on this disk yet"
            return row
        if not remote_digest:
            row.state = "unknown"
            row.reason = remote_reason or f"the registry did not answer for {base}"
            return row
        row.state = "current" if local_digest == remote_digest else "behind"
        return row

    # -- the rebuild ---------------------------------------------------------

    @staticmethod
    def rebuild_argv(environment: Environment) -> list[str] | None:
        """`podman build --pull=newer` for one environment, or None.

        None means there is no recipe to build, which is a thing the page has to
        be able to say: an environment directory can lose its Containerfile and
        still be an environment with workspaces in it.

        `--pull=newer` rather than `--pull=always`: always re-fetches a base
        that has not changed, which on a slow line is the difference between a
        rebuild you will wait for and one you will cancel.
        """
        if environment.containerfile is None:
            return None
        return build_argv(
            image_name(environment.name),
            environment.containerfile,
            environment.path,
            pull_newer=True,
        )

    # -- the containers ------------------------------------------------------

    def stale_containers(self) -> tuple[list[StaleContainer], str | None]:
        """Containers running on an image id their tag has left behind.

        Only this package's own images are considered. A container of somebody
        else's image being on an old id is true and none of devpods' business,
        and offering to stop it would make this page a container manager, which
        it is not.

        A container whose image id still matches is not reported, and neither is
        one whose current id could not be read -- an unreadable id is not
        evidence of staleness, and the page would be offering to stop a
        container for no reason it could state.
        """
        containers, reason = self.engine.containers()
        if reason is not None:
            return [], reason

        # No discovery reason here, deliberately. `unavailable_reason` covers
        # an unreadable root AND a root with nothing in it, and an empty vault
        # genuinely has nothing running on a superseded image -- there are no
        # images of ours for a container to be behind. The root is the bases
        # card's subject, and it reports the reason once; repeating it under
        # this heading would be the same sentence twice with two meanings.
        by_image = {image_name(env.name): env.name for env in self.discovery.environments()}
        if not by_image:
            return [], None

        current: dict[str, str] = {}
        rows: list[StaleContainer] = []
        for container in containers:
            dev_env = by_image.get(container.image)
            if dev_env is None:
                continue
            if container.image not in current:
                image_id, id_reason = self.engine.image_id(container.image)
                if id_reason is not None:
                    logger.debug(
                        "Could not read the id of %s: %s", container.image, id_reason
                    )
                current[container.image] = image_id
            current_id = current[container.image]
            if not current_id or not container.image_id:
                continue
            if self._same_id(container.image_id, current_id):
                continue
            rows.append(
                StaleContainer(
                    container=container,
                    dev_env=dev_env,
                    running_image_id=container.image_id,
                    current_image_id=current_id,
                )
            )
        return rows, None

    @staticmethod
    def _same_id(left: str, right: str) -> bool:
        """Whether two image ids name the same image.

        podman prints an id as a bare 64-character hex string in one place and
        as `sha256:`-prefixed in another, and `podman ps` has been seen to give
        a 12-character short form. Comparing the strings as they arrive reports
        every container as stale, which is a page that cries wolf about the
        whole vault the first time the format differs.
        """
        one = left.split(":", 1)[-1]
        two = right.split(":", 1)[-1]
        if not one or not two:
            return False
        shortest = min(len(one), len(two))
        return one[:shortest] == two[:shortest]

    # -- the act -------------------------------------------------------------

    def stop(self, container: ContainerInfo) -> object:
        """Stop one stale container. The run used `--rm`, so it is then gone.

        Passed through to the engine rather than reimplemented, so there is one
        place that knows how to stop a container; this exists so the view talks
        to one service rather than two.
        """
        return self.engine.stop_container(container.name)
