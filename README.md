# CAD Inspector

Upload a CAD file (DXF or DWG) and find out whether its profile is a **closed
contour** — or where it isn't. CAD Inspector scans for **open entities** and
returns the part rendered with every problem circled, a findings report, a
pass/fail verdict, and a downloadable gap-closed DXF.

This is the check that laser/waterjet/CNC services (SendCutSend and friends) run
on a submitted profile. A part that *looks* closed on screen can still have tiny
gaps, dangling ends, or unclosed polylines that get a job rejected. CAD Inspector
finds them before you upload.

![CAD Inspector flagging open entities on a plate with four edge tabs](docs/screenshot.png)

## What it detects

| Class | Meaning |
|---|---|
| **Gap in loop** | Two open endpoints that nearly meet — the contour almost closes but doesn't |
| **Dangling endpoint** | A free endpoint with no neighbour anywhere near it |
| **Unclosed polyline** | A `POLYLINE`/`LWPOLYLINE` whose *closed* flag is false |
| **Self-intersection** | An entity that crosses itself, or two entities whose interiors cross |

A **connection tolerance** (slider in the UI, default `0.01` drawing units) sets
how close two endpoints must be to count as joined. You can re-run any upload at
a different tolerance without re-uploading.

## Why it's not just "read the DXF in 2D"

CAD profiles are two-dimensional, but they are **not always drawn in the XY
plane**. A profile exported from a 3D model — or sketched on a different datum —
commonly lands in the XZ or YZ plane, or an arbitrary tilted plane. A naive
XY-only reader sees such a file as degenerate (everything collapsed onto a line)
and reports nothing.

CAD Inspector pulls every entity as WCS 3D points, finds the plane the geometry
actually lives in (drop a near-constant axis, otherwise PCA), and projects into
that plane before analysing and rendering. Detection then runs on a connectivity
graph: endpoints are clustered within the tolerance, and any cluster touched by
only one entity is an open end.

## Supported formats

- **DXF** — parsed directly.
- **DWG** — converted to DXF on the fly via the [ODA File
  Converter](https://www.opendesign.com/guestfiles/oda_file_converter) (see
  [ODA note](#oda-file-converter) below).
- **IPT** (Autodesk Inventor) and other native 3D formats are **out of scope** —
  they need heavyweight vendor tooling and aren't cut profiles.

## Quickstart

All you need is [Docker](https://www.docker.com/products/docker-desktop/). The
image is prebuilt — there's nothing to compile.

```bash
mkdir cad-inspector && cd cad-inspector
curl -O https://raw.githubusercontent.com/gnet-labs/cad-inspector/main/docker-compose.yml
docker compose up -d
# open http://localhost:8000
```

### Windows (no command line)

On Windows you don't need to touch a terminal — see the step-by-step
[Windows Install Guide](WINDOWS-INSTALL.md), or in short:

1. Install **[Docker Desktop for Windows](https://www.docker.com/products/docker-desktop/)** and start it
   (it sets up WSL2 automatically).
2. On this repo's page, click the green **Code ▾ → Download ZIP**, and extract it.
3. Double-click **`start.bat`**. It pulls the image, starts the app, and opens
   `http://localhost:8000` in your browser. Use **`stop.bat`** to stop it.

The first launch pulls the image (~1–2 min). The first time you upload a **DWG**,
the container downloads the ODA File Converter once (~56 MB) — see
[ODA note](#oda-file-converter). DXF files need no download.

A sample file is included at [`testfiles/baseplate.dwg`](testfiles/baseplate.dwg)
— a plate with four edge tabs whose walls meet the outline at T-junctions,
leaving eight open endpoints. It's a good first upload.

### Build from source (development)

```bash
git clone https://github.com/gnet-labs/cad-inspector.git
cd cad-inspector
docker compose -f docker-compose.build.yml up -d --build
```

## Outputs

Every upload is persisted under the `data/` volume and listed under **Past
uploads**. For each one you get:

- an **annotated PNG** (open entities circled, colour-coded, with a legend),
- a **pass/fail badge** (`CLOSED ✓` or `N open entities`),
- a **JSON report** (`/api/report/{id}`) with type, layer, coordinates and gap
  size per finding,
- a **cleaned DXF** with detected gaps bridged on a `CLOSED_GAPS` layer.

## Configuration

| Env var | Default | Purpose |
|---|---|---|
| `CAD_DATA_DIR` | `/data` | Where uploads and the SQLite history live |

The connection tolerance is per-request (UI slider), not an env var.

## ODA File Converter

DWG is a proprietary binary format. CAD Inspector converts it with the **ODA File
Converter**, a free tool from the Open Design Alliance. To respect ODA's licence,
the binary is **not** bundled in the published image. Instead, the container
**downloads it from ODA on first use** (cached in the `data/` volume afterward) —
your machine fetches it directly, so nothing is redistributed. By running a DWG
conversion you are accepting the
[ODA licence terms](https://www.opendesign.com/guestfiles/oda_file_converter).
If you only ever feed it DXF, the converter is never downloaded or invoked.

## Security note

CAD Inspector ships with **no authentication** — it's designed to run on a
trusted LAN or behind your own reverse proxy. Do **not** expose it directly to
the public internet. Bind it to `localhost` or put authentication in front of it
if it needs to be reachable beyond a network you trust. Uploaded files are stored
on disk unencrypted.

## Tech

Python 3.12 · FastAPI · [ezdxf](https://ezdxf.mozman.at/) · [Shapely](https://shapely.readthedocs.io/)
· NumPy · Matplotlib · SQLite · Docker.

## License

[MIT](LICENSE).
