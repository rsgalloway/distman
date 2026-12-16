#!/usr/bin/env python3
#
# Copyright (c) 2024-2025, Ryan Galloway (ryan@rsgalloway.com)
#
# Redistribution and use in source and binary forms, with or without
# modification, are permitted provided that the following conditions are met:
#
#  - Redistributions of source code must retain the above copyright notice,
#    this list of conditions and the following disclaimer.
#
#  - Redistributions in binary form must reproduce the above copyright notice,
#    this list of conditions and the following disclaimer in the documentation
#    and/or other materials provided with the distribution.
#
#  - Neither the name of the software nor the names of its contributors
#    may be used to endorse or promote products derived from this software
#    without specific prior written permission.
#
# THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS"
# AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE
# IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE
# ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE
# LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR
# CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF
# SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS
# INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN
# CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE)
# ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED OF THE
# POSSIBILITY OF SUCH DAMAGE.
#

"""Acquire wheels, plan independent targets, validate, and publish them."""

import argparse
import os
import shlex
import shutil
import tempfile
import zipfile
from collections import defaultdict
from pathlib import Path, PurePosixPath
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name, parse_wheel_filename

from distman import config, util
from distman.deployment import TargetPublication, publish_targets
from distman.install import InstallError
from distman.install.models import Groups, InstalledArtifact, Selection
from distman.install.ownership import check_dependencies, check_script_pairs, validate_files
from distman.install.projects import (
    Project,
    distribute_project,
    distribution_paths,
    prepare_arguments,
)
from distman.install.targets import Target, expand_targets
from distman.install.wheels import acquire, build_project, stage, staged_path
from distman.inventory import file_mode, inventory, sha256
from distman.logger import log
from distman.metadata import Store
from distman.operations import operation
from distman.policy import Policy
from distman.terminal import Spinner

_SCOPE_PATHS = {
    "shared": ("DISTMAN_SHARED_LIB_PATH", "DISTMAN_SHARED_BIN_PATH"),
    "python": ("DISTMAN_PYTHON_LIB_PATH", "DISTMAN_PYTHON_BIN_PATH"),
    "platform": ("DISTMAN_PLATFORM_LIB_PATH", "DISTMAN_PLATFORM_BIN_PATH"),
    "runtime": ("DISTMAN_RUNTIME_LIB_PATH", "DISTMAN_RUNTIME_BIN_PATH"),
}
_SCOPE_DIMENSIONS = {
    "shared": frozenset(),
    "python": frozenset({"python"}),
    "platform": frozenset({"platform"}),
    "runtime": frozenset({"python", "platform"}),
}
_SCOPE_PRECEDENCE = {"runtime": 0, "platform": 1, "python": 2, "shared": 3}


def _package_members(paths: Sequence[str], wheel: bool = False) -> Tuple[set, set]:
    """Return contributed package directories and regular-package markers.

    :param paths: Archive or installed inventory paths to inspect.
    :param wheel: Strip wheel data-scheme prefixes before inspecting paths.
    :return: Contributed directory prefixes and directories with an initializer.
    """
    contributed = set()
    regular = set()
    for name in paths:
        parts = PurePosixPath(name).parts
        if (
            wheel
            and len(parts) >= 3
            and parts[0].endswith(".data")
            and parts[1] in ("purelib", "platlib")
        ):
            parts = parts[2:]
        if len(parts) < 2 or parts[0].endswith((".dist-info", ".data")):
            continue
        contributed.update("/".join(parts[:depth]) for depth in range(1, len(parts)))
        if parts[-1] == "__init__.py":
            regular.add("/".join(parts[:-1]))
    return contributed, regular


def _wheel_package_members(path: Path) -> Tuple[set, set]:
    """Return package directory contributions from a wheel archive.

    :param path: Wheel archive to inspect.
    :return: Contributed directory prefixes and directories with an initializer.
    """
    with zipfile.ZipFile(path) as archive:
        return _package_members(archive.namelist(), wheel=True)


