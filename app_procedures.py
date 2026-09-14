# ============================================================
# Éditeur de procédures — v2
# ------------------------------------------------------------
# Nouveautés :
#   - Chargement inframaths.csv (IMs avec coûts m/v/p)
#   - Calcul de coût nominal par procédure (et par étape)
#   - Calcul de coût ajusté au profil élève
#   - Édition et suppression de procédures existantes
#   - Export LaTeX avec colonnes de coût
#   - Génération automatique d'un template profils.csv
# ============================================================

import streamlit as st
import pandas as pd
from datetime import datetime
from pathlib import Path
import shutil
import unicodedata

st.set_page_config(page_title="Éditeur de procédures", layout="wide")

# ============================================================
# CONSTANTES
# ============================================================
DIM_LABELS = {"m": "Manipulation", "v": "Perception", "p": "Planification"}


# ============================================================
# FONCTIONS UTILITAIRES — I/O
# ============================================================

def ensure_backup_dir():
    Path("backup").mkdir(exist_ok=True)

def backup_file(path: str) -> Path:
    ensure_backup_dir()
    ts = datetime.now().strftime("%Y%m%d-%H%M%S")
    dst = Path("backup") / f"{Path(path).stem}_{ts}.csv"
    shutil.copy2(path, dst)
    return dst

def read_csv_auto(path: str) -> pd.DataFrame:
    """Lit un CSV avec détection automatique de l'encodage et du séparateur."""
    for enc in ["utf-8-sig", "utf-8", "latin-1", "cp1252"]:
        try:
            return pd.read_csv(path, encoding=enc, sep=None, engine="python")
        except Exception:
            continue
    raise ValueError(f"Impossible de lire {path}")

def normalize_col(c: str) -> str:
    """Nettoie un nom de colonne : sans accents, minuscule, underscores."""
    clean = (unicodedata.normalize("NFKD", str(c))
             .encode("ascii", errors="ignore").decode())
    return clean.strip().lower().replace(" ", "_").replace("-", "_")


# ============================================================
# CHARGEMENT — INFRAMATHS
# ============================================================

def load_inframaths(path: str) -> pd.DataFrame:
    """
    Charge le fichier DEME.
    Retourne un DataFrame indexé par la clef DEME (deme_clic_simple, ...)
    avec colonnes :
    - numero  : numéro d'affichage (pour δ₁, δ₂, ...)
    - label   : action observable
    - m, v, p : coûts (manipulation, perception visuelle, planification)

    La liaison avec les opérateurs et contrôles se fait par la clef
    (nom de colonne), robuste aux changements d'ordre.
    """
    df = read_csv_auto(path)
    col_map = {}
    for c in df.columns:
        nc = normalize_col(c)
        if nc == "clef" or nc == "cle":
            col_map[c] = "clef"
        elif "numero" in nc or "code" in nc:
            col_map[c] = "numero"
        elif "manipulation" in nc:
            col_map[c] = "m"
        elif "perception" in nc:
            col_map[c] = "v"
        elif "planif" in nc:
            col_map[c] = "p"
        elif "action" in nc or "observable" in nc:
            col_map[c] = "label"
        else:
            col_map[c] = nc
    df = df.rename(columns=col_map)

    # Filtrer les lignes vides : garder celles où 'clef' est renseignée
    df = df[df["clef"].notna()].copy()
    df["clef"] = df["clef"].astype(str).str.strip()
    df = df.set_index("clef")

    if "numero" in df.columns:
        df["numero"] = pd.to_numeric(df["numero"], errors="coerce")
    for dim in ["m", "v", "p"]:
        df[dim] = pd.to_numeric(df[dim], errors="coerce").fillna(0)
    return df


def deme_display(code: str, im_df: pd.DataFrame) -> str:
    """Étiquette d'affichage d'un DEME pour l'interface : δ1, δ2, ... (Unicode)."""
    if im_df is not None and code in im_df.index and "numero" in im_df.columns:
        num = im_df.loc[code, "numero"]
        if pd.notna(num):
            return f"δ{int(num)}"
    return str(code)

def deme_latex(code: str, im_df: pd.DataFrame) -> str:
    """Étiquette LaTeX d'un DEME : \\delta_{1}, \\delta_{2}, ..."""
    if im_df is not None and code in im_df.index and "numero" in im_df.columns:
        num = im_df.loc[code, "numero"]
        if pd.notna(num):
            return f"\\delta_{{{int(num)}}}"
    return str(code)


# ============================================================
# CHARGEMENT — OPÉRATEURS & CONTRÔLES
# ============================================================

def _get_im_col_map(df: pd.DataFrame, im_codes: list) -> dict:
    """
    Retourne {clef_deme: nom_colonne_df} pour les colonnes DEME présentes.
    La liaison se fait par correspondance exacte de la clef (nom de colonne),
    robuste à l'ordre. im_codes est la liste des clefs DEME (index de DEME.csv).
    """
    cols = {c.strip(): c for c in df.columns}
    return {code: cols[code] for code in im_codes if code in cols}

def load_operateurs(path: str, im_codes: list) -> pd.DataFrame:
    """
    Charge operateurs.csv.
    Retourne DataFrame indexé par clef avec :
    - numero (colonne Unnamed:1), categorie (colonne Unnamed:0, fill-forward)
    - nom, finalite, scheme, detail
    - im_{code} pour chaque IM (nombre de mobilisations)
    """
    df = read_csv_auto(path)
    df.columns = [c.strip() for c in df.columns]

    clef_col = next((c for c in df.columns if c.lower().strip() == "clef"), None)
    nom_col  = next((c for c in df.columns if c.lower().strip() == "nom"),  None)

    # Colonnes non nommées : Unnamed:0 = catégorie, Unnamed:1 = numéro
    unnamed = [c for c in df.columns if "unnamed" in c.lower()]
    cat_col = unnamed[0] if len(unnamed) >= 1 else None
    num_col = unnamed[1] if len(unnamed) >= 2 else None

    # Propager la catégorie AVANT filtrage (fill-forward sur df complet)
    df["_categorie"] = df[cat_col].ffill() if cat_col else ""
    df["_numero"]    = df[num_col] if num_col else ""

    # Filtrer les lignes sans clef sur le df complet (garde l'alignement)
    df = df[df[clef_col].notna()].copy()

    result = df[[clef_col, nom_col, "_categorie", "_numero"]].copy()
    result.columns = ["clef", "nom", "categorie", "numero"]

    for alias, candidates in [
        ("finalite", ["Finalité immédiate", "Finalite immediate", "finalite_immediate"]),
        ("scheme",   ["Schème", "Scheme", "schème"]),
        ("detail",   ["détail", "detail", "Détail"]),
    ]:
        col = next((c for c in candidates if c in df.columns), None)
        if col:
            result[alias] = df[col].values

    im_col_map = _get_im_col_map(df, im_codes)
    for im_code, col in im_col_map.items():
        result[f"im_{im_code}"] = pd.to_numeric(df[col], errors="coerce").fillna(0)

    return result.set_index("clef")

