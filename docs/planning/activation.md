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
are installed. The proposed default layout is:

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
and command independently inside those containers.

The environment must select a Python interpreter compatible with its runtime path.
Distman validates wheel tags, `Requires-Python`, recorded dependencies, and retained
consumers before publication; activation itself does not solve packages.

## Installation policy

`DISTMAN_TARGET_PATH` should no longer be present in the packaged default policy.
When it is absent, a runtime-specific wheel uses `DISTMAN_RUNTIME_LIB_PATH` as its
publication container, with scripts published into `DISTMAN_RUNTIME_BIN_PATH`.
This matches the existing independent-target behavior used by shared pure-Python
packages.

An explicit `DISTMAN_TARGET_PATH` remains an advanced opt-in for isolated
package/version roots:

```yaml
DISTMAN_TARGET_PATH: '{TOOLS_ROOT}/{package}/{version}'
DISTMAN_RUNTIME_LIB_PATH: '${DISTMAN_TARGET_PATH}/{platform}/{arch}/python{python_version}/lib/python'
DISTMAN_RUNTIME_BIN_PATH: '${DISTMAN_TARGET_PATH}/{platform}/{arch}/python{python_version}/bin'
```

That policy intentionally permits side-by-side package versions. Users choosing it
must compose the selected package and dependency paths into their envstack
environments. Distman must not guess which installed version should be active.

## Environment files

Ordinary wheel installation must not generate or modify user-authored `.env` files.
The environment's stable paths already make standard Python libraries and commands
available. Distman should not infer shell configuration from wheel contents.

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
- Pure and runtime-specific wheels are importable without generated package env files.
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

## Implementation sequence

1. Make `DISTMAN_TARGET_PATH` optional and default runtime publication to
   `DISTMAN_RUNTIME_LIB_PATH`.
2. Change the packaged policy to stable per-runtime library and bin containers.
3. Update composition, ownership, upgrade, uninstall, and collision tests for
   independently versioned runtime targets.
4. Preserve and test the explicit package/version-isolated policy.
5. Update Distman policy documentation and move activation examples or their primary
   maintenance to envstack.
6. Validate live imports and entrypoints in activated Linux, macOS, and Windows
   environments.