def _effective_scopes(
    artifacts: Sequence,
    installed: Sequence[InstalledArtifact] = (),
    target_label: str = "",
) -> Dict[Path, str]:
    """Narrow split regular-package contributors to one compatible scope.

    Retained contributors constrain newly acquired wheels to their existing scope. If
    a newly narrower wheel would require moving a retained contributor, installation
    stops rather than publishing a regular package that Python cannot compose.

    :param artifacts: Resolved wheels for one target runtime.
    :param installed: Existing artifact records that may contribute retained modules.
    :param target_label: Runtime whose retained contributions should be considered.
    :return: Wheel paths mapped to their effective publication scopes.
    :raises InstallError: If retained contributors must move to preserve imports.
    """
    dimensions = [_SCOPE_DIMENSIONS[artifact.scope] for artifact in artifacts]
    contributors = defaultdict(set)
    regular = set()
    names = [artifact.name for artifact in artifacts]
    mutable = set(range(len(artifacts)))
    for number, artifact in enumerate(artifacts):
        packages, initialized = _wheel_package_members(artifact.path)
        regular.update(initialized)
        for package in packages:
            contributors[package].add(number)

    replaced = set(names)
    for record in installed:
        if (
            record.get("component") != "library"
            or record["name"] in replaced
            or target_label not in record.get("targets", [])
        ):
            continue
        number = len(dimensions)
        dimensions.append(_SCOPE_DIMENSIONS[record["scope"]])
        names.append(record["name"])
        packages, initialized = _package_members(record.get("files", {}).keys())
        regular.update(initialized)
        for package in packages:
            contributors[package].add(number)

    changed = True
    while changed:
        changed = False
        for package in regular:
            members = contributors[package]
            combined = frozenset().union(*(dimensions[number] for number in members))
            for number in members & mutable:
                if dimensions[number] != combined:
                    dimensions[number] = combined
                    changed = True

    for package in regular:
        members = contributors[package]
        combined = frozenset().union(*(dimensions[number] for number in members))
        fixed = [number for number in members if number not in mutable]
        incompatible = [number for number in fixed if dimensions[number] != combined]
        if incompatible:
            retained = ", ".join(sorted({names[number] for number in incompatible}))
            raise InstallError(
                f"Regular package {package} requires retained contributor(s) {retained} "
                "to move compatibility scope; reinstall all contributors together"
            )

    scope_names = {value: key for key, value in _SCOPE_DIMENSIONS.items()}
    return {
        artifact.path: scope_names[dimensions[number]] for number, artifact in enumerate(artifacts)
    }


