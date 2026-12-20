"""The window's classes must not reuse names that tkinter needs. The other GUI tests run on a fake tkinter, so they cannot see
this: a method called `_name` was hidden by the string every real widget keeps under that name, and the button that called it did
nothing. This one reads gui.py without opening a window and compares it with the real tkinter."""
import ast
import tkinter
import unittest
from pathlib import Path

GUI = Path(__file__).resolve().parents[1] / "coyote_vrc" / "gui.py"
# what tkinter's BaseWidget and Tk set on every object (they are not on the class, so dir() does not show them)
ON_THE_OBJECT = {"_name", "_w", "widgetName", "master", "tk", "children", "_tclCommands", "_last_child_ids", "_tkloaded"}
ON_PURPOSE = {("App", "report_callback_exception")}      # tkinter asks for this one to be replaced


def names_of(cls: ast.ClassDef) -> set:
    """Its methods and class attributes, and everything assigned to self."""
    names = {n.name for n in cls.body if isinstance(n, ast.FunctionDef)}
    names |= {t.id for n in cls.body if isinstance(n, ast.Assign) for t in n.targets if isinstance(t, ast.Name)}
    names |= {n.attr for n in ast.walk(cls) if isinstance(n, ast.Attribute) and isinstance(n.ctx, ast.Store)
              and isinstance(n.value, ast.Name) and n.value.id == "self"}
    return {n for n in names if not (n.startswith("__") and n.endswith("__"))}


class NamesTkinterNeeds(unittest.TestCase):
    def test_no_class_of_the_window_takes_one(self):
        classes = [n for n in ast.parse(GUI.read_text(encoding="utf-8")).body if isinstance(n, ast.ClassDef)]
        self.assertGreater(len(classes), 15)
        bad = []
        for cls in classes:
            base = {"App": tkinter.Tk, "GoldSlider": tkinter.Canvas}.get(cls.name, tkinter.Frame)
            taken = names_of(cls) & (set(dir(base)) | ON_THE_OBJECT)
            bad += [(cls.name, n) for n in sorted(taken) if (cls.name, n) not in ON_PURPOSE]
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()