def load_controles(path: str, im_codes: list) -> pd.DataFrame:
    """
    Charge controles.csv.
    Retourne DataFrame indexé par Clef avec :
    - categorie (fill-forward depuis la colonne groupement)
    - nom, assertion1, assertion2
    - im_{code} pour chaque IM
    """
    df = read_csv_auto(path)
    df.columns = [c.strip() for c in df.columns]

    clef_col = next((c for c in df.columns if c.lower().strip() in ["clef", "clé"]), None)
    nom_col  = next((c for c in df.columns if c.lower().strip() == "nom"), None)

    # Colonne catégorie : colonne "Unnamed" qui contient des valeurs en majuscules
    cat_col = None
    for c in df.columns:
        if "unnamed" in c.lower():
            vals = df[c].dropna().astype(str)
            if len(vals) > 0 and vals.str.isupper().any():
                cat_col = c
                break

    # Colonne numéro : l'autre colonne "Unnamed" (pas celle des catégories)
    num_col = None
    for c in df.columns:
        if "unnamed" in c.lower() and c != cat_col:
            num_col = c
            break

    # Propager la catégorie AVANT de filtrer (fill-forward sur le df complet)
    if cat_col:
        df["_categorie"] = df[cat_col].ffill()
    else:
        df["_categorie"] = ""
    df["_numero"] = df[num_col] if num_col else ""

    # Filtrer les lignes sans clef, sur le df complet pour garder l'alignement
    df = df[df[clef_col].notna()].copy()

    result = df[[clef_col, nom_col, "_categorie", "_numero"]].copy()
    result.columns = ["clef", "nom", "categorie", "numero"]

    for alias, candidates in [
        ("assertion1", ["Assertion 1", "Assertion1", "assertion_1"]),
        ("assertion2", ["Assertion 2", "Assertion2", "assertion_2"]),
    ]:
        col = next((c for c in candidates if c in df.columns), None)
        if col:
            result[alias] = df[col].values

    im_col_map = _get_im_col_map(df, im_codes)
    for im_code, col in im_col_map.items():
        result[f"im_{im_code}"] = pd.to_numeric(df[col], errors="coerce").fillna(0)

    return result.set_index("clef")


# ============================================================
# CHARGEMENT — PROCÉDURES
# ============================================================

def _fmt_count(x) -> object:
    """Formate un compte : entier si valeur entière (3.0 → 3), sinon flottant."""
    try:
        f = float(x)
    except (ValueError, TypeError):
        return 0
    return int(f) if f == int(f) else f

def _clean_text(x) -> str:
    """Renvoie '' pour NaN/None, sinon la chaîne."""
    s = str(x) if x is not None else ""
    return "" if s.strip().lower() in ("nan", "none") else s

def load_procedures_dict(csv_path: str, list_sep: str = "|") -> dict:
    """
    Charge procedures.csv.
    En plus de clef/nom/description/deroulement, lit les colonnes de comptes
    DEME (préfixe 'deme_') si présentes, et les stocke sous 'deme_counts'.
    Rétrocompatible : si ces colonnes sont absentes (ancien format),
    'deme_counts' est vide et le coût sera calculé depuis le déroulement.
    """
    if not Path(csv_path).exists():
        return {}
    df = read_csv_auto(csv_path)
    df.columns = [c.strip() for c in df.columns]
    df["deroulement"] = (df["deroulement"].fillna("").astype(str)
                         .apply(lambda x: [t.strip() for t in x.split(list_sep) if t.strip()]))
    deme_cols = [c for c in df.columns if c.startswith("deme_")]

    result = {}
    for _, r in df.iterrows():
        counts = {}
        for c in deme_cols:
            val = pd.to_numeric(r[c], errors="coerce")
            counts[c] = 0.0 if pd.isna(val) else float(val)
        result[r["clef"]] = {
            "nom":          _clean_text(r.get("nom", "")),
            "description":  _clean_text(r.get("description", "")),
            "deroulement":  r["deroulement"],
            "deme_counts":  counts,
        }
    return result

def save_procedures_csv(d: dict, csv_path: str, list_sep: str = "|",
                        ops_df: pd.DataFrame = None, ctrl_df: pd.DataFrame = None,
                        im_df: pd.DataFrame = None):
    """
    Sauvegarde procedures.csv.
    Colonnes : clef, nom, description, deroulement, puis une colonne par DEME
    (comptes agrégés sur le déroulement), à la manière des contrôles.
    Les comptes sont recalculés depuis le déroulement quand ops/ctrl/im sont
    fournis (cas normal dans l'app), garantissant leur cohérence à la sauvegarde.
    Ils sont aussi réinjectés dans le dictionnaire en mémoire (deme_counts).
    """
    deme_codes = list(im_df.index) if im_df is not None else []

    rows = []
    for k, v in d.items():
        der = v.get("deroulement", [])
        if im_df is not None:
            counts = aggregate_deme_counts(der, ops_df, ctrl_df, im_df)
            v["deme_counts"] = dict(counts)          # cache en mémoire
        else:
            counts = v.get("deme_counts", {})
        row = {"clef": k,
               "nom": v.get("nom", ""),
               "description": v.get("description", ""),
               "deroulement": list_sep.join(der)}
        for code in deme_codes:
            row[code] = _fmt_count(counts.get(code, 0))
        rows.append(row)

    cols = ["clef", "nom", "description", "deroulement"] + deme_codes
    pd.DataFrame(rows, columns=cols).to_csv(csv_path, index=False, encoding="utf-8")


# ============================================================
# CHARGEMENT / GÉNÉRATION — PROFILS ÉLÈVES
# ============================================================

