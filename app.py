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

import streamlit as st

LEGACY_FILE = Path(__file__).with_name("savings-and-bills.json")
DATA_FILE = LEGACY_FILE.parent / "data" / LEGACY_FILE.name
if LEGACY_FILE.exists() and not DATA_FILE.exists():
    DATA_FILE = LEGACY_FILE
FREQUENCIES = {"Monthly": 1, "Quarterly": 3, "Every 6 months": 6, "Annually": 12}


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
            if not isinstance(item.get("account", ""), str):
                raise ValueError("Invalid account name.")
            if not isinstance(item.get("excluded", False), bool):
                raise ValueError("Invalid budget exclusion.")
            fields = ("balance", "contribution") if key == "savings" else ("amount",)
            if any(not isinstance(item.get(field), (int, float)) or isinstance(item[field], bool) or not math.isfinite(item[field]) or item[field] < 0 for field in fields):
                raise ValueError("An entry has an invalid amount.")
            if key == "bills":
                if item.get("frequency") not in FREQUENCIES:
                    raise ValueError("A bill has an invalid frequency.")
                if item.get("due_date"):
                    date.fromisoformat(item["due_date"])
    parents = data.get("bill_parents", {})
    if not isinstance(parents, dict) or any(
        child not in groups["bills"] or not isinstance(parent, str)
        or parent not in groups["bills"] or parent in parents
        for child, parent in parents.items()
    ):
        raise ValueError("Invalid bill subgroup hierarchy.")
    income = data.get("monthly_income", 0)
    if not isinstance(income, (int, float)) or isinstance(income, bool) or not math.isfinite(income) or income < 0:
        raise ValueError("Monthly income is invalid.")
    return data


def save_data(data, path=DATA_FILE):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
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
    return f'{money(item["amount"])} / { {"Monthly": "month", "Quarterly": "quarter", "Every 6 months": "6 months", "Annually": "year"}[item["frequency"]] }'


bubble_map = st.components.v2.component(
    "expense_bubbles", js=Path(__file__).with_name("bubbles.js").read_text(encoding="utf-8")
)


def valid_position(point):
    return (isinstance(point, list) and len(point) == 2 and
            all(type(n) in (float, int) and 0 <= n <= 1 for n in point))


def parent_groups(data, kind):
    return data.get("bill_parents", {}) if kind == "bills" else {}


def group_path(name, parents):
    return f"{parents[name]} → {name}" if name in parents else name


def ordered_groups(groups, parents):
    for group in groups:
        if group not in parents:
            yield group
            yield from (child for child, parent in parents.items() if parent == group)


def belongs(item, selected, parents):
    group = item.get("group", "Ungrouped")
    return group in selected or parents.get(group) in selected


