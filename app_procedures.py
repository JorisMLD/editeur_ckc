# ============================================================
# Éditeur de procédures cKc
# ------------------------------------------------------------
# Construit des procédures (enchaînements d'opérateurs et de
# contrôles), calcule leur coût selon trois dimensions et
# exporte en LaTeX et en Word.
#
# Dimensions de coût (clef interne -> notation) :
#   m  -> c_M   Manipulation
#   pe -> c_P   Perception
#   fe -> c_FE  Fonctions exécutives (anciennement « planification »)
# ============================================================

import html
import shutil
import unicodedata
from datetime import datetime
from pathlib import Path

import pandas as pd
import streamlit as st

st.set_page_config(page_title="Éditeur de procédures", layout="wide")

# ============================================================
# CONSTANTES
# ============================================================
DIMS = ["m", "pe", "fe"]
DIM_LABELS = {"m": "Manipulation", "pe": "Perception", "fe": "Fonctions exécutives"}
DIM_SHORT  = {"m": "c_M", "pe": "c_P", "fe": "c_FE"}          # Streamlit / Word
DIM_LATEX  = {"m": "$c_M$", "pe": "$c_P$", "fe": "$c_{FE}$"}  # LaTeX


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

def _clean_text(x) -> str:
    """Renvoie '' pour NaN/None, sinon la chaîne (évite d'afficher 'nan')."""
    if x is None:
        return ""
    try:
        if pd.isna(x):
            return ""
    except (TypeError, ValueError):
        pass
    s = str(x)
    return "" if s.strip().lower() in ("nan", "none", "<na>") else s

def _find_col(df: pd.DataFrame, names: list, fichier: str, obligatoire: bool = True):
    """Trouve une colonne par nom (insensible à la casse et aux accents)."""
    wanted = {normalize_col(n) for n in names}
    col = next((c for c in df.columns if normalize_col(c) in wanted), None)
    if col is None and obligatoire:
        raise ValueError(
            f"{fichier} : colonne « {names[0]} » introuvable "
            f"(colonnes présentes : {', '.join(map(str, df.columns))})"
        )
    return col


# ============================================================
# CHARGEMENT — INFRAMATHS
# ============================================================

def load_inframaths(path: str) -> pd.DataFrame:
    """
    Charge le fichier DEME.
    Retourne un DataFrame indexé par la clef DEME (deme_clic_simple, ...)
    avec colonnes :
    - numero   : numéro d'affichage (pour δ₁, δ₂, ...)
    - label    : action observable
    - m, pe, fe : coûts (manipulation, perception, fonctions exécutives)

    Reconnaissance des en-têtes de coût : « Manipulation », « Perception… »,
    et « Fonctions exécutives » ou l'ancien « Planification… ».
    La liaison avec les opérateurs et contrôles se fait par la clef
    (nom de colonne), robuste aux changements d'ordre.
    """
    df = read_csv_auto(path)
    col_map = {}
    for c in df.columns:
        nc = normalize_col(c)
        if nc in ("clef", "cle"):
            col_map[c] = "clef"
        elif "numero" in nc or "code" in nc:
            col_map[c] = "numero"
        elif "manipulation" in nc:
            col_map[c] = "m"
        elif "perception" in nc:
            col_map[c] = "pe"
        elif "planif" in nc or "fonction" in nc or "execut" in nc:
            col_map[c] = "fe"
        elif "action" in nc or "observable" in nc:
            col_map[c] = "label"
        else:
            col_map[c] = nc
    df = df.rename(columns=col_map)

    manquantes = [c for c in ["clef"] + DIMS if c not in df.columns]
    if manquantes:
        raise ValueError(
            f"{path} : colonnes introuvables {manquantes}. En-têtes attendus : "
            "clef, numero, Actions observables, Manipulation, Perception, "
            "Fonctions exécutives."
        )

    # Filtrer les lignes vides : garder celles où 'clef' est renseignée
    df = df[df["clef"].notna()].copy()
    df["clef"] = df["clef"].astype(str).str.strip()
    df = df[df["clef"] != ""]
    if df["clef"].duplicated().any():
        doublons = sorted(set(df.loc[df["clef"].duplicated(), "clef"]))
        raise ValueError(f"{path} : clefs DEME en double {doublons}")
    df = df.set_index("clef")

    if "numero" in df.columns:
        df["numero"] = pd.to_numeric(df["numero"], errors="coerce")
    for dim in DIMS:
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

def _check_keys(keys: pd.Series, fichier: str):
    """Refuse les clefs en double : elles rendraient les coûts ambigus."""
    doublons = sorted(set(keys[keys.duplicated()]))
    if doublons:
        raise ValueError(f"{fichier} : clefs en double {doublons}")