def create_profil_template(im_df: pd.DataFrame, path: str = "profils.csv"):
    """
    Génère un profil neutre en format large (une ligne par profil).
    Colonnes : clef_profil, nom_profil, mult_m, mult_v, mult_p,
    puis un multiplicateur par DEME nommé mult_<clef_deme>.
    """
    im_codes = im_df.index.tolist()
    row = {"clef_profil": "profil_neutre", "nom_profil": "Profil neutre (référence)",
           "mult_m": 1.0, "mult_v": 1.0, "mult_p": 1.0}
    for im in im_codes:
        row[f"mult_{im}"] = 1.0
    cols = ["clef_profil", "nom_profil", "mult_m", "mult_v", "mult_p"] + [f"mult_{im}" for im in im_codes]
    pd.DataFrame([row], columns=cols).to_csv(path, index=False, encoding="utf-8")
    return path

def load_profils(path: str) -> pd.DataFrame:
    """
    Charge profils.csv (format large).
    Index = clef_profil. Colonnes : nom_profil, mult_m, mult_v, mult_p,
    et mult_<clef_deme> pour chaque DEME.
    """
    df = read_csv_auto(path)
    df.columns = [c.strip() for c in df.columns]
    return df.set_index("clef_profil")


# ============================================================
# CALCUL DES COÛTS
# ============================================================

def _im_cols_in(row: pd.Series, im_df: pd.DataFrame) -> list:
    """Retourne les codes DEME ayant une mobilisation > 0 dans une ligne."""
    return [
        code for code in im_df.index
        if f"im_{code}" in row.index and float(row[f"im_{code}"]) > 0
    ]

def aggregate_deme_counts(
    deroulement: list,
    ops_df: pd.DataFrame,
    ctrl_df: pd.DataFrame,
    im_df: pd.DataFrame,
) -> dict:
    """
    Somme les occurrences de chaque DEME sur toutes les étapes du déroulement.
    Retourne {clef_deme: nombre total d'occurrences}.
    C'est la représentation « à la manière des contrôles » : une procédure
    est résumée par son profil de mobilisation DEME.
    """
    totals = {code: 0.0 for code in im_df.index}
    for step in deroulement:
        row = None
        if ops_df is not None and step in ops_df.index:
            row = ops_df.loc[step]
        elif ctrl_df is not None and step in ctrl_df.index:
            row = ctrl_df.loc[step]
        if row is None:
            continue
        for code in im_df.index:
            col = f"im_{code}"
            if col in row.index:
                totals[code] += float(row[col])
    return totals

def cost_from_counts(counts: dict, im_df: pd.DataFrame, profil_row: pd.Series = None) -> dict:
    """
    Coût (m, v, p) à partir de comptes DEME déjà agrégés.
    Nominal si profil_row est None, sinon ajusté au profil :
      coût_dim = mult_dim × Σ_DEME ( count × coût_nominal_DEME_dim × mult_DEME )
    """
    total = {"m": 0.0, "v": 0.0, "p": 0.0}
    for code, cnt in counts.items():
        cnt = float(cnt)
        if cnt <= 0 or code not in im_df.index:
            continue
        mult_im = float(profil_row.get(f"mult_{code}", 1.0)) if profil_row is not None else 1.0
        for dim in ["m", "v", "p"]:
            total[dim] += cnt * float(im_df.loc[code, dim]) * mult_im
    if profil_row is not None:
        for dim in ["m", "v", "p"]:
            total[dim] *= float(profil_row.get(f"mult_{dim}", 1.0))
    return total

def calc_nominal_cost(
    deroulement: list,
    ops_df: pd.DataFrame,
    ctrl_df: pd.DataFrame,
    im_df: pd.DataFrame,
) -> dict:
    """Coût nominal (m, v, p) d'un déroulement — calcul direct depuis les étapes."""
    return cost_from_counts(aggregate_deme_counts(deroulement, ops_df, ctrl_df, im_df), im_df)

def calc_profil_cost(
    deroulement: list,
    ops_df: pd.DataFrame,
    ctrl_df: pd.DataFrame,
    im_df: pd.DataFrame,
    profil_row: pd.Series,
) -> dict:
    """Coût ajusté au profil d'un déroulement — calcul direct depuis les étapes."""
    return cost_from_counts(
        aggregate_deme_counts(deroulement, ops_df, ctrl_df, im_df), im_df, profil_row
    )

def procedure_cost(
    proc: dict,
    ops_df: pd.DataFrame,
    ctrl_df: pd.DataFrame,
    im_df: pd.DataFrame,
    profil_row: pd.Series = None,
) -> dict:
    """
    Coût d'une procédure enregistrée.
    Utilise en priorité les comptes DEME stockés (deme_counts) — pas de
    recalcul par parcours du déroulement. Repli sur le calcul direct si les
    comptes stockés sont absents (ancien format de procedures.csv).
    """
    counts = proc.get("deme_counts")
    if counts:
        return cost_from_counts(counts, im_df, profil_row)
    der = proc.get("deroulement", [])
    return cost_from_counts(aggregate_deme_counts(der, ops_df, ctrl_df, im_df), im_df, profil_row)


# ============================================================
# INTERFACE — BOUTONS EN GRILLE
# ============================================================

def short_label(code: str) -> str:
    """
    Libellé court pour les boutons : retire les préfixes techniques
    (op_, cont_, proc_) qui consomment la place sans distinguer les éléments.
    La clef réelle, elle, reste inchangée (c'est elle qui lie les fichiers).
    """
    s = str(code)
    for prefix in ("op_", "cont_", "proc_"):
        if s.startswith(prefix):
            return s[len(prefix):]
    return s

def button_grid(labels: dict, prefix: str, ncols: int):
    """
    Grille de boutons : chaque clic ajoute la clef au déroulement courant.
    Le bouton porte la clef abrégée ; le nom complet apparaît en infobulle.
    """
    cols = st.columns(ncols)
    for i, (code, label) in enumerate(labels.items()):
        with cols[i % ncols]:
            if st.button(short_label(code), key=f"{prefix}_{code}", help=str(label)):
                st.session_state.current_proc["deroulement"].append(code)
                st.rerun()

