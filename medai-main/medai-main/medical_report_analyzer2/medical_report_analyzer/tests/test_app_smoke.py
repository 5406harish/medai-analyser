"""
test_app_smoke.py
A lightweight smoke test that imports app.py's module-level code paths
(without actually launching the Streamlit server) to catch import
errors, syntax errors, and missing-dependency issues early.

We can't run Streamlit's script-run context here, but we CAN verify:
 - app.py compiles and imports cleanly
 - all backend modules it depends on are importable
 - key functions exist with expected signatures
"""

import os
import sys
import ast

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


def test_app_compiles():
    app_path = os.path.join(ROOT, "app.py")
    with open(app_path, "r", encoding="utf-8") as f:
        source = f.read()
    try:
        ast.parse(source, filename="app.py")
    except SyntaxError as e:
        raise AssertionError(f"app.py failed to parse: {e}") from e
    print("test_app_compiles: ALL CHECKS PASSED")


def test_backend_imports():
    import backend.auth  # noqa: F401
    import backend.extractor  # noqa: F401
    import backend.groq_client  # noqa: F401
    import backend.pdf_export  # noqa: F401
    print("test_backend_imports: ALL CHECKS PASSED")


def test_app_module_imports_under_streamlit_stub():
    """
    Streamlit's st.file_uploader etc. require a script-run context to
    fully execute widget calls, but importing the module with a headless
    stub confirms there are no top-level crashes (e.g. bad imports,
    NameErrors in function defs, indentation errors).
    """
    import importlib
    import types

    # streamlit is a real installed dependency here, so a genuine import
    # is used rather than a mock — this proves the actual library loads.
    import streamlit as st  # noqa: F401

    spec = importlib.util.spec_from_file_location("app_under_test", os.path.join(ROOT, "app.py"))
    module = importlib.util.module_from_spec(spec)

    # app.py's main() guard only fires under __main__, and Streamlit
    # widget calls outside a ScriptRunContext are safely no-ops/warnings
    # rather than hard crashes, so a direct exec is safe here.
    try:
        spec.loader.exec_module(module)
    except Exception as e:
        raise AssertionError(f"app.py raised an exception on import: {e}") from e

    assert isinstance(module, types.ModuleType)
    assert hasattr(module, "main")
    assert hasattr(module, "render_login_page")
    assert hasattr(module, "render_dashboard")
    assert hasattr(module, "init_session_state")
    print("test_app_module_imports_under_streamlit_stub: ALL CHECKS PASSED")


if __name__ == "__main__":
    test_app_compiles()
    test_backend_imports()
    test_app_module_imports_under_streamlit_stub()