def collect(
    args: argparse.Namespace,
    policy: Policy,
    targets: Sequence[Target],
    temporary: Path,
    local_project: Optional[Project] = None,
    phase: Optional[Callable[[str], None]] = None,
) -> Tuple[Groups, List[InstalledArtifact]]:
    """Acquire wheels and group staged payloads by configured deployment boundary.

    :param args: Effective install options after local-project discovery.
    :param policy: Resolved installation policy used to compute import and target paths.
    :param targets: Runtime selections for which pip should acquire compatible wheels.
    :param temporary: Existing workspace for downloads, project builds, and staged wheel
        payloads.
    :param local_project: Optional project descriptor identifying custom dist.json ownership.
    :param phase: Optional callback receiving acquisition and staging phase descriptions.
    :return: Grouped publication additions and validation-only receipts for dist-owned project
        wheels.
    :raises InstallError: If acquisition fails or configured paths/artifacts cannot coexist
        safely.
    """
    if args.project and phase:
        phase("Building local project wheel")
    project = build_project(args, temporary / "project") if args.project else None
    excluded_name = (
        parse_wheel_filename(project.name)[0]
        if project and local_project and local_project.distribution
        else None
    )
    groups: Groups = defaultdict(dict)
    project_records: List[InstalledArtifact] = []
    _, installed_artifacts = _active_targets(Store(policy.deploy_root))
    payloads = {}
    for number, target in enumerate(targets):
        artifacts = acquire(
            args,
            target,
            temporary / f"download-{number}",
            project,
            phase,
        )
        effective_scopes = _effective_scopes(
            artifacts,
            list(installed_artifacts.values()),
            target.label,
        )
        for artifact in artifacts:
            if phase:
                phase(f"Staging {artifact.name} {artifact.version}")
            effective_scope = effective_scopes[artifact.path]
            provenance = Selection(
                **artifact.provenance,
                scope=effective_scope,
                targets=[target.label],
                compatibility={target.label: target.compatibility_python},
                acquisition="pip resolution report",
                library_boundary="",
                library_path="",
                scripts_path="",
                component="library",
                separate_scripts=False,
                support_links={},
            )
            if artifact.name == excluded_name:
                project_records.append(InstalledArtifact(**provenance, files={}, target_files={}))
                continue
            # pip may combine config files, environment and requirement-file indexes.
            # Do not invent an index of origin or persist credentials from these.
            library_key, scripts_key = _SCOPE_PATHS[effective_scope]
            import_root = policy.path(library_key, artifact, target)
            destination = import_root
            if ".." in destination.parts:
                raise InstallError("Installation paths must not contain '..'")
            scripts_root = policy.path(scripts_key, artifact, target)
            if ".." in scripts_root.parts or scripts_root in destination.parents:
                raise InstallError(f"Invalid or overlapping scripts root: {scripts_root}")
            external_scripts = (
                scripts_root != destination and destination not in scripts_root.parents
            )
            provenance.update(
                library_boundary=str(destination),
                library_path=str(import_root),
                scripts_path=str(scripts_root),
                separate_scripts=external_scripts,
            )
            key = artifact.name
            launcher_platforms = {target.platform}
            previous = installed_artifacts.get(_owner(key, "library", destination))
            if previous:
                provenance["targets"] = sorted(set(provenance["targets"] + previous["targets"]))
                provenance["compatibility"] = {
                    **previous["compatibility"],
                    **provenance["compatibility"],
                }
                launcher_platforms.update(label.split("-")[0] for label in previous["targets"])
            for requested in targets:
                requested_library = policy.path(library_key, artifact, requested)
                requested_scripts = policy.path(scripts_key, artifact, requested)
                if requested_library == import_root and requested_scripts == scripts_root:
                    launcher_platforms.add(requested.platform)
            identity = (
                provenance["sha256"],
                target.platform,
                import_root,
                scripts_root,
                destination,
            )
            if identity not in payloads:
                payload = temporary / f"wheel-{len(payloads)}"
                stage(
                    artifact,
                    payload,
                    target,
                    import_root,
                    scripts_root,
                    destination,
                    sorted(launcher_platforms),
                )
                payloads[identity] = payload
            payload = payloads[identity]
            pieces = [(destination, staged_path(payload, destination), key, "library")]
            if external_scripts:
                pieces.append((scripts_root, staged_path(payload, scripts_root), key, "scripts"))
            for boundary, contents, owner, component in pieces:
                selection = provenance.copy()
                selection["component"] = component
                selection["support_links"] = (
                    _native_support_links(contents, boundary, target.platform)
                    if component == "library" and artifact.native
                    else {}
                )
                previous = groups[boundary].get(owner)
                if previous:
                    if (
                        previous[2]["sha256"] != selection["sha256"]
                        or previous[2]["component"] != component
                        or previous[2]["library_path"] != selection["library_path"]
                        or inventory(previous[1]) != inventory(contents)
                    ):
                        raise InstallError(
                            f"Incompatible artifacts share {boundary}: {artifact.name}. "
                            "Use narrower runtime selection or separate configured paths."
                        )
                    previous[2]["targets"] = sorted(set(previous[2]["targets"] + [target.label]))
                    previous[2]["compatibility"].update(selection["compatibility"])
                    continue
                groups[boundary][owner] = (owner, contents, selection, Path("."))
    _cross_scope_dependency_links(groups)
    return groups, project_records


def _target_inventory(path: Path) -> dict:
    """Inventory one active or staged target.

    :param path: File or directory payload.
    :return: Relative file digests and modes.
    """
    if path.is_dir():
        return inventory(path)
    return {".": {"sha256": sha256(path), "mode": file_mode(path)}}


