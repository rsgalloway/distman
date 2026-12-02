# Environment-first installation

## Decision

Envstack owns environment selection, shell activation, command execution, nesting,
and restoration. Distman should not add `activate` or `deactivate` commands that
wrap those responsibilities.

The canonical interactive workflow is:

```bash
envstack dev
distman install numpy
```

The activated environment supplies `ENV`, `DEPLOY_ROOT`, `TOOLS_ROOT`, and any
`DISTMAN_*` path-policy overrides. Distman already gives active values precedence,
so install, uninstall, dist, undist, recovery, status, and restoration can operate
on the selected environment without a second activation layer.

Automation can use envstack's existing command execution form:

```bash
envstack dev -- distman install numpy --yes
```

Envstack should maintain the reusable activation examples and shell behavior.
Distman documents the variables it consumes and reports the effective deployment
root and target paths.

## Environment contract

An environment represents one compatible platform, architecture, and Python
runtime unless its policy explicitly defines a broader matrix. Like a virtualenv
or Conda environment, it normally exposes one active version of each distribution.
Separate envstack environments are the normal way to select incompatible package
sets or versions.

The active environment must define stable library and command paths before packages
are installed. The default layout is:

```yaml
DISTMAN_SHARED_LIB_PATH: ${TOOLS_ROOT}/lib/python
DISTMAN_SHARED_BIN_PATH: ${TOOLS_ROOT}/bin
DISTMAN_RUNTIME_LIB_PATH: '{TOOLS_ROOT}/{platform}/{arch}/python{python_version}/lib/python'
DISTMAN_RUNTIME_BIN_PATH: '{TOOLS_ROOT}/{platform}/{arch}/python{python_version}/bin'
```

The corresponding envstack environment adds its resolved shared and active-runtime
paths to `PYTHONPATH` and `PATH`. Because those container paths remain stable,
installing another wheel does not require editing or reloading the environment.
Distman publishes each wheel-owned package, module, metadata directory, data target,
and command independently inside those containers. When split distributions contribute
to one regular package tree, Distman composes that package target while retaining
per-distribution file ownership.

The environment must select a Python interpreter compatible with its runtime path.
Distman validates wheel tags, `Requires-Python`, recorded dependencies, and retained
consumers before publication; activation itself does not solve packages.

### Runtime metadata

The remaining setup friction is selecting the active platform, normalized
architecture, and Python major/minor for envstack's concrete `PYTHONPATH` and
`PATH` values. The preferred follow-up is for envstack to expose reserved,
normalized runtime metadata as proposed in its runtime-metadata issue. The default
environment can then derive its concrete runtime paths without command substitution,
`ALLOW_COMMANDS`, or manually exported `PYVERSION` and `PYARCH`.

The Python value must describe the interpreter selected by the activated environment,
not an unrelated interpreter used to run envstack. Until that contract exists, the
examples accept explicit runtime values. This is environment-level setup and does
not justify generating one env file per installed package.

## Installation policy

A runtime-specific wheel uses `DISTMAN_RUNTIME_LIB_PATH` as its publication
container, with scripts published into `DISTMAN_RUNTIME_BIN_PATH`. The packaged
defaults are stable per-runtime containers and use the same independent-target
behavior as shared pure-Python wheels.

Package/version isolation remains an advanced opt-in encoded directly in those
runtime templates:

```yaml
DISTMAN_RUNTIME_LIB_PATH: '{TOOLS_ROOT}/{package}/{version}/{platform}/{arch}/python{python_version}/lib/python'
DISTMAN_RUNTIME_BIN_PATH: '{TOOLS_ROOT}/{package}/{version}/{platform}/{arch}/python{python_version}/bin'
```

That policy intentionally permits side-by-side package versions. Users choosing it
must compose the selected package and dependency paths into their envstack
environments. Distman must not guess which installed version should be active.

## Environment files

Ordinary wheel installation must not generate or modify user-authored `.env` files.
The environment's stable paths already make standard Python libraries and commands
available, including transitive dependencies installed into those containers.
Distman should not infer shell configuration from wheel contents.

Packages needing additional runtime variables, plugin paths, license settings,
non-wheel acquisition, or other custom integration remain separate future work.
Those integrations may publish ordinary envstack files, but they are not required
for direct PyPI wheel installation.

## Policy discovery and diagnostics

The selected environment is determined before Distman starts. Policy precedence
remains:

1. Active `ROOT`, `ENV`, `DEPLOY_ROOT`, `TOOLS_ROOT`, and `DISTMAN_*` variables.
2. A discoverable `distman.env` loaded through envstack.
3. Packaged standalone defaults.

Distman must report the effective deployment root. Dry runs and future diagnostic
commands should also show resolved shared/runtime containers and policy sources.
It must not silently create or activate another environment when dependency
validation fails.

## Acceptance criteria

- Running `distman install PACKAGE` inside an envstack environment installs into
  that environment's configured deployment and runtime paths.
- Pure and runtime-specific wheels and their dependencies are importable without
  generated package env files.
- Console entrypoints are available through stable environment bin paths.
- One active package version per compatible environment is the default policy.
- Separate environments can contain different package versions without sharing
  ownership accidentally.
- The package/version-isolated layout remains available through explicit custom policy.
- Install, uninstall, list, status, restore, dist, and undist resolve the same active
  deployment policy.
- Dependency and compatibility failures leave active targets unchanged and recommend
  selecting or creating another envstack environment when appropriate.
- Linux, macOS, and Windows layouts and path separators are covered.
- Envstack examples demonstrate default and custom layouts; Distman does not implement
  shell activation or deactivation.

## Implementation status

- Implemented stable per-runtime defaults with no package-specific environment files.
- Runtime wheels decompose into independently versioned targets in every layout.
- Package/version isolation is expressed through custom runtime path templates.
- Distman policy and activation examples describe the environment-first workflow.
- Unit coverage validates install, import, entrypoints, upgrade, and uninstall.
- Linux, macOS, and Windows CI validation remains required before release.