def button_grid_grouped(df: pd.DataFrame, prefix: str, ncols: int, show_cat: bool = True):
    """
    Grille de boutons en flux continu.
    Le changement de catégorie insère une simple case colorée non cliquable,
    qui occupe un emplacement comme un bouton et n'interrompt pas le flux :
    la liste reste aussi compacte que possible.
    df doit avoir une colonne 'nom' et 'categorie', indexé par clef.
    """
    if df is None or df.empty:
        st.caption("Aucun élément chargé.")
        return

    has_cat = (
        show_cat
        and "categorie" in df.columns
        and df["categorie"].fillna("").astype(str).str.strip().any()
    )

    # Construire la séquence des cases : ("sep", texte) ou ("btn", clef, nom)
    items = []
    current_cat = None
    for code, row in df.iterrows():
        if has_cat:
            cat = str(row.get("categorie", "") or "").strip() or "(sans catégorie)"
            if cat != current_cat:
                current_cat = cat
                items.append(("sep", cat, ""))
        items.append(("btn", code, str(row["nom"])))

    # Placement séquentiel : une nouvelle ligne de colonnes tous les ncols
    cols = None
    for i, item in enumerate(items):
        if i % ncols == 0:
            cols = st.columns(ncols)
        with cols[i % ncols]:
            if item[0] == "sep":
                st.markdown(
                    f"<div class='cat-sep' title='{item[1]}'>{item[1]}</div>",
                    unsafe_allow_html=True,
                )
            else:
                code, nom = item[1], item[2]
                if st.button(short_label(code), key=f"{prefix}_{code}", help=nom):
                    st.session_state.current_proc["deroulement"].append(code)
                    st.rerun()


# ============================================================
# EXPORT LATEX
# ============================================================

def escape_latex(text) -> str:
    if not isinstance(text, str):
        return ""
    for src, dst in [("&","\\&"),("_","\\_"),("%","\\%"),
                     ("#","\\#"),("{","\\{"),("}","\\}")]:
        text = text.replace(src, dst)
    return text

def fmt_numero(v) -> str:
    """Formate un numéro CSV : 4.0 → '4', '11bis' → '11bis', NaN → ''."""
    s = str(v).strip()
    if s in ("", "nan", "NaN", "None"):
        return ""
    # '4.0' → '4' (mais garder '11bis' tel quel)
    try:
        f = float(s)
        return str(int(f))
    except (ValueError, TypeError):
        return s

def export_latex(
    ops_df: pd.DataFrame,
    ctrl_df: pd.DataFrame,
    im_df: pd.DataFrame,
    dict_procs: dict,
    profil_row: pd.Series = None,
) -> Path:
    tex = []

    # Préambule
    tex += [
        "% ---- Préambule LaTeX requis ----",
        "\\newcommand{\\rref}[1]{$r_{\\ref{#1}}$}",
        "\\newcommand{\\cref}[1]{$\\sigma_{\\ref{#1}}$}",
        "\\newcommand{\\pref}[1]{$\\rho_{\\ref{#1}}$}",
        "\\newcommand{\\dref}[1]{$\\delta_{\\ref{#1}}$}",
        "",
    ]

    # --- Tableau DEME ---
    tex += [
        "\\section*{DEME}",
        "\\begin{longtable}{|c|p{5cm}|c|c|c|}",
        "\\hline",
        "DEME & Action observable & $c_M$ & $c_V$ & $c_P$ \\\\ \\hline",
    ]
    for code, row in im_df.iterrows():
        disp  = deme_latex(code, im_df)   # \delta_{1}, \delta_{2}, ...
        label = escape_latex(str(row.get("label", code)))
        tex.append(f"${disp}$\\label{{{code}}} & {label} & {row['m']:.0f} & {row['v']:.0f} & {row['p']:.0f} \\\\ \\hline")
    tex.append("\\end{longtable}\n")

    # --- Tableau opérateurs ---
    tex += [
        "\\section*{Opérateurs}",
        "\\begin{longtable}{|c|p{3cm}|p{4cm}|p{4cm}|c|c|c|}",
        "\\hline",
        "$r_i$ & Nom & Finalité & Schème & $c_M$ & $c_V$ & $c_P$ \\\\ \\hline",
    ]
    current_cat = None
    for k, row in ops_df.iterrows():
        cat = str(row.get("categorie", "")).strip()
        if cat and cat != current_cat:
            current_cat = cat
            tex.append(f"\\multicolumn{{7}}{{|l|}}{{\\textbf{{{escape_latex(cat)}}}}} \\\\ \\hline")
        num  = fmt_numero(row.get("numero", ""))
        cost = calc_nominal_cost([k], ops_df, ctrl_df, im_df)
        nom  = escape_latex(str(row.get("nom", "")))
        fin  = escape_latex(str(row.get("finalite", "")))
        sch  = escape_latex(str(row.get("scheme", "")))
        tex.append(
            f"$r_{{{num}}}$\\label{{{k}}} & {nom} & {fin} & {sch}"
            f" & {cost['m']:.1f} & {cost['v']:.1f} & {cost['p']:.1f} \\\\ \\hline"
        )
    tex.append("\\end{longtable}\n")

    # --- Tableau contrôles ---
    tex += [
        "\\section*{Contrôles}",
        "\\begin{longtable}{|c|p{3cm}|p{4cm}|p{4cm}|c|c|c|}",
        "\\hline",
        "$\\sigma_j$ & Nom & Assertion 1 & Assertion 2 & $c_M$ & $c_V$ & $c_P$ \\\\ \\hline",
    ]
    current_cat = None
    for k, row in ctrl_df.iterrows():
        cat = str(row.get("categorie", "")).strip()
        if cat and cat != current_cat:
            current_cat = cat
            tex.append(f"\\multicolumn{{7}}{{|l|}}{{\\textbf{{{escape_latex(cat)}}}}} \\\\ \\hline")
        num = fmt_numero(row.get("numero", ""))
        cost = calc_nominal_cost([k], ops_df, ctrl_df, im_df)
        nom = escape_latex(str(row.get("nom", "")))
        a1  = escape_latex(str(row.get("assertion1", "")))
        a2  = escape_latex(str(row.get("assertion2", "")))
        tex.append(
            f"$\\sigma_{{{num}}}$\\label{{{k}}} & {nom} & {a1} & {a2}"
            f" & {cost['m']:.1f} & {cost['v']:.1f} & {cost['p']:.1f} \\\\ \\hline"
        )
    tex.append("\\end{longtable}\n")

    # --- Tableau procédures ---
    with_profil = profil_row is not None
    extra_cols  = "|c|c|c" if with_profil else ""
    extra_head  = " & $c_M^p$ & $c_V^p$ & $c_P^p$" if with_profil else ""
    tex += [
        "\\section*{Procédures}",
        f"\\begin{{longtable}}{{|c|p{{3cm}}|p{{4cm}}|p{{5cm}}|c|c|c{extra_cols}|}}",
        "\\hline",
        f"$\\rho_k$ & Nom & Description & Déroulement & $c_M$ & $c_V$ & $c_P${extra_head} \\\\ \\hline",
    ]
    ops_keys  = set(ops_df.index)
    ctrl_keys = set(ctrl_df.index)
    for idx, (k, v) in enumerate(dict_procs.items(), 1):
        der  = v.get("deroulement", [])
        nom  = escape_latex(v.get("nom", ""))
        desc = escape_latex(v.get("description", ""))
        der_str = " $\\to$ ".join([
            f"\\rref{{{c}}}" if c in ops_keys else
            f"\\cref{{{c}}}" if c in ctrl_keys else
            f"\\pref{{{c}}}"
            for c in der
        ])
        cost = calc_nominal_cost(der, ops_df, ctrl_df, im_df)
        line = (
            f"$\\rho_{{{idx}}}$\\label{{{k}}} & {nom} & {desc} & {der_str}"
            f" & {cost['m']:.1f} & {cost['v']:.1f} & {cost['p']:.1f}"
        )
        if with_profil:
            pc = calc_profil_cost(der, ops_df, ctrl_df, im_df, profil_row)
            line += f" & {pc['m']:.1f} & {pc['v']:.1f} & {pc['p']:.1f}"
        tex.append(line + " \\\\ \\hline")
    tex.append("\\end{longtable}\n")

    ts  = datetime.now().strftime("%Y%m%d_%H%M%S")
    out = Path(f"export_latex_{ts}.tex")
    out.write_text("\n".join(tex), encoding="utf-8")
    return out


