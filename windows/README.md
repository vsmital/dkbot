# make-aas: bot navigation for any map, on Windows

`make-aas.bat` compiles the navigation file (`.aas`) the bots need for a map that has none: a custom map in `data\maps`, or one inside a pak. It runs BSPC 1.4 natively, with no Linux host or wine.

## Install

Needs Python 3 (`winget install -e --id Python.Python.3.12`) and a working dkbot install. In the folder that holds `daikatana.exe`:

| File | From |
|---|---|
| `make-aas.bat` | this folder |
| `aas-tools\make_aas.py` | this folder |
| `aas-tools\dkbsp.py`, `aas-tools\dkpak.py` | `tools/` |
| `aas-tools\bspc.exe` | `gladiator-bot-restored/tools/vendor/bspc/` (not redistributed here; see `NOTICE.md`) |

## Use

    make-aas.bat                 every map without an .aas
    make-aas.bat e1dm3 mymap     these maps (or drag .bsp files onto make-aas.bat)
    make-aas.bat --force mymap   rebuild

Files go to `botdata\daikatana\maps`. The library computes a new map's routes on its first load with bots, so expect a short delay then.

A map is first prepared as `tools/dkbsp.py bspc` prepares it; if BSPC fails, the tool retries with `-nocsg`, then with `dkbsp.py convert`'s output. BSPC drops brushes beyond +-4096 units: a map built further out, which would fit inside that range, is moved there for BSPC and its `.aas` moved back.