def _native_support_links(source: Path, destination: Path, platform: str) -> Dict[str, str]:
    """Describe stable revision-namespace links required by native wheels.

    Native wheels commonly encode loader paths relative to an extension module or
    resolve a package link before locating a sibling package. Independent target
    revisions place those payloads below the versions directory, so stable bridges
    in that namespace preserve the wheel's expected layout.

    :param source: Staged wheel library root.
    :param destination: Configured shared runtime library directory.
    :param platform: Selected wheel target platform.
    :return: Absolute support-link paths mapped to relative link targets.
    """
    links = {}
    for child in source.iterdir():
        bundled = child.name.endswith((".libs", ".dylibs"))
        windows_package = platform == "windows" and not child.name.endswith((".dist-info", ".data"))
        if child.is_dir() and (bundled or windows_package):
            path = destination / config.DIR_VERSIONS / child.name
            links[str(path)] = os.path.join("..", child.name)
    return links


def _cross_scope_dependency_links(groups: Groups) -> None:
    """Link Windows native dependencies beside consumer package revisions.

    :param groups: Complete staged additions grouped by publication boundary.
    :return: None; consumer support-link records are updated in place.
    :raises InstallError: If one consumer boundary requires conflicting providers.
    """
    providers = defaultdict(list)
    consumers = []
    for boundary, additions in groups.items():
        for _, contents, selection, _ in additions.values():
            if selection["component"] != "library":
                continue
            value = (boundary, contents, selection)
            providers[canonicalize_name(selection["name"])].append(value)
            consumers.append(value)

    for boundary, _, selection in consumers:
        windows = {label for label in selection["targets"] if label.startswith("windows-")}
        native = any(not tag.endswith("-none-any") for tag in selection["tags"])
        if not windows or not native:
            continue
        for text in selection["requires_dist"]:
            dependency = canonicalize_name(Requirement(text).name)
            for provider_boundary, provider_contents, provider in providers.get(dependency, []):
                if not windows.intersection(provider["targets"]):
                    continue
                for child in provider_contents.iterdir():
                    if not child.is_dir() or child.name.endswith((".dist-info", ".data")):
                        continue
                    link = boundary / config.DIR_VERSIONS / child.name
                    target = os.path.relpath(provider_boundary / child.name, link.parent)
                    previous = selection["support_links"].get(str(link))
                    if previous is not None and os.path.normpath(previous) != os.path.normpath(
                        target
                    ):
                        raise InstallError(
                            f"Conflicting native dependency locations for {child.name} "
                            f"beside {selection['name']}"
                        )
                    selection["support_links"][str(link)] = target


def _validate_support_links(record: dict, managed_targets: set) -> None:
    """Validate structural links recorded for one installed artifact.

    :param record: Centralized artifact ownership record.
    :param managed_targets: Active publication destinations links may reference.
    :return: None.
    :raises InstallError: If a support-link record or active link is invalid.
    """
    links = record.get("support_links", {})
    if not isinstance(links, dict):
        raise InstallError("Invalid native-library support-link metadata")
    boundary = Path(record.get("library_boundary", ""))
    for raw_path, target in links.items():
        if not isinstance(raw_path, str) or not isinstance(target, str):
            raise InstallError("Invalid native-library support-link metadata")
        path = Path(raw_path)
        resolved_target = Path(os.path.normpath(path.parent / target))
        if (
            not path.is_absolute()
            or Path(target).is_absolute()
            or path.parent != boundary / config.DIR_VERSIONS
            or resolved_target not in managed_targets
            or resolved_target.name != path.name
        ):
            raise InstallError(f"Invalid native-library support link: {path}")
        if not path.is_symlink() or os.path.normpath(os.readlink(path)) != os.path.normpath(target):
            raise InstallError(f"Native-library support link is missing or changed: {path}")
        if not (path.parent / os.path.normpath(target)).is_dir():
            raise InstallError(f"Native-library support target is missing: {path}")


def _remove_root_command(root: Path) -> str:
    """Return a platform-appropriate command for removing a deployment root.

    :param root: Deployment root that must be recreated.
    :return: Shell command suitable for the current platform.
    """
    if os.name == "nt":
        return f'rmdir /s /q "{root}"'
    return f"rm -rf {shlex.quote(str(root))}"