def to_subscript(s) -> str:
    """
    Convertit des chiffres en indices Unicode : '11' → '₁₁', '11bis' → '₁₁bis'.
    Les caractères non numériques sont laissés tels quels.
    """
    subs = {"0":"₀","1":"₁","2":"₂","3":"₃","4":"₄",
            "5":"₅","6":"₆","7":"₇","8":"₈","9":"₉"}
    return "".join(subs.get(ch, ch) for ch in str(s))

def deme_unicode(code: str, im_df: pd.DataFrame) -> str:
    """Étiquette Unicode d'un DEME : δ₁, δ₂, ... à partir de la clef."""
    if im_df is not None and code in im_df.index and "numero" in im_df.columns:
        num = im_df.loc[code, "numero"]
        if pd.notna(num):
            return f"δ{to_subscript(int(num))}"
    return str(code)

def export_docx(
    ops_df: pd.DataFrame,
    ctrl_df: pd.DataFrame,
    im_df: pd.DataFrame,
    dict_procs: dict,
    profil_row: pd.Series = None,
    profil_nom: str = None,
) -> Path:
    """
    Exporte en document Word (.docx) les quatre tableaux, comme l'export LaTeX :
    DEME, opérateurs, contrôles et procédures, avec leurs coûts.

    La notation symbolique utilise les caractères Unicode avec indices :
    DEME δ₁…, opérateurs r₁…, contrôles σ₁…, procédures ρ₁…
    Les opérateurs et contrôles sont regroupés par catégorie, avec une ligne
    d'en-tête pleine largeur à chaque changement.

    Nécessite python-docx (pip install python-docx).
    """
    from docx import Document
    from docx.shared import Pt
    from docx.enum.section import WD_ORIENT

    def _clean(x) -> str:
        """Renvoie '' pour NaN/None, sinon la chaîne."""
        s = str(x) if x is not None else ""
        return "" if s.strip().lower() in ("nan", "none") else s

    with_profil = profil_row is not None

    doc = Document()

    # Orientation paysage : les tableaux sont larges
    sec = doc.sections[0]
    sec.orient = WD_ORIENT.LANDSCAPE
    sec.page_width, sec.page_height = sec.page_height, sec.page_width

    def add_table(headers: list):
        """Crée un tableau avec sa ligne d'en-tête en gras."""
        t = doc.add_table(rows=1, cols=len(headers))
        t.style = "Light Grid Accent 1"
        for i, h in enumerate(headers):
            cell = t.rows[0].cells[i]
            cell.text = h
            for par in cell.paragraphs:
                for r in par.runs:
                    r.bold = True
        return t

    def add_category_row(t, cat: str, ncols: int):
        """Ligne pleine largeur en gras pour une catégorie (cellules fusionnées)."""
        cells = t.add_row().cells
        merged = cells[0]
        for c in cells[1:]:
            merged = merged.merge(c)
        merged.text = cat
        for par in merged.paragraphs:
            for r in par.runs:
                r.bold = True

    def shrink(t, size=9):
        """Réduit la police d'un tableau pour la lisibilité."""
        for row in t.rows:
            for cell in row.cells:
                for par in cell.paragraphs:
                    for r in par.runs:
                        r.font.size = Pt(size)

    # ---- Titre général ----
    doc.add_heading("Opérateurs, contrôles et procédures", level=0)
    sous = doc.add_paragraph()
    if with_profil:
        sous.add_run(
            f"Coûts nominaux et ajustés au profil : {profil_nom or 'profil actif'}"
        ).italic = True
    else:
        sous.add_run("Coûts nominaux (aucun profil appliqué)").italic = True

    # ---- 1. Tableau DEME ----
    doc.add_heading("DEME", level=1)
    headers = ["DEME", "Action observable", "c_M", "c_V", "c_P"]
    t = add_table(headers)
    for code, row in im_df.iterrows():
        cells = t.add_row().cells
        vals = [
            deme_unicode(code, im_df),
            _clean(row.get("label", code)),
            f"{row['m']:.0f}", f"{row['v']:.0f}", f"{row['p']:.0f}",
        ]
        for i, val in enumerate(vals):
            cells[i].text = str(val)
    shrink(t)

    # ---- 2. Tableau opérateurs ----
    doc.add_heading("Opérateurs", level=1)
    headers = ["r_i", "Nom", "Finalité", "Schème", "c_M", "c_V", "c_P"]
    t = add_table(headers)
    current_cat = None
    for k, row in ops_df.iterrows():
        cat = _clean(row.get("categorie", "")).strip()
        if cat and cat != current_cat:
            current_cat = cat
            add_category_row(t, cat, len(headers))
        num  = fmt_numero(row.get("numero", ""))
        cost = calc_nominal_cost([k], ops_df, ctrl_df, im_df)
        cells = t.add_row().cells
        vals = [
            f"r{to_subscript(num)}",
            _clean(row.get("nom", "")),
            _clean(row.get("finalite", "")),
            _clean(row.get("scheme", "")),
            f"{cost['m']:.1f}", f"{cost['v']:.1f}", f"{cost['p']:.1f}",
        ]
        for i, val in enumerate(vals):
            cells[i].text = str(val)
    shrink(t)

    # ---- 3. Tableau contrôles ----
    doc.add_heading("Contrôles", level=1)
    headers = ["σ_j", "Nom", "Assertion 1", "Assertion 2", "c_M", "c_V", "c_P"]
    t = add_table(headers)
    current_cat = None
    for k, row in ctrl_df.iterrows():
        cat = _clean(row.get("categorie", "")).strip()
        if cat and cat != current_cat:
            current_cat = cat
            add_category_row(t, cat, len(headers))
        num  = fmt_numero(row.get("numero", ""))
        cost = calc_nominal_cost([k], ops_df, ctrl_df, im_df)
        cells = t.add_row().cells
        vals = [
            f"σ{to_subscript(num)}",
            _clean(row.get("nom", "")),
            _clean(row.get("assertion1", "")),
            _clean(row.get("assertion2", "")),
            f"{cost['m']:.1f}", f"{cost['v']:.1f}", f"{cost['p']:.1f}",
        ]
        for i, val in enumerate(vals):
            cells[i].text = str(val)
    shrink(t)

    # ---- 4. Tableau procédures ----
    doc.add_heading("Procédures", level=1)
    headers = ["ρ_k", "Nom", "Description", "Déroulement", "c_M", "c_V", "c_P", "Total"]
    if with_profil:
        headers += ["c_M (profil)", "c_V (profil)", "c_P (profil)", "Total (profil)"]
    t = add_table(headers)

    # Correspondance clef -> notation symbolique, pour écrire le déroulement
    sym = {}
    for k, row in ops_df.iterrows():
        sym[k] = f"r{to_subscript(fmt_numero(row.get('numero', '')))}"
    for k, row in ctrl_df.iterrows():
        sym[k] = f"σ{to_subscript(fmt_numero(row.get('numero', '')))}"

    for idx, (k, v) in enumerate(dict_procs.items(), 1):
        der  = v.get("deroulement", [])
        der_str = " → ".join(sym.get(c, c) for c in der)
        cost  = procedure_cost(v, ops_df, ctrl_df, im_df)
        total = sum(cost.values())
        cells = t.add_row().cells
        vals = [
            f"ρ{to_subscript(idx)}",
            _clean(v.get("nom", "")),
            _clean(v.get("description", "")),
            der_str,
            f"{cost['m']:.1f}", f"{cost['v']:.1f}", f"{cost['p']:.1f}", f"{total:.1f}",
        ]
        if with_profil:
            pc = procedure_cost(v, ops_df, ctrl_df, im_df, profil_row)
            ptot = sum(pc.values())
            vals += [f"{pc['m']:.1f}", f"{pc['v']:.1f}", f"{pc['p']:.1f}", f"{ptot:.1f}"]
        for i, val in enumerate(vals):
            cells[i].text = str(val)
    shrink(t)

    # ---- Légende de la notation ----
    doc.add_paragraph()
    leg = doc.add_paragraph()
    leg.add_run("Notation : ").bold = True
    leg.add_run("δᵢ = DEME, rᵢ = opérateur, σⱼ = contrôle, ρₖ = procédure. "
                "c_M, c_V, c_P = coûts de manipulation, perception visuelle et planification.")
    for r in leg.runs:
        r.font.size = Pt(9)

    ts  = datetime.now().strftime("%Y%m%d_%H%M%S")
    out = Path(f"export_procedures_{ts}.docx")
    doc.save(str(out))
    return out


