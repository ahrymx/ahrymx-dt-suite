"""What the vault holds, and what is running in it.

Two readings, and they are two because they go stale at different speeds and
fail for different reasons:

* **The vault** -- how many environments there are, which of them are built and
  what their images cost, how many workspaces each has, and how many containers
  are up. Read from the walk of the root and two podman lists, none of which
  can be refused separately from the page itself.
* **What is running** -- one sample of `podman stats` per container, joined to
  the environment it belongs to. The containers can be known while the figures
  cannot: `podman stats` rootless wants cgroups v2 with the cpu and memory
  controllers delegated, and a host without them still runs containers and
  still lists them.

**Three podman asks for the whole page, however many environments there are.**
`podman images` once for every size, `podman ps -a` once for every container,
`podman stats` once for every figure. The page this replaced asked the registry
once per distinct base image and then inspected each one, which made opening it
slower in exact proportion to how many environments you had; counting is not
worth a round trip apiece.

**Whose container is it.** A container is attributed to an environment by image
**id** first, which is the rule `views/images.py` already keeps and states:
a reference is `localhost/devpod-env-a:latest` in one command's output and
`devpod-env-a:latest` in the name devpods asked for, and comparing those two
strings answers no every time. The id settles it -- except for the container
that was already running when its environment was rebuilt, which keeps the id
the tag has left behind. That one is claimed by name instead
(`naming.env_of_container`), and if even the name cannot place it but devpods
clearly made it, it is listed with no environment beside it. A container that
is neither is somebody else's and is left alone, which is the one rule carried
over wholesale from the page this replaced: devpods is not a container manager for
the machine.

**Nothing here upgrades, rebuilds or prunes anything.** The one act is stopping
a container, and it is here rather than on the engine alone so that the page
talks to one service. A rebuild is the Launch page's; disk is the Reclaim
page's.
"""

from __future__ import annotations

import logging

from devpods.core.models import (
    ContainerInfo,
    ContainerStats,
    Environment,
    EnvironmentStats,
    LocalImage,
    Outcome,
    RunningContainer,
)
from devpods.core.naming import (
    env_of_container,
    image_name,
    is_devpods_container,
    is_image_of,
)
from devpods.services.discovery import DiscoveryService
from devpods.services.engine import PodmanService

logger = logging.getLogger(__name__)