def make_map(items, kind, groups, parents=None):
    parents = parents or {}
    branches = {name: [] for name in groups}
    direct = []
    for item in items:
        name = item.get("group")
        if name and name != "Ungrouped":
            branches[parents.get(name, name)].append(item)
        else:
            direct.append(item)

    nodes = []
    peak = max((monthly(item, kind) for item in items), default=0)
    # Balance whole branches across the center, keeping siblings on one side.
    sides = {1: [], -1: []}
    heights = {1: 0, -1: 0}
    for name in sorted(branches, key=lambda g: -len(branches[g])):
        children = branches[name]
        if children:
            side = min(heights, key=heights.get)
            nested = any(i["group"] in parents for i in children)
            span = max(138, len(children) * (130 if nested else 78))
            sides[side].append((name, children, heights[side] + span / 2))
            heights[side] += span + 32

    for item in direct:
        side = min(heights, key=heights.get)
        sides[side].append((None, [item], heights[side] + 39))
        heights[side] += 110

    def summary(x, y, name, members, color, root=False, parent="root"):
        total = sum(monthly(item, kind) for item in members)
        detail = ("per month" if kind == "bills" else
                  f"+{money(sum(i['contribution'] for i in members))} / month")
        nodes.append(dict(id="root" if root else "group:"+name,
                          parent=None if root else parent, x=x, y=y,
                          color=color, radius=65 if root else 57,
                          labels=[name, money(total), detail] if root or kind == "bills"
                          else [name, money(total)],
                          edge=detail if not root and kind == "savings" else None))

    summary(0, 0, "Total saved" if kind == "savings" else "Monthly bills",
            items, "#243653", root=True)
    for side, rows in sides.items():
        for name, children, middle in rows:
            color = groups.get(name, "#A4B3C8")
            center = (heights[side] - 32) / 2 - middle
            # Keep each subgroup's entries contiguous so its node sits between them.
            buckets = {}
            for entry in children:
                buckets.setdefault(entry.get("group"), []).append(entry)
            nested = any(key in parents for key in buckets)
            if name:
                summary(side * (165 if nested else 255), center * 0.88, name, children, color)
            rows_for_items = []
            for group, members in buckets.items():
                if group in parents:
                    mid = (len(children) - len(members)) / 2 - len(rows_for_items)
                    summary(side * 305, center + mid * 130, group, members,
                            groups[group], parent="group:"+name)
                rows_for_items.extend(members)
            for offset, item in enumerate(rows_for_items):
                group = item.get("group")
                delta = (len(children) - 1) / 2 - offset
                y = center + delta * (130 if nested else 78)
                radius = 438 - 80 * (2 * delta / len(children)) ** 2 if name else 212
                if nested:
                    radius = 455 if group in parents else 368
                x = side * radius
                value = monthly(item, kind)
                # Compress the range so smaller bills stay distinct beside large ones.
                size = max(14, 72 * (value / peak) ** 0.35) if peak else 14
                amount = money(value) + (" / month" if kind == "bills" else "")
                labels = [item["name"]]
                if kind == "savings" or item["frequency"] != "Monthly":
                    labels.append(amount)
                nodes.append(dict(id="item:"+item["id"], parent="group:"+group if group else "root",
                                  x=x, y=y, radius=size/2, color=groups.get(group, color), labels=labels,
                                  edge=line_label(item, kind), due=item.get("due_date")))

    height = max(540, max(heights.values()) + 100)
    for node in nodes:
        node["x"] = 0.5 + node["x"]/1320
        node["y"] = 0.5 - node["y"]/height
    return dict(nodes=nodes, height=height)


def render_map(items, kind, groups, parents=None):
    path = DATA_FILE.parent / "data" if DATA_FILE == LEGACY_FILE else DATA_FILE.parent
    path = path / f"{kind}-layout.json"
    model = make_map(items, kind, groups, parents)
    try:
        positions = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        if not isinstance(positions, dict) or not all(map(valid_position, positions.values())):
            raise ValueError("Invalid positions")
    except (OSError, ValueError):
        st.warning("Cannot read the saved layout. Reset layout to enable saving again.")
        positions = None
    if st.button("Reset layout", key=f"reset-{kind}", disabled=positions == {}):
        try:
            path.unlink(missing_ok=True)
            positions = {}
        except OSError as exc:
            st.error(f"Could not reset layout: {exc}")
    for node in model["nodes"]:
        if positions and node["id"] in positions:
            node["x"], node["y"] = positions[node["id"]]
    result = bubble_map(key=f"map-{kind}", data=model, on_move_change=lambda: None)
    move = result.move
    if (positions is not None and isinstance(move, dict)
            and move.get("id") in [n["id"] for n in model["nodes"]]
            and valid_position(move.get("point"))
            and positions.get(move["id"]) != move["point"]):
        positions[move["id"]] = move["point"]
        try:
            save_data(positions, path)
        except OSError as exc:
            st.error(f"Could not save layout: {exc}")
        else:
            st.rerun()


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
        parents = parent_groups(data, kind)
        options = ["Ungrouped", *ordered_groups(data["groups"][kind], parents)]
        group = st.selectbox("Group", options, format_func=lambda g: group_path(g, parents), index=options.index(existing.get("group", "Ungrouped")))
        accounts = sorted({entry["account"] for category in ("savings", "bills")
                           for entry in data[category] if entry.get("account")}, key=str.casefold)
        account = st.selectbox("Account", accounts, accept_new_options=True,
                               placeholder="Choose or type an account",
                               index=accounts.index(existing["account"]) if existing.get("account") else None)
        if kind == "savings":
            balance = st.number_input("Current balance (SEK)", value=float(existing.get("balance", 0)), step=100.0, format="%.2f")
            contribution = st.number_input("Planned monthly contribution (SEK)", value=float(existing.get("contribution", 0)), step=100.0, format="%.2f")
        else:
            amount = st.number_input("Amount per payment (SEK)", value=float(existing.get("amount", 0)), step=100.0, format="%.2f")
            frequency = st.selectbox("Billing frequency", list(FREQUENCIES), index=list(FREQUENCIES).index(existing.get("frequency", "Monthly")))
            excluded = st.checkbox("Exclude from monthly budget", value=existing.get("excluded", False),
                                   help="Keep this bill on the map and list it separately in Overview.")
            has_due = st.checkbox("Add a next due date", value=bool(existing.get("due_date")))
            due = st.date_input("Next due date", value=date.fromisoformat(existing["due_date"]) if existing.get("due_date") else date.today()) if has_due else None
        if st.form_submit_button("Save changes" if item else "Add entry", type="primary"):
            amounts = (balance, contribution) if kind == "savings" else (amount,)
            if not name.strip() or any(not math.isfinite(value) or value < 0 for value in amounts):
                st.error("Enter a name and nonnegative amounts.")
            else:
                updated = {"id": existing.get("id", str(uuid.uuid4())), "name": name.strip()}
                if account and account.strip():
                    updated["account"] = account.strip()
                if kind == "bills":
                    updated["excluded"] = excluded
                if group != "Ungrouped":
                    updated["group"] = group
                updated.update({"balance": balance, "contribution": contribution} if kind == "savings" else {"amount": amount, "frequency": frequency, "due_date": due.isoformat() if due else None})
                new_data = {**data, kind: [updated if entry["id"] == key else entry for entry in data[kind]] if item else [*data[kind], updated]}
                persist(new_data)


