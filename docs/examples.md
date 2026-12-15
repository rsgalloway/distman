# Installation and activation examples

The repository provides complete configurations for installing packages and
launching applications through envstack. Each defines TOOLS_ROOT once and includes
both installation policy and runtime search paths.

## Two files, two jobs

- `distman.env` defines **installation policy**. Its tokenized templates use values
  such as `{platform}`, `{arch}`, and `{python_version}`. Distman resolves them for
  each wheel and target runtime when it installs a package.
- `tools.env` defines **activation paths**. Envstack resolves concrete paths for the
  current runtime from `ENVSTACK_PLATFORM`, `ENVSTACK_ARCH`, and
  `ENVSTACK_PYVERSION`, then adds them to `PYTHONPATH` and `PATH`.

For example:

```yaml
# distman.env: installation template
DISTMAN_RUNTIME_LIB_PATH: '{TOOLS_ROOT}/{platform}/{arch}/python{python_version}/lib/python'

# tools.env: active runtime path
DISTMAN_RUNTIME_LIB_PATH: ${TOOLS_ROOT}/${ENVSTACK_PLATFORM}/${ENVSTACK_ARCH}/python${ENVSTACK_PYVERSION}/lib/python
PYTHONPATH: ${DISTMAN_RUNTIME_LIB_PATH}:${PYTHONPATH}
```

The files intentionally use the same `DISTMAN_*` names. Concrete values from the
activated environment override the installation templates, so Distman installs into
the containers that envstack exposes to applications.

Both base examples also use the packaged `~/.local/distman/${ENV}` root and
`ENV=prod` default. Choose one layout for an existing deployment.

### Override the deployment root

`ROOT` is the base directory; the default `DEPLOY_ROOT` is `${ROOT}/${ENV}`. Pass
the same `ROOT` and `ENV` when installing and launching through envstack:

```bash
ROOT=/studio/distman ENV=dev ENVPATH="$PWD/examples/default" \
  envstack -- distman install pyside6
ROOT=/studio/distman ENV=dev ENVPATH="$PWD/examples/default" \
  envstack -- pyside6-designer
```

These active values override the defaults in `distman.env`. A permanent environment
can define them in its own included envstack file instead.

| Example | Configuration and layout |
|---|---|
| [Flat](https://github.com/rsgalloway/distman/tree/master/examples/flat) | One default.env supplies all settings; distman.env explicitly includes it |
| [Default](https://github.com/rsgalloway/distman/tree/master/examples/default) | default.env activates runtime, platform, Python-specific, and shared paths; distman.env defines installation policy |
| [NumPy](https://github.com/rsgalloway/distman/tree/master/examples/numpy) | An advanced package/version-isolated environment layered over the default example |

Follow the [example instructions](https://github.com/rsgalloway/distman/blob/master/examples/README.md)
for preview, installation, import checks, and command execution.

Both base layouts add the configured runtime, platform, Python-specific, and shared
bin directories to PATH and library directories to PYTHONPATH. These examples do not require the
proposed recipe catalog. The flat layout is dedicated to one platform, architecture,
and Python runtime. The default layout uses envstack 1.1.0 runtime metadata to select the active runtime
and its compatible broader scopes. The separate NumPy
example preserves the advanced package/version-isolated activation model.

Envstack selects the environment before installation and application launch.
With the example directory on ENVPATH, run `envstack -- distman install PACKAGE`
and launch through the same stack. Each base default.env already includes its runtime
paths. Select the NumPy stack only when testing the advanced isolated layout.

See [installation policy and path templates](install.md#destinations) for customization.
