"""Download and extract the published CT pose controls for the soft-contact pilot."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
from zipfile import ZipFile

REPOSITORY = "https://github.com/AlexBorovinskiy/home-workouts/raw/"
CONTROLS = {
    "nominalStance": {
        "previewCommit": "ce46f315fe2471a7bdf5346a370e48c21c47085a",
        "sourceCommit": "aa16e34bb4790a4839b41218c9a177d134084110",
        "zipSha256": "26087e3e9f8ab6b5057f2bf0c8b02d46b27a64514b96446286b0dacccd09efb0",
        "archive": "nominal-stance.zip",
        "files": ["nominal-stance.json"],
    },
    "visualSquat": {
        "previewCommit": "f3a0694a55a4380742a4ca317df8c3c4feabed3c",
        "sourceCommit": "901bfc65c728240894309b5c454948df5b79568a",
        "zipSha256": "68628e4375b652d63b61b45120974e5b25179e5efbfe159e677d965d2efe015e",
        "archive": "visual-squat.zip",
        "files": ["visual-squat.json", "visual-squat-track.json"],
    },
}
DONOR_STANCE_CONTROL = {
    "previewCommit": "42d38dae932939a59e410a65951e3af1292abfc8",
    "sourceCommit": "31987532ac76aa65e2fd0fb63e1ba3423d56da59",
    "zipSha256": "a544b50fdf14279510e631b979ff0ce799d494e8b916f928c3545683218bd5fb",
    "archive": "strict-stance-seeds.zip",
    "files": ["soft-contact-stance.json"],
}
DONOR_RAY_CONTROL = {
    "previewCommit": "597560ccfc1b06842d0b9575e79016ee74d9ccd6",
    "sourceCommit": "0fdda5ee73f374bae9e3945771c1c9a57529d11a",
    "jsonSha256": "80fff6878dec17317f5146e0d3a7c8827a706999bbf873b73ba42c59c6c71a08",
    "file": "plantar-rays.json",
}


def fetch(directory, commit, remote_name, digest, local_name=None):
    target = directory / (local_name or remote_name)
    if not target.is_file():
        temporary = target.with_suffix(".part")
        subprocess.run([
            "curl", "--fail", "--silent", "--show-error", "--location", "--retry", "3",
            "--max-time", "120", REPOSITORY + commit + "/" + remote_name,
            "--output", str(temporary),
        ], check=True)
        if hashlib.sha256(temporary.read_bytes()).hexdigest() != digest:
            raise SystemExit(f"Checksum mismatch: {temporary}")
        temporary.replace(target)
    if hashlib.sha256(target.read_bytes()).hexdigest() != digest:
        raise SystemExit(f"Checksum mismatch: {target}")
    return target


def main():
    directory = Path(".qa-cache/soft-contact-stance")
    directory.mkdir(parents=True, exist_ok=True)
    controls = dict(CONTROLS)
    if os.environ.get("CT_SOFT_CONTACT_STANCE_STRICT") == "1":
        controls["stanceVariants"] = {
            "previewCommit": "3d331ad07d204045381f5e3b96334b278df00db7",
            "sourceCommit": "9f5d2725bbf7ec26b0677a171e5fc01b3f488846",
            "zipSha256": "fe50cf94f81376f5aba759566fd5d866d7a92b7c88f83155cf355a418783a472",
            "archive": "soft-contact-stance.zip",
            "files": ["soft-contact-stance.json"],
        }
    donor = os.environ.get("CT_SOFT_CONTACT_STANCE_DONOR") == "1"
    if donor:
        controls["donorStrictSeeds"] = DONOR_STANCE_CONTROL
    for label, control in controls.items():
        remote_name = "soft-contact-stance.zip" if label == "donorStrictSeeds" else control["archive"]
        target = fetch(directory, control["previewCommit"], remote_name, control["zipSha256"], control["archive"])
        with ZipFile(target) as archive:
            for name in control["files"]:
                local_name = "strict-stance-seeds.json" if label == "donorStrictSeeds" else name
                (directory / local_name).write_bytes(archive.read(name))
    if donor:
        fetch(directory, DONOR_RAY_CONTROL["previewCommit"], DONOR_RAY_CONTROL["file"], DONOR_RAY_CONTROL["jsonSha256"])
        controls["donorPlantarRays"] = DONOR_RAY_CONTROL
    (directory / "controls.json").write_text(json.dumps(controls, indent=2) + "\n")


if __name__ == "__main__":
    main()
