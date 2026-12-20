"""A local savings and recurring bills map."""
import json
import math
import os
import re
from html import escape
import tempfile
import uuid
from datetime import date
from pathlib import Path

import plotly.graph_objects as go
import streamlit as st

DATA_FILE = Path(__file__).with_name("savings-and-bills.json")
FREQUENCIES = {"Monthly": 1, "Quarterly": 3, "Annually": 12}


def load_data(path=DATA_FILE):
    if not path.exists():
        data = {"savings": [], "bills": []}
    else:
        with path.open(encoding="utf-8") as file:
            data = json.load(file)
    if not isinstance(data, dict) or any(not isinstance(data.get(key), list) for key in ("savings", "bills")):
        raise ValueError("The data file must contain savings and bills lists.")
    groups = data.setdefault("groups", {
        "savings": {},
        "bills": {"Essential": "#62B6A1", "Optional": "#F4AD61"},
    })
    for key in ("savings", "bills"):
        if not isinstance(groups, dict) or not isinstance(groups.get(key), dict):
            raise ValueError("Invalid group list.")
        for name, color in groups[key].items():
            if not name.strip() or not isinstance(color, str) or not re.fullmatch(r"#[a-fA-F0-9]{6}", color):
                raise ValueError("Invalid group name or color.")
        for item in data[key]:
            if not isinstance(item, dict) or not isinstance(item.get("id"), str) or not isinstance(item.get("name"), str) or not item["name"].strip():
                raise ValueError("An entry has an invalid ID or name.")
            if "group" in item and item["group"] not in groups[key]:
                raise ValueError("Unknown group.")
            fields = ("balance", "contribution") if key == "savings" else ("amount",)
            if any(not isinstance(item.get(field), (int, float)) or isinstance(item[field], bool) or not math.isfinite(item[field]) or item[field] < 0 for field in fields):
                raise ValueError("An entry has an invalid amount.")
            if key == "bills":
                if item.get("frequency") not in FREQUENCIES:
                    raise ValueError("A bill has an invalid frequency.")
                if item.get("due_date"):
                    date.fromisoformat(item["due_date"])
    income = data.get("monthly_income", 0)
    if not isinstance(income, (int, float)) or isinstance(income, bool) or not math.isfinite(income) or income < 0:
        raise ValueError("Monthly income is invalid.")
    return data


def save_data(data, path=DATA_FILE):
    temp_name = None
    try:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, prefix=f".{path.name}.", suffix=".tmp", delete=False) as file:
            temp_name = file.name
            json.dump(data, file, ensure_ascii=False, indent=2, allow_nan=False)
            file.write("\n")
            file.flush()
            os.fsync(file.fileno())
        os.replace(temp_name, path)
    finally:
        if temp_name and os.path.exists(temp_name):
            os.unlink(temp_name)


def money(value):
    return f"{value:,.2f}".replace(",", " ").removesuffix(".00") + " SEK"


def monthly(item, kind):
    return item["balance"] if kind == "savings" else item["amount"] / FREQUENCIES[item["frequency"]]


def line_label(item, kind):
    if kind == "savings":
        return f'+{money(item["contribution"])} / month'
    return f'{money(item["amount"])} / { {"Monthly": "month", "Quarterly": "quarter", "Annually": "year"}[item["frequency"]] }'


