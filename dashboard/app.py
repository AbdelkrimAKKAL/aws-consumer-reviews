"""Dashboard Streamlit : résultats des avis consommateurs (Membre 4).

Lancement : streamlit run app.py
"""
from datetime import datetime

import altair as alt
import pandas as pd
import streamlit as st
from dotenv import load_dotenv

import data

load_dotenv()

# Durée du cache : une nouvelle collecte apparaît au plus tard après ce délai.
CACHE_SECONDS = 30
COLUMNS = {
    "product": "Produit",
    "rating": "Note",
    "title": "Titre",
    "text": "Avis",
    "date": "Date",
    "source": "Source",
    "url": "Lien",
}


@st.cache_data(ttl=CACHE_SECONDS, show_spinner="Lecture des résultats…")
def load(name: str):
    return data.read_json(name)


def fr(value: float, decimals: int) -> str:
    return f"{value:.{decimals}f}".replace(".", ",")


def format_date(value) -> str:
    try:
        return datetime.fromisoformat(value).strftime("%d/%m/%Y à %H:%M UTC")
    except (TypeError, ValueError):
        return "inconnue"


def show_indicators(summary: dict) -> None:
    average = summary.get("average_rating")
    satisfied = data.satisfaction(summary)
    total, mean, share = st.columns(3)
    total.metric("Avis uniques", summary.get("total_unique_reviews", 0), border=True)
    mean.metric(
        "Note moyenne",
        "Aucune note" if average is None else f"{fr(average, 2)} / 5",
        border=True,
    )
    share.metric(
        "Satisfaction",
        "Aucune note" if satisfied is None else f"{fr(satisfied, 0)} %",
        help="Part des avis notés 4 ou 5 parmi les avis notés.",
        border=True,
    )


def show_distribution(summary: dict) -> None:
    st.subheader("Répartition des notes")
    counts = data.distribution(summary)
    if not any(counts.values()):
        st.info("Aucun avis noté pour le moment.")
        return
    frame = pd.DataFrame({"Note": list(counts), "Avis": list(counts.values())})
    base = alt.Chart(frame).encode(
        x=alt.X("Note:O", title="Note sur 5", axis=alt.Axis(labelAngle=0)),
        y=alt.Y("Avis:Q", title="Nombre d'avis", axis=alt.Axis(tickMinStep=1, format="d")),
        tooltip=["Note", "Avis"],
    )
    bars = base.mark_bar(
        color="#257de0", size=48, cornerRadiusTopLeft=4, cornerRadiusTopRight=4
    )
    labels = base.mark_text(dy=-8, color="#808080").encode(text="Avis:Q")
    st.altair_chart((bars + labels).properties(height=300), width="stretch")
    unrated = summary.get("reviews_without_rating") or 0
    if unrated:
        st.caption(f"{unrated} avis sans note, exclus du graphique et de la moyenne.")


def show_reviews() -> None:
    st.subheader("Avis")
    try:
        reviews = load(data.REVIEWS)
    except (data.NoData, data.DataError) as exc:
        st.warning(f"La liste des avis n'a pas pu être lue ({exc}).")
        return
    frame = pd.DataFrame(reviews).reindex(columns=list(COLUMNS))
    frame["rating"] = frame["rating"].astype("Int64")

    left, right = st.columns([2, 1])
    search = left.text_input("Rechercher", placeholder="Produit, titre ou mot de l'avis")
    rating = right.selectbox(
        "Note", [None, 5, 4, 3, 2, 1], format_func=lambda n: "Toutes" if n is None else f"{n} / 5"
    )
    if search:
        content = frame[["product", "title", "text"]].fillna("").agg(" ".join, axis=1)
        frame = frame[content.str.contains(search, case=False, regex=False)]
    if rating is not None:
        frame = frame[frame["rating"].eq(rating).fillna(False).astype(bool)]

    st.caption(f"{len(frame)} avis affichés")
    st.dataframe(
        frame.rename(columns=COLUMNS),
        hide_index=True,
        width="stretch",
        column_config={"Lien": st.column_config.LinkColumn(display_text="Ouvrir")},
    )


def main() -> None:
    st.set_page_config(page_title="Avis consommateurs", page_icon="⭐", layout="wide")
    title, button = st.columns([5, 1], vertical_alignment="bottom")
    title.title("Avis consommateurs")
    if button.button("Rafraîchir", width="stretch"):
        st.cache_data.clear()

    try:
        summary = load(data.SUMMARY)
    except data.NoData as exc:
        st.info("Aucune donnée pour le moment : lancez une collecte, puis rafraîchissez.")
        st.caption(
            "Si une collecte a déjà été traitée, vérifiez que le rôle a le droit "
            f"de lire processed/. Détail : {exc}"
        )
        return
    except data.DataError as exc:
        st.error(f"Impossible de lire les résultats : {exc}")
        return

    st.caption(
        f"Dernière mise à jour : {format_date(summary.get('last_updated'))} · "
        f"dernier fichier traité : {summary.get('last_processed_file') or 'inconnu'}"
    )
    show_indicators(summary)
    show_distribution(summary)
    show_reviews()


main()
