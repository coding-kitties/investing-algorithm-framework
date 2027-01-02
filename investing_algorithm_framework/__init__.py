"""Deprecated import namespace for QuantRig; scheduled for removal in v10."""

import sys
import warnings
from importlib import import_module
from importlib.abc import InspectLoader, Loader, MetaPathFinder
from importlib.machinery import ModuleSpec
from importlib.util import find_spec, spec_from_loader
from types import CodeType, ModuleType
from typing import Optional, Sequence


_LEGACY_NAME = "investing_algorithm_framework"


class _LegacyLoader(Loader):
    def __init__(self, canonical_name: str) -> None:
        self.canonical_name = canonical_name

    def create_module(self, spec: ModuleSpec) -> None:
        return None

    def exec_module(self, module: ModuleType) -> None:
        # Reuse canonical modules: re-executing them duplicates ORM classes.
        sys.modules[module.__name__] = import_module(self.canonical_name)

    def get_code(self, fullname: str) -> Optional[CodeType]:
        spec = find_spec(self.canonical_name)
        if spec is None or not isinstance(spec.loader, InspectLoader):
            raise ImportError(f"Cannot execute {fullname}")
        return spec.loader.get_code(self.canonical_name)


class _LegacyFinder(MetaPathFinder):
    def find_spec(
        self,
        fullname: str,
        path: Optional[Sequence[str]] = None,
        target: Optional[ModuleType] = None,
    ) -> Optional[ModuleSpec]:
        if not fullname.startswith(_LEGACY_NAME + "."):
            return None
        canonical_name = "quantrig" + fullname[len(_LEGACY_NAME):]
        spec = find_spec(canonical_name)
        if spec is None:
            return None
        return spec_from_loader(
            fullname,
            _LegacyLoader(canonical_name),
            origin=spec.origin,
            is_package=spec.submodule_search_locations is not None,
        )


warnings.warn(
    "investing_algorithm_framework is deprecated; use quantrig instead. "
    "The legacy import namespace will be removed in v10.",
    DeprecationWarning,
    stacklevel=2,
)
sys.meta_path.insert(0, _LegacyFinder())
sys.modules[__name__] = import_module("quantrig")
