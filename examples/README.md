# Installation and activation examples

These configurations keep deployment policy and runtime paths together, with
TOOLS_ROOT defined once per layout. They use the current deployment commands, without
requiring the proposed recipe catalog.

## Two files, two jobs

- `distman.env` defines **installation policy** with tokenized path templates such
  as `{platform}`, `{arch}`, and `{python_version}`. Distman resolves them while
  installing each wheel.
- `tools.env` defines **activation paths**. Envstack resolves concrete paths for the
  current runtime and adds them to `PYTHONPATH` and `PATH`.

Both files use the same `DISTMAN_*` variable names so the active concrete paths
override the installation templates. Installation and activation therefore point at
the same containers. The flat example combines both jobs in one `default.env`; the
default example keeps them separate.

| Example | Files | Layout |
|---|---|---|
| [Flat](flat/default.env) | All settings in default.env; distman.env only includes default | All compatibility scopes share one root for one runtime |
| [Default](default/default.env) | default.env → tools.env → distman.env | Four compatibility scopes in stable containers |
| [NumPy](numpy/numpy.env) | A package environment layered over the default example | Advanced package/version-isolated binary layout |

## Shared PATH setup

Both base layouts add their configured runtime, platform, Python-specific, and shared
bin directories to PATH and library directories to PYTHONPATH. The installer writes wheel
entrypoints into those configured bin directories.

The default example contains no package-specific settings. NumPy is an optional,
separate example; it does not get included automatically by default.env.

## Before starting

Use a Python environment with `distman[install]` and envstack 1.1.0 or newer.
Envstack injects the current platform, normalized architecture, and Python major/minor
as reserved runtime metadata. From the distman checkout, save only the absolute
examples location:

```bash
DISTMAN_EXAMPLES="$PWD/examples"
```

Use one base layout at a time and select the same files for deployment and
activation through ENVPATH. Exported ROOT, ENV, DEPLOY_ROOT, TOOLS_ROOT, and
DISTMAN_* values still override file policy. Both base examples use the packaged
`~/.local/distman/${ENV}` deployment root and default to `ENV=prod`, so installing
with or without an example selects the same root and tier. The flat and layered
examples define different layouts; use one layout for a populated deployment rather
than switching between them. Commands below use a POSIX shell; envstack normalizes
search-path separators on Windows.

### Override ROOT and ENV

`ROOT` is the deployment base directory, and the default final root is
`${ROOT}/${ENV}`. Supply the same overrides for installation and launch:

```bash
ROOT=/studio/distman ENV=dev ENVPATH="$DISTMAN_EXAMPLES/default" \
  envstack -- distman install pyside6
ROOT=/studio/distman ENV=dev ENVPATH="$DISTMAN_EXAMPLES/default" \
  envstack -- pyside6-designer
```

Active values override `distman.env`. For a permanent configuration, define `ROOT`
and `ENV` in an envstack file included by both installation and application stacks.

## Flat

All configuration lives in `flat/default.env`, which includes nothing. A minimal
`distman.env` explicitly includes default; it contains no settings of its own.
Envstack does not automatically substitute default for a missing named stack.

The current envstack checkout retains include-tracking state across independent
loads, which can skip this include after distman's packaged policy has loaded it.
For now, explicitly activate the flat stack for installation as well as runtime:

```bash
cd "$DISTMAN_EXAMPLES/flat"
export ENVPATH="$PWD"
envstack -- distman install packaging --dryrun
envstack -- distman install packaging --yes
envstack -- python -c "import packaging; print(packaging.__file__)"
```

Every wheel compatibility scope uses `${TOOLS_ROOT}/lib/python`. No package-specific
environment file is needed. Use exactly one platform, architecture, and Python
runtime per root. Packages form one compatible environment; restore matching library and bin
revisions when rolling it back.
Change TOOLS_ROOT once in default.env to relocate both install and activation paths.

## Default

The layered configuration separates responsibilities without duplicating roots:

```text
default.env
  tools.env       shared PATH and PYTHONPATH
    distman.env   roots and deployment policy
```

```bash
cd "$DISTMAN_EXAMPLES/default"
export ENVPATH="$PWD"
envstack -- distman install packaging --dryrun
envstack -- distman install packaging --yes
envstack -- python -c "import packaging; print(packaging.__file__)"
envstack tools -r TOOLS_ROOT DISTMAN_PLATFORM_LIB_PATH DISTMAN_RUNTIME_LIB_PATH PYTHONPATH PATH
```

TOOLS_ROOT is defined only in distman.env. Envstack 1.1.0 supplies
`ENVSTACK_PLATFORM`, `ENVSTACK_ARCH`, and `ENVSTACK_PYVERSION`; the tools stack uses
them to expose runtime, platform, Python-specific, and shared containers. Packages
therefore become available without a package-specific environment file.

## NumPy advanced layout

The NumPy stack demonstrates the optional package/version-isolated policy retained
for applications that deliberately compose package paths. Ordinary installations
should use the default environment-scoped layout above. Layer numpy.env over the
default configuration rather than copying the base files:

```bash
cd "$DISTMAN_EXAMPLES/numpy"
export ENVPATH="$DISTMAN_EXAMPLES/numpy:$DISTMAN_EXAMPLES/default"
export NUMPY_VERSION=2.2.6
envstack numpy -- distman install "numpy==$NUMPY_VERSION" --dryrun
envstack numpy -- distman install "numpy==$NUMPY_VERSION" --yes
envstack numpy -- python -c "import numpy; print(numpy.__version__, numpy.__file__)"
envstack numpy -- python -m numpy.f2py -v
```

Use a supported CPython runtime such as Python 3.11 for NumPy 2.2.6. Envstack's
reserved runtime metadata follows the interpreter running envstack. Embedded
applications using another interpreter must resolve or override activation paths for
that interpreter explicitly.

The include chain is `numpy → tools → distman`; the base default stack remains
package-independent. NumPy adds its resolved import root to PYTHONPATH and the sibling runtime
bin directory to PATH. For Linux x86_64 Python 3.11:

```text
${TOOLS_ROOT}/numpy/2.2.6/linux/x86_64/python3.11/lib/python
${TOOLS_ROOT}/numpy/2.2.6/linux/x86_64/python3.11/bin
```

The same NUMPY_VERSION selects acquisition and activation. Changing TOOLS_ROOT
once relocates all paths. Changing the binary layout template itself requires
updating numpy.env to match. This is an advanced manual policy, not a requirement
for ordinary NumPy installation. An application can include numpy when it needs it,
or launch through the explicit
numpy stack as shown. Activation does not install missing builds.

Generated POSIX commands select `python3` from PATH; put the application's matching
interpreter there. Windows commands select `python.exe`. For example, after NumPy
activation, `envstack numpy -- f2py -v` runs its installed entrypoint directly.

## Adopt a layout

Copy the flat or default directory into your configuration repository and select
it through ENVPATH. Add package environments only for deliberate isolated layouts
or genuine package-specific settings. Review includes
before merging with an existing studio default.env. Activate through envstack before
installation and launch so Distman and the application consume the same environment.