# ============================================================
# CSS
# ============================================================
# Le style des boutons (taille de police) est injecté plus bas,
# une fois le réglage de la barre latérale connu — voir inject_button_css().
st.markdown("""
<style>
/* Boutons de la grille : libellé sur UNE seule ligne, tronqué avec « … »
   même pour une chaîne sans espace (break/wrap désactivés explicitement). */
div.stButton > button,
div.stButton > button *,
div[data-testid="stButton"] > button,
div[data-testid="stButton"] > button * {
    white-space: nowrap !important;
    overflow: hidden !important;
    text-overflow: ellipsis !important;
    word-break: normal !important;
    overflow-wrap: normal !important;
    line-height: 1.2 !important;
}
div.stButton > button,
div[data-testid="stButton"] > button {
    padding: 0.25rem 0.5rem;
    height: auto !important;
    min-height: 2rem;
    width: 100%;
    display: block;
    text-align: center;
}
/* Séparateur de catégorie : occupe une case, même gabarit qu'un bouton,
   fond coloré, non cliquable, texte tronqué sur une ligne. */
.cat-sep {
    background: #dce6f2;
    border: 1px solid #b6c9de;
    color: #23456b;
    font-weight: 600;
    font-size: 0.78rem;
    line-height: 1.2;
    min-height: 2rem;
    padding: 0.25rem 0.5rem;
    border-radius: 0.5rem;
    display: flex;
    align-items: center;
    justify-content: center;
    text-align: center;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
    user-select: none;
}
</style>
""", unsafe_allow_html=True)

def inject_button_css(font_size: float):
    """Applique la taille de police choisie aux boutons des grilles."""
    st.markdown(
        f"""<style>
        div.stButton > button, div.stButton > button *,
        div[data-testid="stButton"] > button, div[data-testid="stButton"] > button * {{
            font-size: {font_size}rem !important;
        }}
        </style>""",
        unsafe_allow_html=True,
    )


# ============================================================
# SESSION STATE — INITIALISATION
# ============================================================
_defaults = {
    "dict_procedures": {},
    "operateurs":      None,
    "controles":       None,
    "inframaths":      None,
    "profils":         None,
    "profil_actif":    "Nominal",
    "ops_cols":        3,
    "sig_cols":        3,
    "btn_font":        0.70,
}
for _k, _v in _defaults.items():
    if _k not in st.session_state:
        st.session_state[_k] = _v


# ============================================================
# BARRE LATÉRALE
# ============================================================
st.sidebar.header("Fichiers de données")