def _active_targets(store: Store) -> Tuple[dict, dict]:
    """Read and verify centralized target ownership.

    :param store: Deployment metadata store selected by the active policy.
    :return: Target records and deduplicated artifact ownership records.
    :raises InstallError: If active links, payloads, or ownership records disagree.
    """
    targets = store.target_records()
    artifacts = {}
    for destination, target in targets.items():
        if not destination.is_symlink() or not destination.exists():
            raise InstallError(f"Recorded target is missing: {destination}")
        payload = Path(target.get("payload", ""))
        if not payload.is_absolute():
            payload = store.root / payload
        expected_link = os.path.relpath(payload, destination.parent)
        if os.readlink(destination) != expected_link:
            raise InstallError(f"Recorded target selection changed: {destination}")
        if target.get("inventory") != _target_inventory(destination):
            raise InstallError(f"Installed content changed or is incomplete: {destination}")
        state = target.get("state", {})
        owned = state.get("artifacts", {})
        if not isinstance(owned, dict):
            raise InstallError(f"Invalid centralized ownership for {destination}")
        for owner, record in owned.items():
            try:
                scope = record.get("scope")
                if scope is None:
                    raise InstallError(
                        "Deployment metadata predates wheel compatibility scopes. "
                        "Remove and recreate this deployment:\n"
                        f"  {_remove_root_command(store.root)}"
                    )
                if scope not in _SCOPE_PATHS:
                    raise ValueError(f"unknown wheel compatibility scope: {scope}")
                validate_files(record.get("files"))
                target_files = record.get("target_files")
                if target_files is not None:
                    if not isinstance(target_files, dict):
                        raise ValueError("target files inventory is not a mapping")
                    managed = set(record.get("managed_targets", []))
                    if set(target_files) != managed or str(destination) not in target_files:
                        raise ValueError("target files do not match managed targets")
                    for target_path, files in target_files.items():
                        if not Path(target_path).is_absolute():
                            raise ValueError("target ownership path is not absolute")
                        validate_files(files)
            except (AttributeError, ValueError) as exc:
                raise InstallError(
                    f"Invalid centralized ownership for {destination}: {exc}"
                ) from exc
            _validate_support_links(record, set(targets))
            previous = artifacts.get(owner)
            if previous is not None and previous != record:
                raise InstallError(f"Inconsistent centralized ownership record: {owner}")
            artifacts[owner] = record
    return targets, artifacts


def _owner(key: str, component: str, boundary: Path) -> str:
    """Build a stable ownership key for one package component and layout.

    :param key: Package or package/runtime identity.
    :param component: Library or scripts component.
    :param boundary: Configured logical publication root.
    :return: Stable centralized ownership identifier.
    """
    return f"{component}:{key}:{boundary}"


def _target_sources(source: Path, destination: Path):
    """Yield independently versioned targets from a staged shared component.

    Regular and namespace-package directories are bounded targets. Per-file ownership
    permits several distributions to contribute safely without creating managed
    descendants beneath a package link.

    :param source: Staged component root.
    :param destination: Configured shared container root.
    :yields: Staged source and active target path pairs.
    """
    for child in sorted(source.iterdir()):
        yield child, destination / child.name


def _owned_target_files(record: dict, destination: Path) -> dict:
    """Return one artifact's inventory relative to a managed target.

    Older centralized records predate per-target ownership. Derive their view from
    the component inventory so existing installations remain removable.

    :param record: Installed artifact ownership record.
    :param destination: Managed target whose owned files are requested.
    :return: Relative paths mapped to content digests and modes.
    """
    recorded = record.get("target_files", {}).get(str(destination))
    if recorded is not None:
        return recorded
    boundary = Path(
        record.get("scripts_path", "")
        if record.get("component") == "scripts"
        else record.get("library_boundary", "")
    )
    try:
        prefix = destination.relative_to(boundary).as_posix()
    except ValueError:
        return {}
    result = {}
    for name, digest in record.get("files", {}).items():
        if name == prefix:
            result["."] = digest
        elif name.startswith(prefix + "/"):
            result[name[len(prefix) + 1 :]] = digest
    return result


