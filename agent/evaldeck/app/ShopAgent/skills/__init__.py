"""Skill directories: skills/<name>/SKILL.md (instructions) + optional skills/<name>/tools.py (the skill's code).

A directory name like `pre-sales-consultation` is not a valid Python module name, so tools.py is loaded by path.
Every `tools.py` must define `TOOLS` (a list of @tool functions); main.py registers them next to the shop's own tools
only while skills are enabled.
"""

import importlib.util
from pathlib import Path

SKILLS_DIR = Path(__file__).parent


def skill_tools() -> list:
    tools = []
    for path in sorted(SKILLS_DIR.glob("*/tools.py")):
        name = "skill_tools_" + path.parent.name.replace("-", "_")
        spec = importlib.util.spec_from_file_location(name, path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        tools += module.TOOLS
    return tools