ops_path  = st.sidebar.text_input("Opérateurs CSV",    value="operateurs.csv")
sig_path  = st.sidebar.text_input("Contrôles CSV",     value="controles.csv")
im_path   = st.sidebar.text_input("DEME CSV",          value="DEME.csv")
proc_path = st.sidebar.text_input("Procédures CSV",    value="procedures.csv")
prof_path = st.sidebar.text_input("Profils élèves CSV",value="profils.csv")
list_sep  = st.sidebar.text_input("Séparateur déroulement", value="|", max_chars=1)

display_mode = st.sidebar.radio(
    "Afficher le déroulement avec :",
    ["Clefs", "Noms"], horizontal=True
)

# --- Boutons chargement / fin ---
col_sb1, col_sb2 = st.sidebar.columns(2)
with col_sb1:
    load_clicked = st.button("⬇️ Charger", type="primary", use_container_width=True)
with col_sb2:
    if st.button("🛑 Finir", use_container_width=True):
        st.session_state.pop("current_proc", None)
        st.sidebar.info("Édition terminée.")

if load_clicked:
    try:
        if Path(proc_path).exists():
            backup = backup_file(proc_path)
            st.sidebar.info(f"Sauvegarde : {backup}")
        im_df = load_inframaths(im_path)
        st.session_state.inframaths  = im_df
        st.session_state.operateurs  = load_operateurs(ops_path, im_df.index.tolist())
        st.session_state.controles   = load_controles(sig_path,  im_df.index.tolist())
        st.session_state.dict_procedures = load_procedures_dict(proc_path, list_sep=list_sep)
        if Path(prof_path).exists():
            st.session_state.profils = load_profils(prof_path)
        else:
            create_profil_template(im_df, prof_path)
            st.sidebar.info(f"Template profils créé : {prof_path}")
        st.success("Données chargées ✅")
    except Exception as e:
        st.error(f"Erreur de chargement : {e}")

# --- Sélecteur de profil ---
st.sidebar.divider()
st.sidebar.subheader("Profil élève")
if st.session_state.profils is not None:
    profil_options = ["Nominal"] + st.session_state.profils.index.tolist()
    st.session_state.profil_actif = st.sidebar.selectbox("Profil actif", profil_options)
else:
    st.sidebar.caption("Aucun profil chargé — coûts nominaux uniquement.")



# --- Affichage des boutons ---
st.sidebar.divider()
st.sidebar.subheader("Affichage grilles")
st.session_state.ops_cols = st.sidebar.slider("Colonnes opérateurs", 2, 10, st.session_state.ops_cols)
st.session_state.sig_cols = st.sidebar.slider("Colonnes contrôles",  2, 10, st.session_state.sig_cols)
st.session_state.btn_font = st.sidebar.slider(
    "Taille du texte des boutons", 0.50, 1.10, st.session_state.btn_font, step=0.05,
    help="Réduire si les noms sont tronqués sur un écran peu résolu.",
)
st.session_state.show_cat = st.sidebar.checkbox(
    "Afficher les séparateurs de catégorie", value=True
)
_height_presets = {"Compact": 350, "Moyen": 500, "Grand": 700, "Très grand": 900}
_preset_choice = st.sidebar.radio(
    "Hauteur zone boutons",
    list(_height_presets.keys()),
    index=1,  # "Moyen" par défaut
    horizontal=True,
)
st.session_state.grid_height = _height_presets[_preset_choice]

# --- Exports ---
st.sidebar.divider()
st.sidebar.subheader("Exports")

def _get_export_data():
    """Rassemble les données nécessaires aux exports, ou None si incomplètes."""
    ops  = st.session_state.operateurs
    ctrl = st.session_state.controles
    im   = st.session_state.inframaths
    if ops is None or ctrl is None or im is None or not st.session_state.dict_procedures:
        return None
    profil_row = None
    profil_nom = None
    if st.session_state.profil_actif != "Nominal" and st.session_state.profils is not None:
        profil_row = st.session_state.profils.loc[st.session_state.profil_actif]
        profil_nom = profil_row.get("nom_profil", st.session_state.profil_actif)
    return ops, ctrl, im, profil_row, profil_nom

if st.sidebar.button("📤 Exporter en LaTeX", type="secondary", use_container_width=True):
    data = _get_export_data()
    if data:
        ops, ctrl, im, profil_row, _ = data
        out_file = export_latex(ops, ctrl, im, st.session_state.dict_procedures, profil_row)
        st.sidebar.success(f"Export LaTeX créé : {out_file}")
    else:
        st.sidebar.warning("Charger les données avant d'exporter.")

if st.sidebar.button("📄 Exporter en Word (.docx)", type="secondary", use_container_width=True):
    data = _get_export_data()
    if data:
        ops, ctrl, im, profil_row, profil_nom = data
        try:
            out_file = export_docx(ops, ctrl, im, st.session_state.dict_procedures,
                                   profil_row, profil_nom)
            st.sidebar.success(f"Export Word créé : {out_file}")
        except ModuleNotFoundError:
            st.sidebar.error("Module manquant : lancez « pip install python-docx » puis réessayez.")
    else:
        st.sidebar.warning("Charger les données avant d'exporter.")


# ============================================================
# RACCOURCIS — données chargées
# ============================================================
ops    = st.session_state.operateurs
ctrl   = st.session_state.controles
im_df  = st.session_state.inframaths
profs  = st.session_state.profils

ops_labels = ops["nom"].to_dict()   if isinstance(ops,  pd.DataFrame) else {}
sig_labels = ctrl["nom"].to_dict()  if isinstance(ctrl, pd.DataFrame) else {}
labels_all = {**ops_labels, **sig_labels}

profil_row = None
if profs is not None and st.session_state.profil_actif != "Nominal":
    profil_row = profs.loc[st.session_state.profil_actif]


# ============================================================
# INTERFACE PRINCIPALE
# ============================================================
st.title("Éditeur de procédures")

# ---- Tableau des procédures existantes ----
st.subheader("Procédures existantes")