def _remove_owned_files(staged: Path, owned: dict, protected: set) -> None:
    """Remove replaced ownership from a staged target while retaining shared files."""
    for name in owned:
        if name in protected:
            continue
        path = staged if name == "." else staged / name
        if path.is_file() or path.is_symlink():
            path.unlink()
    if staged.is_dir():
        for path in sorted(staged.rglob("*"), key=lambda value: len(value.parts), reverse=True):
            if path.is_dir() and not any(path.iterdir()):
                path.rmdir()


def _merge_target(source: Path, staged: Path, destination: Path, owner: str) -> None:
    """Merge a candidate target, accepting only byte-for-byte identical overlaps."""
    if source.is_file():
        if staged.exists():
            if _target_inventory(staged) != _target_inventory(source):
                raise InstallError(
                    f"Package target collision at {destination}: conflicting file from {owner}"
                )
            return
        staged.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, staged)
        return
    if staged.exists() and not staged.is_dir():
        raise InstallError(f"Package target collision at {destination}: {owner}")
    staged.mkdir(parents=True, exist_ok=True)
    for source_path in sorted(source.rglob("*")):
        relative = source_path.relative_to(source)
        target = staged / relative
        if source_path.is_dir():
            if target.exists() and not target.is_dir():
                raise InstallError(
                    f"Package target collision at {destination}: conflicting {relative}"
                )
            target.mkdir(parents=True, exist_ok=True)
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            if target.is_dir() or _target_inventory(target) != _target_inventory(source_path):
                raise InstallError(
                    f"Package target collision at {destination}: conflicting {relative}"
                )
            continue
        shutil.copy2(source_path, target)


def _retire_scope_overlaps(
    owner: str,
    record: InstalledArtifact,
    proposed: Dict[str, InstalledArtifact],
    candidates: dict,
    updated: set,
) -> None:
    """Retire older scope records for the runtimes replaced by a new selection.

    Records in a deliberately package/version-isolated layout keep the same scope
    and are left alone. When a distribution changes scope, an older higher-priority
    container cannot remain active for the replaced runtime because it would shadow
    the new wheel.

    :param owner: Ownership key for the new selection.
    :param record: Proposed new artifact record.
    :param proposed: Mutable complete artifact selection.
    :param candidates: Publication targets requiring replanning.
    :param updated: Ownership keys whose target state changed.
    :return: None.
    :raises InstallError: If an older higher-priority container also serves runtimes
        that the current installation did not replace.
    """
    selected = set(record["targets"])
    for previous_owner, previous in list(proposed.items()):
        same_component = previous.get("component") == record["component"]
        obsolete_scripts = (
            record["component"] == "library"
            and not record["separate_scripts"]
            and previous.get("component") == "scripts"
        )
        if (
            previous_owner == owner
            or previous["name"] != record["name"]
            or not (same_component or obsolete_scripts)
            or previous.get("scope") == record["scope"]
        ):
            continue
        overlap = selected & set(previous.get("targets", []))
        if not overlap:
            continue
        remaining = set(previous["targets"]) - overlap
        if (
            remaining
            and same_component
            and _SCOPE_PRECEDENCE[previous["scope"]] < _SCOPE_PRECEDENCE[record["scope"]]
        ):
            labels = ", ".join(sorted(remaining))
            raise InstallError(
                f"{record['name']} cannot move from {previous['scope']} to "
                f"{record['scope']} for only part of shared container "
                f"{previous['library_boundary']}; also select {labels} or use separate "
                "environment paths"
            )
        for destination in previous.get("managed_targets", []):
            candidates[Path(destination)]
        updated.add(previous_owner)
        if remaining:
            retained = previous.copy()
            retained["targets"] = sorted(remaining)
            retained["compatibility"] = {
                label: version
                for label, version in previous["compatibility"].items()
                if label in remaining
            }
            proposed[previous_owner] = retained
        else:
            proposed.pop(previous_owner)


