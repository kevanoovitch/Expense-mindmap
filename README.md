# Savings and Bills Map

A local, single-user Streamlit app for tracking savings and recurring bills in SEK. The interface is in English.

## Run locally

Requires Python 3.9 or newer.

With [uv](https://docs.astral.sh/uv/), run:

```bash
uv run --with-requirements requirements.txt streamlit run app.py
```

`uv` installs the dependencies into an isolated environment automatically. The first run needs internet access. Alternatively, create a Python virtual environment, install `requirements.txt` with pip, and run `streamlit run app.py`.

Add and edit entries below each map. Bills can be monthly, quarterly, or annual; the map compares their monthly equivalents. Confirm deletion using the checkbox before deleting an entry.

Data is stored in `savings-and-bills.json` beside `app.py` on the machine running Streamlit. Back up this file to keep your data. Writes replace the file atomically, and an unreadable file is left untouched for recovery. This app is intended for local, single-user use; it does not provide authentication or synchronization.

## Groups

Use **Manage groups** on each tab to create, rename, recolor, or delete groups. Bills start with Essential and Optional. Savings groups start empty. Assign one group per entry in its form. Existing entries and entries from deleted groups appear under Ungrouped.

Select groups to filter the map and entry list. The map branches from the selected total through each group subtotal to its individual entries. Each ungrouped entry connects directly to the total. Named groups keep their subtotal even when only one group is visible. Group summaries and the monthly overview always include all entries.
