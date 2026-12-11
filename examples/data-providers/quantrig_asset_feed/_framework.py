"""
The one place that imports the framework. The framework is being renamed
to QuantRig, so this tries the new name first and falls back to the old one.
Nothing else in the package needs to change after the rename.
"""
try:
    from quantrig import (  # noqa: F401
        DataProvider,
        DataSource,
        DataType,
        OperationalException,
    )
except ImportError:
    from investing_algorithm_framework import (  # noqa: F401
        DataProvider,
        DataSource,
        DataType,
        OperationalException,
    )
