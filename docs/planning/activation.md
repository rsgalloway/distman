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
DISTMAN_PYTHON_LIB_PATH: '{TOOLS_ROOT}/python{python_version}/lib/python'
DISTMAN_PLATFORM_LIB_PATH: '{TOOLS_ROOT}/{platform}/{arch}/lib/python'
DISTMAN_RUNTIME_LIB_PATH: '{TOOLS_ROOT}/{platform}/{arch}/python{python_version}/lib/python'
DISTMAN_SHARED_BIN_PATH: ${TOOLS_ROOT}/bin
DISTMAN_PYTHON_BIN_PATH: '{TOOLS_ROOT}/python{python_version}/bin'
DISTMAN_PLATFORM_BIN_PATH: '{TOOLS_ROOT}/{platform}/{arch}/bin'
DISTMAN_RUNTIME_BIN_PATH: '{TOOLS_ROOT}/{platform}/{arch}/python{python_version}/bin'
```

The corresponding envstack environment adds the resolved paths from most specific to
least specific: runtime, platform, Python, then shared. Because those container paths remain stable,
installing another wheel does not require editing or reloading the environment.
Distman publishes each wheel-owned package, module, metadata directory, data target,
and command independently inside those containers. When split distributions contribute
to one regular package tree, Distman composes that package target while retaining
per-distribution file ownership.

The environment must select a Python interpreter compatible with its runtime path.
Distman validates wheel tags, `Requires-Python`, recorded dependencies, and retained
consumers before publication; activation itself does not solve packages.

### Runtime metadata

Envstack 1.1.0 injects reserved runtime metadata during every load:
`ENVSTACK_PLATFORM`, `ENVSTACK_ARCH`, and `ENVSTACK_PYVERSION`. The default
example uses those values to activate the current interpreter's concrete paths
without command substitution, `ALLOW_COMMANDS`, or manually exported runtime
variables. Architecture aliases are normalized to Distman's `x86_64` and `arm64`
names.

The Python value describes the interpreter running envstack. Applications embedding
a different interpreter must supply an environment resolved for that interpreter or
override the concrete activation paths explicitly. This remains environment-level
setup and does not justify generating one env file per installed package.

## Installation policy

Distman chooses one of four publication scopes from wheel tags. Universal wheels use
the shared container; interpreter-specific portable wheels use the Python container;
platform/architecture wheels with stable ABI tags use the platform container; exact
ABI wheels use the runtime container. Scripts use the corresponding bin scope. Every
scope uses the same independent-target publication model.

Package/version isolation remains an advanced opt-in encoded directly in all scope
templates:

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
commands should also show resolved compatibility-scope containers and policy sources.
It must not silently create or activate another environment when dependency
validation fails.

## Acceptance criteria

- Running `distman install PACKAGE` inside an envstack environment installs into
  that environment's configured deployment and runtime paths.
- Shared, Python-specific, platform-stable, and exact-runtime wheels and their
  dependencies are importable without generated package env files.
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
