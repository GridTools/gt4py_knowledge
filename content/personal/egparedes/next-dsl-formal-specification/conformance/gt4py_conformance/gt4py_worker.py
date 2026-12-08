"""Runs inside an interpreter that has gt4py installed; started by the gt4py-frontend adapter.

Reads test paths from the command line. For each, it keeps the imports,
dataclasses, constants and functions of the module, decorates every function
with ``gt4py.next.field_operator`` and imports the result, which makes the
gt4py frontend parse and type every definition. It prints one JSON object per
test: ``accept``, ``reject`` (a ``DSLError``) or ``crash`` (anything else).

This file must not import the rest of the package: it runs standalone.
"""

from __future__ import annotations

import ast
import importlib
import json
import pathlib
import sys
import tempfile
import warnings


def transform(source: str) -> str:
    tree = ast.parse(source)
    body: list[ast.stmt] = [ast.parse("import gt4py.next as gtx").body[0]]
    for node in tree.body:
        if isinstance(node, ast.FunctionDef):
            decorator = ast.Attribute(ast.Name("gtx", ast.Load()), "field_operator", ast.Load())
            node.decorator_list.insert(0, decorator)
            body.append(node)
        elif isinstance(node, (ast.ClassDef, ast.Import, ast.ImportFrom, ast.AnnAssign, ast.Assign)):
            body.append(node)
    tree.body = body
    return ast.unparse(ast.fix_missing_locations(tree))


def main() -> None:
    warnings.simplefilter("ignore")
    with tempfile.TemporaryDirectory() as tmp:
        sys.path.insert(0, tmp)
        for index, arg in enumerate(sys.argv[1:]):
            path = pathlib.Path(arg)
            module = f"gt4py_conformance_case_{index}"
            record = {"test": path.stem}
            try:
                (pathlib.Path(tmp) / f"{module}.py").write_text(transform(path.read_text()))
                importlib.import_module(module)
                record["outcome"] = "accept"
            except SyntaxError as error:
                record.update(outcome="reject", detail=f"SyntaxError: {error.msg}")
            except Exception as error:
                is_dsl_error = any(cls.__name__ == "DSLError" for cls in type(error).__mro__)
                text = " ".join(str(error).split())
                text = text.split(" File ")[0][:160]
                record.update(outcome="reject" if is_dsl_error else "crash", detail=f"{type(error).__name__}: {text}")
            print(json.dumps(record), flush=True)


if __name__ == "__main__":
    main()
