# Installation and activation examples

The repository provides complete configurations for installing packages and
launching applications through envstack. Each defines TOOLS_ROOT once and includes
both installation policy and runtime search paths.

| Example | Configuration and layout |
|---|---|
| [Flat](https://github.com/rsgalloway/distman/tree/master/examples/flat) | One default.env supplies all settings; distman.env explicitly includes it |
| [Default](https://github.com/rsgalloway/distman/tree/master/examples/default) | default.env activates shared and runtime-specific paths; distman.env defines installation policy |
| [NumPy](https://github.com/rsgalloway/distman/tree/master/examples/numpy) | An advanced package/version-isolated environment layered over the default example |

Follow the [example instructions](https://github.com/rsgalloway/distman/blob/master/examples/README.md)
for preview, installation, import checks, and command execution.

Both base layouts add the configured shared and active-runtime bin directories
to PATH and library directories to PYTHONPATH. These examples do not require the
proposed recipe catalog. The flat layout is dedicated to one platform, architecture,
and Python runtime. The default layout selects the configured active runtime. The separate NumPy
example preserves the advanced package/version-isolated activation model.

Envstack selects the environment before installation and application launch.
With the example directory on ENVPATH, run `envstack -- distman install PACKAGE`
and launch through the same stack. Each base default.env already includes its runtime
paths. Select the NumPy stack only when testing the advanced isolated layout.

See [installation policy and path templates](install.md#destinations) for customization.
