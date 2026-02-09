import streamlit as st
import numpy as np
import pandas as pd
import plotly.express as px
from astroquery.gaia import Gaia
from sklearn.cluster import DBSCAN
from datetime import datetime

# -------------------------------------------------
# Page configuration
# -------------------------------------------------
st.set_page_config(
    page_title="Color–Magnitude Diagram of Star Clusters",
    layout="wide"
)

st.title("Color–Magnitude Diagram of Star Clusters")
st.markdown(
    "Gaia DR3 based CMD analysis with cluster membership cleaning "
    "and extinction correction."
)

# -------------------------------------------------
# Cluster definitions (UNCHANGED)
# -------------------------------------------------
CLUSTERS = {
    "Pleiades": {
        "ra_min": 55.0, "ra_max": 57.0,
        "dec_min": 23.0, "dec_max": 25.0,
        "parallax_min": 6.5
    },
    "Hyades": {
        "ra_min": 60.0, "ra_max": 75.0,
        "dec_min": 10.0, "dec_max": 25.0,
        "parallax_min": 15.0
    },
    "M67": {
        "ra_min": 130.0, "ra_max": 133.0,
        "dec_min": 10.0, "dec_max": 13.0,
        "parallax_min": 0.8
    },
    "NGC 188": {
        "ra_min": 11.0, "ra_max": 13.0,
        "dec_min": 84.5, "dec_max": 86.0,
        "parallax_min": 0.6
    },
    "NGC 2420": {
        "ra_min": 114.0, "ra_max": 116.0,
        "dec_min": 20.5, "dec_max": 22.0,
        "parallax_min": 0.5
    },
    "NGC 6791": {
        "ra_min": 289.0, "ra_max": 291.0,
        "dec_min": 36.0, "dec_max": 38.0,
        "parallax_min": 0.25
    }
}

# -------------------------------------------------
# Sidebar controls
# -------------------------------------------------
st.sidebar.header("Controls")

cluster_name = st.sidebar.selectbox(
    "Primary cluster",
    list(CLUSTERS.keys())
)

compare_mode = st.sidebar.checkbox("Enable cluster comparison")

if compare_mode:
    cluster_name_2 = st.sidebar.selectbox(
        "Secondary cluster",
        [c for c in CLUSTERS if c != cluster_name]
    )

mag_limit = st.sidebar.slider(
    "Apparent G magnitude limit",
    10.0, 20.0, 18.0
)

ebv = st.sidebar.slider(
    "E(B−V) reddening",
    0.0, 0.5, 0.04, 0.01
)

refresh = st.sidebar.button("Refresh Gaia data")

# -------------------------------------------------
# Gaia query and processing
# -------------------------------------------------
@st.cache_data(ttl=3600)
def fetch_gaia_data(cluster, mag_limit):
    p = CLUSTERS[cluster]

    query = f"""
    SELECT
        ra, dec,
        phot_g_mean_mag,
        bp_rp,
        parallax,
        pmra,
        pmdec
    FROM gaiadr3.gaia_source
    WHERE
        ra BETWEEN {p['ra_min']} AND {p['ra_max']}
        AND dec BETWEEN {p['dec_min']} AND {p['dec_max']}
        AND parallax > {p['parallax_min']}
        AND phot_g_mean_mag < {mag_limit}
        AND bp_rp IS NOT NULL
    """

    job = Gaia.launch_job_async(query)
    df = job.get_results().to_pandas()

    df["distance_pc"] = 1000.0 / df["parallax"]
    df["abs_mag"] = (
        df["phot_g_mean_mag"]
        - 5 * np.log10(df["distance_pc"] / 10)
    )

    return df

def clean_members(df):
    X = df[["pmra", "pmdec", "parallax"]].values
    labels = DBSCAN(eps=1.5, min_samples=10).fit_predict(X)
    df["label"] = labels
    main_label = df["label"].value_counts().idxmax()
    return df[df["label"] == main_label]

def apply_extinction(df, ebv):
    A_G = 2.742 * ebv
    E_BP_RP = 1.289 * ebv
    df["bp_rp_corr"] = df["bp_rp"] - E_BP_RP
    df["abs_mag_corr"] = df["abs_mag"] - A_G
    return df

def find_turnoff(df):
    ms = df.sort_values("bp_rp_corr")
    grad = np.gradient(ms["abs_mag_corr"])
    return ms.iloc[np.argmax(grad)]

# -------------------------------------------------
# Load data
# -------------------------------------------------
if refresh:
    st.cache_data.clear()

with st.spinner("Querying Gaia archive"):
    df1 = clean_members(fetch_gaia_data(cluster_name, mag_limit))
    df1 = apply_extinction(df1, ebv)

if compare_mode:
    df2 = clean_members(fetch_gaia_data(cluster_name_2, mag_limit))
    df2 = apply_extinction(df2, ebv)

# -------------------------------------------------
# Plot CMD
# -------------------------------------------------
fig = px.scatter(
    df1,
    x="bp_rp_corr",
    y="abs_mag_corr",
    color="bp_rp_corr",
    color_continuous_scale="Turbo",
    labels={
        "bp_rp_corr": "BP − RP (corrected)",
        "abs_mag_corr": "Absolute G magnitude"
    },
    title=f"Color–Magnitude Diagram: {cluster_name}",
    height=700
)

if compare_mode:
    fig.add_scatter(
        x=df2["bp_rp_corr"],
        y=df2["abs_mag_corr"],
        mode="markers",
        marker=dict(size=4, symbol="circle-open"),
        name=cluster_name_2
    )

fig.update_yaxes(autorange="reversed")

# Spectral class regions
spectral_bands = [
    ("O", -0.5, -0.3),
    ("B", -0.3, 0.0),
    ("A", 0.0, 0.3),
    ("F", 0.3, 0.6),
    ("G", 0.6, 0.9),
    ("K", 0.9, 1.5),
    ("M", 1.5, 3.0)
]

for spec, x0, x1 in spectral_bands:
    fig.add_vrect(
        x0=x0,
        x1=x1,
        fillcolor="gray",
        opacity=0.07,
        annotation_text=spec,
        annotation_position="top"
    )

# Turn-off point
to = find_turnoff(df1)
fig.add_scatter(
    x=[to["bp_rp_corr"]],
    y=[to["abs_mag_corr"]],
    mode="markers",
    marker=dict(size=12, symbol="x"),
    name="Main-sequence turn-off"
)

st.plotly_chart(fig, use_container_width=True)

# -------------------------------------------------
# Metadata and downloads
# -------------------------------------------------
st.sidebar.markdown("### Data status")
st.sidebar.write("Gaia DR3")
st.sidebar.write(f"Stars used: {len(df1)}")
st.sidebar.write(f"Last query: {datetime.utcnow()} UTC")

st.download_button(
    "Download cleaned catalog",
    df1.to_csv(index=False),
    file_name=f"{cluster_name}_members.csv"
)