def make_map(items, kind, groups):
    branches = {name: [] for name in groups}
    direct = []
    for item in items:
        name = item.get("group")
        if name and name != "Ungrouped":
            branches.setdefault(name, []).append(item)
        else:
            direct.append(item)

    fig = go.Figure()
    peak = max((monthly(item, kind) for item in items), default=0)
    # Balance whole branches across the center, keeping siblings on one side.
    sides = {1: [], -1: []}
    heights = {1: 0, -1: 0}
    for name in sorted(branches, key=lambda g: -len(branches[g])):
        children = branches[name]
        if children:
            side = min(heights, key=heights.get)
            span = max(138, len(children) * 78)
            sides[side].append((name, children, heights[side] + span / 2))
            heights[side] += span + 32

    for item in direct:
        side = min(heights, key=heights.get)
        sides[side].append((None, [item], heights[side] + 39))
        heights[side] += 110

    def connect(x, y, end_x, end_y, color):
        # Draw through the centers so the opaque circles mask the ends at any scale.
        rgb = bytes.fromhex(color[1:])
        stroke = color if sum(rgb) < 630 else "#64748B"
        fig.add_trace(go.Scatter(
            x=[x, end_x], y=[y, end_y], mode="lines",
            line=dict(color=stroke, width=3), hoverinfo="skip", showlegend=False,
        ))

    def summary(x, y, name, members, color, root=False):
        total = sum(monthly(item, kind) for item in members)
        detail = ("per month" if kind == "bills" else
                  f"+{money(sum(i['contribution'] for i in members))} / month")
        label = escape(name if len(name) <= 18 else name[:17] + "…")
        fig.add_trace(go.Scatter(
            x=[x], y=[y], mode="markers+text", showlegend=False,
            marker=dict(size=114 if root else 100, color=color if root else "white",
                        line=dict(color=color, width=3)),
            text=[f"<b>{label}</b><br>{money(total)}<br>{detail}"],
            textfont=dict(size=11, color="white" if root else "#243653"),
            hovertemplate=escape(name) + "<extra></extra>",
        ))

    summary(0, 0, "Total saved" if kind == "savings" else "Monthly bills",
            items, "#243653", root=True)
    for side, rows in sides.items():
        for name, children, middle in rows:
            color = groups.get(name, "#A4B3C8")
            center = (heights[side] - 32) / 2 - middle
            gx = gy = 0
            if name:
                gx, gy = side * 255, center * 0.88
                connect(0, 0, gx, gy, color)
                summary(gx, gy, name, children, color)
            for offset, item in enumerate(children):
                # Bow the outer nodes around their parent in a fan.
                delta = (len(children) - 1) / 2 - offset
                y = center + delta * 78
                radius = 438 - 80 * (2 * delta / len(children)) ** 2 if name else 212
                x = side * radius
                connect(gx, gy, x, y, color)
                value = monthly(item, kind)
                # Compress the range so smaller bills stay distinct beside large ones.
                size = max(14, 72 * (value / peak) ** 0.35) if peak else 14
                title = escape(item["name"])
                amount = money(value) + (" / month" if kind == "bills" else "")
                detail = escape(line_label(item, kind))
                due = f'<br>Next due: {item["due_date"]}' if item.get("due_date") else ""
                fig.add_trace(go.Scatter(
                    x=[x], y=[y], mode="markers", cliponaxis=False,
                    marker=dict(size=size, color=color, line=dict(color="white", width=2)),
                    hovertemplate=f"{escape(name or 'Ungrouped')}<br><b>{title}</b><br>{amount}<br>{detail}{due}<extra></extra>",
                    showlegend=False,
                ))
                caption = "" if kind == "bills" and item["frequency"] == "Monthly" else f"<br>{detail}"
                short = escape(item["name"][:27] + "…") if len(item["name"]) > 28 else title
                anchor = "left" if side == 1 else "right"
                fig.add_annotation(x=x, y=y, xshift=side * (size / 2 + 7),
                                   xanchor=anchor, align=anchor,
                                   showarrow=False, text=f"<b>{short}</b><br>{amount}{caption}",
                                   hovertext=f"{title}{due}", font=dict(size=11, color="#243653"))

    # Keep every connector behind both endpoint markers.
    fig.data = sorted(fig.data, key=lambda trace: trace.mode != "lines")
    height = max(540, max(heights.values()))
    # Reserve label space only on sides that need it.
    def extent(rows):
        if not rows:
            return 100
        return 476 if any(name for name, _, _ in rows) else 250

    fig.update_layout(
        height=height, margin=dict(l=92 if sides[-1] else 0, r=148 if sides[1] else 0, t=0, b=0),
        plot_bgcolor="#f7f9fc", paper_bgcolor="#f7f9fc",
        xaxis=dict(visible=False, range=[-extent(sides[-1]), extent(sides[1])], fixedrange=True),
        yaxis=dict(visible=False, range=[-height / 2, height / 2], fixedrange=True),
    )
    return fig


def persist(data):
    try:
        save_data(data)
    except (OSError, ValueError) as exc:
        st.error(f"Could not save your data: {exc}")
        return False
    st.rerun()


