# Bible epiframe

Displays OurManna's verse of the day over each photo, with the Bible reference
and translation. Requires **epiframe 2.0 or later (Plugin API v2)** and Python 3.11+.

## Install

For a script installation of epiframe, clone this repository into its plugins folder:

```sh
cd ~/ePiframe-v2/plugins  # use your own epiframe installation folder
git clone https://github.com/motoxcrazy/Bible_ePiframe.git
```

Private repositories require your normal GitHub authentication. Set `is_enabled=1`
in `Bible_ePiframe/config.cfg`, then check and restart the frame:

```sh
epiframe check-config
epiframe test --no-skip  # prepares a photo without sending it to the display
sudo systemctl restart ePiframe
```

No additional Python dependencies are needed: requests and Pillow are included
with epiframe. The plugin uses epiframe's bundled Noto Sans font.

For a DEB installation, put the plugin in `/var/lib/epiframe/plugins` instead
and ensure the `epiframe` user owns it. Restart `epiframe.service`.

## Settings and migration from 1.x

Copy an existing plugin's `config.cfg` into the updated plugin folder before
starting epiframe. The four original setting names and values are preserved:

| Setting | Default | Meaning |
| --- | --- | --- |
| `is_enabled` | `0` | Set to `1` to enable the overlay. |
| `position` | `0` | `0` top-left, `1` top-right, `2` bottom-left, `3` bottom-right. |
| `font` | `20` | Font size in pixels, minimum `8`. |
| `font_color` | `white` | `white` or `black`. The outline or block uses the opposite color. |
| `translation` | `Original (OurManna)` | Select a Bible edition, including English, Spanish, German, Italian, Dutch, Portuguese, Swedish and Finnish. |
| `shadow_style` | `classic` | `classic` keeps the original 2-pixel outline, `thick` uses a 4-pixel outline, and `block` adds a solid, rounded background that follows each line. |

![Classic, thick and block styles applied to the same verse](docs/shadow-styles.png)

Choose `shadow_style` on the plugin's settings page in the epiframe web interface.
When an existing configuration is loaded, epiframe adds `shadow_style=classic` automatically.
When supported by ePiframe, the four global display safe margins are added to the plugin's built-in padding. Older installations continue to use the original margin.
Verses wrap inside a 30-pixel margin and reduce their font size when needed to
fit the display. Portrait frames work with either rotation. If a verse cannot
fit even at size 8, the photo is left unchanged and a warning is logged.

The v2 update replaces the old framework imports, nested configuration manager
and multi-argument photo hook with `PluginContext`, `settings()` and
`postprocess_photo(PhotoFile)`. It uses Pillow's current rotation API and finds
the existing font in its new package location. Older `modules.*` imports and
the old `static/fonts` path are no longer used.

The free [OurManna API](https://www.ourmanna.com/verses/api/) requires internet
access and no API key. It is queried with a ten-second timeout. Network errors,
HTTP failures or invalid responses leave the photo unchanged and log a warning.
By default, the verse and translation come from OurManna. Selecting another edition fetches the same passage from [bible-api.com](https://bible-api.com/), a free service offering public-domain and freely licensed translations. If a translation is temporarily unavailable, the original verse is shown with its original version label.

## Tests

Run in an environment containing epiframe 2.0:

```sh
python -m unittest discover -s tests -v
```

Tests load the actual Plugin API v2, check legacy settings, exercise layout in
all corners and both portrait rotations, and verify that API failures do not
damage the original image. See [docs/preview.png](docs/preview.png) for an example
rendered through the v2 photo hook.

The `docs/SETUP.md`, `docs/TUTORIAL.md` and `docs/ePiSync_code_tutorial/` files are
the original upstream 1.x template documentation, retained as historical material.
Use the current [Plugin API v2 documentation](https://github.com/MikeGawi/ePiframe_plugin)
when extending this plugin.
