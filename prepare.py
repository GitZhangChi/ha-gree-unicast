"""Generate a per-device override for the discovery module of greeclimate 4.3.1."""

import argparse
import hashlib
import json
import os
import re
import subprocess
from ipaddress import IPv4Address, IPv4Network
from pathlib import Path, PurePosixPath

SOURCE_SHA256 = "3874337702f4a3187c147c7da85e6b0c5df641026219fb66dbe11f332f48e383"
PRIVATE = tuple(
    IPv4Network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
)
READ_MODULE = """
import importlib.metadata, importlib.util, json, pathlib
path = pathlib.Path(importlib.util.find_spec("greeclimate.discovery").origin)
print(json.dumps([importlib.metadata.version("greeclimate"), str(path), path.read_text()]))
"""


def target(ip: str, mac: str) -> tuple[str, str]:
    address = IPv4Address(ip)
    if not any(address in net for net in PRIVATE):
        raise ValueError("Use the LAN device's private IPv4 address")
    if not re.fullmatch(
        r"[0-9a-fA-F]{2}([:-]?)[0-9a-fA-F]{2}(?:\1[0-9a-fA-F]{2}){4}", mac
    ):
        raise ValueError("Expected six hexadecimal MAC octets")
    mac = mac.lower().replace(":", "").replace("-", "")
    if not int(mac, 16) or int(mac[:2], 16) & 1:
        raise ValueError("Use a nonzero unicast MAC")
    return str(address), mac


def adapt(source: str, ip: str, mac: str) -> str:
    ip, mac = target(ip, mac)
    if hashlib.sha256(source.encode()).hexdigest() != SOURCE_SHA256:
        raise ValueError(
            "Unrecognized upstream source. Review the image before adapting it."
        )
    changes = {
        "        await self.search_devices(target_addresses=target_addresses)": (
            "        # Colima isolates the LAN broadcast. Query only the paired Gree's address.\n"
            f'        await self.search_devices(target_addresses=[IPv4Address("{ip}")])'
        ),
        "        if mac is None:": (
            "        # Ignore another unit if the DHCP address is reassigned.\n"
            f'        if mac != _canonical_mac("{mac}") or str(device_info.ip) != "{ip}":'
        ),
    }
    for original, replacement in changes.items():
        if source.count(original) != 1:
            raise ValueError("Unexpected discovery implementation")
        source = source.replace(original, replacement)
    compile(source, "discovery.py", "exec")
    return source


def read_image(image: str) -> tuple[str, str]:
    if not re.fullmatch(
        r"ghcr\.io/home-assistant/home-assistant(?::[\w.-]+|@sha256:[a-f0-9]{64})",
        image,
    ):
        raise ValueError("Specify a local Home Assistant image by tag or digest")
    output = subprocess.check_output(
        [
            "docker",
            "run",
            "--rm",
            "--pull=never",
            "--network=none",
            "--read-only",
            "--entrypoint=python",
            image,
            "-B",
            "-c",
            READ_MODULE,
        ],
        text=True,
    )
    version, path, source = json.loads(output)
    if version != "4.3.1" or not re.fullmatch(
        r"/usr/local/lib/python3\.\d+/site-packages/greeclimate/discovery\.py", path
    ):
        raise ValueError("Unsupported greeclimate version or installation path")
    return path, source


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", required=True)
    parser.add_argument("--ip", required=True)
    parser.add_argument("--mac", required=True)
    parser.add_argument("--output-dir", type=Path, default=Path("gree-local"))
    args = parser.parse_args()
    try:
        ip, mac = target(args.ip, args.mac)
        path, source = read_image(args.image)
        result = adapt(source, ip, mac)
        args.output_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        output = args.output_dir / PurePosixPath(path).name
        fd = os.open(output, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(fd, "wb") as file:
            file.write(result.encode())
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        parser.error(str(exc))
    print("Add this read-only bind mount under the Home Assistant service's volumes:")
    print("      - " + json.dumps(f"{output.resolve()}:{path}:ro"))


if __name__ == "__main__":
    main()
