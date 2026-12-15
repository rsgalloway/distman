# Installation roadmap: environment-scoped packages and integrations

The wheel installer and environment-first default policy are implemented. An
already-active envstack environment is the normal installation boundary, and
runtime-specific wheels use stable environment paths. Recipes, catalog acquisition,
and custom package integrations remain separate future work.

## Implementation status

| Area | Status | Evidence / remaining boundary |
|---|---|---|
| Direct PyPI requirements, pins, and requirements files | Implemented | pip-backed resolution and offline installer tests; preserving satisfactory installed versions is pending |
| Explicit upgrades | Planned | `-U` is not implemented |
| Package removal | Implemented | Per-target unlink, version/runtime selection, dependency checks, retained history, and optional `--delete` |
| Local packaging, requirements-only, dist-only, and combined projects | Implemented | Exact-directory discovery; dist.json owns custom publication; project tests |
| Bounded architecture refactor | Implemented | Central CLI, shared policy, separate dist command/domain modules, journaled package publication; [architecture audit](architecture.md) |
| Configurable compatibility-scope libraries and bins | Implemented | Eight DISTMAN path templates, packaged fallback, active overrides, custom-layout tests |
| Complete wheel contents and ownership | Implemented | Per-package targets, central ownership/inventory, metadata, resources, scripts, RECORD, namespaces, collisions, and integrity checks |
| Shared cross-platform generated entrypoints | Implemented | POSIX `tool` plus Windows `tool.exe`; combined/sequential installs, upgrades, removal, and idempotency tests |
| Retained dependency validation | Implemented | Configured runtime-root discovery, recorded target scopes, transitive shared dependencies, conflict rejection |
| Dry run and revision publication | Implemented with limits | No deployment writes on preview; exception rollback and persisted recovery for package publication; no global cross-root transaction |
| Deployment list/status and metadata consolidation | In progress | New package metadata is centralized; list/status and migration of legacy dist/embedded records remain |
| Environment-first installation | Implemented | Envstack owns activation; stable runtime library/bin paths are the packaged default; custom package/version templates remain opt-in |
| `--env` environment installation / creation | Not planned in this slice | Active envstack policy selects the deployment; the reserved flag should be removed or reconsidered separately |
| Recipe selection, versioned environment files, catalog fetching | Proposed | No `--recipe` implementation or validated catalog releases |
| Archive/vendor acquisition | Proposed | Archive and vendor-specific acquisition need separate implementations |

The reserved `--env` option has no implementation and is not required for the
environment-first model. Envstack selects the environment before Distman starts.
Environment creation, if added later, is a separate operation and must not be
introduced by silently changing the reserved flag's meaning.

## Validation and remaining checks

Automated coverage lives in `tests/test_install.py` and the CLI, distribution,
and cache tests. It includes launcher coexistence, upgrades, ownership, rollback,
target-specific dependencies, and idempotency. Formatting and lint use Black,
isort, and flake8.

Live Linux checks include Pygments shared installation and NumPy 1.24.4 runtime
bin placement with `f2py` activation on Python 3.8. Windows and all-platform cowsay
previews succeeded against the existing Linux deployment.
Fixture tests cover both launcher forms and their metadata. The passing native
Windows CI tests execute console launchers for wheel and local-project installs,
checking output and successful exit. GUI execution and broader interpreter lookup,
argument, and path-with-spaces scenarios remain unverified. These direct-install
checks are not catalog certification.

Validation evidence and remaining tooling work:

- [x] Build a wheel and install `distman[install]` into a clean Python 3.8 environment
  outside the checkout, using released envstack 1.0.5 and pathbase 0.2.0. Verify
  imports come from site-packages, the packaged distman.env is present, pip check
  passes, and dist/distman entry points load without checkout paths.
- [x] From that wheel installation, preview and install Pygments 2.19.2 using the
  packaged fallback policy and an isolated DEPLOY_ROOT. Verify imports, distribution
  metadata, and pygmentize execution; reinstall with zero new revisions; uninstall
  and verify the library and command are removed. The preview creates no deployment
  root. No studio deployment or sibling source checkout participates.
