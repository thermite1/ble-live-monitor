"""Scan, connect, and read smartwatch data over BLE or in simulation."""

import asyncio
import sys
from contextlib import suppress
from dataclasses import dataclass
from datetime import datetime, timezone

from bleak import BleakClient, BleakScanner
from bleak.backends.device import BLEDevice
from bleak.uuids import normalize_uuid_16


BATTERY_SERVICE = normalize_uuid_16(0x180F)
DEVICE_INFORMATION_SERVICE = normalize_uuid_16(0x180A)
GENERIC_ACCESS_SERVICE = normalize_uuid_16(0x1800)
BATTERY_LEVEL = normalize_uuid_16(0x2A19)
BATTERY_LEVEL_STATUS = normalize_uuid_16(0x2BED)
DEVICE_NAME = normalize_uuid_16(0x2A00)
HEART_RATE_SERVICE = normalize_uuid_16(0x180D)
HEART_RATE_MEASUREMENT = normalize_uuid_16(0x2A37)
FITPRO_ACTIVITY_SERVICE = "6e400801-b5a3-f393-e0a9-e50e24dcca9d"
FITPRO_ACTIVITY_NOTIFY = "6e400003-b5a3-f393-e0a9-e50e24dcca9d"
FITPRO_DAY_TOTALS_HEADER = bytes.fromhex("cd 00 11 15 01 0c 00 0c")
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


