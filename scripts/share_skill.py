"""Make one existing personal skill discoverable by another local CLI."""
import argparse
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys


def register_agy(source, config):
    manifest = config / "skills.json"
    original = manifest.read_bytes() if manifest.exists() else None
    data = json.loads(original.decode("utf-8-sig")) if original is not None else {}
    if not isinstance(data, dict) or not isinstance(data.get("entries", []), list):
        raise ValueError(f"Expected a discovery manifest with an entries array in {manifest}")
    if source.name in data.get("exclude", []):
        raise ValueError(f"{source.name} is excluded in {manifest}")
    for root in (config / "skills", config.parent / "skills", config.parent / "antigravity-cli/skills"):
        other = root / source.name
        if (other / "SKILL.md").is_file() and other.resolve() != source:
            raise ValueError(f"Another AGY skill exists at {other}; compare the two sources before sharing")
    if source.parent == (config / "skills").resolve():
        return "already in the AGY skills directory"
    entries = data.setdefault("entries", [])
    parent_entry = None
    registered = corrected_path = False
    for entry in entries:
        raw_path = Path(entry["path"])
        # AGY does not expand ~. Recognize the intended source and repair its saved path.
        uses_tilde = raw_path.parts[:1] == ("~",)
        path = (config / (raw_path.expanduser() if uses_tilde else raw_path)).resolve()
        allowed = entry.get("include_only")
        excluded = set(entry.get("exclude", [])) | set(data.get("exclude", []))
        if not uses_tilde and source.name not in excluded:
            single = path.parent if path.name == "SKILL.md" else path
            is_single = (single / "SKILL.md").is_file()
            for item in allowed if allowed is not None else (source.name,):
                if Path(item).name != source.name or item in excluded:
                    continue
                other = single if is_single else path / item
                if other.name == source.name and (other / "SKILL.md").is_file() and other.resolve() != source:
                    raise ValueError(f"Another AGY skill is registered at {other}; compare the two sources before sharing")
        direct = path in (source.parent, source, source / "SKILL.md")
        if not direct and not source.is_relative_to(path):
            continue
        names = {source.name}
        if source.is_relative_to(path):
            names.add(source.relative_to(path).as_posix())
        if names.intersection(excluded):
            raise ValueError(f"{source.name} is excluded by the entry for {path}")
        included = allowed is not None and bool(names.intersection(allowed))
        if not direct and source.relative_to(path).as_posix() not in (allowed or []):
            continue
        if uses_tilde:
            entry["path"] = path.as_posix()
            corrected_path = True
        if allowed is None or included:
            registered = True
        else:
            parent_entry = entry
    if registered and not corrected_path:
        return "already registered with AGY"
    if not registered:
        if parent_entry is None:
            entries.append({"path": source.parent.as_posix(), "include_only": [source.name]})
        else:
            parent_entry["include_only"].append(source.name)

    config.mkdir(parents=True, exist_ok=True)
    # Reserve the staging name so two registrations cannot overwrite each other.
    staging = manifest.with_name("skills.json.gpt-with-gemini.tmp")
    stream = staging.open("x", encoding="utf-8", newline="\n")
    try:
        with stream:
            json.dump(data, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
        current = manifest.read_bytes() if manifest.exists() else None
        if current != original:
            raise ValueError("AGY skills.json changed during registration; retry with the latest settings")
        mode = stat.S_IMODE(manifest.stat().st_mode) if original is not None else 0o600
        staging.chmod(mode)
        os.replace(staging, manifest)
    except BaseException:
        staging.unlink(missing_ok=True)
        raise
    return "registered with AGY"


def link_codex(source, skills_dir):
    target = skills_dir / source.name
    if os.path.lexists(target):
        if target.resolve() == source:
            return "already in the Codex skills directory"
        raise ValueError(f"A different skill already occupies {target}")
    skills_dir.mkdir(parents=True, exist_ok=True)
    try:
        target.symlink_to(source, target_is_directory=True)
    except OSError as error:
        if os.name != "nt" or getattr(error, "winerror", None) != 1314:
            raise
        # A local NTFS junction also works without the Windows symlink privilege.
        shell = shutil.which("pwsh") or "powershell.exe"
        env = dict(os.environ, COLLAB_SKILL_LINK=str(target), COLLAB_SKILL_SOURCE=str(source))
        subprocess.run([shell, "-NoProfile", "-NonInteractive", "-Command",
                        "New-Item -ItemType Junction -Path $env:COLLAB_SKILL_LINK "
                        "-Target $env:COLLAB_SKILL_SOURCE -ErrorAction Stop | Out-Null"],
                       env=env, check=True)
    return "linked to the Codex skills directory"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receiver", choices=("agy", "codex"))
    parser.add_argument("source", type=Path, help="Directory containing the portable skill's SKILL.md")
    args = parser.parse_args()
    source = args.source.expanduser().resolve(strict=True)
    if not (source / "SKILL.md").is_file():
        parser.error(f"No SKILL.md in {source}")
    home = Path.home()
    if args.receiver == "agy":
        status = register_agy(source, home / ".gemini" / "config")
    else:
        status = link_codex(source, home / ".agents" / "skills")
    print(f"{source.name}: {status}")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as error:
        sys.exit(f"share_skill: {error}")