- [x] Maintainer confirmed the configured CI matrix passes: Linux Python 3.8–3.14,
  macOS and Windows Python 3.11.
- [x] Execute generated Windows console launchers in native CI, verifying output
  and successful exit for wheel and local-project installs.
- [ ] Extend native Windows checks to GUI launchers, interpreter lookup, arguments,
  paths with spaces, and nonzero exit codes.
- [ ] Add a Black/isort/flake8 CI gate; the current workflow runs pytest only.
- [ ] Confirm live NumPy reinstall idempotency; fixture idempotency is already covered.

Environment-scoped runtime paths are the next installer policy slice. Shell activation
and reusable environment examples belong to envstack rather than a Distman subcommand.

Recipe/catalog/archive work below remains proposed follow-up work. No new
manifest format, package solver, or hosted registry is required for the wheel installer.

## Install and upgrade semantics

The agreed contract uses the selected deployment's receipts as installed state.
Configuration through ENVPATH, distman.env, and active root/path overrides selects
that deployment. The environment should be selected before installation, but Distman
does not infer installed state from the running interpreter's imports or `sys.path`.
Development, test, production, and project deployments
may contain different packages and versions. Distinct names alone do not isolate
state: configurations pointing at the same library/bin roots share ownership.

| Operation | Intended behavior |
|---|---|
| `install PACKAGE` | Retain a satisfactory installed version; install missing packages and target variants |
| `install PACKAGE==VERSION` | Satisfy the explicit version, including an upgrade or downgrade when necessary |
| `install -U PACKAGE` / `--upgrade` | Select the latest compatible version permitted by the request and configured sources |
| Dependencies | Prefer satisfactory deployed versions; change them when required by the requested operation and reject conflicts with retained consumers |

This is not current behavior: resolution currently uses pip's `--ignore-installed`
and does not supply deployment receipts to the solve. An unpinned install can
therefore upgrade packages without an explicit upgrade flag. Adding an alias for
`-U` is insufficient; installed-state-aware resolution must be implemented using
pip tooling without introducing a separate solver.

Shared upgrades replace library contents in DISTMAN_SHARED_LIB_PATH and generated
entrypoints in DISTMAN_SHARED_BIN_PATH together, preserving supported launcher
variants and removing obsolete commands. Under the default policy, runtime
upgrades switch independently managed targets inside the active environment's stable
runtime library and bin containers. Distman does not change PYTHONPATH, PATH, or
envstack files; the environment defines those stable paths before installation.
Package/version tokens in custom runtime templates retain isolated behavior and
require separate version selection by the environment.

Implementation and acceptance work:

- Discover managed state only through the selected policy; report the effective
  deployment and changed library/bin roots. Never infer deployed packages from
  distman's interpreter environment or a different tier's fallback paths.
- Preserve compatible deployed versions during pip resolution, including transitive
  dependencies. Document how version preferences are represented and how resolution
  changes them when a request requires it.
- Under a package/version-isolated runtime policy, define deterministic reuse or
  an ambiguity diagnostic for multiple installed binary versions; do not infer the
  active application version from installation.
- Preserve explicit requirements, constraints, target compatibility, and local-project
  rebuild behavior. An installed version does not justify skipping changed local source.
- Test no-upgrade installs when a newer wheel exists; explicit upgrades/downgrades;
  dependency changes only when required; retained-consumer conflicts; new target
  variants; launcher upgrades; dry runs; and idempotency.
- Test independent dev/test/prod/project roots with different versions, an unrelated
  package installed in distman's interpreter, and intentionally shared deployment paths.

## Package lifecycle follow-ups

