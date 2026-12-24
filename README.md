# BLE Live Monitor

## Contributors

| Student ID | Name | GitHub |
| --- | --- | --- |
| 230029008 | Berkay Demiral | [@thermite1](https://github.com/thermite1) |
| 230029007 | Anıl Efe Çakmak | [@ANLLEFE](https://github.com/ANLLEFE) |
| 230029021 | Elif Yıldırım | [@Elifbuseyildirm](https://github.com/Elifbuseyildirm) |
| 240043002 | Öykünur Akyüz | [@oykunurakyz](https://github.com/oykunurakyz) |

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
| Connected to a physical smartwatch | BLE Live Monitor connected to the Ultra2, discovered 7 GATT services, completed 14 characteristic reads, and subscribed to 6 characteristics. |
| Passed with mocks | Both standard battery formats were checked with boundary percentages, optional fields, invalid data, and missing batteries. The Battery Level Status fallback was not verified on a physical watch. |
| Failed initially, fixed and retested | Multiple Battery Service instances caused the GATT lookup to fail, and an unavailable adapter displayed a raw exception tuple. The app now uses the first valid battery reading and shows a readable error message. Both checks passed after the fixes. |
| Pending | A disabled-adapter test and testing on macOS and Linux. |

### Physical smartwatch test

> **Hardware test.** BLE Live Monitor connected to a physical **Ultra2** smartwatch with Simulation Mode disabled. The screenshot shows the app's device information panel from that test.

![BLE Live Monitor connected to an Ultra2 smartwatch showing LS767(4th), firmware V26644, and a reported battery level of 0%](docs/ultra2-hardware-test.png)

The watch returned `LS767(4th)` in the Manufacturer Name characteristic. Seven of the fourteen successful reads contained data and seven returned empty payloads.

| Characteristic | Raw hex | Reported value |
| --- | --- | --- |
| Manufacturer Name (`2A29`) | `4c 53 37 36 37 28 34 74 68 29` | `LS767(4th)` |
| Firmware Revision (`2A26`) | `56 32 36 36 34 34` | `V26644` |
| Hardware Revision (`2A27`) | `4c 4a 37 33 37 5f 4d 42 5f 56 32 2e 33` | `LJ737_MB_V2.3` |
| Battery Level (`2A19`) | `00` | 0% as reported by the watch |

All six subscriptions showed `Subscribed`. No live packets arrived before the capture was taken, and the watch did not expose the standard Heart Rate Measurement (`2A37`) characteristic in this session..

#### Live activity notifications

A follow-up Ultra2 capture contains five complete notifications from characteristic `6e400003-b5a3-f393-e0a9-e50e24dcca9d` under service `6e400801-b5a3-f393-e0a9-e50e24dcca9d`. It also includes one additional payload whose timestamp and characteristic were cut off in the pasted capture. [Raw notification excerpt](docs/ultra2-live-notifications.json)

The 20-byte payloads start with `cd 00 11 15 01 0c 00 0c`, which matches the FitPro daily activity summary. The receiving code in Gadgetbridge reads big-endian step total, distance, and calories from zero-based byte ranges `[10:14]`, `[14:18]`, and `[18:20]`. The distance unit was unverified for this watch, so BLE Live Monitor exposes it as `distance_raw`. [FitPro frame format](https://gadgetbridge.org/internals/specifics/fitpro-protocol/) · [Gadgetbridge FitPro decoder](https://github.com/Freeyourgadget/Gadgetbridge/blob/master/app/src/main/java/nodomain/freeyourgadget/gadgetbridge/service/devices/fitpro/FitProDeviceSupport.java#L3508)

| Receive time (UTC) | Steps | Distance (raw) | Calories |
| --- | ---: | ---: | ---: |
| `10:59:23.803` | 3,163 | 1,897 | 53 |
| `10:59:29.180` | 3,169 | 1,900 | 53 |
| `11:00:40.267` | 3,172 | 1,903 | 53 |
| `11:00:48.397` | 3,182 | 1,909 | 53 |
| `11:01:08.201` | 3,187 | 1,912 | 53 |
| Timestamp omitted in capture | 3,192 | 1,915 | 53 |

On matching live packets, the right panel shows steps and calories. The JSON keeps the original `data_hex` and adds the decoded `activity_totals` fields. This decoder was verified by replaying the captured packets through the notification display.

<details>
<summary>Full Ultra2 JSON capture from the initial connection</summary>

The Bluetooth address is redacted. The GATT reads, service inventory, and subscription results are reproduced from the captured session.

```json
{
  "address": "[redacted]",
  "simulated": false,
  "notifications": [],
  "gatt_reads": [
    {
      "service_uuid": "00001800-0000-1000-8000-00805f9b34fb",
      "characteristic_uuid": "00002a00-0000-1000-8000-00805f9b34fb",
      "handle": 2,
      "data_hex": ""
    },
    {
      "service_uuid": "0000180a-0000-1000-8000-00805f9b34fb",
      "characteristic_uuid": "00002a29-0000-1000-8000-00805f9b34fb",
      "handle": 5,
      "data_hex": "4c 53 37 36 37 28 34 74 68 29"
    },
    {
      "service_uuid": "0000180a-0000-1000-8000-00805f9b34fb",
      "characteristic_uuid": "00002a24-0000-1000-8000-00805f9b34fb",
      "handle": 7,
      "data_hex": ""
    },
    {
      "service_uuid": "0000180a-0000-1000-8000-00805f9b34fb",
      "characteristic_uuid": "00002a25-0000-1000-8000-00805f9b34fb",
      "handle": 9,
      "data_hex": "4c 4a"
    },
    {
      "service_uuid": "0000180a-0000-1000-8000-00805f9b34fb",
      "characteristic_uuid": "00002a26-0000-1000-8000-00805f9b34fb",
      "handle": 11,
      "data_hex": "56 32 36 36 34 34"
    },
    {
      "service_uuid": "0000180a-0000-1000-8000-00805f9b34fb",
      "characteristic_uuid": "00002a27-0000-1000-8000-00805f9b34fb",
      "handle": 13,
      "data_hex": "4c 4a 37 33 37 5f 4d 42 5f 56 32 2e 33"
    },
    {
      "service_uuid": "0000180a-0000-1000-8000-00805f9b34fb",
      "characteristic_uuid": "00002a28-0000-1000-8000-00805f9b34fb",
      "handle": 15,
      "data_hex": "30 30 31 30 30 30 30 31 30 33 31 31 30 31 31 30 30 30 30 31 31 31 30 31 30 30 31 00"
    },
    {
      "service_uuid": "0000180a-0000-1000-8000-00805f9b34fb",
      "characteristic_uuid": "00002a23-0000-1000-8000-00805f9b34fb",
      "handle": 17,
      "data_hex": ""
    },
    {
      "service_uuid": "0000180a-0000-1000-8000-00805f9b34fb",
      "characteristic_uuid": "00002a2a-0000-1000-8000-00805f9b34fb",
      "handle": 19,
      "data_hex": "4c 53 37 36 37 28 34 74 68 29"
    },
    {
      "service_uuid": "0000180a-0000-1000-8000-00805f9b34fb",
      "characteristic_uuid": "00002a50-0000-1000-8000-00805f9b34fb",
      "handle": 21,
      "data_hex": ""
    },
    {
      "service_uuid": "0000180f-0000-1000-8000-00805f9b34fb",
      "characteristic_uuid": "00002a19-0000-1000-8000-00805f9b34fb",
      "handle": 24,
      "data_hex": "00"
    },
    {
      "service_uuid": "6e400801-b5a3-f393-e0a9-e50e24dcca9d",
      "characteristic_uuid": "6e400004-b5a3-f393-e0a9-e50e24dcca9d",
      "handle": 33,
      "data_hex": ""
    },
    {
      "service_uuid": "0000fee7-0000-1000-8000-00805f9b34fb",
      "characteristic_uuid": "0000fec9-0000-1000-8000-00805f9b34fb",
      "handle": 42,
      "data_hex": ""
    },
    {
      "service_uuid": "00003802-0000-1000-8000-00805f9b34fb",
      "characteristic_uuid": "00004a02-0000-1000-8000-00805f9b34fb",
      "handle": 45,
      "data_hex": ""
    }
  ],
  "gatt_services": [
    {
      "uuid": "00001800-0000-1000-8000-00805f9b34fb",
      "handle": 1,
      "characteristics": [
        {
          "uuid": "00002a00-0000-1000-8000-00805f9b34fb",
          "handle": 2,
          "properties": [
            "read",
            "write"
          ],
          "descriptors": []
        }
      ]
    },
    {
      "uuid": "0000180a-0000-1000-8000-00805f9b34fb",
      "handle": 4,
      "characteristics": [
        {
          "uuid": "00002a29-0000-1000-8000-00805f9b34fb",
          "handle": 5,
          "properties": [
            "read"
          ],
          "descriptors": []
        },
        {
          "uuid": "00002a24-0000-1000-8000-00805f9b34fb",
          "handle": 7,
          "properties": [
            "read"
          ],
          "descriptors": []
        },
        {
          "uuid": "00002a25-0000-1000-8000-00805f9b34fb",
          "handle": 9,
          "properties": [
            "read"
          ],
          "descriptors": []
        },
        {
          "uuid": "00002a26-0000-1000-8000-00805f9b34fb",
          "handle": 11,
          "properties": [
            "read"
          ],
          "descriptors": []
        },
        {
          "uuid": "00002a27-0000-1000-8000-00805f9b34fb",
          "handle": 13,
          "properties": [
            "read"
          ],
          "descriptors": []
        },
        {
          "uuid": "00002a28-0000-1000-8000-00805f9b34fb",
          "handle": 15,
          "properties": [
            "read"
          ],
          "descriptors": []
        },
        {
          "uuid": "00002a23-0000-1000-8000-00805f9b34fb",
          "handle": 17,
          "properties": [
            "read"
          ],
          "descriptors": []
        },
        {
          "uuid": "00002a2a-0000-1000-8000-00805f9b34fb",
          "handle": 19,
          "properties": [
            "read"
          ],
          "descriptors": []
        },
        {
          "uuid": "00002a50-0000-1000-8000-00805f9b34fb",
          "handle": 21,
          "properties": [
            "read"
          ],
          "descriptors": []
        }
      ]
    },
    {
      "uuid": "0000180f-0000-1000-8000-00805f9b34fb",
      "handle": 23,
      "characteristics": [
        {
          "uuid": "00002a19-0000-1000-8000-00805f9b34fb",
          "handle": 24,
          "properties": [
            "notify",
            "read"
          ],
          "descriptors": [
            {
              "uuid": "00002902-0000-1000-8000-00805f9b34fb",
              "handle": 26
            }
          ],
          "notification_status": "Subscribed"
        }
      ]
    },
    {
      "uuid": "6e400801-b5a3-f393-e0a9-e50e24dcca9d",
      "handle": 27,
      "characteristics": [
        {
          "uuid": "6e400002-b5a3-f393-e0a9-e50e24dcca9d",
          "handle": 28,
          "properties": [
            "write-without-response",
            "write"
          ],
          "descriptors": []
        },
        {
          "uuid": "6e400003-b5a3-f393-e0a9-e50e24dcca9d",
          "handle": 30,
          "properties": [
            "notify"
          ],
          "descriptors": [
            {
              "uuid": "00002902-0000-1000-8000-00805f9b34fb",
              "handle": 32
            }
          ],
          "notification_status": "Subscribed"
        },
        {
          "uuid": "6e400004-b5a3-f393-e0a9-e50e24dcca9d",
          "handle": 33,
          "properties": [
            "write-without-response",
            "notify",
            "read"
          ],
          "descriptors": [
            {
              "uuid": "00002902-0000-1000-8000-00805f9b34fb",
              "handle": 35
            }
          ],
          "notification_status": "Subscribed"
        }
      ]
    },
    {
      "uuid": "0000fee7-0000-1000-8000-00805f9b34fb",
      "handle": 36,
      "characteristics": [
        {
          "uuid": "0000fec7-0000-1000-8000-00805f9b34fb",
          "handle": 37,
          "properties": [
            "write"
          ],
          "descriptors": []
        },
        {
          "uuid": "0000fec8-0000-1000-8000-00805f9b34fb",
          "handle": 39,
          "properties": [
            "indicate"
          ],
          "descriptors": [
            {
              "uuid": "00002902-0000-1000-8000-00805f9b34fb",
              "handle": 41
            }
          ],
          "notification_status": "Subscribed"
        },
        {
          "uuid": "0000fec9-0000-1000-8000-00805f9b34fb",
          "handle": 42,
          "properties": [
            "read"
          ],
          "descriptors": []
        }
      ]
    },
    {
      "uuid": "00003802-0000-1000-8000-00805f9b34fb",
      "handle": 44,
      "characteristics": [
        {
          "uuid": "00004a02-0000-1000-8000-00805f9b34fb",
          "handle": 45,
          "properties": [
            "notify",
            "read",
            "write"
          ],
          "descriptors": [
            {
              "uuid": "00002902-0000-1000-8000-00805f9b34fb",
              "handle": 47
            }
          ],
          "notification_status": "Subscribed"
        }
      ]
    },
    {
      "uuid": "0000ae00-0000-1000-8000-00805f9b34fb",
      "handle": 128,
      "characteristics": [
        {
          "uuid": "0000ae01-0000-1000-8000-00805f9b34fb",
          "handle": 129,
          "properties": [
            "write-without-response"
          ],
          "descriptors": []
        },
        {
          "uuid": "0000ae02-0000-1000-8000-00805f9b34fb",
          "handle": 131,
          "properties": [
            "notify"
          ],
          "descriptors": [
            {
              "uuid": "00002902-0000-1000-8000-00805f9b34fb",
              "handle": 133
            }
          ],
          "notification_status": "Subscribed"
        }
      ]
    }
  ]
}
```

</details>

## Limitations

The app supports one BLE connection at a time and displays one battery level. The available data depends on what the device exposes to this BLE client. Some watches use proprietary services or require system pairing. Simultaneous access while a watch or accessory is connected to a phone depends on the device. Model-specific history sync, such as stored workouts or sleep, requires separate support. On macOS, the address column shows a platform-assigned UUID.
