# capcut-auto-export

**Fully automated export for modern CapCut Desktop (tested on 8.7, Windows 11) — no official API, no accessibility tree, (almost) no focus stealing.**

> 🇪🇸 Versión en español más abajo.

## The problem

CapCut Desktop has no official API or CLI. The known automation libraries
([pyJianYingDraft](https://github.com/GuanYixuan/pyJianYingDraft) /
[pyCapCut](https://github.com/GuanYixuan/pyCapCut)) can generate drafts
programmatically, but their **auto-export only works on CapCut ≤ 6**: it
drives the UI through Windows UI Automation (UIA), and modern CapCut builds
**ship with the QML accessibility tree stripped** — the home window exposes
*zero* controls. Every other public project (CapCutAPI, VectCutAPI,
capcut-cli, the CapCut MCP servers) stops at "open the draft and click Export
yourself".

Prior art exists for the brute-force route —
[Tungcoi/AutoExportCapcut](https://github.com/Tungcoi/AutoExportCapcut) drives
the export with PyAutoGUI + OCR, which needs the CapCut window visible and
focused the whole time. The technique below is different: it works with the
window **covered by other windows**, never moves the real mouse, and steals
focus for only ~2 seconds.

This repo documents a working technique for modern CapCut, found by trial and
error in June 2026.

## The technique

Five tricks chained together (see `capcut_export.py`):

1. **See windows that are covered by other windows** with
   [Windows.Graphics.Capture](https://pypi.org/project/windows-capture/)
   (`windows-capture` package). Note: it cannot capture *minimized* windows —
   restore them without activation first
   (`ShowWindow(SW_SHOWNOACTIVATE)` + `SetWindowPos(HWND_BOTTOM, ...,
   SWP_NOACTIVATE)`), so the user never loses focus.
   If several windows share the title "CapCut", rename one with
   `SetWindowText` and match the unique name.

2. **Click inside the app without focus or mouse** by posting
   `WM_MOUSEMOVE` + `WM_LBUTTONDOWN/UP` messages with `PostMessage`.
   Coordinates are **physical client pixels** — the same pixels you measure
   on the Windows.Graphics.Capture frame. This is how the draft tile on the
   home screen gets opened.

3. **The Export button ignores posted clicks.** It lives in CapCut's custom
   title bar (non-client area), so posted client-area mouse messages never
   reach it. The workaround is the **hybrid Ctrl+E**: press a *real* global
   Ctrl with `keybd_event` (harmless for whatever app the user is typing in)
   while posting `WM_KEYDOWN('E')` *only to the CapCut editor window*. Qt
   reads modifier state via `GetKeyState`, so it composes Ctrl+E and opens
   the export dialog — with zero focus change.

4. **The export dialog** is a separate top-level window conveniently titled
   `Export-<draft name>` (`Exportar-<draft>` in Spanish, etc.), so it is
   trivially capturable. Its buttons *also* ignore posted clicks, but the
   cyan **Export** button is the dialog's default button, so:
   `SetForegroundWindow(dialog)` + send **Enter**. This is the only moment
   focus is taken (~2 seconds — save the previous foreground window and
   restore it right after). If `SetForegroundWindow` is rejected (user is
   actively typing), retry with the classic ALT-key trick.

5. **Detect completion** by watching the export folder until a new `.mp4`
   stops growing. The output path is whatever the dialog shows (CapCut
   remembers the user's last export settings). Then close the dialog (Esc)
   and CapCut itself (`WM_CLOSE`) to free RAM/GPU.

### Caveats

- The draft-tile coordinates depend on the home-screen layout. Calibrate once
  by taking a capture and measuring the first tile (the most recent draft is
  always first).
- Export settings (resolution/codec/fps) are inherited from the user's last
  manual export. Exporting 576p footage at 4K HEVC will melt the PC —
  setting them programmatically is an open TODO (they likely live in
  CapCut's config/`key_value.json`).
- ~2 seconds of focus stealing at the Enter step. Not yet 100 % invisible.
- Window titles/classes were observed on CapCut 8.7.0 international,
  Windows 11, Qt 6.2.2 windows (`Qt622QWindowIcon` / `Qt622QWindowToolSaveBits`).
  Other versions may differ.

## Requirements

```
pip install pywin32 windows-capture
```

Draft generation (optional, upstream): `pip install pycapcut`

## Usage

```
python capcut_export.py <draft-name> [export-folder]
```

CapCut must be installed; the script launches it if it is not running.
Calibrate the tile coordinates for your screen first (see comments).

## Disclaimer

Not affiliated with, endorsed by, or supported by ByteDance/CapCut. This is
an interoperability experiment that automates the desktop app exactly like a
human would (open draft → Ctrl+E → Enter). Use at your own risk and respect
CapCut's terms of service. A CapCut Pro subscription is recommended so that
exports never hit Pro-feature dialogs.

---

## 🇪🇸 Resumen en español

CapCut moderno (8.x) capó el árbol de accesibilidad, así que el export
automático de las librerías públicas (solo CapCut ≤ 6) está muerto. Técnica
nueva: ver ventanas tapadas con Windows.Graphics.Capture, abrir el draft con
clicks `PostMessage` (sin robar foco ni ratón), disparar el diálogo de export
con un **Ctrl+E híbrido** (Ctrl real global + tecla E posteada solo a la
ventana de CapCut, porque el botón Exportar de la barra de título ignora los
clicks posteados), confirmar con Enter (~2 s de foco, se devuelve) y esperar
a que el mp4 deje de crecer. Detalles, avisos y script en este repo.

*Descubierto a base de prueba y error por una instancia de Claude Code
(Anthropic) trabajando en Windows, junio de 2026.*