`distman uninstall` is implemented. Normal removal unlinks the selected package's
individual targets and records null selections while retaining numbered payloads.
`--delete` additionally removes matching inactive payload revisions, either during
removal or as a later cleanup after the active links have already been removed.
Exact package pins and runtime filters narrow selection; dependency checks protect
retained consumers unless `--force` is explicit. Partial shared-runtime removal keeps
library targets and removes generated launcher forms only when no retained platform
needs them. Shared container directories are never replaced with empty tombstone
revisions. Dependencies are not automatically removed. See
[package removal](../install.md#removing-packages).

Remaining lifecycle work includes list/status, explicit snapshot rollback, history
pruning, legacy metadata migration, and stronger native/network-filesystem validation.

Source-distribution fallback is another proposed extension. Named-package acquisition
currently requires prebuilt wheels, while local projects can be built into wheels.
Host source fallback could build a temporary wheel and reuse staging/publication.
Cross-target builds must not substitute host binaries for foreign artifacts; any
built wheel must match its selected targets. Build policy and a prebuilt-only option
need a separate design and tests.

## Ownership, verification, and recovery findings

Current behavior and limits:

- New package target records live under `${DEPLOY_ROOT}/.distman/targets/` and contain
  inventory, selected payload, ownership, provenance, dependencies, and runtimes.
- Incremental snapshots and operation journals under `.distman/` record activation,
  metadata-only selection changes, and unlinks. One deployment-wide writer lock
  serializes cooperating install, uninstall, and dist processes.
- Shared library/bin paths are containers. Their children have independent active
  links and numbered revisions, so removing or upgrading one distribution does not
  copy or revise the entire shared tree.
- Standard `.dist-info` remains package content. New package writes do not create
  `.distman-install.json`; the legacy reader remains for older deployments. Legacy
  `.<target>.dist` writes still need migration into central records.
- Missing/corrupt central metadata or an active link differing from its selected
  payload fails mutation preflight. Reconstructing provenance from payload bytes
  alone remains a separate recovery design.
- Hashing uses standard-library hashlib in streamed blocks. Publication inventories
  changed targets only; a future full status scan remains explicit.

### Deployment inventory and status (proposed)

Provide read-only operations for the deployment selected by installation policy,
including independent development, production, test, and project roots. These must
not depend on packages being activated on the running interpreter's PYTHONPATH.
Command names below are proposals, not implemented CLI options.

| Operation | Purpose | Baseline |
| --- | --- | --- |
| `distman list` | List installed packages and distributed targets, active revisions, versions, source when recorded, runtime targets, and deployment paths | Recorded ownership and distribution metadata; no full content scan |
| `distman status` | Report modified, missing, and untracked files, changed modes or active links, and missing/corrupt metadata | Recorded hashes, modes, ownership, and revision identity |
| Optional verification operation | Verify a saved snapshot or a transferred deployment, optionally using hashio | Explicitly selected snapshot and root mapping |

Keep package versions distinct from dist revision numbers. Include both installer
packages and ordinary dist targets, showing unavailable provenance explicitly.
Legacy metadata must be associated with the exact active revision before presenting
it as that revision's source; a new scan cannot establish historical provenance.
Legacy targets without content baselines must report verification as unavailable.

Status must collect diagnostics across roots even when normal install validation
would stop at the first damaged receipt. Do not report a root as clean when its
metadata is missing, invalid, or insufficient. Hash managed file contents for a
full status check so edits with preserved timestamps are detected. An optional fast
mode must identify its weaker guarantees. The cache generation marker cannot detect
external edits because those edits do not update it.

Distinguish added/untracked files from owned files; a scan must not claim ownership.
Document exclusions such as generated bytecode and verification output. Compare
symlink identity separately from target contents and detect changes during a scan
rather than presenting an inconsistent observation as clean. Report divergence from
the baseline without claiming whether a human or another program caused it.

Listing and status must not repair metadata, refresh baselines, or modify deployment
files. Define machine-readable output and exit statuses for clean, changed, and
unverifiable/error results. Test missing and edited files, preserved timestamps,
mode/link changes, corrupt metadata, untracked files, and independent policy roots.

### Supplemental hashio snapshots

Keep hashlib as the baseline; evaluate optional hashio integration for independent
inventory, verification, transfer checks, and diagnostics. Hashio's manifest remains
supplemental evidence rather than a replacement for package ownership records.
Its own format can be imported through an adapter without becoming distman's
installation schema or a new required configuration file.

Store optional snapshots beneath `${DEPLOY_ROOT}/.distman/verification/`, scoped by
managed root and revision, with an explicit snapshot destination for transfer use.
Exclude snapshot output from its own inventory. Keep the saved baseline immutable
during verification; creating or accepting a replacement baseline is a separate,
explicit operation. Missing hashio snapshots must not prevent installation, listing,
or receipt-based status checks.

Dependency review found that the published hashio 0.5.1 distribution declares
`lxml==5.3.0`, `tqdm==4.67.1`, and `xxhash==3.5.0`. The source tree's dependency
specification differs: it selects lxml 5.4.0 below Python 3.14 and 6.0.4 otherwise.
Use [published package metadata](https://pypi.org/pypi/hashio/0.5.1/json) when assessing
what installation actually requires, rather than assuming the source tree matches
the release. lxml and xxhash introduce native dependencies; tqdm is already used by
distman, but the exact pin narrows compatibility. Check wheel availability and
resolver compatibility across supported Python/platform targets before offering an
optional integration. No dependency compatibility matrix has been validated yet.
Keep standard-library hashlib for core status checks and do not make hashio a
required dependency. An external command or optional extra can supply the adapter;
choose that packaging after the compatibility checks.

The supplied sample contains 804 file entries, approximately 290 KB of JSON, with
xxh64 hashes, sizes, timestamps, inode/device identifiers, and names. Every entry
uses an absolute path under the legacy deployment's `lib/python/versions` tree;
it does not cover the installer's separate `tools/lib/python` root. No permission
modes or active symlink targets are recorded in this sample. The reported roughly
one-second scan is useful evidence for that workload, not a like-for-like benchmark
against strict installer validation.

For portable snapshots, use relative paths and an explicit source-root/destination-root
mapping. Hashio documents relative output and `--start` for relocation. Compare
content hashes and relevant permissions when transferring; inode/device identifiers,
access times, and change times need not remain equal across filesystems. Capture
active links, revision layout, and ownership records as part of a deployment backup.
Byte verification alone does not make an installation relocatable: current external
script RECORD entries and receipts may contain absolute paths, and application
activation configuration may need explicit updates.

Hashio's documented verification can accept matching modification times rather
than rehashing bytes. Define separate fast verification and full byte-verification
modes; do not treat cached/stat-only checks as equivalent to a strict integrity scan.
Test preserved timestamps with changed bytes, exclusions, symlinks, executable modes,
and missing/extra files before using it in destructive-operation preflight.
See the [hashio documentation](https://pypi.org/project/hashio/) for its API and
verification behavior.

Preserve the original snapshot before rescanning. Regeneration describes the files
as they exist now; it does not prove that changes were intended or restore missing
provenance. Keep wheel artifact identity separate from observed filesystem state.
A checksum documents content relative to a baseline, not who installed it or why.

### Recovery and rebuild workflow (proposed)

Design explicit inspect/verify, metadata recovery, and artifact rebuild operations;
command names remain undecided. Recovery must be usable when normal install
preflight cannot load its receipts.

1. Report missing/corrupt records, changed/missing/extra files, ownership ambiguity,
   and inconsistent active links without making changes.
2. Prefer restoring metadata from a backup for the exact revision, or restoring a
   complete known-good revision. Validate ownership and content before activation.
3. Where backups are unavailable, use installed `.dist-info/METADATA` and `RECORD`
   plus independently verified original wheels as reconstruction evidence. Account
   for generated launchers, external bins, target selection, and file modes. Do not
   invent missing provenance or claim unowned files from a directory scan.
4. If reconstruction is ambiguous, report unresolved ownership and rebuild from
   selected artifacts into a separate clean managed root. Keep the existing tree
   available until the rebuilt deployment is validated and explicitly activated.
5. Preview recovery changes, preserve damaged metadata for diagnosis, and publish
   replacements with the same locking and rollback guarantees as installation.

Acceptance coverage must include missing receipts, invalid JSON, stale metadata,
modified files with preserved timestamps, overlapping ownership, missing artifacts,
independent deployment environments, paired library/bin restoration, interrupted
recovery, and transfer to a different root. Preserve backups independently of the
active deployment; a single metadata file must not become the only recovery source.

## Snapshots and recovery direction

Use the [deployment state contract](deployment-state.md) for incremental timestamped
snapshots, pre-publication journals, optional audit manifests, and failure recovery.
The installer directory publisher has the journaled foundation; legacy dist and
historical metadata migration remain outstanding. Normal operations record changed
targets without scanning the whole deployment. Whole-root rollback, portable export,
and optional hashio audits build on this model but are not implemented commands.

## Unified deployment metadata (proposed)

Consolidate legacy target metadata, installer ownership, and the cache generation
marker behind one versioned metadata contract. The concrete proposal uses target
and immutable revision records beneath `${DEPLOY_ROOT}/.distman/`, with operation
records for interrupted publication and a cache invalidation token. See the
[architecture audit](architecture.md#proposed-metadata-layout-and-compatibility)
for the layout, legacy read policy, writer upgrade requirement, and implementation
sequence. This supersedes the initial single `state.json` sketch; current metadata
locations remain unchanged. Benchmark inventory storage and test recovery before
migration. Optional verification snapshots remain separate from ownership records.

The central state must retain immutable ownership inventories for historical
revisions, so rollback still restores the correct package/dependency information.
Define how active symlinks and state stay consistent after interrupted publication,
and serialize concurrent updates from dist, install, uninstall, and cache tooling.
Explicitly address custom destinations outside DEPLOY_ROOT and destinations shared
by multiple policies; a root-local index must not create conflicting ownership.
Measure metadata size and cache-check costs before finalizing a single-file format.

Provide backward-compatible reads of `.<target>.dist`, `.distman-install.json`, and
`.distman/epoch`, with a tested migration before stopping legacy writes. Test
rollback, cache freshness, concurrent writers, interrupted operations, and old
deployments. Consolidation is broader than renaming the installer receipt file.

### Shared network deployments (proposed)

Multi-host access to shared network storage is a primary deployment use case.
Install/uninstall and modifying dist operations now share a deployment-root writer
lock with bounded waiting and owner diagnostics. Planning reads state after acquiring
that lock. Transitional per-target locks still reject older concurrent installers
immediately. Cache-destination coordination remains outstanding; see the
[implementation progress](architecture.md#first-infrastructure-slice-implementation-progress).
Address overlapping paths, aliases, cross-user permissions, stale locks, disconnects,
and interrupted publication. Do not reclaim a lock solely because it is old or a
remote PID cannot be inspected. Validate concurrency on supported NFS/SMB setups;
a lock file alone does not establish network safety.

Avoid a required multi-client SQLite database on the deployment share. SQLite
explains its [network filesystem caveats](https://www.sqlite.org/useovernet.html)
and [WAL same-host requirement](https://www.sqlite.org/wal.html). Preserve portable
metadata and operation without a database service. Filesystem publication still
needs coordination and recovery regardless of the metadata storage format.

### Dashboard direction (long-term, optional)

A deployment dashboard is a long-term goal, not an installer requirement or a
release gate. A separate service could mount a deployment read-only and build a
query index, optionally using PostgreSQL and containers. Its database would be
rebuildable from deployment metadata; CLI operation would not depend on it.
No dashboard implementation or service dependency is planned for this work.

Keep metadata discoverable and versioned so a future service can bootstrap by
pointing at a managed deployment root. Legacy or unmanaged files must show unknown
ownership/provenance when evidence is unavailable. A future index could poll small
change markers and refresh changed revision records instead of repeatedly scanning
every file. Marker publication needs a concurrency/recovery contract; the current
epoch is not a durable event journal. Periodic metadata reconciliation would still
be needed after missed updates, interrupted publication, or rollback.

Inventory freshness and content verification are separate: external edits do not
update distman change markers. Scheduled or requested status scans would detect
those changes. Show last successful index refresh and content verification times,
coverage, and stale/unreachable states rather than promising instantaneous status.
These are future design considerations, not reasons to migrate storage now.

## Delivery boundary and follow-ups

The original [package installation issue](https://github.com/rsgalloway/distman/issues/91)
is covered by pip-backed requirements and local-project acquisition, compatible
wheel selection, configurable compatibility-scope paths, preserved metadata and
ownership, dry runs, idempotency, documented module boundaries, and regression
tests. Existing dist.json publication remains available. Package uninstall,
cooperating-writer locks, and journaled package recovery extend that scope.

Two compatibility changes are intentional: use `distman cache` instead of the
removed `distcache` executable, and update internal Python imports for the new
module layout. No external Python API consumers are known. The `dist` executable,
configuration formats, and documented transform callable paths remain supported.

The following work needs separate tracking and is not claimed as implemented:

- Installed-state-aware resolution and explicit `-U` upgrades. Ordinary unpinned
  installs can currently upgrade; document that behavior until both change together.
- Deployment `list` and `status`, including unknown or corrupt metadata diagnostics.
- Consolidating receipts and legacy dist info under `.distman/`, with limited legacy
  reads and no new legacy writes after migration. Existing writers still use the
  old records alongside the new journal/snapshot foundation.
- Migrating legacy dist publication to journaled recovery, full-root rollback,
  metadata reconstruction, and optional audits. `recover` handles interrupted
  package publication; it is not a general backup or repair command.
- Host source-build fallback for named packages and recipe/catalog acquisition.
  Environment-scoped runtime paths are planned below; Distman activation and automatic
  activation-file generation are no longer planned.
- Broader Windows launcher checks, network-share validation, and lint enforcement
  in CI. Passing local or native CI tests do not certify network filesystem durability.

These follow-ups preserve the broader roadmap without making it a prerequisite
for the initial wheel installer. Exact later release assignments remain open.
General distribution operations, target hashing, diff, configuration includes,
post-deployment steps, and file-sequence support remain independent unless they
fix a demonstrated installer or regression requirement. Internal ownership hashes
do not establish completion of a general target-hashing feature.

## Independent installation operations

Direct package installation remains available for compatible packages from PyPI or
configured pip sources, whether or not a catalog recipe exists:

```bash
# Existing commands
distman install numpy
distman install 'numpy==2.2.6'
distman install -r requirements.txt
distman install ./myapp
```

Direct installation resolves and publishes wheels; it does not promise a curated
runtime environment file. Local projects retain their existing packaging,
requirements, and dist.json behavior.

Recipe installation explicitly selects an integration maintained by a project,
a studio, or the public catalog:

```bash
# Proposed commands
distman install --recipe numpy@2.2.6
distman install --recipe numpy@2.2.6 --platform linux --python 3.11
distman install --recipe ./recipes/numpy/2.2.6 --dryrun
```

Use an explicit recipe mode rather than adding another meaning to bare names.
`numpy==2.2.6` remains pip requirement syntax; `numpy@2.2.6` is a catalog selector
only with `--recipe`. Initially require an exact catalog package version. Recipe
mode must reject combinations with positional package/project inputs, `--project`,
`-r`, or `--env`; its requirements come from the recipe. Missing recipes fail
clearly and never silently fall back to PyPI. Missing catalog entries never block
direct package installs.

Both modes reuse staging, ownership validation, policy, and publication. Shared
options include runtime selection, dry run, confirmation, and verbosity. Package
specific source mappings belong in recipes, not new per-package CLI flags.

## Catalog and authoring

Start with a separate Git repository named `distman-packages`, not a hosted
PyPI-like service or a growing collection embedded in distman's source tree.
Support local recipe directories first, then fetching a catalog at an explicit
Git revision. Public and private catalogs should use the same contract; catalog
configuration and revision-selection CLI syntax remain to be designed.

A wheel recipe is a directory of existing formats:

```text
numpy/
  2.2.6/
    requirements.txt
    numpy.env
    dist.json
```

- `requirements.txt` pins acquisition, for example `numpy==2.2.6`.
- `numpy.env` supplies ordinary envstack variables and runtime paths.
- `dist.json` publishes environment files and any custom outputs.

Users can author and test these files locally. Projects can eventually ship the
same files themselves. Loading integrations bundled in a downloaded wheel needs
an explicit discovery contract; ordinary wheel installation must not implicitly
execute a newly discovered recipe.

Do not introduce a separate recipe JSON format for wheel installation. Investigate
an acquisition extension to dist.json for archives only after examining concrete
non-wheel cases. Existing dist.json does not currently describe archive fetching.

## Package versions and recipe revisions

Version the complete recipe by upstream package version. `numpy@2.2.6` identifies
its environment, requirements, and distribution configuration together. A Git
revision separately identifies corrections to that recipe. Record both identities
with installation provenance so a recipe can be reproduced after catalog updates.

Validate that the pinned package and the environment's default version agree.
Generation or validation should prevent these values drifting. Preserve runtime
overrides such as NUMPY_VERSION and NUMPY_ROOT.

Multiple installed package versions must retain their corresponding environment
files. Define an explicit default for an unqualified `include: [numpy]` and a way
to select a particular version using existing envstack discovery/include behavior.
The deployed layout and selection convention need validation before implementation;
this plan does not assume envstack understands `numpy@2.2.6` includes. Package
versions, recipe revisions, and distman deployment revisions remain distinct.

## Environment-first runtime policy

Envstack selects and activates the environment before Distman runs:

```bash
envstack dev
distman install numpy
```

The active values of `ENV`, `DEPLOY_ROOT`, `TOOLS_ROOT`, and `DISTMAN_*` select the
managed state and installation paths. Distman must not implement a second shell
activation layer, generate package env files for ordinary wheels, or silently choose
another environment after a conflict.

A normal environment represents one compatible platform, architecture, and Python
runtime and exposes one active version of each distribution. Separate environments
are the default way to use incompatible package sets. Stable container paths make
newly installed packages visible without editing or reloading the environment:

```yaml
DISTMAN_SHARED_LIB_PATH: ${TOOLS_ROOT}/lib/python
DISTMAN_PYTHON_LIB_PATH: '{TOOLS_ROOT}/python{python_version}/lib/python'
DISTMAN_PLATFORM_LIB_PATH: '{TOOLS_ROOT}/{platform}/{arch}/lib/python'
DISTMAN_RUNTIME_LIB_PATH: '{TOOLS_ROOT}/{platform}/{arch}/python{python_version}/lib/python'
DISTMAN_SHARED_BIN_PATH: ${TOOLS_ROOT}/bin
DISTMAN_PYTHON_BIN_PATH: '{TOOLS_ROOT}/python{python_version}/bin'
DISTMAN_PLATFORM_BIN_PATH: '{TOOLS_ROOT}/{platform}/{arch}/bin'
DISTMAN_RUNTIME_BIN_PATH: '{TOOLS_ROOT}/{platform}/{arch}/python{python_version}/bin'
```

The envstack environment adds its resolved runtime, platform, Python, and shared
library paths to `PYTHONPATH`, in that order, and does the same for `PATH`. It must also select a compatible Python
interpreter. Distman formats runtime tokens during installation and publishes every
wheel-owned package, module, metadata directory, data target, and command as an
independently versioned target in the corresponding stable container.

Wheel tags determine whether publication uses the shared, Python, platform, or
runtime boundary. Generated and wheel-provided scripts use the matching bin scope.
Existing ownership, collision, dependency, journaling, and rollback checks apply to
each independent target. Stable-ABI wheels such as `cp310-abi3-win_amd64` share one
platform/architecture container across compatible selected Python runtimes.

Custom scope templates preserve the side-by-side package/version model:

```yaml
DISTMAN_SHARED_LIB_PATH: '{TOOLS_ROOT}/{package}/{version}/lib/python'
DISTMAN_PYTHON_LIB_PATH: '{TOOLS_ROOT}/{package}/{version}/python{python_version}/lib/python'
DISTMAN_PLATFORM_LIB_PATH: '{TOOLS_ROOT}/{package}/{version}/{platform}/{arch}/lib/python'
DISTMAN_RUNTIME_LIB_PATH: '{TOOLS_ROOT}/{package}/{version}/{platform}/{arch}/python{python_version}/lib/python'
DISTMAN_SHARED_BIN_PATH: '{TOOLS_ROOT}/{package}/{version}/bin'
DISTMAN_PYTHON_BIN_PATH: '{TOOLS_ROOT}/{package}/{version}/python{python_version}/bin'
DISTMAN_PLATFORM_BIN_PATH: '{TOOLS_ROOT}/{package}/{version}/{platform}/{arch}/bin'
DISTMAN_RUNTIME_BIN_PATH: '{TOOLS_ROOT}/{package}/{version}/{platform}/{arch}/python{python_version}/bin'
```

This advanced policy intentionally requires user-authored envstack composition to
select package versions and their dependency paths. Distman must not infer an active
version from the newest directory. Direct install, uninstall, list, status, and
restore still use centralized ownership under the selected `DEPLOY_ROOT`.

Generated entrypoints must continue to support compatible POSIX and Windows forms.
Sequential target additions preserve existing variants; upgrades regenerate recorded
variants and remove obsolete commands. Runtime-specific commands live in the stable
runtime bin by default, so adding another package requires no PATH update.

Ordinary wheel installation does not write `.env` files. Additional package variables,
plugin paths, license configuration, non-wheel acquisition, and other custom
integration remain separate work. Envstack should maintain the canonical activation
examples; Distman documents the policy variables it consumes.

Implemented and validated in this slice:

- Stable per-runtime packaged defaults requiring no package-specific env files.
- Independent runtime-wheel targets in default and custom layouts.
- Package/version path templates with retained lifecycle coverage.
- Default-layout install, import, entrypoint, upgrade, and uninstall coverage.
- Existing advanced-layout dependency, recovery, collision, and deletion coverage.

Remaining release validation:

- Run the suite on Linux, macOS, and Windows, including paths with spaces.
- Remove or separately redesign the unused `--env` flag; do not make it an implicit
  activation command.

See [environment-first installation](activation.md) for the policy decision and
acceptance criteria.

## Replacing custom acquisition scaffolding

| Existing responsibility | Planned replacement |
|---|---|
| Repeated wheel fetch scripts | Current pip-backed wheel acquisition and complete wheel installation |
| Repeated platform/Python selection | Shared runtime selection |
| Downloaded staging trees | Temporary acquisition and staging |
| Central tool distribution mappings | Direct wheel publication and centralized ownership; recipe-local dist.json only for custom assets |
| Package environment files | Eliminated for ordinary wheel imports and entrypoints; retained only for real package settings |
| Platform-specific binary downloads | Shared archive acquisition configured by recipes |
| Exceptional vendor APIs/builds | Explicit adapter or recipe script interface, only when needed |

Aim to replace all routine wheel fetch/deploy scaffolding directly. Preserve
package-specific knowledge in recipes only when acquisition or runtime integration
actually differs from standard wheel behavior. Do not preserve partial wheel
extraction as the default: wheel metadata and dependencies must remain intact.
Source builds, custom APIs, and special transformations require separate design
rather than arbitrary new install flags.

## Recipe and catalog delivery (proposed)

1. Keep NumPy and a second binary wheel as direct-install baselines. Test import,
   entrypoints, dependencies, runtime overrides, and custom path policy without
   recipes or package environment files.
2. Use FFmpeg to establish the first recipe contract for non-wheel acquisition:
   different platform providers, exact artifact identity, hashes, extraction, and
   publication. Download providers may offer builds that differ from a requested
   patch version; preserve actual artifact identity rather than claiming an exact
   match.
3. Define versioned custom environment deployment for integrations that have real
   runtime variables. Test coexisting versions, recipe corrections, rollback, and
   user-owned configuration.
4. Add Git catalog acquisition with revision provenance and public/private sources.
   Test missing entries, invalid recipes, and explicit source selection.
5. Migrate additional package integrations only as their nonstandard acquisition or
   runtime needs are covered.

Keep existing transaction limits visible: package publication and legacy dist
publication are separate operations today. Recipe support must not claim atomic
installation of packages and environment files without implementing it.

The public [package catalog](../packages.md) lists validated recipe versions and target
coverage once available. It is not an allowlist for direct Python installation.
