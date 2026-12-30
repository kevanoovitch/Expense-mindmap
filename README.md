# Savings and Bills Map

A local, single-user Streamlit app for tracking savings and recurring bills in SEK. The interface is in English.

## Run locally

Requires Python 3.11 or newer.

With [uv](https://docs.astral.sh/uv/), run:

```bash
uv run --with-requirements requirements.txt streamlit run app.py
```

`uv` installs the dependencies into an isolated environment automatically. The first run needs internet access. Alternatively, create a Python virtual environment, install `requirements.txt` with pip, and run `streamlit run app.py`.

Add and edit entries below each map. Bills can be monthly, quarterly, every 6 months, or annual; the map compares their monthly equivalents. Confirm deletion using the checkbox before deleting an entry.
Choose or type an optional account on any savings entry or bill. Overview groups monthly contributions and bills by account, with expandable details. Entries without an account appear under Unassigned.

Select **Exclude from monthly budget** for bills you pay separately. They remain on the map and appear under Excluded expenses in Overview. They never reduce Remaining, even in the due month.


Data is stored in `data/savings-and-bills.json` on the machine running Streamlit. Back up this file to keep your data. Writes replace the file atomically, and an unreadable file is left untouched for recovery. This app is intended for local, single-user use. It does not provide authentication or synchronization.

## Hosting on Linux or a 64-bit Raspberry Pi

Run one server at a time. Anyone who can reach the app can view and change your finances. Use a trusted network and never forward port 8501 on your router. Avoid editing simultaneously on multiple devices.

Create the storage directory as your regular user. Older local installs still read the top-level JSON file until you move it. Stop the old app and back up the file before moving it.

```bash
mkdir -p -m 700 data backups
# Only for an older installation with a top-level file
# mv -n savings-and-bills.json data/
```

Compose reads the ignored `.env` file. On a new machine create it with the following command, replacing the loopback address with the host's LAN IPv4 address for direct home network access. Reserve the LAN address in your router if it changes frequently.

```bash
printf 'BIND_IP=127.0.0.1\nAPP_UID=%s\nAPP_GID=%s\n' "$(id -u)" "$(id -g)" > .env
```

With Docker Engine and Compose installed, build on the target machine. Use sudo for Docker commands if your account requires it. If switching from the temporary PC service, run `systemctl --user stop expense-mindmap` after the build succeeds and before starting Compose.

```bash
docker compose build
docker compose up -d --wait
docker compose ps
```

Open `http://<host-address>:8501`. Run `docker compose down` to stop. The host directory persists across container replacements. To migrate to the Pi, stop the PC service and securely copy the latest JSON into the Pi's data directory as the user specified in .env before starting Compose. Keep a separate backup off the host.

### Temporary PC service without Docker

From the repository with dependencies installed in .venv and a LAN address configured in .env, run the following after login. This transient service ends when the user manager exits or the PC reboots.

```bash
source .env
systemd-run --user --unit=expense-mindmap --working-directory="$PWD" \
  "$PWD/.venv/bin/python" -m streamlit run app.py --server.address="$BIND_IP" \
  --server.port=8501 --server.headless=true --browser.gatherUsageStats=false --server.fileWatcherType=none
```

### Private remote access

Install Tailscale on the host and phone and sign in to the same private network. Restrict access to trusted devices. With [Docker Engine 28 or newer](https://docs.docker.com/engine/network/port-publishing/), set `BIND_IP=127.0.0.1` in .env, then run `docker compose up -d --wait`. Run [Tailscale Serve](https://tailscale.com/docs/reference/tailscale-cli/serve) on the host with `tailscale serve --bg 8501`. Follow any HTTPS setup prompt and open the printed HTTPS URL on the connected phone. Use `tailscale serve status` to check the address.

## Groups

Use **Manage groups** on each tab to create, rename, recolor, or delete groups. Bills start with Essential and Optional. Savings groups start empty. Assign one group per entry in its form. Existing entries and entries from deleted groups appear under Ungrouped.

Select groups to filter the map and entry list. The map branches from the selected total through each group subtotal to its individual entries. Each ungrouped entry connects directly to the total. Named groups keep their subtotal even when only one group is visible. Group summaries and the monthly overview always include all entries.

## Arrange the map

Drag an entry, group or total by its bubble or label. Use Tab and the arrow keys
for small moves. Swipe the background to scroll on narrow screens. A moved
bubble stays in place when you filter the map. Reset layout clears all positions
on that tab, including hidden groups. Layouts are shared by devices and stored
separately in data/savings-layout.json and data/bills-layout.json.

The Pi dashboard uses HTTPS port 9443 for this app. If the existing service
responds at http://127.0.0.1:8501/_stcore/health and port 9443 is unused in
`sudo tailscale serve status`, run
`sudo tailscale serve --bg --https=9443 http://127.0.0.1:8501` on the Pi.

## Bill subgroups

In Bills & Subscriptions, open Manage groups, choose Create group, enter the
company name and select a parent such as Essential. Assign each product to
Essential → Synsam in its entry form. The company appears on the map once
it has an entry. Each subtotal includes its children. Selecting both a parent
and its subgroup in the filter counts each bill once.

Bills support one level of subgroups. Deleting a subgroup moves its bills to
the parent. Move or delete subgroups before removing a parent. Existing saved
positions still apply, so drag bubbles to adjust the layout if needed.

## Backup and recovery

The pi-infrastructure installer schedules scripts/backup.py. To test locally,
choose a new archive filename and a new destination directory.

```sh
python3 scripts/backup.py backup /tmp/expense-test.zip --source data
python3 scripts/backup.py verify /tmp/expense-test.zip
python3 scripts/backup.py restore /tmp/expense-test.zip --source /tmp/expense-restore
```

The archive contains the main JSON and any saved layouts. Restore as the app's
file owner. Verify the recovered files before switching data directories.