class StatsService:
    """The two readings above, from the engine and the vault."""

    def __init__(
        self,
        engine: PodmanService | None = None,
        discovery: DiscoveryService | None = None,
    ) -> None:
        self.engine = engine or PodmanService()
        self.discovery = discovery or DiscoveryService()

    # -- the vault -----------------------------------------------------------

    def vault(self) -> tuple[list[EnvironmentStats], str | None]:
        """One counted row per environment, in the order the vault lists them.

        `DiscoveryService.unavailable_reason` covers four cases -- the root does
        not exist, is not a directory, could not be read, or holds no
        environments -- and its wording is better than anything this service
        could invent for any of them, so it is passed through for the page to
        print where it would otherwise print its own empty state.

        **Built is read off the image list, not asked per environment.**
        `engine.image_exists` is one `podman image exists` apiece and the
        answer is already in the list the sizes come from; an environment whose
        image is in that list is built, by the same evidence that gives its
        size. The two cannot then disagree, which they could if one came from a
        list and the other from a probe taken a moment later.

        A podman that cannot answer is not a reason here: the rows are still
        worth drawing. An environment is an environment, with a recipe and
        workspaces, whether or not podman can say what it built -- so a failed
        image or container read leaves those columns unknown and the counted
        half of the page intact.
        """
        environments = self.discovery.environments()
        if not environments:
            return [], self.discovery.get_state().unavailable_reason

        images, images_reason = self.engine.images()
        if images_reason is not None:
            logger.debug("Could not read the image list: %s", images_reason)
        containers, containers_reason = self.engine.containers()
        if containers_reason is not None:
            logger.debug("Could not read the container list: %s", containers_reason)

        # Attributed once for the whole page rather than per environment: the
        # question "whose container is this" is asked of every container by
        # both readings, and asking it inside the per-environment loop makes
        # the cost of opening the page the square of the size of the vault.
        owner = self._owners(containers, environments, images)

        rows: list[EnvironmentStats] = []
        for env in environments:
            image = image_name(env.name)
            mine = [found for found in images if is_image_of(found.reference, env.name)]
            theirs = [
                container
                for container in containers
                if owner.get(container.name) == env.name
            ]
            rows.append(
                EnvironmentStats(
                    dev_env=env.name,
                    reserved=env.reserved,
                    image=image,
                    built=bool(mine),
                    # The size of the one image, not a sum: two references
                    # cannot both be this environment's, and summing would
                    # double-count the day podman reports a reference twice.
                    image_size=mine[0].size if mine else None,
                    workspaces=len(env.workspaces),
                    containers=len(theirs),
                    running=sum(1 for container in theirs if container.running),
                )
            )
        return rows, None

    # -- what is running -----------------------------------------------------

    def live(self) -> tuple[list[RunningContainer], str | None]:
        """Every running container of devpods' own, with its figures.

        The invariant the rest of this package's reads keep is kept here too:
        **a reason means no rows.** `podman ps` failing is the one thing that
        leaves nothing to say, so that is the only thing returned as a reason.
        `podman stats` failing leaves the containers perfectly well known, so
        its reason rides on each row as `figures_reason` and the page says it
        once above a table it can still draw.

        Only running containers, because that is what `podman stats` reports and
        a row with no figures next to rows with them would read as a failure
        rather than as a container that is not up. The stopped ones are counted
        on the vault card, which is where a count belongs.
        """
        containers, reason = self.engine.containers()
        if reason is not None:
            return [], reason

        environments = self.discovery.environments()
        images, _ = self.engine.images()
        owner = self._owners(containers, environments, images)

        running = [container for container in containers if container.running]
        mine = [
            container
            for container in running
            if owner.get(container.name) or is_devpods_container(container.name)
        ]
        if not mine:
            # `podman stats` is not asked at all. It is the slowest read on the
            # page -- it takes a cgroup sample before it answers -- and there is
            # nothing on screen for it to fill in.
            return [], None

        figures, figures_reason = self.engine.container_stats()
        by_name = {row.name: row for row in figures if row.name}
        by_id = {row.id: row for row in figures if row.id}

        rows: list[RunningContainer] = []
        for container in mine:
            rows.append(
                RunningContainer(
                    container=container,
                    dev_env=owner.get(container.name, ""),
                    stats=self._figures_for(container, by_name, by_id),
                    figures_reason=figures_reason or "",
                )
            )
        return rows, None

    @staticmethod
    def _figures_for(
        container: ContainerInfo,
        by_name: dict[str, ContainerStats],
        by_id: dict[str, ContainerStats],
    ) -> ContainerStats | None:
        """This container's sample, matched by name and then by id.

        Name first because it is the one field both commands spell the same
        way; `podman ps` gives a full 64-character id and `podman stats` has
        been seen to give both that and a 12-character short form, which is why
        the id is a fallback and is compared on the shorter of the two.
        """
        found = by_name.get(container.name)
        if found is not None:
            return found
        if not container.id:
            return None
        for id_, row in by_id.items():
            shortest = min(len(id_), len(container.id))
            if shortest and id_[:shortest] == container.id[:shortest]:
                return row
        return None

    # -- attribution ---------------------------------------------------------

    @staticmethod
    def _owners(
        containers: list[ContainerInfo],
        environments: list[Environment],
        images: list[LocalImage],
    ) -> dict[str, str]:
        """Container name -> the environment it runs for, for the ones it can place.

        By image id, then by name. See the module docstring for why there are
        two routes and why the id is the one that is trusted. A container that
        neither route places is absent from the map rather than present with an
        empty value, so `owner.get(name)` is the whole of the question "is this
        one of ours that we can name".

        Keyed by container name because podman will not give two containers the
        same one, and because it is the field both `podman ps` and
        `podman stats` spell identically.
        """
        names = [env.name for env in environments]
        # Image id -> environment, built once from the list rather than probed:
        # an environment's image id is already in the document its size came
        # from.
        env_of_image: dict[str, str] = {}
        for image in images:
            if not image.id:
                continue
            for name in names:
                if is_image_of(image.reference, name):
                    env_of_image[image.id] = name
                    break

        owner: dict[str, str] = {}
        for container in containers:
            found = env_of_image.get(container.image_id) if container.image_id else None
            if found is None:
                found = env_of_container(container.name, names) or None
            if found is not None:
                owner[container.name] = found
        return owner

    # -- the act -------------------------------------------------------------

    def stop(self, container: ContainerInfo) -> Outcome:
        """Stop one container. The launch used `--rm`, so it is then gone.

        Passed through to the engine rather than reimplemented, so there is one
        place that knows how to stop a container; this exists so the page talks
        to one service rather than two.
        """
        return self.engine.stop_container(container.name)
