"""Tkinter interface for BLE Live Monitor."""

import asyncio
import json
import threading
import tkinter as tk
from collections import deque
from queue import Empty, SimpleQueue
from time import monotonic
from tkinter import ttk
from tkinter.scrolledtext import ScrolledText

from bleak.exc import BleakBluetoothNotAvailableError

from bluetooth_manager import BluetoothManager, INFORMATION_FIELDS


APP_NAME = "BLE Live Monitor"
NOTIFICATION_HISTORY = 100


class BleLiveMonitorApp:
    def __init__(self, root):
        self.root = root
        root.title(APP_NAME)
        root.geometry("740x620")
        root.minsize(630, 570)
        root.protocol("WM_DELETE_WINDOW", self.close)

        self.simulation = tk.BooleanVar(value=True)
        self.show_unnamed = tk.BooleanVar(value=False)
        self.mode = tk.StringVar()
        self.status = tk.StringVar(value="Disconnected")
        self.message = tk.StringVar()
        self.live_value = tk.StringVar(value="—")
        self.live_detail = tk.StringVar()
        self.devices = []
        self.visible_devices = []
        self.connected_device = None
        self.operation = None
        self.closing = False
        self.pending_notifications = None
        self.notifications = deque(maxlen=NOTIFICATION_HISTORY)
        self.connected_json = None

        self.lost_connections = SimpleQueue()
        self.reading_information = threading.Event()
        self.bluetooth = BluetoothManager(self.lost_connections.put)

        # Tk stays on the main thread. All BLE operations share one asyncio loop.
        self.loop = asyncio.new_event_loop()
        self.worker = threading.Thread(target=self._run_bluetooth_loop, daemon=True)
        self.worker.start()

        self._build_interface()
        self._change_mode()
        root.after(50, self._check_operations)
        self.notification_timer = root.after(200, self._check_notifications)

    def _run_bluetooth_loop(self):
        self.loop.run_forever()
        self.loop.close()

    def _build_interface(self):
        style = ttk.Style(self.root)
        style.theme_use("clam")
        style.configure("TFrame", background="#f5f7fa")
        style.configure("TLabel", background="#f5f7fa", foreground="#172637")
        style.configure("TCheckbutton", background="#f5f7fa")
        style.configure("TLabelframe", background="#f5f7fa")
        style.configure("TLabelframe.Label", background="#f5f7fa", foreground="#172637")
        style.configure("Title.TLabel", font=("TkDefaultFont", 18, "bold"))
        style.configure("Status.TLabel", font=("TkDefaultFont", 10, "bold"))
        style.configure("Live.TLabel", foreground="#15685a", font=("TkDefaultFont", 10, "bold"))
        style.configure("Treeview", rowheight=26, fieldbackground="white")

        page = ttk.Frame(self.root, padding=20)
        page.pack(fill="both", expand=True)
        page.columnconfigure(0, weight=3)
        page.columnconfigure(1, weight=2)
        page.rowconfigure(3, weight=1)
        page.rowconfigure(6, weight=1)

        ttk.Label(page, text=APP_NAME, style="Title.TLabel").grid(
            row=0, column=0, sticky="w"
        )
        self.mode_toggle = ttk.Checkbutton(
            page, text="Simulation Mode", variable=self.simulation, command=self._change_mode
        )
        self.mode_toggle.grid(row=0, column=1, sticky="e")
        ttk.Label(page, textvariable=self.mode).grid(row=1, column=0, sticky="w", pady=(4, 14))

        toolbar = ttk.Frame(page)
        toolbar.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(0, 12))
        self.scan_button = ttk.Button(toolbar, text="Scan", command=self.scan)
        self.connect_button = ttk.Button(toolbar, text="Connect", command=self.connect)
        self.disconnect_button = ttk.Button(toolbar, text="Disconnect", command=self.disconnect)
        for button in (self.scan_button, self.connect_button, self.disconnect_button):
            button.pack(side="left", padx=(0, 8))
        self.unnamed_toggle = ttk.Checkbutton(
            toolbar, text="Show unnamed devices", variable=self.show_unnamed,
            command=self._change_device_filter,
        )
        self.unnamed_toggle.pack(side="right")

        device_panel = ttk.LabelFrame(page, text="Nearby devices", padding=8)
        device_panel.grid(row=3, column=0, sticky="nsew", padx=(0, 12))
        self.device_list = ttk.Treeview(
            device_panel, columns=("name", "address", "signal"), show="headings",
            selectmode="browse", height=6
        )
        self.device_list.heading("name", text="Name")
        self.device_list.heading("address", text="Address / ID")
        self.device_list.heading("signal", text="Signal")
        self.device_list.column("name", width=180, minwidth=100)
        self.device_list.column("address", width=155, minwidth=90)
        self.device_list.column("signal", width=65, minwidth=65, stretch=False, anchor="center")
        scrollbar = ttk.Scrollbar(device_panel, orient="vertical", command=self.device_list.yview)
        self.device_list.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        self.device_list.pack(fill="both", expand=True)
        self.device_list.tag_configure("broadcast", foreground="#687684")
        self.device_list.bind("<<TreeviewSelect>>", self._select_device)

        info_panel = ttk.LabelFrame(page, text="Device information", padding=12)
        info_panel.grid(row=3, column=1, sticky="nsew")
        self.fields = {}
        for row, label in enumerate(("Name", *INFORMATION_FIELDS)):
            self.fields[label] = tk.StringVar(value="—")
            ttk.Label(info_panel, text=label).grid(row=row, column=0, sticky="nw", padx=(0, 10), pady=2)
            ttk.Label(info_panel, textvariable=self.fields[label], wraplength=145).grid(
                row=row, column=1, sticky="w", pady=2
            )
        live_row = len(self.fields)
        ttk.Separator(info_panel).grid(row=live_row, column=0, columnspan=2, sticky="ew", pady=6)
        ttk.Label(info_panel, text="Latest BLE data", style="Status.TLabel").grid(
            row=live_row + 1, column=0, columnspan=2, sticky="w"
        )
        ttk.Label(info_panel, textvariable=self.live_value, style="Live.TLabel", wraplength=210).grid(
            row=live_row + 2, column=0, columnspan=2, sticky="w", pady=(2, 0)
        )
        ttk.Label(info_panel, textvariable=self.live_detail, wraplength=210).grid(
            row=live_row + 3, column=0, columnspan=2, sticky="w"
        )

        ttk.Label(page, textvariable=self.status, style="Status.TLabel").grid(
            row=4, column=0, columnspan=2, sticky="w", pady=(12, 2)
        )
        message = ttk.Label(page, textvariable=self.message)
        message.grid(row=5, column=0, columnspan=2, sticky="ew")
        message.bind("<Configure>", lambda event: message.configure(wraplength=event.width))

        json_panel = ttk.LabelFrame(page, text="Live GATT data (JSON)", padding=8)
        json_panel.grid(row=6, column=0, columnspan=2, sticky="nsew", pady=(12, 0))
        self.json_view = ScrolledText(
            json_panel, height=6, width=1, wrap="char", font="TkFixedFont",
            background="#132333", foreground="#e2edf7", selectbackground="#31577a",
            borderwidth=0, padx=10, pady=8,
        )
        self.json_view.pack(fill="both", expand=True)
        self._show_json()

    def _show_json(self, data=None, preserve_scroll=False):
        position = self.json_view.yview()[0] if preserve_scroll else 0
        self.json_view.configure(state="normal")
        self.json_view.delete("1.0", "end")
        if data is not None:
            self.json_view.insert("1.0", json.dumps(data, ensure_ascii=False, indent=2))
        self.json_view.configure(state="disabled")
        self.json_view.yview_moveto(position)

    def _check_notifications(self):
        pending = self.pending_notifications
        if self.connected_json is not None and pending:
            for _ in range(len(pending)):
                packet = pending.popleft()
                self.notifications.append(packet)
                if "battery_percent" in packet:
                    self.fields["Battery"].set(f"{packet['battery_percent']}%")

            self._show_latest_packet(self.notifications[-1])
            self.connected_json["notifications"] = list(reversed(self.notifications))
            self._show_json(self.connected_json, preserve_scroll=True)
        self.notification_timer = self.root.after(200, self._check_notifications)

    def _show_latest_packet(self, packet):
        if "heart_rate_bpm" in packet:
            self.live_value.set(f"Heart rate: {packet['heart_rate_bpm']} bpm")
        elif "battery_percent" in packet:
            self.live_value.set(f"Battery: {packet['battery_percent']}%")
        elif "activity_totals" in packet:
            totals = packet["activity_totals"]
            self.live_value.set(f"Steps: {totals['steps']:,} · Calories: {totals['calories']}")
        else:
            self.live_value.set(packet["characteristic_uuid"])
        data = packet["data_hex"]
        preview = f"{data[:35]}…" if len(data) > 35 else data or "Empty payload"
        received_at = packet.get("received_at")
        self.live_detail.set(f"{received_at[11:19]} UTC · {preview}" if received_at else f"Read · {preview}")

    def _change_mode(self):
        self._show_devices([])
        if self.simulation.get():
            self.mode.set("Mode: Simulation (demo data)")
            self.message.set("Select Scan to find the simulated smartwatch.")
        else:
            self.mode.set("Mode: Real Bluetooth")
            self.message.set("Select Scan to look for nearby BLE devices.")

    def _show_devices(self, devices):
        self.device_list.delete(*self.device_list.get_children())
        self.devices = devices
        self.visible_devices = [device for device in devices if device.name or self.show_unnamed.get()]
        for index, device in enumerate(self.visible_devices):
            signal = "—" if device.rssi is None else f"{device.rssi} dBm"
            broadcast = device.connectable is False
            name = f"{device.display_name} (broadcast only)" if broadcast else device.display_name
            self.device_list.insert(
                "", "end", iid=str(index), values=(name, device.address, signal),
                tags=("broadcast",) if broadcast else (),
            )
        self._update_controls()

    def _change_device_filter(self):
        if self.devices:
            self._finish_scan(self.devices)

    def _selected_device(self):
        selection = self.device_list.selection()
        return self.visible_devices[int(selection[0])] if selection else None

    def _select_device(self, _event):
        self._update_controls()
        if self.operation is not None or self.connected_device is not None or self.closing:
            return
        device = self._selected_device()
        if device:
            if device.connectable is False:
                self.message.set("This advertisement does not accept connections. Rescan if the device changes mode.")
            else:
                self.message.set(f"Select Connect to try {device.display_name}.")

    def _update_controls(self):
        idle = self.operation is None and not self.closing
        connected = self.connected_device is not None
        self.scan_button.configure(state="normal" if idle and not connected else "disabled")
        self.mode_toggle.configure(state="normal" if idle and not connected else "disabled")
        can_filter = idle and not connected and not self.simulation.get()
        self.unnamed_toggle.configure(state="normal" if can_filter else "disabled")
        device = self._selected_device()
        can_connect = idle and not connected and device is not None and device.connectable is not False
        self.connect_button.configure(state="normal" if can_connect else "disabled")
        self.disconnect_button.configure(state="normal" if idle and connected else "disabled")

    def _start(self, action, coroutine, on_success):
        future = asyncio.run_coroutine_threadsafe(coroutine, self.loop)
        self.operation = (action, future, on_success)
        self.operation_started = monotonic()
        self._update_controls()

    def _check_operations(self):
        if self.operation is not None:
            action, future, on_success = self.operation
            if future.done():
                self.operation = None
                try:
                    result = future.result()
                except Exception as error:
                    if isinstance(error, asyncio.TimeoutError):
                        reason = str(error) or "The operation timed out."
                    elif isinstance(error, BleakBluetoothNotAvailableError):
                        reason = str(error.args[0])
                    else:
                        reason = str(error) or type(error).__name__
                    self.message.set(f"{action} failed. {reason}")
                    if action == "Connection":
                        self.pending_notifications = None
                        self.status.set("Disconnected")
                else:
                    on_success(result)
                self._update_controls()
            elif action == "Connection":
                elapsed = int(monotonic() - self.operation_started)
                stage = "Reading device information" if self.reading_information.is_set() else "Connecting"
                self.status.set(f"{stage}… ({elapsed} s)")

        if self.operation is None:
            self._check_connection_lost()
            if self.closing:
                if self.connected_device is not None:
                    self._start("Disconnect", self.bluetooth.disconnect(), self._show_disconnected)
                    # Close after this attempt even if the adapter reports an error.
                    self.connected_device = None
                else:
                    self.loop.call_soon_threadsafe(self.loop.stop)
                    self.root.after_cancel(self.notification_timer)
                    self.root.destroy()
                    return
        self.root.after(50, self._check_operations)

    def _check_connection_lost(self):
        try:
            device = self.lost_connections.get_nowait()
        except Empty:
            return
        if device is self.connected_device:
            self._show_disconnected()
            self.message.set(f"Connection to {device.display_name} was lost.")
            self._update_controls()

    def scan(self):
        self._show_devices([])
        self.message.set("Scanning for devices…")
        self._start("Scan", self.bluetooth.scan(self.simulation.get()), self._finish_scan)

    def _finish_scan(self, devices):
        self._show_devices(devices)
        hidden = len(devices) - len(self.visible_devices)
        if not devices:
            self.message.set("No BLE devices found. Check that the device is advertising and scan again.")
        elif hidden:
            self.message.set(
                f"{len(self.visible_devices)} shown, {hidden} unnamed hidden. "
                "Select Show unnamed devices to see all results."
            )
        else:
            self.message.set("Select a device, then select Connect.")

    def connect(self):
        device = self._selected_device()
        if device is None or device.connectable is False:
            return
        self.reading_information.clear()
        self.pending_notifications = deque(maxlen=NOTIFICATION_HISTORY)
        self.status.set("Connecting… (0 s)")
        self.message.set(f"Selected device: {device.display_name} ({device.address})")
        self._start(
            "Connection",
            self.bluetooth.connect(device, self.reading_information.set, self.pending_notifications.append),
            lambda result: self._show_connected(device, result),
        )

    def _show_connected(self, device, result):
        information, reads, services = result
        self.connected_device = device
        self.status.set("Connected (simulated)" if device.simulated else "Connected")
        self.fields["Name"].set(device.display_name)
        for label, value in information.items():
            if label in self.fields:
                self.fields[label].set(value)
        subscriptions = [
            characteristic["notification_status"]
            for service in services
            for characteristic in service["characteristics"]
            if "notification_status" in characteristic
        ]
        if reads:
            self._show_latest_packet(reads[-1])
        elif "Subscribed" in subscriptions:
            self.live_value.set("Waiting for BLE notifications…")
        elif subscriptions:
            self.live_value.set("Notification subscriptions failed")
        else:
            self.live_value.set("No live characteristics exposed")
        self.connected_json = {
            "address": device.address,
            "simulated": device.simulated,
            "notifications": [],
            "gatt_reads": reads,
            "gatt_services": services,
        }
        self._show_json(self.connected_json)
        self.message.set(f"Device address / ID: {device.address}")

    def disconnect(self):
        self.message.set("Disconnecting…")
        self._start("Disconnect", self.bluetooth.disconnect(), self._show_disconnected)

    def _show_disconnected(self, _result=None):
        self.connected_device = None
        self.pending_notifications = None
        self.notifications.clear()
        self.connected_json = None
        self.status.set("Disconnected")
        self.live_value.set("—")
        self.live_detail.set("")
        for field in self.fields.values():
            field.set("—")
        self._show_json()
        self.message.set("Select a device to connect or scan again.")

    def close(self):
        self.closing = True
        self._update_controls()


def main():
    root = tk.Tk()
    BleLiveMonitorApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