def _notification_packet(service_uuid, characteristic_uuid, handle, data):
    packet = {
        "received_at": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
        "service_uuid": service_uuid,
        "characteristic_uuid": characteristic_uuid,
        "handle": handle,
        "data_hex": data.hex(" "),
    }
    if service_uuid == BATTERY_SERVICE and characteristic_uuid == BATTERY_LEVEL:
        if len(data) == 1 and data[0] <= 100:
            packet["battery_percent"] = data[0]
    if service_uuid == HEART_RATE_SERVICE and characteristic_uuid == HEART_RATE_MEASUREMENT and data:
        value_end = 3 if data[0] & 1 else 2
        if len(data) >= value_end:
            packet["heart_rate_bpm"] = int.from_bytes(data[1:value_end], "little")
    if (service_uuid == FITPRO_ACTIVITY_SERVICE and characteristic_uuid == FITPRO_ACTIVITY_NOTIFY
            and len(data) == 20 and data.startswith(FITPRO_DAY_TOTALS_HEADER)):
        packet["activity_totals"] = {
            "steps": int.from_bytes(data[10:14], "big"),
            "distance_raw": int.from_bytes(data[14:18], "big"),
            "calories": int.from_bytes(data[18:20], "big"),
        }
    return packet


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
        self.simulation_task = None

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

    async def connect(self, device, on_connected=None, on_notification=None):
        if self.device is not None:
            raise RuntimeError("Disconnect the current device first.")

        if device.simulated:
            await asyncio.sleep(0.3)
            self.device = device
            reads = [
                {"service_uuid": BATTERY_SERVICE, "characteristic_uuid": BATTERY_LEVEL,
                 "data_hex": bytes([78]).hex(" ")},
                *(
                    {"service_uuid": DEVICE_INFORMATION_SERVICE, "characteristic_uuid": uuid,
                     "data_hex": SIMULATED_INFORMATION[label].encode("utf-8").hex(" ")}
                    for label, uuid in TEXT_CHARACTERISTICS.items()
                ),
            ]
            demo_services = [
                {"uuid": BATTERY_SERVICE, "characteristics": []},
                {"uuid": DEVICE_INFORMATION_SERVICE, "characteristics": []},
                {"uuid": HEART_RATE_SERVICE, "characteristics": [
                    {"uuid": HEART_RATE_MEASUREMENT, "handle": 7,
                     "properties": ["notify"], "descriptors": [],
                     "notification_status": "Subscribed" if on_notification else "Not subscribed"},
                ]},
            ]
            for handle, read in enumerate(reads, start=1):
                read["handle"] = handle
                service = demo_services[0 if read["service_uuid"] == BATTERY_SERVICE else 1]
                service["characteristics"].append({
                    "uuid": read["characteristic_uuid"], "handle": handle,
                    "properties": ["read"], "descriptors": [],
                })
            if on_notification is not None:
                self.simulation_task = asyncio.create_task(self._simulate_notifications(on_notification))
            return SIMULATED_INFORMATION.copy(), reads, demo_services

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
            cache = {}
            information = await self._read_information(client, device.name, cache)
            reads, services = await self._inspect_gatt(client, cache, on_notification)
            if not client.is_connected:
                raise RuntimeError("The device disconnected before its information could be read.")
        except Exception:
            # A failed connection or read may leave a partially opened connection.
            with suppress(Exception):
                await asyncio.wait_for(client.disconnect(), timeout=3)
            raise

        self.client = client
        self.device = device
        return information, reads, services

    async def disconnect(self):
        if self.simulation_task is not None:
            self.simulation_task.cancel()
            with suppress(asyncio.CancelledError):
                await self.simulation_task
            self.simulation_task = None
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

    @staticmethod
    async def _simulate_notifications(on_notification):
        bpm = 72
        while True:
            on_notification(_notification_packet(
                HEART_RATE_SERVICE, HEART_RATE_MEASUREMENT, 7, bytes((0, bpm))
            ))
            await asyncio.sleep(1)
            bpm = 72 if bpm == 76 else bpm + 1

    async def _read_information(self, client, device_name, cache):
        information = {"Battery": await self._read_battery(client, cache)}
        device_service = client.services.get_service(DEVICE_INFORMATION_SERVICE)
        for label, uuid in TEXT_CHARACTERISTICS.items():
            value, message = await self._read_text(client, device_service, uuid, cache)
            information[label] = value or message

        manufacturer = information["Manufacturer"].casefold().rstrip(".")
        if manufacturer in {"apple", "apple inc", "apple computer, inc"}:
            for label, uuid in APPLE_CHARACTERISTICS.items():
                value, message = await self._read_text(client, device_service, uuid, cache)
                information[label] = value or message

        if not device_name:
            generic_access = client.services.get_service(GENERIC_ACCESS_SERVICE)
            name, _ = await self._read_text(client, generic_access, DEVICE_NAME, cache)
            if name:
                information["Name"] = name
        return information

    async def _inspect_gatt(self, client, cache, on_notification):
        reads = []
        services = []
        for service in client.services:
            characteristics = []
            services.append({"uuid": service.uuid, "handle": service.handle, "characteristics": characteristics})
            for characteristic in service.characteristics:
                if not client.is_connected:
                    return reads, services
                properties = list(characteristic.properties)
                entry = {
                    "uuid": characteristic.uuid,
                    "handle": characteristic.handle,
                    "properties": properties,
                    "descriptors": [
                        {"uuid": descriptor.uuid, "handle": descriptor.handle}
                        for descriptor in characteristic.descriptors
                    ],
                }
                characteristics.append(entry)
                if "read" in properties:
                    data, error = await self._read_gatt_value(client, characteristic, cache)
                    if data is None:
                        entry["read_error"] = error
                    else:
                        reads.append({
                            "service_uuid": service.uuid,
                            "characteristic_uuid": characteristic.uuid,
                            "handle": characteristic.handle,
                            "data_hex": data.hex(" "),
                        })
                if on_notification is not None and ("notify" in properties or "indicate" in properties):
                    entry["notification_status"] = await self._subscribe(client, characteristic, on_notification)
        return reads, services

    @staticmethod
    async def _subscribe(client, characteristic, on_notification):
        def receive(sender, data):
            on_notification(_notification_packet(sender.service_uuid, sender.uuid, sender.handle, data))

        try:
            await asyncio.wait_for(client.start_notify(characteristic, receive), timeout=3)
        except Exception as error:
            return str(error) or type(error).__name__
        return "Subscribed"

    async def _read_text(self, client, service, uuid, cache):
        data, message = await self._read_characteristic(client, service, uuid, cache)
        if data is None:
            return None, message
        value = data.decode("utf-8", errors="replace").rstrip("\x00").strip()
        return value, "Unavailable"

    async def _read_battery(self, client, cache):
        # Devices with several batteries can expose several Battery Services.
        services = [service for service in client.services if service.uuid == BATTERY_SERVICE]
        message = "Not supported"
        for service in services:
            battery, reason = await self._read_characteristic(client, service, BATTERY_LEVEL, cache)
            if battery is None:
                if reason != "Not supported":
                    message = reason
            elif len(battery) == 1 and battery[0] <= 100:
                return f"{battery[0]}%"
            else:
                message = "Invalid value"

        for service in services:
            status, reason = await self._read_characteristic(client, service, BATTERY_LEVEL_STATUS, cache)
            if status is not None:
                percentage = self._battery_percentage_from_status(status)
                if percentage is not None:
                    return f"{percentage}%"
                if message == "Not supported":
                    message = "Unavailable"
            elif reason != "Not supported" and message == "Not supported":
                message = reason
        return message

    @staticmethod
    def _battery_percentage_from_status(data):
        # The flags and two-byte power state precede the optional fields.
        if len(data) < 3:
            return None
        flags = data[0]
        battery_present = data[1] & 0x01
        if not battery_present or not (flags & 0x02):
            return None
        # The percentage follows the optional two-byte battery identifier.
        level_index = 5 if flags & 0x01 else 3
        required_length = level_index + 1 + bool(flags & 0x04)
        if len(data) >= required_length and data[level_index] <= 100:
            return data[level_index]
        return None

    async def _read_characteristic(self, client, service, uuid, cache):
        if service is None:
            return None, "Not supported"
        characteristic = service.get_characteristic(uuid)
        if characteristic is None:
            return None, "Not supported"
        if "read" not in characteristic.properties:
            return None, "Not readable"
        return await self._read_gatt_value(client, characteristic, cache)

    @staticmethod
    async def _read_gatt_value(client, characteristic, cache):
        handle = characteristic.handle
        if handle not in cache:
            try:
                data = await asyncio.wait_for(client.read_gatt_char(characteristic), timeout=3)
                cache[handle] = (data, "")
            except Exception:
                # A failed optional read should not hide information from other fields.
                cache[handle] = (None, "Read failed")
        return cache[handle]