if st.session_state.dict_procedures and ops is not None and ctrl is not None and im_df is not None:
    rows = []
    for k, v in st.session_state.dict_procedures.items():
        der      = v.get("deroulement", [])
        der_disp = [labels_all.get(c, c) for c in der] if display_mode == "Noms" else der
        cost     = procedure_cost(v, ops, ctrl, im_df)
        row = {
            "clef":        k,
            "nom":         v["nom"],
            "description": v["description"],
            "déroulement": " → ".join(der_disp),
            "Coût M":      round(cost["m"], 1),
            "Coût V":      round(cost["v"], 1),
            "Coût P":      round(cost["p"], 1),
            "Total":       round(sum(cost.values()), 1),
        }
        if profil_row is not None:
            pc = procedure_cost(v, ops, ctrl, im_df, profil_row)
            row["M (profil)"] = round(pc["m"], 1)
            row["V (profil)"] = round(pc["v"], 1)
            row["P (profil)"] = round(pc["p"], 1)
            row["Total (profil)"] = round(sum(pc.values()), 1)
        rows.append(row)

    st.dataframe(pd.DataFrame(rows), use_container_width=True, height=300)

    # Édition / suppression
    st.markdown("**Modifier ou supprimer une procédure existante**")
    proc_keys = list(st.session_state.dict_procedures.keys())
    edit_key  = st.selectbox("Sélectionner une procédure", proc_keys, key="edit_select")
    col_edit, col_del = st.columns(2)
    with col_edit:
        if st.button("✏️ Éditer cette procédure"):
            existing = st.session_state.dict_procedures[edit_key]
            st.session_state.current_proc = {
                "clef":        edit_key,
                "nom":         existing["nom"],
                "description": existing["description"],
                "deroulement": existing["deroulement"].copy(),
                "_editing":    True,
            }
            st.rerun()
    with col_del:
        if st.button("🗑️ Supprimer cette procédure"):
            del st.session_state.dict_procedures[edit_key]
            save_procedures_csv(st.session_state.dict_procedures, proc_path,
                                list_sep=list_sep, ops_df=ops, ctrl_df=ctrl, im_df=im_df)
            st.success(f"Procédure '{edit_key}' supprimée.")
            st.rerun()

elif not st.session_state.dict_procedures:
    st.info("Aucune procédure chargée. Utilisez le panneau latéral pour charger les données.")

st.divider()

# ---- Formulaire nouvelle / édition de procédure ----
is_editing = "current_proc" in st.session_state and st.session_state.current_proc.get("_editing", False)
st.subheader("Éditer une procédure" if is_editing else "Nouvelle procédure")

cur_defaults = st.session_state.get("current_proc", {})
with st.form("form_new_proc", clear_on_submit=False):
    colA, colB = st.columns([1, 1])
    with colA:
        new_key  = st.text_input("Clé",  value=cur_defaults.get("clef",  ""), key="form_clef")
        new_name = st.text_input("Nom",  value=cur_defaults.get("nom",   ""), key="form_nom")
    with colB:
        new_desc = st.text_area("Description",
                                value=cur_defaults.get("description", ""),
                                key="form_desc", height=80)
    go_select = st.form_submit_button("Commencer la sélection", type="secondary")

if go_select and new_key and new_name:
    existing_der = cur_defaults.get("deroulement", [])
    st.session_state.current_proc = {
        "clef":        new_key.strip(),
        "nom":         new_name.strip(),
        "description": new_desc.strip(),
        "deroulement": existing_der,
        "_editing":    is_editing,
    }
    st.rerun()

# ---- Zone de construction du déroulement ----
if "current_proc" in st.session_state:
    cur = st.session_state.current_proc
    der_disp = (
        [labels_all.get(c, c) for c in cur["deroulement"]]
        if display_mode == "Noms" else cur["deroulement"]
    )

    mode_label = "Édition" if cur.get("_editing") else "Construction"
    st.info(f"**{mode_label}** — procédure `{cur['clef']}`")
    st.markdown(f"**Nom :** {cur['nom']}  \n**Description :** {cur['description']}")
    st.write("**Déroulement actuel :**", " → ".join(der_disp) or "—")

    # Métriques de coût en temps réel
    if ops is not None and ctrl is not None and im_df is not None and cur["deroulement"]:
        cost = calc_nominal_cost(cur["deroulement"], ops, ctrl, im_df)
        mc1, mc2, mc3, mc4 = st.columns(4)
        mc1.metric("Manipulation",  f"{cost['m']:.1f}")
        mc2.metric("Perception",    f"{cost['v']:.1f}")
        mc3.metric("Planification", f"{cost['p']:.1f}")
        mc4.metric("Total",         f"{sum(cost.values()):.1f}")
        if profil_row is not None:
            pc = calc_profil_cost(cur["deroulement"], ops, ctrl, im_df, profil_row)
            st.caption(
                f"📊 Coût profil **{st.session_state.profil_actif}** — "
                f"M : {pc['m']:.1f} | V : {pc['v']:.1f} | P : {pc['p']:.1f} | "
                f"Total : {sum(pc.values()):.1f}"
            )

    # Grilles de boutons (grille continue, séparateur à chaque catégorie)
    # Chaque grille a son propre conteneur à défilement indépendant :
    # faire défiler les opérateurs ne déplace pas les contrôles, et inversement.
    # La zone déroulement/métriques ci-dessus reste visible dans tous les cas.
    inject_button_css(st.session_state.get("btn_font", 0.80))
    show_cat = st.session_state.get("show_cat", True)
    grid_height = st.session_state.get("grid_height", 450)
    cL, cR = st.columns(2)
    with cL:
        st.markdown("### Opérateurs")
        with st.container(height=grid_height):
            button_grid_grouped(ops, "op", st.session_state.ops_cols, show_cat=show_cat)
    with cR:
        st.markdown("### Contrôles")
        with st.container(height=grid_height):
            button_grid_grouped(ctrl, "sig", st.session_state.sig_cols, show_cat=show_cat)

    # Bouton corriger
    c_corr, _, _ = st.columns([1, 3, 1])
    with c_corr:
        if st.button("↩️ Retirer le dernier élément"):
            if cur["deroulement"]:
                cur["deroulement"].pop()
                st.rerun()

    # Bouton enregistrer
    st.write("")
    _, c2, _ = st.columns([1, 1, 1])
    with c2:
        if st.button("✅ Enregistrer la procédure", type="primary"):
            st.session_state.dict_procedures[cur["clef"]] = {
                "nom":         cur["nom"],
                "description": cur["description"],
                "deroulement": cur["deroulement"].copy(),
            }
            save_procedures_csv(st.session_state.dict_procedures, proc_path,
                                list_sep=list_sep, ops_df=ops, ctrl_df=ctrl, im_df=im_df)
            st.session_state.pop("current_proc", None)
            st.success("Procédure enregistrée et CSV mis à jour ✅")
            st.rerun()