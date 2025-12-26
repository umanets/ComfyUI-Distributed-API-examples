from __future__ import annotations

import os
from typing import Optional


def select_png_file(
    *,
    title: str = "Select PNG image to edit",
    initial_dir: Optional[str] = None,
) -> Optional[str]:
    """Open a native file dialog and return selected PNG path (or None if cancelled)."""
    try:
        import tkinter as tk
        from tkinter import filedialog
    except Exception as e:  # pragma: no cover
        raise RuntimeError("tkinter is not available; cannot open file dialog") from e

    root = tk.Tk()
    root.withdraw()
    try:
        try:
            root.attributes("-topmost", True)
        except Exception:
            pass

        initialdir = None
        if initial_dir:
            candidate = os.path.abspath(initial_dir)
            if os.path.isdir(candidate):
                initialdir = candidate

        path = filedialog.askopenfilename(
            title=title,
            filetypes=[("PNG images", "*.png"), ("All files", "*.*")],
            initialdir=initialdir,
        )
        return path or None
    finally:
        try:
            root.destroy()
        except Exception:
            pass