def plan(
    groups: Groups, force: bool, deploy_root: Path, temporary: Path
) -> Tuple[List[TargetPublication], List[InstalledArtifact]]:
    """Convert staged wheels into package-level target publications.

    Configured library and bin roots remain ordinary containers. Packages, metadata
    directories, bundled libraries, and commands become independent targets within
    the formatted shared or runtime-specific path. When distributions contribute to
    the same regular package directory, only that logical target is composed.

    :param groups: Staged wheel components grouped by configured logical root.
    :param force: Publish new payload revisions even when content is unchanged.
    :param deploy_root: Deployment root owning centralized target records.
    :param temporary: Workspace for composing targets shared by multiple distributions.
    :return: Target publications and complete proposed artifact records.
    :raises InstallError: If ownership, integrity, or target collisions are unsafe.
    """
    store = Store(deploy_root)
    current_targets, current_artifacts = _active_targets(store)
    proposed_artifacts = dict(current_artifacts)
    publications: Dict[Path, TargetPublication] = {}
    candidates = defaultdict(list)
    updated_owners = set()
    script_pairs = {
        (
            addition[2]["name"],
            addition[2]["library_path"],
            addition[2]["scripts_path"],
        )
        for additions in groups.values()
        for addition in additions.values()
        if addition[2]["component"] == "scripts" and any(addition[1].iterdir())
    }

    for boundary, additions in groups.items():
        for key, contents, original_selection, _ in additions.values():
            selection = original_selection.copy()
            component = selection["component"]
            pair = (selection["name"], selection["library_path"], selection["scripts_path"])
            selection["separate_scripts"] = pair in script_pairs
            if component == "scripts" and pair not in script_pairs:
                continue
            owner = _owner(key, component, boundary)
            old = current_artifacts.get(owner)
            if component == "library" and pair not in script_pairs:
                for old_owner, old_record in list(current_artifacts.items()):
                    if (
                        old_record.get("component") == "scripts"
                        and old_record["name"] == selection["name"]
                        and old_record.get("library_path") == selection["library_path"]
                        and old_record.get("scripts_path") == selection["scripts_path"]
                    ):
                        for obsolete in old_record.get("managed_targets", []):
                            candidates[Path(obsolete)]
                        proposed_artifacts.pop(old_owner, None)
                        updated_owners.add(old_owner)
            record = InstalledArtifact(**selection, files=inventory(contents), target_files={})
            if old:
                record["targets"] = sorted(set(old["targets"] + record["targets"]))
                record["compatibility"] = {**old["compatibility"], **record["compatibility"]}
            _retire_scope_overlaps(
                owner,
                record,
                proposed_artifacts,
                candidates,
                updated_owners,
            )
            targets = list(_target_sources(contents, boundary))
            managed = [str(destination) for _, destination in targets]
            record["managed_targets"] = managed
            record["target_files"] = {
                str(destination): _target_inventory(source) for source, destination in targets
            }
            old_targets = set(old.get("managed_targets", [])) if old else set()
            for obsolete in sorted(old_targets - set(managed)):
                candidates[Path(obsolete)]
            for source, destination in targets:
                managed_ancestor = next(
                    (target for target in current_targets if target in destination.parents), None
                )
                if managed_ancestor is not None:
                    raise InstallError(
                        f"Target {destination} is beneath managed target {managed_ancestor}"
                    )
                if os.path.lexists(destination) and not destination.is_symlink():
                    raise InstallError(f"Refusing unmanaged destination: {destination}")
                candidates[destination].append((owner, source, record))
            proposed_artifacts[owner] = record
            updated_owners.add(owner)
            before = old["version"] if old else "absent"
            log.info(
                "%s: %s -> %s at %s",
                key,
                before,
                record["version"],
                boundary,
                extra={"status": "addition" if old is None else "success"},
            )

    for number, (destination, additions) in enumerate(sorted(candidates.items())):
        existing = current_targets.get(destination)
        current = existing.get("state", {}).get("artifacts", {}) if existing else {}
        incoming = {owner: record for owner, _, record in additions}
        retained = {
            owner: (proposed_artifacts[owner] if owner in updated_owners else record)
            for owner, record in current.items()
            if owner not in updated_owners
            or str(destination) in proposed_artifacts.get(owner, {}).get("managed_targets", [])
        }
        retained.update(incoming)
        if not retained:
            publications[destination] = TargetPublication(destination, delete=True)
            continue
        state = {"artifacts": retained}
        if not additions and set(current) == set(retained):
            if existing.get("state") != state:
                publications[destination] = TargetPublication(destination, state=state)
            continue
        if len(retained) == 1 and len(additions) == 1:
            source = additions[0][1]
        else:
            source = temporary / f"composite-{number}"
            retained_current = {
                owner: record
                for owner, record in current.items()
                if owner in retained and owner not in incoming
            }
            if retained_current:
                if destination.is_dir():
                    shutil.copytree(
                        destination, source, ignore=shutil.ignore_patterns("__pycache__")
                    )
                else:
                    source.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(destination, source)
            protected = {
                name
                for record in retained_current.values()
                for name in _owned_target_files(record, destination)
            }
            for owner, record in current.items():
                if owner not in retained_current:
                    _remove_owned_files(source, _owned_target_files(record, destination), protected)
            for owner, candidate, _ in additions:
                _merge_target(candidate, source, destination, owner)
        if (
            not force
            and existing
            and existing.get("inventory") == _target_inventory(source)
            and existing.get("state") == state
        ):
            continue
        support_links = {
            (Path(path), target)
            for record in retained.values()
            for path, target in record.get("support_links", {}).items()
        }
        publications[destination] = TargetPublication(
            destination,
            source,
            state,
            reuse=not force,
            support_links=tuple(sorted(support_links)),
        )

    return list(publications.values()), list(proposed_artifacts.values())


