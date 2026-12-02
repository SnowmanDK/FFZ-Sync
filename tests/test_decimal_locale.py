import ast
import math
from pathlib import Path
import re
import unittest

SOURCE = Path(__file__).resolve().parents[1] / "FFZSync" / "__init__.py"
TREE = ast.parse(SOURCE.read_text())
FUNCTION = next(node for node in TREE.body
                if isinstance(node, ast.FunctionDef) and node.name == "_parse_decimal_input")
NAMESPACE = {"math": math, "re": re}
exec(compile(ast.Module(body=[FUNCTION], type_ignores=[]), str(SOURCE), "exec"), NAMESPACE)


class DecimalLocaleTests(unittest.TestCase):
    def test_comma_and_period(self):
        parse = NAMESPACE["_parse_decimal_input"]
        self.assertEqual(parse("0,25"), 0.25)
        self.assertEqual(parse("0.25"), 0.25)
        self.assertEqual(parse(",75"), 0.75)
        self.assertEqual(parse(".75"), 0.75)

    def test_rejects_ambiguous_or_invalid_values(self):
        parse = NAMESPACE["_parse_decimal_input"]
        for value in ("1,234.5", "1.234,5", "one", "", None, float("nan"), float("inf")):
            with self.subTest(value=value), self.assertRaises(ValueError):
                parse(value)


if __name__ == "__main__":
    unittest.main()