def load_operateurs(path: str, im_codes: list) -> pd.DataFrame:
    """
    Charge operateurs.csv.
    Retourne DataFrame indexé par clef avec :
    - numero (colonne Unnamed:1), categorie (colonne Unnamed:0, fill-forward)
    - nom, finalite, scheme, detail
    - im_{code} pour chaque IM (nombre de mobilisations)
    """
    df = read_csv_auto(path)
    df.columns = [str(c).strip() for c in df.columns]

    clef_col = _find_col(df, ["clef", "clé"], path)
    nom_col  = _find_col(df, ["nom"], path)

    # Colonnes non nommées : Unnamed:0 = catégorie, Unnamed:1 = numéro
    unnamed = [c for c in df.columns if "unnamed" in c.lower()]
    cat_col = unnamed[0] if len(unnamed) >= 1 else None
    num_col = unnamed[1] if len(unnamed) >= 2 else None

    # Propager la catégorie AVANT filtrage (fill-forward sur df complet)
    df["_categorie"] = df[cat_col].ffill() if cat_col else ""
    df["_numero"]    = df[num_col] if num_col else ""

    # Filtrer les lignes sans clef sur le df complet (garde l'alignement)
    df = df[df[clef_col].notna()].copy()
    df[clef_col] = df[clef_col].astype(str).str.strip()
    df = df[df[clef_col] != ""]
    _check_keys(df[clef_col], path)

    result = df[[clef_col, nom_col, "_categorie", "_numero"]].copy()
    result.columns = ["clef", "nom", "categorie", "numero"]
    result["categorie"] = result["categorie"].map(_clean_text)
    result["nom"] = result["nom"].map(_clean_text)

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
    df.columns = [str(c).strip() for c in df.columns]

    clef_col = _find_col(df, ["clef", "clé"], path)
    nom_col  = _find_col(df, ["nom"], path)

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
    df[clef_col] = df[clef_col].astype(str).str.strip()
    df = df[df[clef_col] != ""]
    _check_keys(df[clef_col], path)

    result = df[[clef_col, nom_col, "_categorie", "_numero"]].copy()
    result.columns = ["clef", "nom", "categorie", "numero"]
    result["categorie"] = result["categorie"].map(_clean_text)
    result["nom"] = result["nom"].map(_clean_text)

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
        clef = _clean_text(r.get("clef", "")).strip()
        if not clef:
            continue                      # ligne vide ou sans clef : ignorée
        counts = {}
        for c in deme_cols:
            val = pd.to_numeric(r[c], errors="coerce")
            counts[c] = 0.0 if pd.isna(val) else float(val)
        result[clef] = {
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
    Colonnes : clef_profil, nom_profil, mult_m, mult_pe, mult_fe,
    puis un multiplicateur par DEME nommé mult_<clef_deme>.
    """
    im_codes = im_df.index.tolist()
    row = {"clef_profil": "profil_neutre", "nom_profil": "Profil neutre (référence)"}
    for dim in DIMS:
        row[f"mult_{dim}"] = 1.0
    for im in im_codes:
        row[f"mult_{im}"] = 1.0
    cols = (["clef_profil", "nom_profil"] + [f"mult_{d}" for d in DIMS]
            + [f"mult_{im}" for im in im_codes])
    pd.DataFrame([row], columns=cols).to_csv(path, index=False, encoding="utf-8")
    return path

def migrate_profil_columns(df: pd.DataFrame) -> tuple:
    """
    Convertit les anciens noms de multiplicateurs globaux vers
    mult_m, mult_pe (perception), mult_fe (fonctions exécutives).

    Ancien format : mult_v = perception, mult_p = planification
                    -> mult_v → mult_pe, mult_p → mult_fe
    Format intermédiaire (brièvement utilisé) : mult_p = perception, mult_fe
                    -> mult_p → mult_pe
    Le nom mult_pe n'ayant jamais existé avant, aucune colonne ne change
    de sens sans être renommée. Retourne (df, migré: bool).
    """
    cols = set(df.columns)
    if "mult_pe" in cols:
        return df, False                                  # format actuel
    if "mult_v" in cols:
        return df.rename(columns={"mult_v": "mult_pe", "mult_p": "mult_fe"}), True
    if "mult_p" in cols and "mult_fe" in cols:
        return df.rename(columns={"mult_p": "mult_pe"}), True
    return df, False

def load_profils(path: str) -> pd.DataFrame:
    """
    Charge profils.csv (format large).
    Index = clef_profil. Colonnes : nom_profil, mult_m, mult_pe, mult_fe,
    et mult_<clef_deme> pour chaque DEME.
    Un multiplicateur vide vaut 1 (pas d'ajustement). L'ancien format
    (mult_v) est converti automatiquement à la lecture.
    """
    df = read_csv_auto(path)
    df.columns = [str(c).strip() for c in df.columns]
    df, migrated = migrate_profil_columns(df)
    if "clef_profil" not in df.columns:
        raise ValueError(f"{path} : colonne « clef_profil » introuvable")
    df = df[df["clef_profil"].notna()].copy()
    df["clef_profil"] = df["clef_profil"].astype(str).str.strip()
    _check_keys(df["clef_profil"], path)
    for c in df.columns:
        if c.startswith("mult_"):
            df[c] = pd.to_numeric(df[c], errors="coerce").fillna(1.0)
    df = df.set_index("clef_profil")
    df.attrs["migrated"] = migrated
    return df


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
    Coût (m, p, fe) à partir de comptes DEME déjà agrégés.
    Nominal si profil_row est None, sinon ajusté au profil :
      coût_dim = mult_dim × Σ_DEME ( count × coût_nominal_DEME_dim × mult_DEME )
    """
    total = {dim: 0.0 for dim in DIMS}
    for code, cnt in counts.items():
        cnt = float(cnt)
        if cnt <= 0 or code not in im_df.index:
            continue
        mult_im = float(profil_row.get(f"mult_{code}", 1.0)) if profil_row is not None else 1.0
        for dim in DIMS:
            total[dim] += cnt * float(im_df.loc[code, dim]) * mult_im
    if profil_row is not None:
        for dim in DIMS:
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

def stale_procedures(dict_procs: dict, ops_df, ctrl_df, im_df) -> list:
    """
    Liste les procédures dont les comptes DEME stockés ne correspondent plus
    au déroulement (opérateurs/contrôles ou DEME modifiés depuis l'enregistrement,
    ou ancien format sans comptes).
    """
    stale = []
    for k, v in dict_procs.items():
        fresh = aggregate_deme_counts(v.get("deroulement", []), ops_df, ctrl_df, im_df)
        stored = v.get("deme_counts") or {}
        if not stored or any(abs(float(stored.get(c, 0)) - fresh[c]) > 1e-9 for c in fresh) \
                or any(c not in fresh for c in stored):
            stale.append(k)
    return stale

def unknown_steps(dict_procs: dict, ops_df, ctrl_df) -> dict:
    """Étapes de déroulement qui ne correspondent à aucun opérateur ni contrôle."""
    known = set(ops_df.index) | set(ctrl_df.index)
    out = {}
    for k, v in dict_procs.items():
        bad = [s for s in v.get("deroulement", []) if s not in known]
        if bad:
            out[k] = bad
    return out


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
            cat = _clean_text(row.get("categorie", "")).strip() or "(sans catégorie)"
            if cat != current_cat:
                current_cat = cat
                items.append(("sep", cat, ""))
        items.append(("btn", code, _clean_text(row["nom"]) or str(code)))

    # Placement séquentiel : une nouvelle ligne de colonnes tous les ncols
    cols = None
    for i, item in enumerate(items):
        if i % ncols == 0:
            cols = st.columns(ncols)
        with cols[i % ncols]:
            if item[0] == "sep":
                txt = html.escape(item[1], quote=True)
                st.markdown(
                    f"<div class='cat-sep' title=\"{txt}\">{txt}</div>",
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
    """Échappe les caractères spéciaux LaTeX (NaN/None → chaîne vide)."""
    text = _clean_text(text)
    rep = {
        "\\": r"\textbackslash{}", "&": r"\&", "%": r"\%", "$": r"\$",
        "#": r"\#", "_": r"\_", "{": r"\{", "}": r"\}",
        "~": r"\textasciitilde{}", "^": r"\textasciicircum{}",
    }
    return "".join(rep.get(ch, ch) for ch in text)

def latex_breakable_key(key: str) -> str:
    """Clef échappée avec points de coupure après chaque '_' et '-' (colonnes étroites)."""
    return escape_latex(key).replace(r"\_", r"\_\allowbreak{}").replace("-", r"-\allowbreak{}")

def fmt_numero(v) -> str:
    """Formate un numéro CSV : 4.0 → '4', '11bis' → '11bis', NaN → ''."""
    s = _clean_text(v).strip()
    if not s:
        return ""
    # '4.0' → '4' (mais garder '11bis' tel quel)
    try:
        f = float(s)
        return str(int(f)) if f == int(f) else s
    except (ValueError, TypeError, OverflowError):
        return s

def step_symbols(ops_df: pd.DataFrame, ctrl_df: pd.DataFrame) -> dict:
    """
    Correspondance clef → (type, numéro) pour écrire un déroulement en notation
    symbolique : type 'r' (opérateur) ou 's' (contrôle).
    """
    sym = {}
    for k, row in ctrl_df.iterrows():
        sym[k] = ("s", fmt_numero(row.get("numero", "")))
    for k, row in ops_df.iterrows():          # un opérateur prime en cas de collision
        sym[k] = ("r", fmt_numero(row.get("numero", "")))
    return sym

def export_latex(
    ops_df: pd.DataFrame,
    ctrl_df: pd.DataFrame,
    im_df: pd.DataFrame,
    dict_procs: dict,
    profil_row: pd.Series = None,
    profil_nom: str = None,
) -> Path:
    r"""
    Export LaTeX : tableaux DEME, opérateurs, contrôles et procédures.
    Nécessite \usepackage{longtable}. Paysage conseillé pour les procédures.
    Chaque ligne pose une étiquette (\cKclabel) : dans le texte de l'article,
    \rref{op_...}, \cref{cont_...}, \pref{proc_...}, \dref{deme_...}
    affichent r_i, σ_j, ρ_k, δ_n avec le bon numéro (deux compilations).
    """
    hd = " & ".join(DIM_LATEX[d] for d in DIMS)          # $c_M$ & $c_P$ & $c_{FE}$
    tex = []

    # Préambule
    tex += [
        "% ---- À placer dans le préambule (une seule fois) ----",
        "% \\usepackage{longtable}",
        "\\makeatletter",
        "\\providecommand{\\cKclabel}[2]{\\def\\@currentlabel{#1}\\label{#2}}",
        "\\makeatother",
        "\\providecommand{\\rref}[1]{$r_{\\ref{#1}}$}",
        "\\providecommand{\\cref}[1]{$\\sigma_{\\ref{#1}}$}",
        "\\providecommand{\\pref}[1]{$\\rho_{\\ref{#1}}$}",
        "\\providecommand{\\dref}[1]{$\\delta_{\\ref{#1}}$}",
        "% ----------------------------------------------------",
        "",
    ]

    # --- Tableau DEME ---
    tex += [
        "\\section*{DEME}",
        "\\begin{longtable}{|c|p{6cm}|c|c|c|}",
        "\\hline",
        f"DEME & Action observable & {hd} \\\\ \\hline",
        "\\endhead",
    ]
    for code, row in im_df.iterrows():
        num   = fmt_numero(row.get("numero", ""))
        label = escape_latex(row.get("label", code))
        vals  = " & ".join(f"{row[d]:.0f}" for d in DIMS)
        tex.append(f"$\\delta_{{{num}}}$\\cKclabel{{{num}}}{{{code}}} & {label} & {vals} \\\\ \\hline")
    tex.append("\\end{longtable}\n")

    # --- Tableaux opérateurs et contrôles (même gabarit) ---
    def element_table(df, titre, symbole, col_a, col_b, head_a, head_b):
        lines = [
            f"\\section*{{{titre}}}",
            "\\begin{longtable}{|c|p{3cm}|p{4cm}|p{4cm}|c|c|c|}",
            "\\hline",
            f"{symbole} & Nom & {head_a} & {head_b} & {hd} \\\\ \\hline",
            "\\endhead",
        ]
        current_cat = None
        for k, row in df.iterrows():
            cat = _clean_text(row.get("categorie", "")).strip()
            if cat and cat != current_cat:
                current_cat = cat
                lines.append(f"\\multicolumn{{7}}{{|l|}}{{\\textbf{{{escape_latex(cat)}}}}} \\\\ \\hline")
            num  = fmt_numero(row.get("numero", ""))
            cost = calc_nominal_cost([k], ops_df, ctrl_df, im_df)
            vals = " & ".join(f"{cost[d]:.1f}" for d in DIMS)
            lettre = "r" if symbole.startswith("$r") else "\\sigma"
            lines.append(
                f"${lettre}_{{{num}}}$\\cKclabel{{{num}}}{{{k}}} & {escape_latex(row.get('nom', ''))}"
                f" & {escape_latex(row.get(col_a, ''))} & {escape_latex(row.get(col_b, ''))}"
                f" & {vals} \\\\ \\hline"
            )
        lines.append("\\end{longtable}\n")
        return lines

    tex += element_table(ops_df,  "Opérateurs", "$r_i$",      "finalite",   "scheme",
                         "Finalité", "Schème")
    tex += element_table(ctrl_df, "Contrôles",  "$\\sigma_j$", "assertion1", "assertion2",
                         "Assertion 1", "Assertion 2")

    # --- Tableau procédures : deux colonnes de déroulement (codes, clefs) ---
    with_profil = profil_row is not None
    sym = step_symbols(ops_df, ctrl_df)
    ncost = len(DIMS) * (2 if with_profil else 1)
    spec = "|c|p{2.4cm}|p{2.8cm}|p{3.2cm}|p{4.2cm}|" + "c|" * ncost
    head = f"$\\rho_k$ & Nom & Description & Déroulement (codes) & Déroulement (clefs) & {hd}"
    if with_profil:
        head += " & " + " & ".join(f"{DIM_LATEX[d]} profil" for d in DIMS)
    titre = "Procédures"
    if with_profil:
        titre += f" (profil : {escape_latex(profil_nom or '')})"
    tex += [
        f"\\section*{{{titre}}}",
        f"\\begin{{longtable}}{{{spec}}}",
        "\\hline",
        head + " \\\\ \\hline",
        "\\endhead",
    ]
    for idx, (k, v) in enumerate(dict_procs.items(), 1):
        der = v.get("deroulement", [])
        codes = []
        for c in der:
            if c in sym:
                t, n = sym[c]
                codes.append(f"$r_{{{n}}}$" if t == "r" else f"$\\sigma_{{{n}}}$")
            else:
                codes.append(f"?{escape_latex(c)}")        # étape inconnue : signalée
        codes_str = " $\\to$ ".join(codes)
        clefs_str = " $\\to$ ".join(latex_breakable_key(c) for c in der)
        cost = procedure_cost(v, ops_df, ctrl_df, im_df)
        line = (
            f"$\\rho_{{{idx}}}$\\cKclabel{{{idx}}}{{{k}}} & {escape_latex(v.get('nom', ''))}"
            f" & {escape_latex(v.get('description', ''))} & {codes_str} & {clefs_str} & "
            + " & ".join(f"{cost[d]:.1f}" for d in DIMS)
        )
        if with_profil:
            pc = procedure_cost(v, ops_df, ctrl_df, im_df, profil_row)
            line += " & " + " & ".join(f"{pc[d]:.1f}" for d in DIMS)
        tex.append(line + " \\\\ \\hline")
    tex.append("\\end{longtable}\n")

    tex.append(
        "% Notation : $\\delta_n$ DEME, $r_i$ opérateur, $\\sigma_j$ contrôle, "
        "$\\rho_k$ procédure ; $c_M$ manipulation, $c_P$ perception, "
        "$c_{FE}$ fonctions exécutives."
    )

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
    DEME, opérateurs, contrôles et procédures, avec leurs coûts c_M, c_P, c_FE.

    Notation symbolique en caractères Unicode avec indices :
    DEME δ₁…, opérateurs r₁…, contrôles σ₁…, procédures ρ₁…
    Les procédures ont deux colonnes de déroulement : codes et clefs.

    Nécessite python-docx (pip install python-docx).
    """
    from docx import Document
    from docx.shared import Pt
    from docx.enum.section import WD_ORIENT

    with_profil = profil_row is not None
    cost_heads = [DIM_SHORT[d] for d in DIMS]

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

    def add_category_row(t, cat: str):
        """Ligne pleine largeur en gras pour une catégorie (cellules fusionnées)."""
        cells = t.add_row().cells
        merged = cells[0]
        for c in cells[1:]:
            merged = merged.merge(c)
        merged.text = cat
        for par in merged.paragraphs:
            for r in par.runs:
                r.bold = True

    def fill_row(t, vals: list):
        cells = t.add_row().cells
        for i, val in enumerate(vals):
            cells[i].text = str(val)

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
    t = add_table(["DEME", "Action observable"] + cost_heads)
    for code, row in im_df.iterrows():
        fill_row(t, [deme_unicode(code, im_df), _clean_text(row.get("label", code))]
                 + [f"{row[d]:.0f}" for d in DIMS])
    shrink(t)

    # ---- 2 et 3. Opérateurs et contrôles (même gabarit) ----
    def element_table(df, titre, lettre, col_a, col_b, head_a, head_b, symbole):
        doc.add_heading(titre, level=1)
        t = add_table([symbole, "Nom", head_a, head_b] + cost_heads)
        current_cat = None
        for k, row in df.iterrows():
            cat = _clean_text(row.get("categorie", "")).strip()
            if cat and cat != current_cat:
                current_cat = cat
                add_category_row(t, cat)
            num  = fmt_numero(row.get("numero", ""))
            cost = calc_nominal_cost([k], ops_df, ctrl_df, im_df)
            fill_row(t, [f"{lettre}{to_subscript(num)}",
                         _clean_text(row.get("nom", "")),
                         _clean_text(row.get(col_a, "")),
                         _clean_text(row.get(col_b, ""))]
                     + [f"{cost[d]:.1f}" for d in DIMS])
        shrink(t)

    element_table(ops_df,  "Opérateurs", "r", "finalite",   "scheme",
                  "Finalité", "Schème", "rᵢ")
    element_table(ctrl_df, "Contrôles",  "σ", "assertion1", "assertion2",
                  "Assertion 1", "Assertion 2", "σⱼ")

    # ---- 4. Procédures : deux colonnes de déroulement ----
    titre = "Procédures"
    if with_profil:
        titre += f" (profil : {profil_nom or 'profil actif'})"
    doc.add_heading(titre, level=1)
    headers = ["ρₖ", "Nom", "Description", "Déroulement (codes)", "Déroulement (clefs)"] + cost_heads
    if with_profil:
        headers += [f"{h} (profil)" for h in cost_heads]
    t = add_table(headers)

    sym = step_symbols(ops_df, ctrl_df)
    def code_of(c):
        if c in sym:
            typ, num = sym[c]
            return f"{'r' if typ == 'r' else 'σ'}{to_subscript(num)}"
        return f"?{c}"                                   # étape inconnue : signalée

    for idx, (k, v) in enumerate(dict_procs.items(), 1):
        der  = v.get("deroulement", [])
        cost = procedure_cost(v, ops_df, ctrl_df, im_df)
        vals = [
            f"ρ{to_subscript(idx)}",
            _clean_text(v.get("nom", "")),
            _clean_text(v.get("description", "")),
            " → ".join(code_of(c) for c in der),
            " → ".join(der),
        ] + [f"{cost[d]:.1f}" for d in DIMS]
        if with_profil:
            pc = procedure_cost(v, ops_df, ctrl_df, im_df, profil_row)
            vals += [f"{pc[d]:.1f}" for d in DIMS]
        fill_row(t, vals)
    shrink(t)

    # ---- Légende de la notation ----
    doc.add_paragraph()
    leg = doc.add_paragraph()
    leg.add_run("Notation : ").bold = True
    leg.add_run("δₙ = DEME, rᵢ = opérateur, σⱼ = contrôle, ρₖ = procédure. "
                "c_M = manipulation, c_P = perception, c_FE = fonctions exécutives.")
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
    # Champs du formulaire (pilotés par clef de widget)
    "form_clef":       "",
    "form_nom":        "",
    "form_desc":       "",
    "_flash":          [],
}
for _k, _v in _defaults.items():
    if _k not in st.session_state:
        st.session_state[_k] = _v


def flash(msg: str, kind: str = "success"):
    """Message affiché après le prochain rafraîchissement (survit à st.rerun)."""
    st.session_state._flash.append((kind, msg))

def request_form(clef: str = "", nom: str = "", desc: str = ""):
    """
    Demande le remplissage du formulaire au prochain passage.
    On ne peut pas modifier un widget déjà affiché dans le passage courant :
    la valeur est donc appliquée juste avant la création du formulaire.
    """
    st.session_state._form_pending = (clef, nom, desc)

def end_construction():
    """Termine la construction en cours et vide le formulaire."""
    st.session_state.pop("current_proc", None)
    request_form()


# ============================================================
# BARRE LATÉRALE
# ============================================================
st.sidebar.header("Fichiers de données")

ops_path  = st.sidebar.text_input("Opérateurs CSV",    value="operateurs.csv")
sig_path  = st.sidebar.text_input("Contrôles CSV",     value="controles.csv")
im_path   = st.sidebar.text_input("DEME CSV",          value="DEME.csv")
proc_path = st.sidebar.text_input("Procédures CSV",    value="procedures.csv")
prof_path = st.sidebar.text_input("Profils élèves CSV",value="profils.csv")
list_sep  = st.sidebar.text_input("Séparateur déroulement", value="|", max_chars=1) or "|"

display_mode = st.sidebar.radio(
    "Afficher le déroulement avec :",
    ["Clefs", "Noms"], horizontal=True
)

# --- Boutons chargement / fin ---
col_sb1, col_sb2 = st.sidebar.columns(2)
with col_sb1:
    load_clicked = st.button("⬇️ Charger", type="primary", width="stretch")
with col_sb2:
    if st.button("🛑 Finir", width="stretch",
                 help="Abandonne la procédure en cours de construction (rien n'est enregistré)."):
        end_construction()
        flash("Construction abandonnée.", "info")
        st.rerun()

if load_clicked:
    try:
        if Path(proc_path).exists():
            backup = backup_file(proc_path)
            flash(f"Sauvegarde de {proc_path} : {backup}", "info")
        im_df = load_inframaths(im_path)
        ops_new  = load_operateurs(ops_path, im_df.index.tolist())
        ctrl_new = load_controles(sig_path,  im_df.index.tolist())
        procs_new = load_procedures_dict(proc_path, list_sep=list_sep)
        if Path(prof_path).exists():
            profs_new = load_profils(prof_path)
            if profs_new.attrs.get("migrated"):
                flash(f"{prof_path} utilise d'anciens noms de colonnes : converti à la lecture "
                      "en mult_pe (perception) et mult_fe (fonctions exécutives). "
                      "Pensez à renommer ces colonnes dans le fichier.", "warning")
        else:
            create_profil_template(im_df, prof_path)
            profs_new = load_profils(prof_path)
            flash(f"Template profils créé : {prof_path}", "info")
        # Tout a été lu sans erreur : on remplace l'état d'un seul coup
        st.session_state.inframaths      = im_df
        st.session_state.operateurs      = ops_new
        st.session_state.controles       = ctrl_new
        st.session_state.dict_procedures = procs_new
        st.session_state.profils         = profs_new
        flash("Données chargées ✅")
        st.rerun()
    except Exception as e:
        st.error(f"Erreur de chargement : {e}")

# --- Sélecteur de profil ---
st.sidebar.divider()
st.sidebar.subheader("Profil élève")
if st.session_state.profils is not None:
    profil_options = ["Nominal"] + st.session_state.profils.index.tolist()
    st.session_state.profil_actif = st.sidebar.selectbox("Profil actif", profil_options)
else:
    st.session_state.profil_actif = "Nominal"
    st.sidebar.caption("Aucun profil chargé : coûts nominaux uniquement.")

# --- Affichage des boutons ---
st.sidebar.divider()
st.sidebar.subheader("Affichage grilles")
st.session_state.ops_cols = st.sidebar.slider("Colonnes opérateurs", 2, 10, st.session_state.ops_cols)
st.session_state.sig_cols = st.sidebar.slider("Colonnes contrôles",  2, 10, st.session_state.sig_cols)
st.session_state.btn_font = st.sidebar.slider(
    "Taille du texte des boutons", 0.50, 1.10, st.session_state.btn_font, step=0.05,
    help="Réduire si les libellés sont tronqués sur un écran peu résolu.",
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


# ============================================================
# RACCOURCIS — données chargées
# ============================================================
ops    = st.session_state.operateurs
ctrl   = st.session_state.controles
im_df  = st.session_state.inframaths
profs  = st.session_state.profils
data_ready = ops is not None and ctrl is not None and im_df is not None

ops_labels = ops["nom"].to_dict()   if isinstance(ops,  pd.DataFrame) else {}
sig_labels = ctrl["nom"].to_dict()  if isinstance(ctrl, pd.DataFrame) else {}
labels_all = {**ops_labels, **sig_labels}

profil_row = None
profil_nom = None
if profs is not None and st.session_state.profil_actif in profs.index:
    profil_row = profs.loc[st.session_state.profil_actif]
    profil_nom = _clean_text(profil_row.get("nom_profil", "")) or st.session_state.profil_actif

def save_all():
    """Enregistre procedures.csv (les comptes DEME sont recalculés au passage)."""
    save_procedures_csv(st.session_state.dict_procedures, proc_path,
                        list_sep=list_sep, ops_df=ops, ctrl_df=ctrl, im_df=im_df)


# --- Exports ---
st.sidebar.divider()
st.sidebar.subheader("Exports")

if st.sidebar.button("📤 Exporter en LaTeX", type="secondary", width="stretch"):
    if data_ready and st.session_state.dict_procedures:
        out_file = export_latex(ops, ctrl, im_df, st.session_state.dict_procedures,
                                profil_row, profil_nom)
        st.sidebar.success(f"Export LaTeX créé : {out_file}")
    else:
        st.sidebar.warning("Charger les données avant d'exporter.")

if st.sidebar.button("📄 Exporter en Word (.docx)", type="secondary", width="stretch"):
    if data_ready and st.session_state.dict_procedures:
        try:
            out_file = export_docx(ops, ctrl, im_df, st.session_state.dict_procedures,
                                   profil_row, profil_nom)
            st.sidebar.success(f"Export Word créé : {out_file}")
        except ModuleNotFoundError:
            st.sidebar.error("Module manquant : lancez « pip install python-docx » puis réessayez.")
    else:
        st.sidebar.warning("Charger les données avant d'exporter.")


# ============================================================
# INTERFACE PRINCIPALE
# ============================================================
st.title("Éditeur de procédures")

# Messages en attente (posés avant un st.rerun)
for _kind, _msg in st.session_state._flash:
    getattr(st, _kind, st.info)(_msg)
st.session_state._flash = []

# ---- Tableau des procédures existantes ----
st.subheader("Procédures existantes")

if st.session_state.dict_procedures and data_ready:
    dp = st.session_state.dict_procedures

    # Contrôles de cohérence : comptes DEME périmés, étapes inconnues
    stale = stale_procedures(dp, ops, ctrl, im_df)
    if stale:
        cw1, cw2 = st.columns([4, 1])
        cw1.warning(
            "Coûts stockés à mettre à jour (opérateurs, contrôles ou DEME modifiés "
            f"depuis l'enregistrement) : {', '.join(stale)}"
        )
        if cw2.button("🔄 Recalculer et enregistrer", width="stretch"):
            save_all()
            flash(f"Comptes DEME recalculés pour {len(stale)} procédure(s).")
            st.rerun()
    unknown = unknown_steps(dp, ops, ctrl)
    if unknown:
        st.error("Étapes inconnues (clef absente des opérateurs et contrôles) : "
                 + " ; ".join(f"{k} → {', '.join(v)}" for k, v in unknown.items()))

    rows = []
    for k, v in dp.items():
        der      = v.get("deroulement", [])
        der_disp = [labels_all.get(c, c) for c in der] if display_mode == "Noms" else der
        cost     = procedure_cost(v, ops, ctrl, im_df)
        row = {
            "clef":        k,
            "nom":         v["nom"],
            "description": v["description"],
            "déroulement": " → ".join(der_disp),
        }
        for d in DIMS:
            row[DIM_SHORT[d]] = round(cost[d], 1)
        if profil_row is not None:
            pc = procedure_cost(v, ops, ctrl, im_df, profil_row)
            for d in DIMS:
                row[f"{DIM_SHORT[d]} (profil)"] = round(pc[d], 1)
        rows.append(row)

    st.dataframe(pd.DataFrame(rows), width="stretch", height=300, hide_index=True)

    # Édition / suppression
    st.markdown("**Modifier ou supprimer une procédure existante**")
    proc_keys = list(dp.keys())
    edit_key  = st.selectbox("Sélectionner une procédure", proc_keys, key="edit_select")
    col_edit, col_del, col_conf = st.columns([2, 2, 2])
    with col_edit:
        if st.button("✏️ Éditer cette procédure"):
            existing = dp[edit_key]
            st.session_state.current_proc = {
                "clef":        edit_key,
                "nom":         existing["nom"],
                "description": existing["description"],
                "deroulement": list(existing["deroulement"]),
                "_editing":    True,
                "_orig_clef":  edit_key,
            }
            request_form(edit_key, existing["nom"], existing["description"])
            st.rerun()
    with col_conf:
        confirm = st.checkbox("Confirmer la suppression", key=f"confirm_del_{edit_key}")
    with col_del:
        if st.button("🗑️ Supprimer cette procédure", disabled=not confirm):
            del dp[edit_key]
            save_all()
            cur = st.session_state.get("current_proc")
            if cur and cur.get("_orig_clef") == edit_key:
                end_construction()
            flash(f"Procédure « {edit_key} » supprimée.")
            st.rerun()

elif not data_ready:
    st.info("Aucune donnée chargée. Utilisez le bouton ⬇️ Charger du panneau latéral.")
else:
    st.info("Aucune procédure enregistrée pour l'instant.")

st.divider()

# ---- Formulaire nouvelle / édition de procédure ----
# Valeurs demandées au passage précédent (Éditer, Finir, Enregistrer…)
if "_form_pending" in st.session_state:
    _c, _n, _d = st.session_state.pop("_form_pending")
    st.session_state.form_clef, st.session_state.form_nom, st.session_state.form_desc = _c, _n, _d

cur_proc = st.session_state.get("current_proc")
is_editing = bool(cur_proc and cur_proc.get("_editing"))
if is_editing:
    st.subheader(f"Éditer la procédure « {cur_proc.get('_orig_clef')} »")
else:
    st.subheader("Nouvelle procédure")

with st.form("form_new_proc", clear_on_submit=False):
    colA, colB = st.columns([1, 1])
    with colA:
        new_key  = st.text_input("Clé", key="form_clef")
        new_name = st.text_input("Nom", key="form_nom")
    with colB:
        new_desc = st.text_area("Description", key="form_desc", height=80)
    submit_label = "Mettre à jour clé, nom et description" if cur_proc else "Commencer la sélection"
    go_select = st.form_submit_button(submit_label, type="secondary")

if go_select:
    k_, n_, d_ = new_key.strip(), new_name.strip(), new_desc.strip()
    if not k_ or not n_:
        st.warning("La clé et le nom sont obligatoires.")
    elif list_sep in k_:
        st.warning(f"La clé ne doit pas contenir le séparateur « {list_sep} ».")
    else:
        st.session_state.current_proc = {
            "clef":        k_,
            "nom":         n_,
            "description": d_,
            "deroulement": list(cur_proc["deroulement"]) if cur_proc else [],
            "_editing":    is_editing,
            "_orig_clef":  cur_proc.get("_orig_clef") if cur_proc else None,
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
    st.info(f"**{mode_label}** : procédure `{cur['clef']}`")
    st.markdown(f"**Nom :** {cur['nom']}  \n**Description :** {cur['description']}")
    st.write("**Déroulement actuel :**", " → ".join(der_disp) or "—")

    if not data_ready:
        st.warning("Chargez les données pour afficher les opérateurs et contrôles.")
    else:
        # Métriques de coût en temps réel (une par dimension, pas de total)
        if cur["deroulement"]:
            cost = calc_nominal_cost(cur["deroulement"], ops, ctrl, im_df)
            mcols = st.columns(len(DIMS))
            for col, d in zip(mcols, DIMS):
                col.metric(f"{DIM_SHORT[d]} · {DIM_LABELS[d]}", f"{cost[d]:.1f}")
            if profil_row is not None:
                pc = calc_profil_cost(cur["deroulement"], ops, ctrl, im_df, profil_row)
                st.caption(
                    f"📊 Coût profil **{profil_nom}** : "
                    + " | ".join(f"{DIM_SHORT[d]} {pc[d]:.1f}" for d in DIMS)
                )

        # Grilles de boutons, chacune avec son propre défilement
        inject_button_css(st.session_state.get("btn_font", 0.70))
        show_cat = st.session_state.get("show_cat", True)
        grid_height = st.session_state.get("grid_height", 500)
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
        if st.button("↩️ Retirer le dernier élément", disabled=not cur["deroulement"]):
            cur["deroulement"].pop()
            st.rerun()

    # Bouton enregistrer
    st.write("")
    _, c2, _ = st.columns([1, 1, 1])
    with c2:
        if st.button("✅ Enregistrer la procédure", type="primary", disabled=not data_ready):
            dp   = st.session_state.dict_procedures
            clef = cur["clef"]
            orig = cur.get("_orig_clef")
            if clef in dp and clef != orig:
                # Évite d'écraser silencieusement une autre procédure
                st.error(f"La clé « {clef} » est déjà utilisée par une autre procédure. "
                         "Changez la clé (formulaire ci-dessus) ou éditez cette procédure.")
            else:
                if orig and orig != clef and orig in dp:
                    # Renommage : la procédure garde sa place dans l'ordre
                    st.session_state.dict_procedures = dp = {
                        (clef if k == orig else k): v for k, v in dp.items()
                    }
                dp[clef] = {
                    "nom":         cur["nom"],
                    "description": cur["description"],
                    "deroulement": list(cur["deroulement"]),
                }
                save_all()
                end_construction()
                msg = f"Procédure « {clef} » enregistrée et CSV mis à jour ✅"
                if orig and orig != clef:
                    msg += f" (renommée depuis « {orig} »)"
                flash(msg)
                st.rerun()
