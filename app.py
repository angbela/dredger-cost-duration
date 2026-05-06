import math
import re
from typing import List

import pandas as pd
import streamlit as st


def parse_cut_volumes(raw_text: str) -> List[float]:
    """
    Parse user pasted cut_volume values.
    Accepts values separated by newline, comma, semicolon, space, or tab.
    """
    text = raw_text.strip()
    if not text:
        return []

    tokens = re.split(r"[\s,;]+", text)
    values: List[float] = []
    for token in tokens:
        if not token:
            continue
        cleaned = token.replace("_", "")
        values.append(float(cleaned))
    return values


def build_dataframe(
    cut_volumes: List[float],
    initial_sta_m: float,
    data_interval_m: float,
    segment_interval_m: float,
) -> pd.DataFrame:
    records = []
    for idx, vol in enumerate(cut_volumes):
        sta_m = initial_sta_m + idx * data_interval_m
        seg_idx = int(math.floor((sta_m - initial_sta_m) / segment_interval_m))
        seg_start = initial_sta_m + seg_idx * segment_interval_m
        seg_end = seg_start + segment_interval_m
        segment_label = f"{seg_start:,.0f} - {seg_end:,.0f}"
        records.append(
            {
                "row_no": idx + 1,
                "sta_m": sta_m,
                "cut_volume_cum": vol,
                "segment_index": seg_idx + 1,
                "segment_range_m": segment_label,
            }
        )
    return pd.DataFrame(records)


def summarize_segments(df: pd.DataFrame) -> pd.DataFrame:
    return (
        df.groupby(["segment_index", "segment_range_m"], as_index=False)["cut_volume_cum"]
        .sum()
        .rename(columns={"cut_volume_cum": "segment_cut_volume_cum"})
        .sort_values("segment_index")
    )


def format_num(value: float) -> str:
    return f"{value:,.2f}"


st.set_page_config(page_title="Dredging Volume Segmentation", layout="wide")
st.title("Dredging Work Analysis")
st.caption(
    "A practical planning tool to process dredging volume data, estimate dredger productivity, "
    "and prepare inputs for duration and cost calculations."
)

tab1, tab2, tab3, tab4 = st.tabs(["Tab1 - Volume Segmentation", "Tab2 - Dredger Productivity", "Tab3 - Work Duration", "Tab4 - Cost Estimation"])

