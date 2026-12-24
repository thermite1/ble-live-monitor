"""Scan, connect, and read smartwatch data over BLE or in simulation."""

import asyncio
import sys
from contextlib import suppress
from dataclasses import dataclass

from bleak import BleakClient, BleakScanner
from bleak.backends.device import BLEDevice
from bleak.uuids import normalize_uuid_16


BATTERY_SERVICE = normalize_uuid_16(0x180F)
DEVICE_INFORMATION_SERVICE = normalize_uuid_16(0x180A)
GENERIC_ACCESS_SERVICE = normalize_uuid_16(0x1800)
BATTERY_LEVEL = normalize_uuid_16(0x2A19)
DEVICE_NAME = normalize_uuid_16(0x2A00)
CONNECT_TIMEOUT = 12
TEXT_CHARACTERISTICS = {
    "Manufacturer": normalize_uuid_16(0x2A29),
    "Model": normalize_uuid_16(0x2A24),
    "Firmware": normalize_uuid_16(0x2A26),
}
APPLE_CHARACTERISTICS = {
    "Hardware": normalize_uuid_16(0x2A27),
    "Software": normalize_uuid_16(0x2A28),
}
INFORMATION_FIELDS = ("Battery", *TEXT_CHARACTERISTICS, *APPLE_CHARACTERISTICS)


def _advertised_connectability(advertisement):
    # Bleak exposes the Windows advertisement and scan response separately.
    platform_data = getattr(advertisement, "platform_data", ())
    if sys.platform == "win32" and len(platform_data) >= 2:
        packet = getattr(platform_data[1], "adv", None)
        return getattr(packet, "is_connectable", None)
    return None


@dataclass(frozen=True)
class Device:
    name: str | None
    address: str
    ble_device: BLEDevice | None = None
    rssi: int | None = None
    connectable: bool | None = None

    @property
    def display_name(self):
        return self.name or "Unnamed device"

    @property
    def simulated(self):
        return self.ble_device is None


SIMULATED_WATCH = Device("Demo SmartWatch (simulated)", "SIM-001")
SIMULATED_INFORMATION = {
    "Battery": "78%",
    "Manufacturer": "Demo Wearables",
    "Model": "SW-100",
    "Firmware": "1.0.0",
}


class BluetoothManager:
    def __init__(self, on_connection_lost):
        self.on_connection_lost = on_connection_lost
        self.device = None
        self.client = None

    async def scan(self, simulation):
        if simulation:
            await asyncio.sleep(0.3)
            return [SIMULATED_WATCH]

        found = await BleakScanner.discover(timeout=5.0, return_adv=True)
        devices = [
            Device((advertisement.local_name or "").strip() or (device.name or "").strip() or None,
                   device.address, device, advertisement.rssi,
                   _advertised_connectability(advertisement))
            for device, advertisement in found.values()
        ]
        return sorted(devices, key=lambda device: (
            device.connectable is False, not device.name, -device.rssi, device.address
        ))

    async def connect(self, device, on_connected=None):
        if self.device is not None:
            raise RuntimeError("Disconnect the current device first.")

        if device.simulated:
            await asyncio.sleep(0.3)
            self.device = device
            return SIMULATED_INFORMATION.copy()

        client = BleakClient(device.ble_device, disconnected_callback=self._connection_lost)
        try:
            try:
                await asyncio.wait_for(client.connect(), timeout=CONNECT_TIMEOUT)
            except asyncio.TimeoutError as error:
                raise asyncio.TimeoutError(
                    f"No connection within {CONNECT_TIMEOUT} seconds. "
                    "Check the device is ready to connect and scan again."
                ) from error
            if on_connected is not None:
                on_connected()
            information = await self._read_information(client, device.name)
            if not client.is_connected:
                raise RuntimeError("The device disconnected before its information could be read.")
        except Exception:
            # A failed connection or read may leave a partially opened connection.
            with suppress(Exception):
                await asyncio.wait_for(client.disconnect(), timeout=3)
            raise

        self.client = client
        self.device = device
        return information

    async def disconnect(self):
        if self.client is not None:
            await asyncio.wait_for(self.client.disconnect(), timeout=8)
        self.client = None
        self.device = None

    def _connection_lost(self, client):
        if client is self.client:
            device = self.device
            self.client = None
            self.device = None
            self.on_connection_lost(device)

    async def _read_information(self, client, device_name):
        information = {"Battery": await self._read_battery(client)}
        device_service = client.services.get_service(DEVICE_INFORMATION_SERVICE)
        for label, uuid in TEXT_CHARACTERISTICS.items():
            value, message = await self._read_text(client, device_service, uuid)
            information[label] = value or message

        manufacturer = information["Manufacturer"].casefold().rstrip(".")
        if manufacturer in {"apple", "apple inc", "apple computer, inc"}:
            for label, uuid in APPLE_CHARACTERISTICS.items():
                value, message = await self._read_text(client, device_service, uuid)
                information[label] = value or message

        if not device_name:
            generic_access = client.services.get_service(GENERIC_ACCESS_SERVICE)
            name, _ = await self._read_text(client, generic_access, DEVICE_NAME)
            if name:
                information["Name"] = name
        return information

    async def _read_text(self, client, service, uuid):
        data, message = await self._read_characteristic(client, service, uuid)
        if data is None:
            return None, message
        value = data.decode("utf-8", errors="replace").rstrip("\x00").strip()
        return value, "Unavailable"

    async def _read_battery(self, client):
        # Devices with several batteries can expose several Battery Services.
        message = "Not supported"
        for service in client.services:
            if service.uuid != BATTERY_SERVICE:
                continue
            battery, message = await self._read_characteristic(client, service, BATTERY_LEVEL)
            if battery is not None:
                if len(battery) == 1 and battery[0] <= 100:
                    return f"{battery[0]}%"
                message = "Invalid value"
        return message

    @staticmethod
    async def _read_characteristic(client, service, uuid):
        if service is None:
            return None, "Not supported"
        characteristic = service.get_characteristic(uuid)
        if characteristic is None:
            return None, "Not supported"
        if "read" not in characteristic.properties:
            return None, "Not readable"
        try:
            data = await asyncio.wait_for(client.read_gatt_char(characteristic), timeout=3)
            return data, ""
        except Exception:
            # A failed optional read should not hide information from other fields.
            return None, "Read failed"
