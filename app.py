import asyncio
import sys

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

"""Streamlit entry point: `streamlit run app.py`."""

from code_reviewer.ui import main

main()