with tab1:
    st.subheader("Dredging Volume Segmentation")
    st.caption(
        "Paste cut_volume data, then calculate segment_cut_volume and total_cut_volume "
        "based on user-defined STA assumptions."
    )

    col1, col2, col3 = st.columns(3)
    with col1:
        initial_sta_m = st.number_input("Initial STA (m)", value=0.0, step=1.0, format="%.3f")
    with col2:
        data_interval_m = st.number_input(
            "Interval Data (m)",
            min_value=0.001,
            value=20.0,
            step=1.0,
            format="%.3f",
        )
    with col3:
        segment_interval_m = st.number_input(
            "Interval for Segmentation (m)",
            min_value=0.001,
            value=100.0,
            step=10.0,
            format="%.3f",
        )

    raw_input = st.text_area(
        "Paste cut_volume (cu.m)",
        height=220,
        placeholder="Example:\n0\n10\n25\n12.5\n...",
    )

    if st.button("Calculate", type="primary"):
        try:
            cut_volumes = parse_cut_volumes(raw_input)
        except ValueError:
            st.error("Invalid number detected in pasted data. Please paste numbers only.")
            st.stop()

        if not cut_volumes:
            st.warning("No cut_volume values found. Please paste at least one number.")
            st.stop()

        detail_df = build_dataframe(
            cut_volumes=cut_volumes,
            initial_sta_m=initial_sta_m,
            data_interval_m=data_interval_m,
            segment_interval_m=segment_interval_m,
        )
        segment_df = summarize_segments(detail_df)
        total_cut_volume = float(detail_df["cut_volume_cum"].sum())
        total_data_points = len(detail_df)

        # Adjust last segment range so the segment end is the actual last STA.
        last_sta = float(detail_df["sta_m"].iloc[-1])
        last_idx = segment_df["segment_index"].max()
        last_start = float(detail_df.loc[detail_df["segment_index"] == last_idx, "sta_m"].min())
        segment_df.loc[segment_df["segment_index"] == last_idx, "segment_range_m"] = (
            f"{last_start:,.0f} - {last_sta:,.0f}"
        )

        display_segment_df = segment_df.copy()
        display_segment_df["segment_index"] = display_segment_df["segment_index"].astype(str)
        display_segment_df["segment_cut_volume_cum"] = display_segment_df["segment_cut_volume_cum"].map(format_num)

        total_row = pd.DataFrame(
            [
                {
                    "segment_index": "TOTAL",
                    "segment_range_m": f"Data Points: {total_data_points:,}",
                    "segment_cut_volume_cum": format_num(total_cut_volume),
                }
            ]
        )
        display_segment_df = pd.concat([display_segment_df, total_row], ignore_index=True)

        def highlight_total_row(row):
            return ["background-color: #1f2937; color: #ffffff; font-weight: 700;" if row["segment_index"] == "TOTAL" else "" for _ in row]

        st.subheader("Segment Summary")
        st.dataframe(
            display_segment_df.style.apply(highlight_total_row, axis=1),
            use_container_width=True,
            hide_index=True,
        )

        st.subheader("Detail Data")
        st.dataframe(
            detail_df.style.format(
                {
                    "sta_m": "{:,.2f}",
                    "cut_volume_cum": "{:,.2f}",
                    "segment_index": "{:,.0f}",
                }
            ),
            use_container_width=True,
            hide_index=True,
        )

        csv_bytes = segment_df.to_csv(index=False).encode("utf-8")
        st.download_button(
            label="Download Segment Summary (CSV)",
            data=csv_bytes,
            file_name="segment_summary.csv",
            mime="text/csv",
        )

        # Persist for other tabs
        st.session_state["tab1_detail_df"] = detail_df.copy()
        st.session_state["tab1_segment_df"] = segment_df.copy()
        st.session_state["tab1_total_cut_volume"] = total_cut_volume