def entry_form(data, kind, item=None):
    existing = item or {}
    key = existing.get("id", "new")
    with st.form(f"{kind}-{key}", clear_on_submit=item is None):
        name = st.text_input("Name", value=existing.get("name", ""))
        options = ["Ungrouped", *data["groups"][kind]]
        group = st.selectbox("Group", options, index=options.index(existing.get("group", "Ungrouped")))
        if kind == "savings":
            balance = st.number_input("Current balance (SEK)", value=float(existing.get("balance", 0)), step=100.0, format="%.2f")
            contribution = st.number_input("Planned monthly contribution (SEK)", value=float(existing.get("contribution", 0)), step=100.0, format="%.2f")
        else:
            amount = st.number_input("Amount per payment (SEK)", value=float(existing.get("amount", 0)), step=100.0, format="%.2f")
            frequency = st.selectbox("Billing frequency", list(FREQUENCIES), index=list(FREQUENCIES).index(existing.get("frequency", "Monthly")))
            has_due = st.checkbox("Add a next due date", value=bool(existing.get("due_date")))
            due = st.date_input("Next due date", value=date.fromisoformat(existing["due_date"]) if existing.get("due_date") else date.today()) if has_due else None
        if st.form_submit_button("Save changes" if item else "Add entry", type="primary"):
            amounts = (balance, contribution) if kind == "savings" else (amount,)
            if not name.strip() or any(not math.isfinite(value) or value < 0 for value in amounts):
                st.error("Enter a name and nonnegative amounts.")
            else:
                updated = {"id": existing.get("id", str(uuid.uuid4())), "name": name.strip()}
                if group != "Ungrouped":
                    updated["group"] = group
                updated.update({"balance": balance, "contribution": contribution} if kind == "savings" else {"amount": amount, "frequency": frequency, "due_date": due.isoformat() if due else None})
                new_data = {**data, kind: [updated if entry["id"] == key else entry for entry in data[kind]] if item else [*data[kind], updated]}
                persist(new_data)


def manage_groups(data, kind):
    groups = data["groups"][kind]
    with st.expander("Manage groups"):
        current = st.selectbox("Edit group", ["Create group", *groups], key=f"edit-{kind}")
        creating = current == "Create group"
        with st.form(f"group-{kind}-{current}", clear_on_submit=creating):
            name = st.text_input("Group name", "" if creating else current).strip()
            color = st.color_picker("Map color", groups.get(current, "#86A6EF"))
            if st.form_submit_button("Add group" if creating else "Save group"):
                taken = {g.casefold() for g in groups if g != current}
                if not name or name.casefold() in taken | {"ungrouped", "create group"}:
                    st.error("Choose a unique name. Ungrouped and Create group are reserved.")
                else:
                    if creating:
                        groups[name] = color
                    else:
                        data["groups"][kind] = {
                            (name if g == current else g): (color if g == current else c)
                            for g, c in groups.items()
                        }
                        for item in data[kind]:
                            if item.get("group") == current:
                                item["group"] = name
                    persist(data)
        if not creating:
            confirm = st.checkbox("Move entries to Ungrouped and delete this group",
                                  key=f"confirm-{kind}-{current}")
            if st.button("Delete group", disabled=not confirm, key=f"remove-{kind}-{current}"):
                del groups[current]
                for item in data[kind]:
                    if item.get("group") == current:
                        del item["group"]
                persist(data)


def group_summary(data, kind):
    groups = data["groups"][kind]
    totals = dict.fromkeys(groups, 0)
    for item in data[kind]:
        group = item.get("group", "Ungrouped")
        totals[group] = totals.get(group, 0) + monthly(item, kind)
    for group, total in totals.items():
        color = groups.get(group, "#B2BDCF")
        suffix = " / month" if kind == "bills" else " saved"
        st.markdown(f'<span style="color:{color}">●</span> {escape(group)} · {money(total)}{suffix}',
                    unsafe_allow_html=True)


