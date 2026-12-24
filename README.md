# BLE Live Monitor

BLE Live Monitor is a desktop app that discovers nearby Bluetooth Low Energy (BLE) devices, reads their GATT characteristics, and streams notifications from a connected device. It uses Tkinter with `ttk` for the interface and Bleak for Bluetooth communication.

## Installation and execution

Use Python 3.10 or newer with Tkinter. Run `python -m tkinter` to check that Tkinter opens a window. Some Linux distributions package it separately, for example as `python3-tk` on Ubuntu.

Open a terminal in the project directory and run the commands for your platform.

**Windows PowerShell**

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

**macOS or Linux**

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python main.py
```

For real Bluetooth, turn on the computer's BLE adapter, allow Bluetooth access if the operating system prompts you, and put the smartwatch in a mode where it advertises over BLE. On Linux, the system also needs a working BlueZ installation.

## Bluetooth connection plan

1. Uncheck **Simulation Mode**, then select **Scan**. Bleak listens for BLE advertisements for about five seconds. The list shows names, addresses or platform IDs, and received signal strength (RSSI). Check **Show unnamed devices** to see devices without names, without rescanning. Results are grouped by name availability and sorted by strongest signal, with known broadcast-only results at the end. On Windows, **Connect** is disabled when the device's last advertisement explicitly indicated that it did not accept connections. Rescan if the device changes mode. Results with unknown connection capability remain selectable for connection.
2. Select your device and click **Connect**. The app displays elapsed time and distinguishes opening the BLE connection from reading GATT information. If the connection attempt times out after 12 seconds, the app displays a message after cleaning up the attempt. Put the watch in its Bluetooth pairing or discovery screen and scan again if needed.
3. Select **Disconnect** to close the connection and clear the displayed readings. Disconnect before changing modes or starting a new scan. Closing the window also attempts to disconnect.

## BLE communication and data retrieval

The connected device is the BLE peripheral and GATT server. The computer acts as the central and GATT client. Advertisements help the computer find the device. After connecting, Bleak discovers its GATT services. Services group related values called characteristics, which the app reads by UUID.

| GATT service | Characteristic | How the app displays it |
| --- | --- | --- |
| Battery Service (`180F`) | Battery Level (`2A19`) | One byte as a percentage from 0 to 100 |
| Battery Service (`180F`) | Battery Level Status (`2BED`) | Fallback percentage when standard Battery Level cannot be read and the status contains a valid percentage |
| Device Information (`180A`) | Manufacturer Name (`2A29`) | UTF-8 text |
| Device Information (`180A`) | Model Number (`2A24`) | UTF-8 text |
| Device Information (`180A`) | Firmware Revision (`2A26`) | UTF-8 text |
| Device Information (`180A`) | Hardware Revision (`2A27`) and Software Revision (`2A28`) | Optional UTF-8 text when the manufacturer identifies as Apple |
| Generic Access (`1800`) | Device Name (`2A00`) | Fallback name when the scan did not report one |
| Heart Rate (`180D`) | Heart Rate Measurement (`2A37`) | Beats per minute from live notifications |

The app shows **Not supported** when a service or characteristic is missing, **Not readable** when the characteristic does not advertise read support, and **Read failed** if a read request fails. It continues reading the other fields. The Apple fields use standard GATT reads and depend on what the connected device exposes, just like the battery level. Tkinter runs on the main thread and Bluetooth operations share one background asyncio event loop so the interface can respond during a scan or connection.

After connection, **Live GATT data (JSON)** shows the discovered services, characteristics, and descriptors, plus successful initial reads and up to the latest 100 notifications or indications. Live packets include a UTC timestamp, characteristic UUID, and hexadecimal payload. **Latest BLE data** shows the most recent packet on the right. Disconnecting clears both views.

See the [Bluetooth SIG Assigned Numbers](https://www.bluetooth.com/wp-content/uploads/Files/Specification/HTML/Assigned_Numbers/out/en/index-en.html), the [Bleak client documentation](https://bleak.readthedocs.io/en/stable/api/client.html), and [Windows advertisement connectability](https://learn.microsoft.com/en-us/uwp/api/windows.devices.bluetooth.advertisement.bluetoothleadvertisementreceivedeventargs.isconnectable).

## Simulation mode

Simulation Mode starts enabled. Click **Scan**, select **Demo SmartWatch (simulated)** with ID `SIM-001`, and click **Connect**. The status becomes **Connected (simulated)**, the battery shows **78%**, and a simulated heart rate packet arrives every second. Manufacturer, model, and firmware are also fixed demo values. Click **Disconnect** to clear the readings. The simulation uses local values and does not access the Bluetooth adapter.

## Test scenarios

| Scenario | Expected result |
| --- | --- |
| Scan, connect, and disconnect in Simulation Mode | The demo watch reports 78%, streams example heart rate packets, and clears both views on disconnect. |
| Switch modes while disconnected | The device list clears so the next scan uses the selected mode. |
| Connect to a BLE device with standard readable characteristics | Available battery and device information appears. |
| Connect to a BLE device with missing or unreadable characteristics | The corresponding fields explain why a value is unavailable. Other fields can still be read. |
| Bluetooth adapter unavailable, connection fails, or link drops | The app displays a message and allows a retry once disconnected. |

## Test results

Environment used for testing was Windows with Python 3.12.10, Tk 8.6, and Bleak 3.1.0.

| Result | Observed outcome |
| --- | --- |
| Passed | Both Python files compiled and imported. `pip check` reported no broken dependencies. Test discovery found zero bundled tests, so the functional checks were run separately. |
| Passed | The app opened normally, and the controls and device list fit at the default and minimum window sizes. The simulated watch was discovered and selected, displayed 78% and all device information, and cleared the readings on disconnect. |
| Passed | A real Windows BLE scan returned 43 devices. Tkinter processed timer callbacks throughout the scan and during mocked connection and disconnection operations. |
| Passed | The updated Windows scan found 39 devices, of which one reported a name and 15 advertised as broadcast-only. Filtering and signal ordering worked, and broadcast-only rows disabled **Connect**. Connection stages and timeout recovery passed with a mocked client. |
| Passed with mocks | An unavailable adapter, empty scan, failed connection and retry, missing or unreadable GATT fields, failed reads, unexpected disconnection, and window-close cleanup produced the expected results. Standard GATT UUIDs and value decoding were verified with Bleak service objects. |
| Passed with mocks | Apple hardware and software revisions, GATT name fallback, and the display of unsupported or failed reads were verified through the interface. |
| Passed in simulation | Incoming heart rate packets refreshed both the right panel and the JSON view. The feed stopped on disconnect and started again on reconnect. |
| Verified on hardware | A connection to an iPad returned four standard GATT reads and one successful notification subscription. The capture contained zero notification packets. |
| Passed with mocks | Both standard battery formats were checked with boundary percentages, optional fields, invalid data, and missing batteries. The Battery Level Status fallback was not verified on a physical watch. |
| Failed initially, fixed and retested | Multiple Battery Service instances caused the GATT lookup to fail, and an unavailable adapter displayed a raw exception tuple. The app now uses the first valid battery reading and shows a readable error message. Both checks passed after the fixes. |
| Pending | A physical smartwatch session, a disabled-adapter test, and testing on macOS and Linux. |

### Example output from the simulated watch

The demo watch reports **78% battery**, manufacturer **Demo Wearables**, model **SW-100**, and firmware **1.0.0**. Here is an excerpt from its live JSON feed. The battery byte `4e` is decimal 78. In the heart rate payload `00 48`, the first byte is the flags field and `48` is decimal 72 bpm.

```json
{
  "address": "SIM-001",
  "simulated": true,
  "notifications": [
    {
      "service_uuid": "0000180d-0000-1000-8000-00805f9b34fb",
      "characteristic_uuid": "00002a37-0000-1000-8000-00805f9b34fb",
      "data_hex": "00 48",
      "heart_rate_bpm": 72
    }
  ],
  "gatt_reads": [
    {
      "service_uuid": "0000180f-0000-1000-8000-00805f9b34fb",
      "characteristic_uuid": "00002a19-0000-1000-8000-00805f9b34fb",
      "data_hex": "4e"
    }
  ]
}
```

### Observed GATT reads from a physical iPad

In a real BLE session with Simulation Mode off, the connected iPad returned these values.

| Characteristic | Bytes (hex) | Decoded value |
| --- | --- | --- |
| Device Name (`2A00`) | `69 50 61 64` | `iPad` |
| Appearance (`2A01`) | `80 02` | `0x0280` (Generic Media Player) |
| Manufacturer Name (`2A29`) | `41 70 70 6c 65 20 49 6e 63 2e` | `Apple Inc.` |
| Model Number (`2A24`) | `69 50 61 64 31 35 2c 33` | `iPad15,3` |

The iPad did not expose the standard Battery Service (`180F`) in this session. One notification subscription succeeded and two returned access or authentication errors. The capture contained no live packets.

## Limitations

The app supports one BLE connection at a time and displays one battery level. The available data depends on what the device exposes to this BLE client. Some watches use proprietary services or require system pairing. Simultaneous access while a watch or accessory is connected to a phone depends on the device. Model-specific history sync, such as stored workouts or sleep, requires separate support. On macOS, the address column shows a platform-assigned UUID.