with tab2:
    st.subheader("Dredger Productivity")
    st.caption("Productivity formula: y = 4.7187 * (x^0.8715), y_hour = y * efficiency, y_day = y_hour * workhours")

    col_a, col_b = st.columns(2)
    with col_a:
        workhours = st.number_input("Workhours per day", min_value=0.01, value=24.0, step=1.0, format="%.2f")
    with col_b:
        efficiency = st.number_input("Efficiency (0-1)", min_value=0.0, max_value=1.0, value=0.50, step=0.01, format="%.2f")

    defaults = [
        {"dredger_name": "TSHD2000", "installed_power": 200.0, "hopper_cap": 2000.0},
        {"dredger_name": "TSHD2900", "installed_power": 350.0, "hopper_cap": 2900.0},
        {"dredger_name": "TSHD4000", "installed_power": 550.0, "hopper_cap": 4000.0},
    ]

    selected_rows = []
    for idx, dredger in enumerate(defaults, start=1):
        st.markdown(f"**Dredger {idx}**")
        c1, c2, c3, c4 = st.columns([1, 2, 2, 2])
        with c1:
            is_used = st.checkbox("Use", key=f"use_{idx}", value=True)
        with c2:
            dredger_name = st.text_input("dredger_name", value=dredger["dredger_name"], key=f"name_{idx}")
        with c3:
            installed_power = st.number_input(
                "installed_power",
                min_value=0.0,
                value=dredger["installed_power"],
                step=10.0,
                format="%.2f",
                key=f"power_{idx}",
            )
        with c4:
            hopper_cap = st.number_input(
                "hopper_cap",
                min_value=0.0,
                value=dredger["hopper_cap"],
                step=100.0,
                format="%.2f",
                key=f"hopper_{idx}",
            )

        if is_used:
            base_y = 4.7187 * (installed_power ** 0.8715)
            productivity_hour = base_y * efficiency
            productivity_day = productivity_hour * workhours
            selected_rows.append(
                {
                    "dredger_name": dredger_name,
                    "hopper_cap": hopper_cap,
                    "productivity_hour": productivity_hour,
                    "productivity_day": productivity_day,
                }
            )

    # Persist selected dredger names and productivity inputs for Tab3
    st.session_state["tab2_selected_dredger_names"] = [row["dredger_name"] for row in selected_rows]
    st.session_state["tab2_selected_rows"] = selected_rows

    if selected_rows:
        prod_df = pd.DataFrame(selected_rows)
        st.session_state["tab2_prod_df"] = prod_df.copy()
        total_row = pd.DataFrame(
            [
                {
                    "dredger_name": "All Dredgers",
                    "hopper_cap": prod_df["hopper_cap"].sum(),
                    "productivity_hour": prod_df["productivity_hour"].sum(),
                    "productivity_day": prod_df["productivity_day"].sum(),
                }
            ]
        )
        prod_display_df = pd.concat([prod_df, total_row], ignore_index=True)

        def highlight_all_dredgers(row):
            return ["background-color: #1f2937; color: #ffffff; font-weight: 700;" if row["dredger_name"] == "All Dredgers" else "" for _ in row]

        st.dataframe(
            prod_display_df.style.apply(highlight_all_dredgers, axis=1).format(
                {
                    "hopper_cap": "{:,.2f}",
                    "productivity_hour": "{:,.2f}",
                    "productivity_day": "{:,.2f}",
                }
            ),
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.info("No dredger selected. Tick at least one checkbox to calculate productivity.")

with tab3:
    st.subheader("Work Duration")

    segment_df_src = st.session_state.get("tab1_segment_df")
    detail_df_src = st.session_state.get("tab1_detail_df")
    prod_df_src = st.session_state.get("tab2_prod_df")
    dredger_names = st.session_state.get("tab2_selected_dredger_names", [])

    if segment_df_src is None or detail_df_src is None:
        st.warning("Please run Tab1 calculation first.")
        st.stop()
    if prod_df_src is None or prod_df_src.empty:
        st.warning("Please select at least one dredger in Tab2.")
        st.stop()

    col_1, col_2, col_3 = st.columns(3)
    with col_1:
        sailing_full_speed = st.number_input("sailing_full_speed (knot)", min_value=0.001, value=8.0, step=0.1, format="%.2f")
    with col_2:
        sailing_empty_speed = st.number_input("sailing_empty_speed (knot)", min_value=0.001, value=10.0, step=0.1, format="%.2f")
    with col_3:
        distance_from_initial = st.number_input("distance_from_initial (Nmil)", min_value=0.0, value=5.0, step=0.1, format="%.2f")

    col_4, col_5 = st.columns(2)
    with col_4:
        t_dump = st.number_input("t_dump (hour)", min_value=0.0, value=0.5, step=0.1, format="%.2f")
    with col_5:
        st.write("")
        st.write(f"distance_from_initial (km): **{distance_from_initial * 1.852:,.2f}**")

    st.caption(
        f"sailing_full_speed (km/hr): {sailing_full_speed * 1.852:,.2f} | "
        f"sailing_empty_speed (km/hr): {sailing_empty_speed * 1.852:,.2f}"
    )

    st.markdown("**Select dredger(s) for work duration**")
    selected_duration_names = []
    for name in dredger_names:
        if st.checkbox(name, value=True, key=f"tab3_use_{name}"):
            selected_duration_names.append(name)

    if not selected_duration_names:
        st.info("No dredger selected for Tab3 calculation.")
        st.stop()

    selected_prod = prod_df_src[prod_df_src["dredger_name"].isin(selected_duration_names)].copy()
    total_hopper_cap = float(selected_prod["hopper_cap"].sum())
    total_productivity_hour = float(selected_prod["productivity_hour"].sum())

    if total_hopper_cap <= 0 or total_productivity_hour <= 0:
        st.error("Selected dredger values produce zero hopper capacity or productivity_hour.")
        st.stop()

    t_fill = (total_hopper_cap * efficiency) / total_productivity_hour

    work_df = segment_df_src.copy()
    work_df = work_df.sort_values("segment_index").reset_index(drop=True)

    segment_sta_df = (
        detail_df_src.groupby("segment_index", as_index=False)
        .agg(first_sta_m=("sta_m", "min"), last_sta_m=("sta_m", "max"))
    )
    work_df = work_df.merge(segment_sta_df, on="segment_index", how="left")

    avg_sta_m = (work_df["first_sta_m"] + work_df["last_sta_m"]) / 2.0
    avg_sta_nmil = avg_sta_m * 0.000539957

    work_df["trips"] = (work_df["segment_cut_volume_cum"] / (total_hopper_cap * efficiency)).apply(lambda x: math.ceil(x))
    work_df["dumping_distance"] = distance_from_initial + avg_sta_nmil

    t_sail = work_df["dumping_distance"] / sailing_full_speed
    t_back = work_df["dumping_distance"] / sailing_empty_speed
    work_df["work_duration"] = work_df["trips"] * (t_fill + t_dump + t_sail + t_back)

    display_work_df = work_df[
        ["segment_index", "segment_range_m", "segment_cut_volume_cum", "trips", "dumping_distance", "work_duration"]
    ].copy()

    total_row = pd.DataFrame(
        [
            {
                "segment_index": "TOTAL",
                "segment_range_m": "",
                "segment_cut_volume_cum": display_work_df["segment_cut_volume_cum"].sum(),
                "trips": display_work_df["trips"].sum(),
                "dumping_distance": None,
                "work_duration": display_work_df["work_duration"].sum(),
            }
        ]
    )
    display_work_df["segment_index"] = display_work_df["segment_index"].astype(str)
    display_work_df = pd.concat([display_work_df, total_row], ignore_index=True)

    def highlight_total_row_tab3(row):
        return ["background-color: #1f2937; color: #ffffff; font-weight: 700;" if row["segment_index"] == "TOTAL" else "" for _ in row]

    st.dataframe(
        display_work_df.style.apply(highlight_total_row_tab3, axis=1).format(
            {
                "segment_cut_volume_cum": "{:,.2f}",
                "trips": "{:,.0f}",
                "dumping_distance": "{:,.2f}",
                "work_duration": "{:,.2f}",
            }
        ),
        use_container_width=True,
        hide_index=True,
    )

    total_work_duration_hours = float(work_df["work_duration"].sum())
    total_work_duration_days = math.ceil(total_work_duration_hours / 24.0)
    total_work_duration_months = math.ceil(total_work_duration_hours / 24.0 / 30.0)
    st.session_state["tab3_total_work_duration_hours"] = total_work_duration_hours
    st.session_state["tab3_total_work_duration_days"] = total_work_duration_days
    st.session_state["tab3_selected_duration_names"] = selected_duration_names
    st.session_state["tab3_sailing_empty_speed"] = sailing_empty_speed

    st.markdown("**Work Duration Summary**")
    summary_df = pd.DataFrame(
        [
            {"metric": "work_duration (hours)", "value": f"{total_work_duration_hours:,.2f}"},
            {"metric": "in days", "value": f"{total_work_duration_days:,.0f}"},
            {"metric": "in months", "value": f"{total_work_duration_months:,.0f}"},
        ]
    )
    st.dataframe(summary_df, use_container_width=True, hide_index=True)

with tab4:
    st.subheader("Cost Estimation")

    total_work_days = st.session_state.get("tab3_total_work_duration_days")
    selected_duration_names = st.session_state.get("tab3_selected_duration_names", [])
    default_mob_speed = float(st.session_state.get("tab3_sailing_empty_speed", 10.0))
    segment_df_src = st.session_state.get("tab1_segment_df")

    if segment_df_src is None:
        st.warning("Please run Tab1 calculation first.")
        st.stop()
    if total_work_days is None or not selected_duration_names:
        st.warning("Please complete Tab3 calculation first.")
        st.stop()

    total_segment_cut_volume = float(segment_df_src["segment_cut_volume_cum"].sum())

    st.markdown("**Mobilization Cost**")
    c1, c2 = st.columns(2)
    with c1:
        mob_distance = st.number_input("mob_distance (Nmil)", min_value=0.0, value=100.0, step=1.0, format="%.2f")
    with c2:
        mob_sailing_speed = st.number_input(
            "mob_sailing_speed (knot)",
            min_value=0.001,
            value=default_mob_speed,
            step=0.1,
            format="%.2f",
        )

    mob_duration_hours = math.ceil(mob_distance / mob_sailing_speed)
    mob_duration_days = math.ceil(mob_duration_hours / 24.0)
    mob_rows = []
    for name in selected_duration_names:
        mob_cost_per_nmil = st.number_input(
            f"{name} mob_cost (per Nmil)",
            min_value=0.0,
            value=1000.0,
            step=100.0,
            format="%.2f",
            key=f"tab4_mob_cost_{name}",
        )
        mob_rows.append({"dredger_name": name, "mob_cost_per_nmil": mob_cost_per_nmil})

    mob_df = pd.DataFrame(mob_rows)
    total_mob_cost = float((mob_df["mob_cost_per_nmil"] * mob_distance).sum()) if not mob_df.empty else 0.0
    total_demob_cost = total_mob_cost

    st.markdown("**Operational Cost**")
    op_rows = []
    for name in selected_duration_names:
        op_cost_day = st.number_input(
            f"{name} op_cost (per day)",
            min_value=0.0,
            value=10000.0,
            step=500.0,
            format="%.2f",
            key=f"tab4_op_cost_{name}",
        )
        op_rows.append({"dredger_name": name, "op_cost_day": op_cost_day})

    op_df = pd.DataFrame(op_rows)
    total_op_cost = float((op_df["op_cost_day"] * total_work_days).sum()) if not op_df.empty else 0.0
    total_net_unit_cost = (total_op_cost / total_segment_cut_volume) if total_segment_cut_volume > 0 else 0.0

    st.markdown("**Final Summary**")
    final_summary_df = pd.DataFrame(
        [
            {"cost_item": "Mobilization Cost", "amount": total_mob_cost},
            {"cost_item": "Operational Cost", "amount": total_op_cost},
            {"cost_item": "De-mobilization Cost", "amount": total_demob_cost},
            {"cost_item": "TOTAL", "amount": total_mob_cost + total_op_cost + total_demob_cost},
        ]
    )

    def highlight_total_cost_row(row):
        return ["background-color: #1f2937; color: #ffffff; font-weight: 700;" if row["cost_item"] == "TOTAL" else "" for _ in row]

    st.dataframe(
        final_summary_df.style.apply(highlight_total_cost_row, axis=1).format({"amount": "{:,.2f}"}),
        use_container_width=True,
        hide_index=True,
    )
    total_work_hours = float(st.session_state.get("tab3_total_work_duration_hours", 0.0))
    total_work_days_recap = int(math.ceil(total_work_hours / 24.0))
    total_work_months_recap = int(math.ceil(total_work_hours / 24.0 / 30.0))

    st.markdown("### Recap")
    st.markdown(
        f"<p style='font-size:1.25rem; font-weight:700;'>"
        f"total_net_unit_cost: {total_net_unit_cost:,.2f} per cu.m"
        f"</p>",
        unsafe_allow_html=True,
    )
    st.markdown(
        f"<p style='font-size:1.25rem; font-weight:700;'>"
        f"operational duration = {total_work_hours:,.2f} hours / {total_work_days_recap:,.0f} days / {total_work_months_recap:,.0f} month"
        f"</p>",
        unsafe_allow_html=True,
    )
    st.markdown(
        f"<p style='font-size:1.25rem; font-weight:700;'>"
        f"mobilization duration = {mob_duration_hours:,.0f} hours / {mob_duration_days:,.0f} days"
        f"</p>",
        unsafe_allow_html=True,
    )
