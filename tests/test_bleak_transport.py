"""BleakTransport against a fake bleak: direct connection by address, scan fallback, cleanup after a lost link.

The real-world case behind these tests: a Coyote that is paired in the Windows Bluetooth settings is reconnected by
Windows itself right after the link drops, so it stops advertising and never shows up in a scan. Version 1.5.0 only
scanned, reported "not found" forever and never got the device back.
"""
import asyncio
import types
import unittest
from unittest import mock

from coyote_vrc import protocol
from coyote_vrc.ble import BleakTransport, CoyoteLink
from coyote_vrc.control import Controller
from coyote_vrc.settings import Settings

ADDR = "AA:BB:CC:00:11:22"   # made up


async def until(cond, timeout=3.0):
    loop = asyncio.get_running_loop()
    end = loop.time() + timeout
    while loop.time() < end:
        if cond():
            return True
        await asyncio.sleep(0.02)
    return cond()


class FakeBLEDevice:
    def __init__(self, address, name, details):
        self.address, self.name, self.details = address, name, details


class FakeRequester:
    """The WinRT BluetoothLEDevice behind a bleak client."""

    def __init__(self):
        self.param_requests = []

    def request_preferred_connection_parameters(self, which):
        self.param_requests.append(which)
        return types.SimpleNamespace(status="SUCCESS", close=lambda: None)

    def get_connection_parameters(self):
        return types.SimpleNamespace(connection_interval=24, link_timeout=400)   # 30 ms, 4 s (Windows default)


class FakeServices:
    def __init__(self, has_write_char=True):
        self.has_write_char = has_write_char

    def get_characteristic(self, uuid):
        if uuid == protocol.CHAR_WRITE and self.has_write_char:
            return types.SimpleNamespace(properties=["write-without-response"])
        return None


class FakeBleak:
    """Stands in for the bleak module. `plan` says what each new client's connect() does, in order:
    "ok", "fail" (raises TimeoutError) or "hang" (never returns); with the plan empty it is "ok"."""

    def __init__(self, advertising=True):
        self.advertising = advertising   # False = what a Coyote held by Windows looks like: absent from every scan
        self.plan = []
        self.clients = []
        self.scans = []
        self.has_write_char = True
        fake = self

        class Client:
            def __init__(self, device, disconnected_callback=None, timeout=10.0):
                self.device, self.on_disc, self.timeout = device, disconnected_callback, timeout
                self.address = device.address
                self.connected = False
                self.disposed = 0
                self.writes = []
                self.services = None
                self._backend = types.SimpleNamespace(_requester=FakeRequester())
                fake.clients.append(self)

            @property
            def is_connected(self):
                return self.connected

            async def connect(self):
                action = fake.plan.pop(0) if fake.plan else "ok"
                if action == "fail":
                    raise asyncio.TimeoutError()
                if action == "cancelled-by-windows":   # bleak's FutureLike on an operation Windows cancelled
                    raise asyncio.CancelledError()
                if action == "hang":
                    await asyncio.Event().wait()
                self.connected = True
                self.services = FakeServices(fake.has_write_char)

            async def start_notify(self, uuid, callback):
                self.notify = callback

            async def write_gatt_char(self, uuid, data, response=False):
                if not self.connected:
                    raise OSError("not connected")
                self.writes.append(bytes(data))

            async def read_gatt_char(self, uuid):
                return bytes([77])

            async def disconnect(self):
                self.disposed += 1
                self.connected = False

            def lose_link(self):
                """What bleak does when the link drops: session closed, callback, GATT objects left open."""
                self.connected = False
                if self.on_disc:
                    self.on_disc(self)

        class Scanner:
            @staticmethod
            async def find_device_by_filter(filt, timeout=10.0):
                fake.scans.append(("name", timeout))
                await asyncio.sleep(0)
                return FakeBLEDevice(ADDR, protocol.DEVICE_NAME, object()) if fake.advertising else None

            @staticmethod
            async def find_device_by_address(address, timeout=10.0):
                fake.scans.append(("address", timeout))
                await asyncio.sleep(0)
                return FakeBLEDevice(address, protocol.DEVICE_NAME, object()) if fake.advertising else None

        self.BleakClient = Client
        self.BleakScanner = Scanner
        self.BLEDevice = FakeBLEDevice


class TransportTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.fake = FakeBleak()
        patcher = mock.patch.object(BleakTransport, "_bleak", staticmethod(lambda: self.fake))
        patcher.start()
        self.addCleanup(patcher.stop)
        self.t = BleakTransport()
        self.lost = []
        self.notes = []

    async def connect(self, address=ADDR):
        return await self.t.connect(address, lambda: self.lost.append(1), self.notes.append)

    async def test_saved_address_connects_directly_without_scanning(self):
        self.fake.advertising = False          # held by Windows: invisible to a scan
        info = await self.connect()
        self.assertEqual(self.fake.scans, [])
        self.assertEqual(len(self.fake.clients), 1)
        self.assertIsInstance(self.fake.clients[0].device, FakeBLEDevice)
        self.assertEqual(self.fake.clients[0].device.address, ADDR)
        self.assertEqual(info, {"name": protocol.DEVICE_NAME, "address": ADDR})
        self.assertTrue(self.t.connected)

    async def test_direct_failure_falls_back_to_a_scan_and_disposes_the_failed_client(self):
        self.fake.plan = ["fail"]
        info = await self.connect()
        self.assertEqual(self.fake.scans, [("name", 10.0)])
        first, second = self.fake.clients
        self.assertEqual(first.disposed, 1)
        self.assertTrue(second.connected)
        self.assertIs(self.t.client, second)
        self.assertEqual(info["address"], ADDR)

    async def test_not_found_message_includes_the_direct_attempt(self):
        self.fake.advertising = False
        self.fake.plan = ["fail"]
        with self.assertRaises(RuntimeError) as ctx:
            await self.connect()
        msg = str(ctx.exception)
        self.assertIn("not found", msg)
        self.assertIn("direct connection: TimeoutError", msg)
        self.assertEqual(self.fake.clients[0].disposed, 1)
        self.assertFalse(self.t.connected)

    async def test_without_a_saved_address_it_scans_by_name(self):
        info = await self.connect(address=None)
        self.assertEqual(self.fake.scans, [("name", 10.0)])
        self.assertEqual(info["name"], protocol.DEVICE_NAME)
        self.assertTrue(self.t.connected)

    async def test_a_lost_link_is_still_disposed_on_disconnect(self):
        await self.connect()
        client = self.fake.clients[0]
        client.lose_link()
        self.assertEqual(self.lost, [1])
        self.assertFalse(self.t.connected)
        await self.t.disconnect()
        self.assertEqual(client.disposed, 1)    # 1.5.0 skipped this because the client was no longer connected
        self.assertIsNone(self.t.client)

    async def test_never_asks_windows_for_other_connection_parameters(self):
        await self.connect()
        self.assertEqual(self.fake.clients[0]._backend._requester.param_requests, [])

    async def test_link_parameters_for_the_log(self):
        self.assertEqual(self.t.link_parameters(), "")
        await self.connect()
        self.assertEqual(self.t.link_parameters(), "interval 30.0 ms, supervision timeout 4.0 s")

    async def test_cancelled_direct_connection_is_disposed(self):
        self.fake.plan = ["hang"]
        task = asyncio.create_task(self.connect())
        self.assertTrue(await until(lambda: len(self.fake.clients) == 1))
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.assertEqual(self.fake.clients[0].disposed, 1)

    async def test_missing_write_characteristic_leaves_the_client_for_cleanup(self):
        self.fake.has_write_char = False
        with self.assertRaises(RuntimeError):
            await self.connect()
        client = self.fake.clients[0]
        self.assertIs(self.t.client, client)
        await self.t.disconnect()
        self.assertEqual(client.disposed, 1)


class LinkWithBleakTransportTests(unittest.IsolatedAsyncioTestCase):
    """The whole loop (CoyoteLink) on the fake bleak: the bug the user hit, end to end."""

    def setUp(self):
        self.fake = FakeBleak(advertising=False)   # like the user's paired Coyote: never seen in a scan
        patcher = mock.patch.object(BleakTransport, "_bleak", staticmethod(lambda: self.fake))
        patcher.start()
        self.addCleanup(patcher.stop)
        self.settings = Settings().validate()
        self.settings.device_address = ADDR
        self.control = Controller(self.settings)
        self.link = CoyoteLink(self.control, self.settings, BleakTransport())

    async def asyncTearDown(self):
        await self.link.disconnect()

    def logs(self):
        return self.control.log_since(0)[1]

    async def test_a_dropped_link_comes_back_without_a_scan(self):
        await self.link.connect()
        self.assertTrue(await until(lambda: self.link.state == "connected"))
        first = self.fake.clients[0]
        self.assertTrue(await until(lambda: len(first.writes) >= 3))
        first.lose_link()
        self.assertTrue(await until(lambda: len(self.fake.clients) == 2 and self.link.state == "connected", 4.0))
        self.assertEqual(first.disposed, 1)
        self.assertEqual(self.fake.scans, [])
        second = self.fake.clients[1]
        self.assertTrue(await until(lambda: len(second.writes) >= 2))
        self.assertEqual(second.writes[0][0], 0xBF)          # the soft limits are written again on every connection
        self.assertTrue(any("Bluetooth connection lost after" in line for line in self.logs()))

    async def test_an_operation_cancelled_by_windows_while_reconnecting_does_not_stop_the_app(self):
        # what happened on 2026-12-02 at 20:38: the link dropped, the reconnection hit a CancelledError raised by bleak
        # for an operation Windows cancelled, and 1.5.0 took it for the Disconnect button and stopped for good
        await self.link.connect()
        self.assertTrue(await until(lambda: self.link.state == "connected"))
        self.fake.plan = ["cancelled-by-windows"]
        self.fake.clients[0].lose_link()
        self.assertTrue(await until(lambda: len(self.fake.clients) == 3 and self.link.state == "connected", 6.0))
        self.assertEqual(self.fake.clients[1].disposed, 1)
        self.assertTrue(any("Windows cancelled a Bluetooth operation" in line for line in self.logs()))

    async def test_the_link_parameters_are_logged_after_connecting(self):
        await self.link.connect()
        self.assertTrue(await until(lambda: any("Bluetooth link: interval 30.0 ms" in line for line in self.logs()),
                                    4.5))
        self.assertEqual(self.fake.clients[0]._backend._requester.param_requests, [])


if __name__ == "__main__":
    unittest.main()