def install(args: argparse.Namespace) -> int:
    """Resolve policy once, validate the complete plan, then confirm and publish.

    :param args: Parsed install options containing inputs, runtime selection, and publication
        flags.
    :return: Zero for success or dry run, one for declined confirmation, or the legacy dist exit
        status.
    :raises InstallError: If project discovery, acquisition, ownership, or preflight validation
        fails.
    :raises OSError: If staging or publication cannot complete.
    """
    args, project = prepare_arguments(args)
    targets = expand_targets(args.platform, args.arch, args.python)
    policy = Policy()
    log.info("Deployment root: %s", policy.deploy_root)
    if project:
        log.info("Local project: %s", project.path)
    progress = Spinner(enabled=not (getattr(args, "quiet", False) or args.verbose))
    with operation(policy.deploy_root, read_only=args.dryrun):
        with tempfile.TemporaryDirectory(prefix="distman-install-") as work:
            temporary = Path(work)
            with progress.activity(
                "Preparing package installation",
                success="Prepared package installation",
                failure="Package preparation failed",
            ):
                groups, project_records = (
                    collect(args, policy, targets, temporary, project, progress.update)
                    if args.packages or args.requirement or args.project
                    else ({}, [])
                )
            for record in project_records:
                log.info("Project %s: publication is owned by dist.json", record["name"])
            if project and project.distribution:
                for custom in distribution_paths(project, policy.values):
                    for package_root in groups:
                        if (
                            custom == package_root
                            or custom in package_root.parents
                            or package_root in custom.parents
                        ):
                            raise InstallError(
                                f"dist.json target overlaps package publication: {custom}"
                            )
                if distribute_project(project, args, policy.values, dryrun=True):
                    raise InstallError(
                        "Local dist.json preflight failed; no packages were published"
                    )
            changes, records = plan(groups, args.force, policy.deploy_root, temporary)
            records.extend(project_records)
            check_script_pairs(records)
            check_targets = {target.label: target for target in targets}
            for record in records:
                for label in record["targets"]:
                    system, arch, python = label.split("-")
                    check_targets.setdefault(
                        label,
                        Target(
                            system,
                            arch,
                            python[2] + "." + python[3:],
                            python_full=record["compatibility"][label],
                        ),
                    )
            for target in check_targets.values():
                check_dependencies(records, target)
            if args.dryrun:
                log.info("Dry run: %d target(s); deployment directories unchanged", len(changes))
                return 0
            if (changes or project) and not args.yes:
                if not util.yesNo(f"Publish installation to {policy.deploy_root}?", default=True):
                    return 1
            with progress.activity(
                "Publishing package installation",
                success="Published package installation",
                failure="Package publication failed",
            ):
                publish_targets(changes, policy.deploy_root)
            log.info("Installed: %d target(s)", len(changes))
            if project and project.distribution:
                return distribute_project(project, args, policy.values, dryrun=False)
        return 0
