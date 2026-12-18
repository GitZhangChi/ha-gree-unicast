import asyncio
import importlib.util
import os
import unittest
from ipaddress import IPv4Address
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from prepare import adapt, read_image, target


class TargetTests(unittest.TestCase):
    def test_normalize(self):
        for mac in ("02000000aabb", "02:00:00:00:AA:BB", "02-00-00-00-aa-bb"):
            self.assertEqual(target("10.0.0.7", mac), ("10.0.0.7", "02000000aabb"))

    def test_reject_invalid(self):
        for mac in (
            "",
            "a:b",
            "00" * 6,
            "ff" * 6,
            "02:00-00-00-00-07",
            '02"0000000007',
        ):
            with self.assertRaises(ValueError):
                target("10.0.0.7", mac)
        for ip in ("127.0.0.1", "224.0.0.1", "8.8.8.8", "invalid", "::1"):
            with self.assertRaises(ValueError):
                target(ip, "02000000aabb")

    def test_reject_changed_source(self):
        with self.assertRaisesRegex(ValueError, "Unrecognized"):
            adapt("unexpected", "10.0.0.7", "02000000aabb")

    def test_reject_wrong_image(self):
        with self.assertRaises(ValueError):
            read_image("--privileged")


@unittest.skipUnless(
    os.environ.get("HA_IMAGE"), "set HA_IMAGE for the offline container test"
)
class DiscoveryTests(unittest.IsolatedAsyncioTestCase):
    async def test_unicast_and_reassignment(self):
        _, source = await asyncio.to_thread(read_image, os.environ["HA_IMAGE"])
        ip, mac = "10.0.0.7", "02000000aabb"
        with TemporaryDirectory(dir=".") as folder:
            module_path = Path(folder) / "discovery.py"
            module_path.write_text(adapt(source, ip, mac))
            spec = importlib.util.spec_from_file_location("test_discovery", module_path)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            device = module.Discovery()
        with patch.object(device, "search_devices", new_callable=AsyncMock) as search:
            await device.scan(bcast_ifaces=[IPv4Address("255.255.255.255")])
            search.assert_awaited_once_with(target_addresses=[IPv4Address(ip)])
        for addr, identity in [(ip, "02000000aabc"), ("10.0.0.8", mac)]:
            await device.device_found(SimpleNamespace(ip=addr, mac=identity))
        self.assertEqual(device.devices, [])
        expected = SimpleNamespace(ip=ip, mac=mac, port=7000)
        await device.device_found(expected)
        self.assertEqual(device.devices, [expected])
        device.close()


if __name__ == "__main__":
    unittest.main()
