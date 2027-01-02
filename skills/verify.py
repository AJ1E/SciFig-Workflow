"""Validate the bundled skill format. Optionally run only the local CLI examples."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent
VIZ_SKILLS = {
    "scifig-federated-learning-visualization",
    "scifig-figure-blind-review",
    "scifig-figure-composer",
    "scifig-figure-data-audit",
    "scifig-kalman-visualization",
    "scifig-paper-export",
    "scifig-paper-figure-review",
    "scifig-pdf-preflight",
    "scifig-research-visualization",
    "scifig-robotics-control-viz",
    "scifig-scientific-design-system",
    "scifig-scientific-plotting",
    "scifig-scientific-schematics",
    "scifig-scientific-statistics",
    "scifig-visualization-maintenance",
}
DOC_SKILLS = {
    "scifig-academic-document",
    "scifig-academic-typesetting",
    "scifig-document-compliance-diff",
    "scifig-equation-table-citation",
    "scifig-latex-typesetting",
    "scifig-pdf-layout-review",
    "scifig-template-extractor",
    "scifig-word-formatting",
}
SKILLS = VIZ_SKILLS | DOC_SKILLS
LINK = re.compile(r"\[([^\]]*)\]\(([^)]+)\)")
FRONT = re.compile(r'---\nname: ([a-z0-9-]{1,64})\ndescription: (".+")\n---\n\n# ')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_doc(path):
    """This collection uses relative inline links to files, without anchors."""
    content = path.read_text(encoding="utf-8")
    links = LINK.findall(content)
    for _, target in links:
        linked = (path.parent / target).resolve()
        require(linked.is_relative_to(ROOT) and linked.is_file(),
                f"{path.name}: unresolved collection link {target}")
    return content, links


def validate():
    folders = {p.parent.name for p in ROOT.glob("*/SKILL.md")}
    require(folders == SKILLS, f"Unexpected or missing skills: {sorted(folders ^ SKILLS)}")
    for name in ("README.md", "README.zh-CN.md"):
        _, links = read_doc(ROOT / name)
        expected = [(s, f"{s}/SKILL.md") for s in sorted(SKILLS)]
        indexed = sorted(pair for pair in links if pair[1].endswith("SKILL.md"))
        require(indexed == expected, f"{name}: list every skill exactly once by full name")

    examples = {}
    for skill in sorted(SKILLS):
        content, _ = read_doc(ROOT / skill / "SKILL.md")
        meta = FRONT.match(content)
        require(meta and meta[1] == skill, f"{skill}: check frontmatter and directory name")
        description = json.loads(meta[2])
        require(len(description) <= 1024 and re.search("[a-zA-Z]", description)
                and re.search("[\u4e00-\u9fff]", description),
                f"{skill}: supply a short bilingual description")
        sections = re.findall(r"^## (.+)$", content, re.MULTILINE)
        require(sections == ["Workflow", "Example", "Checks and limits"],
                f"{skill}: check headings")
        example = content.split("## Example\n")[1].split("## Checks and limits\n")[0]
        blocks = re.findall(r"^```sh\n(.+?)\n```$", example, re.MULTILINE | re.DOTALL)
        tables = re.findall(r"^```csv\n(.+?)\n```$", example, re.MULTILINE | re.DOTALL)
        require(len(blocks) == 1 and len(tables) <= 1, f"{skill}: check example blocks")
        commands = [shlex.split(line) for line in blocks[0].splitlines()]
        actions = set()
        if skill in DOC_SKILLS:
            for command in commands:
                require(len(command) > 1 and command[0] == "scifig-classic",
                        f"{skill}: expected one scifig-classic CLI invocation per line")
                actions.add(command[1])
            require(actions <= {"document", "template", "latex", "equation", "table", "citation", "pdf", "preflight", "placement-verify", "--version"},
                    f"{skill}: unexpected academic-document CLI actions {sorted(actions)}")
        else:
            for command in commands:
                require(len(command) > 1 and command[0] == "scifig-workflow",
                        f"{skill}: expected one CLI invocation per line")
                actions.add(command[1])
            require(actions <= {"gallery", "sample", "plot", "check", "recommend", "diagnose", "plan", "select", "science-audit", "placement", "candidates", "blind-review", "schematic", "run", "--version"}
                    and "check" in actions and actions.intersection({"plot", "gallery", "run"}),
                    f"{skill}: include a render and file check")
        examples[skill] = tables, commands
    return examples


def run_example(skill, tables, commands):
    if skill in DOC_SKILLS:
        print(f"SKIP_CLASSIC_OPTIONAL {skill}", flush=True)
        return
    with TemporaryDirectory(prefix="scifig-") as folder:
        work = Path(folder)
        if tables:
            (work / "input.csv").write_text(tables[0] + "\n", encoding="utf-8")
        for command in commands:
            result = subprocess.run(
                [sys.executable, "-m", "scifig_workflow", *command[1:]],
                cwd=work, env=dict(os.environ, PYTHONIOENCODING="utf-8"),
                capture_output=True, encoding="utf-8", timeout=120,
            )
            require(result.returncode == 0,
                    f"{skill}: {command}\n{result.stderr}\n{result.stdout}")
            if command[1] == "check":
                report = json.loads(result.stdout)
                width = float(command[command.index("--width-mm") + 1])
                require(report["target_width_mm"] == width, f"{skill}: wrong placement width")
        renders = [cmd for cmd in commands if cmd[1] in {"gallery", "plot"}]
        for command in renders:
            destination = work / command[command.index("--out") + 1]
            if command[1] == "gallery":
                destination /= command[command.index("--case") + 1]
                source = (work / command[command.index("--input") + 1]
                          if "--input" in command else destination / "data.csv")
            else:
                source = work / command[2]
            path = destination / "manifest.json"
            manifest = json.loads(path.read_text(encoding="utf-8"))
            require(hashlib.sha256(source.read_bytes()).hexdigest() == manifest["input_sha256"],
                    f"{skill}: input file differs from manifest")
            for name in ("figure.png", "figure.svg", "figure.pdf", "outlined.svg"):
                digest = hashlib.sha256((destination / name).read_bytes()).hexdigest()
                require(manifest["files"].get(name) == digest,
                        f"{skill}: export differs from manifest for {name}")
        print(f"OK {skill}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--examples", action="store_true", help="Run examples with scifig-workflow")
    args = parser.parse_args()
    examples = validate()
    print(f"Checked {len(examples)} skills and both indexes.", flush=True)
    if args.examples:
        for skill, (tables, commands) in examples.items():
            run_example(skill, tables, commands)


if __name__ == "__main__":
    main()
