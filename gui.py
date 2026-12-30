#!/usr/bin/env python3
"""GTK 4 editor for the pages shown on the ROG Ryuo OLED."""

from __future__ import annotations

import subprocess
import threading
import time

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Gdk, Gio, GLib, Gtk, Pango, PangoCairo

import config
import sensors
from daemon import SYSTEM_SERVICE, system_service_active

USER_SERVICE = "ryuo-oled-user.service"
CSS = """
.oled { background: #000; border-radius: 10px; }
.page-row { padding: 8px; }
.notice { background: alpha(orange, 0.2); padding: 10px; border-radius: 8px; }
"""


def systemctl_user(*arguments: str) -> subprocess.CompletedProcess:
    return subprocess.run(["systemctl", "--user", *arguments],
                          capture_output=True, text=True, timeout=20)


class Window(Gtk.ApplicationWindow):
    def __init__(self, app: Gtk.Application) -> None:
        super().__init__(application=app, title="Ryuo OLED Studio",
                         default_width=1080, default_height=600)
        self.sensors = sensors.discover()
        self.by_id = {sensor.id: sensor for sensor in self.sensors}
        self.values: dict[str, str | None] = {}
        self.value_labels: list[tuple[str, Gtk.Label]] = []
        self.preview_index = 0
        self.preview_since = time.monotonic()
        self.closed = threading.Event()
        self.wanted: set[str] = set()
        self.dirty = False
        self.syncing = False

        message = ""
        try:
            saved = config.load()
        except (OSError, ValueError) as error:
            saved, message = None, f"Cannot read the configuration, using the defaults: {error}"
        self.pages = config.default_pages(self.sensors) if saved is None else saved

        self._build()
        self.status.set_text(message)
        self._rebuild_rows()
        self._refresh_service()
        self.connect("close-request", self._on_close)
        GLib.timeout_add(250, self._tick)
        GLib.timeout_add_seconds(3, self._poll_service)
        threading.Thread(target=self._sample, daemon=True).start()

    # --- layout -----------------------------------------------------------

    def _build(self) -> None:
        header = Gtk.HeaderBar()
        self.save_button = Gtk.Button(label="Save and apply", sensitive=False)
        self.save_button.add_css_class("suggested-action")
        self.save_button.connect("clicked", self._on_save)
        header.pack_end(self.save_button)
        self.set_titlebar(header)

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        for side in ("top", "bottom", "start", "end"):
            getattr(root, f"set_margin_{side}")(12)
        self.set_child(root)

        self.notice = Gtk.Box(spacing=12, visible=False)
        self.notice.add_css_class("notice")
        self.notice.append(Gtk.Label(
            label="The original service (root) is already using the display. "
                  "Disable it to use the pages chosen here.",
            wrap=True, xalign=0, hexpand=True))
        disable = Gtk.Button(label="Disable…", valign=Gtk.Align.CENTER)
        disable.connect("clicked", self._on_disable_system)
        self.notice.append(disable)
        root.append(self.notice)

        body = Gtk.Box(spacing=16, vexpand=True)
        root.append(body)

        left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, hexpand=True)
        body.append(left)
        self.rows = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        self.rows.add_css_class("boxed-list")
        self.rows.set_placeholder(Gtk.Label(label="No pages: add a sensor below.",
                                            margin_top=24, margin_bottom=24))
        left.append(Gtk.ScrolledWindow(child=self.rows, vexpand=True,
                                       hscrollbar_policy=Gtk.PolicyType.NEVER))

        adder = Gtk.Box(spacing=8)
        self.chooser = Gtk.DropDown.new_from_strings([sensor.name for sensor in self.sensors])
        self.chooser.set_expression(Gtk.PropertyExpression.new(Gtk.StringObject, None, "string"))
        self.chooser.set_enable_search(True)
        self.chooser.set_search_match_mode(Gtk.StringFilterMatchMode.SUBSTRING)
        self.chooser.set_hexpand(True)
        adder.append(self.chooser)
        add = Gtk.Button(label="Add page", sensitive=bool(self.sensors))
        add.connect("clicked", self._on_add)
        adder.append(add)
        left.append(adder)

        right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, hexpand=False)
        right.set_hexpand_set(True)  # children must not widen this column
        body.append(right)
        self.preview = Gtk.DrawingArea(content_width=280, content_height=224)
        self.preview.add_css_class("oled")
        self.preview.set_draw_func(self._draw)
        right.append(self.preview)
        caption = Gtk.Label(label="Approximate preview: the cooler\nuses its own font and icons.")
        caption.add_css_class("dim-label")
        right.append(caption)
        line = Gtk.Box(spacing=8, margin_top=12)
        line.append(Gtk.Label(label="Show on the display\n(also at next logins)",
                              xalign=0, hexpand=True))
        self.switch = Gtk.Switch(valign=Gtk.Align.CENTER)
        self.switch.connect("notify::active", self._on_switch)
        line.append(self.switch)
        right.append(line)

        self.status = Gtk.Label(xalign=0, wrap=True)
        root.append(self.status)

    def _rebuild_rows(self) -> None:
        self.rows.remove_all()
        self.value_labels = []
        for index, page in enumerate(self.pages):
            self.rows.append(self._row(index, page))
        self.wanted = {page.source for page in self.pages}

    def _row(self, index: int, page: config.Page) -> Gtk.ListBoxRow:
        box = Gtk.Box(spacing=8)
        box.add_css_class("page-row")
        enabled = Gtk.CheckButton(active=page.enabled, tooltip_text="Show this page")
        enabled.connect("toggled", lambda item: self._change(page, enabled=item.get_active()))
        box.append(enabled)

        sensor = self.by_id.get(page.source)
        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, hexpand=True)
        text.append(Gtk.Label(label=sensor.name if sensor else "Sensor not found",
                              xalign=0, ellipsize=Pango.EllipsizeMode.END,
                              tooltip_text=page.source))
        value = Gtk.Label(label=self._value_text(page), xalign=0)
        value.add_css_class("dim-label")
        text.append(value)
        self.value_labels.append((page.source, value))
        box.append(text)

        label = Gtk.Entry(text=page.label, width_chars=14, valign=Gtk.Align.CENTER,
                          tooltip_text="Label shown on the display")
        label.connect("changed", lambda item: self._on_label(page, item))
        box.append(label)
        seconds = Gtk.SpinButton.new_with_range(config.MIN_SECONDS, config.MAX_SECONDS, 1)
        seconds.set_value(page.seconds)
        seconds.set_valign(Gtk.Align.CENTER)
        seconds.set_tooltip_text("Duration in seconds")
        seconds.connect("value-changed", lambda item: self._change(page, seconds=item.get_value()))
        box.append(seconds)
        box.append(Gtk.Label(label="s"))

        for icon, tip, handler, usable in (
                ("go-up-symbolic", "Move up", lambda _: self._move(index, -1), index > 0),
                ("go-down-symbolic", "Move down", lambda _: self._move(index, 1),
                 index < len(self.pages) - 1),
                ("user-trash-symbolic", "Remove", lambda _: self._remove(index), True)):
            button = Gtk.Button(icon_name=icon, tooltip_text=tip, sensitive=usable,
                                valign=Gtk.Align.CENTER, has_frame=False)
            button.connect("clicked", handler)
            box.append(button)
        return Gtk.ListBoxRow(child=box, activatable=False)

    # --- editing ----------------------------------------------------------

    def _mark_dirty(self) -> None:
        self.dirty = True
        self.save_button.set_sensitive(True)
        self.status.set_text("Unsaved changes.")

    def _change(self, page: config.Page, **changes) -> None:
        for name, value in changes.items():
            setattr(page, name, value)
        self._mark_dirty()

    def _on_label(self, page: config.Page, entry: Gtk.Entry) -> None:
        self._change(page, label=entry.get_text())
        try:
            config.check_label(page.label)
            entry.remove_css_class("error")
        except ValueError:
            entry.add_css_class("error")

    def _move(self, index: int, offset: int) -> None:
        self.pages.insert(index + offset, self.pages.pop(index))
        self._rebuild_rows()
        self._mark_dirty()

    def _remove(self, index: int) -> None:
        del self.pages[index]
        self._rebuild_rows()
        self._mark_dirty()

    def _on_add(self, _button: Gtk.Button) -> None:
        selected = self.chooser.get_selected()
        if selected == Gtk.INVALID_LIST_POSITION:
            return
        sensor = self.sensors[selected]
        self.pages.append(config.Page(sensor.id, sensor.default_label))
        self._rebuild_rows()
        self._mark_dirty()

    def _on_save(self, _button: Gtk.Button | None) -> bool:
        try:
            config.save(self.pages)
        except (OSError, ValueError) as error:
            self.status.set_text(f"Not saved: {error}")
            return False
        self.dirty = False
        self.save_button.set_sensitive(False)
        self.status.set_text("Saved: the display updates within a couple of seconds."
                             if self.switch.get_active() and not self.notice.get_visible()
                             else "Saved.")
        return True

    # --- services ---------------------------------------------------------

    def _refresh_service(self) -> None:
        self.notice.set_visible(system_service_active())
        try:
            active = systemctl_user("is-active", USER_SERVICE).returncode == 0
        except (OSError, subprocess.SubprocessError):
            active = False
        self.syncing = True
        self.switch.set_active(active)
        self.syncing = False

    def _poll_service(self) -> bool:
        if self.closed.is_set():
            return False
        self._refresh_service()
        return True

    def _on_switch(self, switch: Gtk.Switch, _parameter) -> None:
        if self.syncing:
            return
        action = "enable" if switch.get_active() else "disable"
        if action == "enable" and self.dirty and not self._on_save(None):
            self._refresh_service()
            return
        try:
            result = systemctl_user(action, "--now", USER_SERVICE)
            error = result.stderr.strip() if result.returncode else ""
        except (OSError, subprocess.SubprocessError) as failure:
            error = str(failure)
        if error:
            self.status.set_text(f"Service not changed: {error} (is the program installed?)")
        else:
            self.status.set_text("Service started." if action == "enable" else
                                 "Service stopped: the last page may stay on the display.")
        self._refresh_service()

    def _on_disable_system(self, _button: Gtk.Button) -> None:
        # pkexec shows the desktop's own password dialog.
        try:
            process = Gio.Subprocess.new(
                ["pkexec", "systemctl", "disable", "--now", SYSTEM_SERVICE],
                Gio.SubprocessFlags.STDERR_SILENCE)
        except GLib.Error as error:
            self.status.set_text(f"Cannot start pkexec: {error.message}")
            return

        def finished(source: Gio.Subprocess, result: Gio.AsyncResult) -> None:
            source.wait_finish(result)
            self._refresh_service()
            self.status.set_text("The original service is still active." if self.notice.get_visible()
                                 else "Original service disabled.")
        process.wait_async(None, finished)

    # --- live values and preview -------------------------------------------

    def _sample(self) -> None:
        """Read sensors away from the GTK thread: nvidia-smi can be slow."""
        while not self.closed.is_set():
            values = {}
            for source in self.wanted:
                sensor = self.by_id.get(source)
                values[source] = sensor.read() if sensor else None
            GLib.idle_add(self._show_values, values)
            self.closed.wait(1)

    def _show_values(self, values: dict[str, str | None]) -> bool:
        self.values.update(values)
        for source, label in self.value_labels:
            label.set_text(self._format(source))
        self.preview.queue_draw()
        return False

    def _format(self, source: str) -> str:
        sensor, value = self.by_id.get(source), self.values.get(source)
        return f"{value} {sensor.unit}" if sensor and value is not None else "N/A"

    def _value_text(self, page: config.Page) -> str:
        return self._format(page.source)

    def _tick(self) -> bool:
        if self.closed.is_set():
            return False
        active = [page for page in self.pages if page.enabled]
        if active:
            self.preview_index %= len(active)
            if time.monotonic() - self.preview_since >= active[self.preview_index].seconds:
                self.preview_index = (self.preview_index + 1) % len(active)
                self.preview_since = time.monotonic()
        self.preview.queue_draw()
        return True

    def _draw(self, area: Gtk.DrawingArea, context, width: int, height: int) -> None:
        active = [page for page in self.pages if page.enabled]
        if not active:
            return
        page = active[self.preview_index % len(active)]
        context.set_source_rgb(1, 1, 1)
        for text, size, top in ((page.label, 20, 0.2), (self._format(page.source), 36, 0.5)):
            layout = area.create_pango_layout(text)
            layout.set_font_description(Pango.FontDescription(f"Sans Bold {size}"))
            layout.set_width((width - 16) * Pango.SCALE)
            layout.set_ellipsize(Pango.EllipsizeMode.END)
            layout.set_alignment(Pango.Alignment.CENTER)
            context.move_to(8, height * top)
            PangoCairo.show_layout(context, layout)

    # --- closing ----------------------------------------------------------

    def _on_close(self, _window) -> bool:
        if not self.dirty:
            self.closed.set()
            return False
        dialog = Gtk.AlertDialog(message="Save changes?",
                                 buttons=["Cancel", "Don't save", "Save"],
                                 cancel_button=0, default_button=2)

        def answered(source: Gtk.AlertDialog, result: Gio.AsyncResult) -> None:
            try:
                choice = source.choose_finish(result)
            except GLib.Error:
                return
            if choice == 1 or (choice == 2 and self._on_save(None)):
                self.dirty = False
                self.close()
        dialog.choose(self, None, answered)
        return True


def activate(app: Gtk.Application) -> None:
    window = app.get_active_window()
    if window is None:
        Gtk.Window.set_default_icon_name("io.github.ryuo_oled.Gui")
        provider = Gtk.CssProvider()
        provider.load_from_string(CSS)
        Gtk.StyleContext.add_provider_for_display(
            Gdk.Display.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        window = Window(app)
    window.present()


def main() -> int:
    app = Gtk.Application(application_id="io.github.ryuo_oled.Gui")
    app.connect("activate", activate)
    return app.run(None)


if __name__ == "__main__":
    raise SystemExit(main())
