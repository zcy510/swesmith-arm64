"""Regenerate profiles.json: every SWE-smith *Python* repo profile, as plain JSON.

Only needed when SWE-smith adds repos. Needs `pip install -e SWE-smith swebench==4.1.0`
(swebench 5.x dropped constants SWE-smith imports).

    python gen_profiles.py > profiles.json
"""

import json
import sys

from swesmith.profiles import registry
from swesmith.profiles.python import PythonProfile

seen = {}
for p in registry.values():
    if isinstance(p, PythonProfile):
        seen[p.image_name] = p

out = [
    dict(
        repo_name=p.repo_name,
        owner=p.owner,
        repo=p.repo,
        commit=p.commit,
        python_version=p.python_version,
        install_cmds=list(p.install_cmds),
        x86_image=p.image_name,
        mirror_url=f"https://github.com/{p.mirror_name}",
        test_cmd=p.test_cmd,
    )
    for _, p in sorted(seen.items())
]
json.dump(out, sys.stdout, indent=1)
print(file=sys.stderr, end=f"{len(out)} python profiles\n")