def manage_groups(data, kind):
    groups = data["groups"][kind]
    parents = parent_groups(data, kind)
    with st.expander("Manage groups"):
        current = st.selectbox("Edit group", ["Create group", *groups], key=f"edit-{kind}")
        creating = current == "Create group"
        has_children = current in parents.values()
        with st.form(f"group-{kind}-{current}", clear_on_submit=creating):
            name = st.text_input("Group name", "" if creating else current).strip()
            parent = None
            if kind == "bills":
                choices = [None, *(g for g in groups if g != current and g not in parents)]
                parent = st.selectbox("Parent group", choices, index=choices.index(parents.get(current)),
                                      format_func=lambda g: g or "Top level", disabled=has_children,
                                      help="Choose Essential to put a company under Essential. Groups with subgroups stay at the top level.")
            color = st.color_picker("Map color", groups.get(current, "#86A6EF"))
            if st.form_submit_button("Add group" if creating else "Save group"):
                taken = {g.casefold() for g in groups if g != current}
                if not name or name.casefold() in taken | {"ungrouped", "create group"}:
                    st.error("Choose a unique name. Ungrouped and Create group are reserved.")
                else:
                    if kind == "bills":
                        links = {child: name if owner == current else owner
                                 for child, owner in parents.items() if child != current}
                        if parent:
                            links[name] = parent
                        data["bill_parents"] = links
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
        if has_children:
            st.caption("Move or delete this group’s subgroups before deleting it.")
        elif not creating:
            destination = parents.get(current, "Ungrouped")
            confirm = st.checkbox(f"Move entries to {destination} and delete this group",
                                  key=f"confirm-{kind}-{current}")
            if st.button("Delete group", disabled=not confirm, key=f"remove-{kind}-{current}"):
                del groups[current]
                for item in data[kind]:
                    if item.get("group") == current:
                        if current in parents:
                            item["group"] = parents[current]
                        else:
                            del item["group"]
                parents.pop(current, None)
                persist(data)


def group_summary(data, kind):
    groups = data["groups"][kind]
    parents = parent_groups(data, kind)
    totals = dict.fromkeys(ordered_groups(groups, parents), 0)
    for item in data[kind]:
        group = item.get("group", "Ungrouped")
        value = monthly(item, kind)
        totals[group] = totals.get(group, 0) + value
        if group in parents:
            totals[parents[group]] += value
    for group, total in totals.items():
        color = groups.get(group, "#B2BDCF")
        suffix = " / month" if kind == "bills" else " saved"
        indent = "&emsp;↳ " if group in parents else ""
        st.markdown(f'{indent}<span style="color:{color}">●</span> {escape(group)} · {money(total)}{suffix}',
                    unsafe_allow_html=True)


