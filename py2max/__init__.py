"""py2max: A pure Python library for generating Max/MSP patcher files.

py2max provides a Python object model that mirrors Max's patch organization with
round-trip conversion capabilities. It enables programmatic creation of Max/MSP
patches (.maxpat) files.

Patches are generated offline -- Max need not be running -- and, through the
js2max bridge, can also be built *inside* an already-open patcher: see
``py2max.js2max_runtime`` and ``Patcher.add_v8_bridge()``.

Main Classes:
    Patcher: Core class for creating and managing Max patches
    Box: Represents individual Max objects (oscillators, effects, etc.)
    Patchline: Represents connections between objects

The SQLite Max-reference database is available as ``from py2max.maxref import
MaxRefDB`` -- kept out of the top-level import so ``import py2max`` does not pull
in ``sqlite3`` and the database layer.

Importing py2max prints nothing and does not configure logging -- that is the
application's decision. Call ``py2max.setup_logging("DEBUG")`` for py2max's
colored console output, set ``PY2MAX_DEBUG=1`` to enable it from the environment,
or configure the ``py2max`` logger yourself with the standard library.

Exceptions:
    Py2MaxError: Base exception for all py2max errors
    InvalidConnectionError: Exception raised for invalid connections
    InvalidObjectError: Exception raised for invalid object configuration
    InvalidPatchError: Exception raised for invalid patcher state
    PatcherIOError: Exception raised for file I/O errors
    MaxRefError: Exception raised for MaxRef XML parsing errors
    LayoutError: Exception raised for layout manager errors
    DatabaseError: Exception raised for database errors

Example:
    >>> from py2max import Patcher
    >>> p = Patcher('my-patch.maxpat')
    >>> osc = p.add_textbox('cycle~ 440')
    >>> gain = p.add_textbox('gain~')
    >>> dac = p.add_textbox('ezdac~')
    >>> p.add_line(osc, gain)
    >>> p.add_line(gain, dac)  # left
    >>> p.add_line(gain, dac, inlet=1)  # right
    >>> p.to_svg('/tmp/preview.svg')  # Export to SVG
    >>> p.save()
"""

__version__ = "0.7.0"

from .core import Box, Patcher, Patchline
from .core.props import BoxProps, TextboxProps
from .exceptions import (
    DatabaseError,
    InvalidConnectionError,
    InvalidObjectError,
    InvalidPatchError,
    LayoutError,
    MaxRefError,
    PatcherIOError,
    Py2MaxError,
)
from .lint import Finding, lint
from .log import setup_logging

__all__ = [
    # Version
    "__version__",
    # Core classes
    "Patcher",
    "Box",
    "Patchline",
    # Typed box properties (for callers annotating their own helpers)
    "BoxProps",
    "TextboxProps",
    # Linting
    "lint",
    "Finding",
    # Logging (opt-in; importing py2max configures nothing and stays silent)
    "setup_logging",
    # Exceptions
    "Py2MaxError",
    "InvalidConnectionError",
    "InvalidObjectError",
    "InvalidPatchError",
    "PatcherIOError",
    "MaxRefError",
    "LayoutError",
    "DatabaseError",
]
