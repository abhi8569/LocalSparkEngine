"""
LocalSpark - Predefined Table Display Helper
Optimized interactive DataFrame visualization powered by itables.
"""

from __future__ import annotations

from typing import Optional
import pandas as pd

try:
    from itables import show, init_notebook_mode
    import itables.options as opt
    _HAS_ITABLES = True
except ImportError:
    _HAS_ITABLES = False


def setup_itables():
    """Configure default itables options for LocalSpark."""
    if not _HAS_ITABLES:
        return
    try:
        init_notebook_mode(all_interactive=False)
    except Exception:
        pass
    opt.maxBytes = 0
    opt.lengthMenu = [10, 25, 50, 100]
    opt.pageLength = 25
    opt.style = "table-layout:auto; width:100%"


# Configure defaults on module load
setup_itables()


def show_table(
    df: pd.DataFrame,
    caption: Optional[str] = None,
    layout: Optional[dict] = None,
    **kwargs,
):
    """
    Display a pandas DataFrame using itables with optimized LocalSpark formatting.

    Preconfigured options:
      - opt.maxBytes = 0 (unlimited byte display)
      - opt.lengthMenu = [10, 25, 50, 100]
      - opt.pageLength = 25
      - opt.style = 'table-layout:auto; width:100%'
      - layout = {"topStart": "search", "topEnd": None}

    Args:
        df: pandas DataFrame to display.
        caption: Optional table title/caption (e.g. table path or SQL query string).
        layout: Optional itables layout dictionary. Defaults to {"topStart": "search", "topEnd": None}.
        **kwargs: Additional keyword arguments passed directly to itables.show().
    """
    if not _HAS_ITABLES:
        raise ImportError(
            "itables package is required for show_table(). "
            "Install it via: pip install itables"
        )
    setup_itables()
    if layout is None:
        layout = {"topStart": "search", "topEnd": None}

    return show(df, caption=caption, layout=layout, **kwargs)