def render_tab(data, kind):
    items = data[kind]
    groups = data["groups"][kind]
    manage_groups(data, kind)
    visible = items
    if groups and items:
        group_summary(data, kind)
        filter_key = f"filter-{kind}"
        if any(g not in groups and g != "Ungrouped" for g in st.session_state.get(filter_key, [])):
            del st.session_state[filter_key]
        selected = st.multiselect("Filter map and entries by group", [*groups, "Ungrouped"],
                                  placeholder="All groups", key=filter_key)
        if selected:
            visible = [i for i in items if i.get("group", "Ungrouped") in selected]
    if visible:
        figure = make_map(visible, kind, groups)
        # Plotly markers use pixels. Keep their centers separated on narrow screens.
        left, right = figure.layout.xaxis.range
        max_width = max(700, int(right - left + figure.layout.margin.l + figure.layout.margin.r))
        with st.container(key=f"{kind}_map", horizontal_alignment="center"):
            st.html(f"""<style>
                .st-key-{kind}_map {{ overflow-x: auto }}
                .st-key-{kind}_canvas {{ min-width: 700px }}
            </style>""")
            with st.container(key=f"{kind}_canvas", width=max_width):
                st.plotly_chart(figure, width="stretch", config={"displayModeBar": False})
    elif items:
        st.info("No entries in the selected groups. Clear the filter to see all entries.")
    else:
        st.info("No entries yet. Use ‘Add an entry’ below to get started.")
    st.subheader("Entries")
    with st.expander("Add an entry", expanded=not items):
        entry_form(data, kind)
    for item in visible:
        description = f'{money(monthly(item, kind))}' + (" / month" if kind == "bills" else f' · +{money(item["contribution"])} / month')
        with st.expander(f'{item["name"]} — {description} · {item.get("group", "Ungrouped")}'):
            if kind == "bills":
                st.write(f'Payment: {line_label(item, kind)}' + (f' · Next due: {item["due_date"]}' if item.get("due_date") else ""))
            entry_form(data, kind, item)
            confirm = st.checkbox("Confirm deletion", key=f'delete-confirm-{kind}-{item["id"]}')
            if st.button("Delete entry", key=f'delete-{kind}-{item["id"]}', disabled=not confirm):
                persist({**data, kind: [entry for entry in items if entry["id"] != item["id"]]})


def main():
    st.set_page_config(page_title="Savings and Bills Map", page_icon="💰", layout="wide")
    st.title("Savings and Bills Map")
    st.caption("A local overview of your savings and recurring costs, in SEK.")
    try:
        data = load_data()
    except (OSError, ValueError, TypeError, json.JSONDecodeError) as exc:
        st.error(f"Could not read the data file. It has been preserved; fix or restore it before continuing. Details: {exc}")
        st.stop()
    overview, savings, bills = st.tabs(["Overview", "Savings", "Bills & Subscriptions"])
    with overview:
        st.subheader("Monthly overview")
        st.caption("Enter your take-home pay to compare it with your planned savings and recurring bills.")
        with st.form("income-form"):
            income = st.number_input("Monthly take-home pay (SEK)", value=float(data.get("monthly_income", 0)), step=100.0, format="%.2f")
            if st.form_submit_button("Save income", type="primary"):
                if not math.isfinite(income) or income < 0:
                    st.error("Enter a nonnegative amount.")
                else:
                    persist({**data, "monthly_income": income})
        income = data.get("monthly_income", 0)
        saving = sum(item["contribution"] for item in data["savings"])
        costs = sum(monthly(item, "bills") for item in data["bills"])
        remaining = income - saving - costs
        cols = st.columns(4)
        cols[0].metric("Take-home pay", money(income))
        cols[1].metric("Planned savings", money(saving))
        cols[2].metric("Bills & subscriptions", money(costs))
        cols[3].metric("Remaining", money(remaining))
        if remaining < 0:
            st.warning(f"Your planned savings and recurring bills exceed your income by {money(-remaining)} per month. Review either tab to adjust entries.")
        elif income > 0:
            st.info("The remaining amount must also cover other spending, such as food, transport, and one-off expenses.")
        else:
            st.info("Enter your monthly take-home pay to see how much remains after savings and recurring bills.")

        if data["bills"] and data["groups"]["bills"]:
            st.subheader("Monthly bills by group")
            group_summary(data, "bills")

    with savings:
        render_tab(data, "savings")
    with bills:
        render_tab(data, "bills")


if __name__ == "__main__":
    main()