def render_tab(data, kind):
    items = data[kind]
    groups = data["groups"][kind]
    manage_groups(data, kind)
    parents = parent_groups(data, kind)
    visible = items
    if groups and items:
        group_summary(data, kind)
        filter_key = f"filter-{kind}"
        if any(g not in groups and g != "Ungrouped" for g in st.session_state.get(filter_key, [])):
            del st.session_state[filter_key]
        selected = st.multiselect("Filter map and entries by group", [*ordered_groups(groups, parents), "Ungrouped"],
                                  format_func=lambda g: group_path(g, parents),
                                  placeholder="All groups", key=filter_key)
        if selected:
            visible = [i for i in items if belongs(i, selected, parents)]
    if visible:
        render_map(visible, kind, groups, parents)
    elif items:
        st.info("No entries in the selected groups. Clear the filter to see all entries.")
    else:
        st.info("No entries yet. Use ‘Add an entry’ below to get started.")
    st.subheader("Entries")
    with st.expander("Add an entry", expanded=not items):
        entry_form(data, kind)
    for item in visible:
        description = f'{money(monthly(item, kind))}' + (" / month" if kind == "bills" else f' · +{money(item["contribution"])} / month')
        if item.get("account"):
            description += f' · {item["account"]}'
        if item.get("excluded"):
            description += " · Excluded from budget"
        with st.expander(f'{item["name"]} — {description} · {group_path(item.get("group", "Ungrouped"), parents)}'):
            if kind == "bills":
                st.write(f'Payment: {line_label(item, kind)}' + (f' · Next due: {item["due_date"]}' if item.get("due_date") else ""))
            entry_form(data, kind, item)
            confirm = st.checkbox("Confirm deletion", key=f'delete-confirm-{kind}-{item["id"]}')
            if st.button("Delete entry", key=f'delete-{kind}-{item["id"]}', disabled=not confirm):
                persist({**data, kind: [entry for entry in items if entry["id"] != item["id"]]})


def account_breakdown(savings, bills):
    accounts = {}
    for kind, entries in (("bills", bills), ("savings", savings)):
        for item in entries:
            name = item.get("account") or "Unassigned"
            row = accounts.setdefault(name, {"bills": 0, "savings": 0, "details": []})
            value = monthly(item, kind) if kind == "bills" else item["contribution"]
            row[kind] += value
            row["details"].append({"Entry": item["name"], "Type": "Bill" if kind == "bills" else "Savings",
                                   "Per month": money(value)})
    return accounts


def show_accounts(accounts, costs, saving):
    st.subheader("Account breakdown")
    def summary(name, bills, savings):
        return {"Account": name, "Monthly bills": money(bills), "Monthly savings": money(savings),
                "Total needed": money(bills + savings)}

    rows = [summary(name, row["bills"], row["savings"]) for name, row in accounts.items()]
    st.table([*rows, summary("Total", costs, saving)], hide_index=True)
    for name, row in accounts.items():
        with st.expander(f'{name} — {money(row["bills"] + row["savings"])} / month'):
            st.table(row["details"], hide_index=True)


def show_excluded(excluded):
    st.subheader("Excluded expenses")
    st.caption("For reference only. These bills do not reduce your remaining budget.")
    rows = [{"Expense": bill["name"], "Account": bill.get("account") or "Unassigned",
             "Payment": line_label(bill, "bills"), "Monthly equivalent": money(monthly(bill, "bills"))}
            for bill in excluded]
    total = sum(monthly(bill, "bills") for bill in excluded)
    rows.append({"Expense": "Total", "Account": "", "Payment": "", "Monthly equivalent": money(total)})
    st.table(rows, hide_index=True)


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
        included = [bill for bill in data["bills"] if not bill.get("excluded")]
        excluded = [bill for bill in data["bills"] if bill.get("excluded")]
        costs = sum(monthly(item, "bills") for item in included)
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

        accounts = account_breakdown(data["savings"], included)
        if accounts:
            show_accounts(accounts, costs, saving)
        if excluded:
            show_excluded(excluded)
        if included and data["groups"]["bills"]:
            st.subheader("Monthly bills by group")
            group_summary({**data, "bills": included}, "bills")

    with savings:
        render_tab(data, "savings")
    with bills:
        render_tab(data, "bills")


if __name__ == "__main__":
    main()
