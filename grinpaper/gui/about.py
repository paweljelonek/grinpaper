import contextlib

from gi.repository import GdkPixbuf, GLib, Gtk

from .. import info


def show_about(parent: Gtk.Window) -> None:
    dialog = Gtk.Dialog(title="About grinpaper", modal=True, resizable=False)
    if parent.get_visible():
        dialog.set_transient_for(parent)
    box = dialog.get_content_area()
    box.set_spacing(10)
    box.set_border_width(16)
    with contextlib.suppress(GLib.Error):  # the icon is only decoration
        box.add(
            Gtk.Image.new_from_pixbuf(
                GdkPixbuf.Pixbuf.new_from_file_at_scale(str(info.ICON_PNG), 96, 96, True)
            )
        )
    text = Gtk.Label(justify=Gtk.Justification.CENTER)
    text.set_markup(
        f"<span size='x-large' weight='bold'>{info.NAME}</span>\n{info.VERSION}\n\n"
        "A different wallpaper on each monitor, on X11 and Wayland.\n"
        "A frontend for xwallpaper, swaybg and awww.\n\n"
        f"<a href='{info.URL}'>{info.URL}</a>\n\n© 2026 {info.AUTHOR}"
    )
    box.add(text)
    license_label = Gtk.Label(label=info.license_text(), selectable=True, margin=8)
    scroll = Gtk.ScrolledWindow(min_content_height=220, min_content_width=560)
    scroll.add(license_label)
    expander = Gtk.Expander(label="MIT License")
    expander.add(scroll)
    box.add(expander)
    dialog.add_button("Close", Gtk.ResponseType.CLOSE)
    dialog.set_default_response(Gtk.ResponseType.CLOSE)
    dialog.show_all()
    dialog.run()
    dialog.destroy()
