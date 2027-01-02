import subprocess
import sys
import textwrap
from unittest import TestCase


class TestPackageCompatibility(TestCase):
    def run_python(self, source, *args):
        result = subprocess.run(
            [sys.executable, "-c", textwrap.dedent(source), *args],
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(
            result.returncode, 0, result.stdout + result.stderr
        )
        return result

    def test_import_orders_preserve_module_and_class_identity(self):
        for first in ("quantrig", "investing_algorithm_framework"):
            with self.subTest(first=first):
                self.run_python("""
                    import importlib
                    import pickle
                    import sys
                    import warnings
                    from unittest.mock import patch

                    with warnings.catch_warnings(record=True) as caught:
                        warnings.simplefilter("always", DeprecationWarning)
                        importlib.import_module(sys.argv[1])
                        current = importlib.import_module("quantrig")
                        legacy = importlib.import_module(
                            "investing_algorithm_framework"
                        )
                    assert legacy is current
                    assert any(
                        item.category is DeprecationWarning
                        and "quantrig" in str(item.message)
                        and "v10" in str(item.message)
                        for item in caught
                    )
                    for suffix in (
                        ".domain",
                        ".domain.models.order.order",
                        ".infrastructure.models",
                        ".cli.mcp_server",
                    ):
                        names = ["quantrig", "investing_algorithm_framework"]
                        if sys.argv[1] != names[0]:
                            names.reverse()
                        modules = [
                            importlib.import_module(name + suffix)
                            for name in names
                        ]
                        assert modules[0] is modules[1], suffix
                        assert modules[0].__name__ == "quantrig" + suffix
                        assert modules[0].__spec__.name == "quantrig" + suffix
                    assert legacy.OrderSide.BUY is current.OrderSide.BUY
                    payload = pickle.dumps(current.Order, protocol=0)
                    payload = payload.replace(
                        b"cquantrig.",
                        b"cinvesting_algorithm_framework.",
                    )
                    assert pickle.loads(payload) is current.Order
                    server = importlib.import_module("quantrig.cli.mcp_server")
                    with patch(
                        "investing_algorithm_framework.cli."
                        "mcp_server._load_notes"
                    ) as mocked:
                        assert server._load_notes is mocked
                    try:
                        importlib.import_module(
                            "investing_algorithm_framework.missing_module"
                        )
                    except ModuleNotFoundError:
                        pass
                    else:
                        raise AssertionError("Missing import did not fail")
                """, first)

    def test_legacy_cli_warns_and_forwards_arguments(self):
        result = self.run_python("""
            from quantrig.cli.cli import legacy_cli
            legacy_cli()
        """, "init", "--help")
        self.assertIn("investing-algorithm-framework init", result.stdout)
        self.assertIn("--replace", result.stdout)
        self.assertIn("DeprecationWarning", result.stderr)
        self.assertIn("quantrig", result.stderr)
        self.assertIn("v10", result.stderr)

    def test_legacy_module_execution(self):
        result = subprocess.run(
            [
                sys.executable, "-m",
                "investing_algorithm_framework.cli.mcp_server", "--help",
            ],
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(
            result.returncode, 0, result.stdout + result.stderr
        )
        self.assertIn("--directory", result.stdout)
