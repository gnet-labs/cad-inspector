# CAD Inspector — Windows Install Guide

A quick, no-terminal guide to running CAD Inspector on Windows.

## 1. Install Docker Desktop (one time)

1. Download **Docker Desktop for Windows**: https://www.docker.com/products/docker-desktop/
2. Run the installer, accept the defaults (it sets up WSL2 for you), and reboot if asked.
3. Launch **Docker Desktop** and wait until the whale icon in the system tray says
   **"Docker Desktop is running."** Leave it running.

## 2. Get CAD Inspector

1. Go to **https://github.com/gnet-labs/cad-inspector**.
2. Click the green **`Code ▾`** button → **Download ZIP**.
3. Right-click the downloaded ZIP → **Extract All…** → pick a folder you'll remember
   (e.g. your Desktop).

## 3. Start it

1. Open the extracted `cad-inspector` folder.
2. Double-click **`start.bat`**.
   - A black window opens and pulls the app (first time only, ~1–2 minutes).
   - Your browser opens to **http://localhost:8000**.

> If Windows shows a "Windows protected your PC" warning for the .bat, click
> **More info → Run anyway** (it's a plain text script — you can open it in
> Notepad to read it).

## 4. Use it

- Drag a **`.dxf`** or **`.dwg`** file onto the page, or click to browse.
- Adjust the **tolerance** slider if needed, then click **Inspect**.
- You'll get the part drawn with any open entities circled, a pass/fail verdict,
  a findings list, and a **Download cleaned DXF** button.
- A sample file, `testfiles\baseplate.dwg`, is in the folder if you want to try it.

> **First DWG note:** the first time you inspect a `.dwg`, the app downloads a
> converter (~56 MB) once, so that one upload takes ~30 seconds longer. DXF files
> are instant. Past uploads are listed on the home page.

## 5. Stop it

Double-click **`stop.bat`** in the same folder. Your uploads are kept in the
`data` folder for next time.

## Troubleshooting

| Problem | Fix |
|---|---|
| `start.bat` says Docker was not found | Install Docker Desktop (step 1) and make sure it's running. |
| "Failed to start" / pull errors | Open Docker Desktop and wait for "running," then run `start.bat` again. |
| Browser shows "can't connect" | Give it a few seconds and refresh `http://localhost:8000`. |
| Port 8000 already in use | Edit `docker-compose.yml`, change `"8000:8000"` to e.g. `"8010:8000"`, then use `http://localhost:8010`. |

## Uninstall

Run `stop.bat`, then delete the `cad-inspector` folder. To remove the downloaded
image, open Docker Desktop → Images → delete `ghcr.io/gnet-labs/cad-inspector`.
