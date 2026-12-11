# Mode d'emploi — Éditeur de procédures cKc

Ce document explique, pas à pas, comment installer et utiliser l'application, même sans connaissance préalable de Python ou des environnements de développement. Suivez les sections dans l'ordre la première fois.

Il couvre deux systèmes d'exploitation (Ubuntu et Windows) et deux façons de gérer l'environnement Python : avec `venv` (léger, intégré à Python) ou avec Anaconda (section 8). Choisissez l'une des deux méthodes, pas les deux.

---

## 1. Vue d'ensemble

Le projet comporte deux outils complémentaires :

L'**application d'édition** (`app_procedures.py`) : une interface visuelle, ouverte dans le navigateur, pour construire des procédures (enchaînements d'opérateurs et de contrôles), visualiser leur coût et exporter le tout en LaTeX.

Le **carnet d'analyse** (`methodo.ipynb`) : un notebook Python pour calculer les coûts en détail, les croiser avec des profils d'élèves et produire des graphiques radar. Il s'utilise dans un second temps, pour l'analyse.

Les deux s'appuient sur les mêmes fichiers de données au format CSV (des tableaux texte).

---

## 2. Installation avec venv (à faire une seule fois)

Cette section décrit la méthode recommandée, avec `venv`. Si vous préférez utiliser Anaconda, passez directement à la section 8.

### 2.1. Vérifier que Python est installé

Ouvrez un terminal. Sous Ubuntu : `Ctrl+Alt+T`, ou dans VSCodium menu Terminal → Nouveau terminal. Sous Windows : dans VSCodium, menu Terminal → Nouveau terminal (le terminal PowerShell s'ouvre en bas).

Tapez, selon votre système :

```bash
python3 --version      # Ubuntu
```

```powershell
python --version       # Windows
```

Si un numéro de version s'affiche (par exemple `Python 3.12`), Python est présent. Sinon, installez-le : sous Ubuntu via la logithèque, sous Windows depuis python.org (en cochant « Add Python to PATH » lors de l'installation). Si sous Windows la commande ouvre le Microsoft Store, c'est que Python n'est pas installé.

### 2.2. Créer un environnement isolé

Un « environnement virtuel » est un dossier qui contient une installation de Python dédiée au projet, pour éviter que les bibliothèques n'entrent en conflit avec le reste du système.

Sous Ubuntu, on le crée **hors** du dossier synchronisé (Nextcloud), pour qu'il ne soit pas copié entre machines :

```bash
python3 -m venv ~/venvs/ckc
```

Sous Windows, on peut le créer dans le dossier du projet (il est exclu de Git par le fichier `.gitignore`, donc sans risque pour le dépôt) :

```powershell
python -m venv .venv
```

### 2.3. Activer l'environnement

À chaque session de travail, il faut **activer** l'environnement avant de lancer l'application.

Sous Ubuntu :

```bash
source ~/venvs/ckc/bin/activate
```

Sous Windows (PowerShell) :

```powershell
.\.venv\Scripts\Activate.ps1
```

Une fois activé, le début de la ligne du terminal affiche `(ckc)` ou `(.venv)`. C'est le signe que tout est prêt.

Remarque Windows : si l'activation échoue avec un message de « politique d'exécution » (execution policy), tapez une fois la commande suivante, confirmez par `O`, puis réessayez l'activation :

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

### 2.4. Installer les bibliothèques nécessaires

Toujours dans le terminal, avec l'environnement activé :

```bash
pip install streamlit pandas matplotlib numpy python-docx
```

Cette étape se fait une seule fois. Elle télécharge les outils dont l'application a besoin.

---

## 3. Lancer l'application d'édition

Placez-vous d'abord dans le dossier du projet (celui qui contient `app_procedures.py` et les fichiers CSV). Par exemple :

```bash
cd ~/chemin/vers/cKc_python
```

Activez l'environnement si ce n'est pas déjà fait (voir 2.3), puis lancez :

```bash
streamlit run app_procedures.py
```

Une page s'ouvre automatiquement dans votre navigateur, à l'adresse `http://localhost:8501`. Si elle ne s'ouvre pas seule, copiez cette adresse dans votre navigateur.

Important : une application Streamlit se lance **toujours** avec `streamlit run`, jamais avec `python app_procedures.py`. Le bouton « exécuter » (▶) de VSCodium utilise `python` et provoquera une erreur ; passez par le terminal.

Pour arrêter l'application, revenez dans le terminal et appuyez sur `Ctrl+C`.

---

## 4. Utiliser l'application

### 4.1. Charger les données

Au premier affichage, la colonne de gauche (la « barre latérale ») liste les fichiers à charger : opérateurs, contrôles, DEME, procédures, profils élèves. Les noms par défaut correspondent aux fichiers du projet. Si vos fichiers portent d'autres noms, corrigez les champs.

Cliquez ensuite sur le bouton **⬇️ Charger**. Un message de confirmation vert apparaît. Les listes d'opérateurs et de contrôles deviennent alors disponibles.

À noter : à chaque chargement, une copie de sauvegarde du fichier de procédures est automatiquement créée dans un sous-dossier `backup/`, par sécurité.

### 4.2. Comprendre l'écran principal

La partie centrale montre d'abord le **tableau des procédures existantes**, avec pour chacune son coût selon trois dimensions : c_M (manipulation), c_P (perception) et c_FE (fonctions exécutives). Il n'y a pas de total : les trois dimensions ne s'additionnent pas.

Si des opérateurs, contrôles ou DEME ont été modifiés depuis l'enregistrement d'une procédure, un avertissement liste les procédures dont le coût stocké est périmé, avec un bouton **🔄 Recalculer et enregistrer**. Un message signale aussi les étapes dont la clef n'existe plus.

En dessous se trouvent les zones pour créer ou modifier une procédure.

### 4.3. Créer une nouvelle procédure

Repérez la section **Nouvelle procédure**. Renseignez une **clé** (identifiant court et unique, sans espace, par exemple `proc_carre_1`) et un **nom** (libellé lisible). La description est facultative. Ces deux champs, clé et nom, sont obligatoires.

Cliquez sur **Commencer la sélection**. Une zone de construction apparaît, avec les opérateurs et les contrôles présentés sous forme de boutons portant la clef abrégée (le nom complet s'affiche au survol). Une case colorée marque le début de chaque catégorie.

Chaque clic sur un bouton **ajoute l'élément correspondant à la fin du déroulement**. Le déroulement en cours et le coût s'actualisent en temps réel au-dessus des boutons.

Si vous vous trompez, le bouton **↩️ Retirer le dernier élément** annule le dernier ajout.

Quand la procédure est complète, cliquez sur **✅ Enregistrer la procédure**. Elle est ajoutée au tableau et le fichier `procedures.csv` est mis à jour.

### 4.4. Modifier ou supprimer une procédure

Sous le tableau, un menu déroulant permet de choisir une procédure existante. Le bouton **✏️ Éditer** recharge son contenu dans la zone de construction (vous pouvez alors ajouter ou retirer des étapes, puis réenregistrer). En édition, vous pouvez aussi changer la clé : la procédure est alors renommée, sans doublon. Le bouton **🗑️ Supprimer** ne s'active qu'après avoir coché « Confirmer la suppression », puis retire la procédure du CSV.

Par sécurité, l'enregistrement est refusé si la clé d'une nouvelle procédure est déjà utilisée : une procédure existante n'est jamais écrasée sans le vouloir.

### 4.5. Réglages d'affichage (barre latérale)

Plusieurs réglages facilitent le confort d'usage : le nombre de colonnes de boutons, la taille du texte des boutons, l'affichage des séparateurs de catégorie, et la hauteur de la zone de boutons (presets Compact / Moyen / Grand / Très grand). La zone de boutons dispose d'un ascenseur interne : le déroulement et les coûts restent visibles en haut pendant que vous faites défiler les boutons.

### 4.6. Appliquer un profil d'élève

Si un fichier de profils est chargé, un menu **Profil actif** apparaît dans la barre latérale. En choisissant un élève, le tableau et les métriques affichent, en plus du coût nominal, le coût ajusté à ce profil. « Nominal » correspond au coût de référence, sans ajustement.

### 4.7. Exporter (LaTeX et Word)

La barre latérale propose deux exports, dans une section « Exports ».

Le bouton **📤 Exporter en LaTeX** génère un fichier `.tex` horodaté dans le dossier du projet. Il contient les tableaux des DEME, des opérateurs, des contrôles et des procédures, avec leurs coûts. Si un profil est actif, ses coûts ajustés figurent également. Les DEME y sont notés δ₁, δ₂, etc. (commande `\delta` en LaTeX).

Le bouton **📄 Exporter en Word (.docx)** génère un document Word horodaté contenant les mêmes quatre tableaux que l'export LaTeX (DEME, opérateurs, contrôles, procédures), en notation δ, r, σ, ρ. Le tableau des procédures a deux colonnes de déroulement : les codes (r₂ → σ₁₈) et les clefs. Si un profil est actif, trois colonnes de coûts ajustés s'ajoutent, et le sous-titre indique le profil appliqué. Cet export nécessite la bibliothèque `python-docx` (voir 2.4) ; si elle manque, le bouton affiche un message invitant à l'installer.

Dans les deux cas, chaque export crée un nouveau fichier horodaté sans écraser les précédents.

---

## 5. Éditer les fichiers CSV

Les données (opérateurs, contrôles, DEME, profils) se modifient dans un tableur. Deux recommandations importantes :

Enregistrez toujours vos fichiers en **UTF-8**, pour préserver les accents. Dans LibreOffice : Enregistrer sous → cocher « Éditer les paramètres du filtre » → choisir l'encodage Unicode (UTF-8).

**Fermez le fichier dans le tableur avant de le charger dans l'application** ou de le sauvegarder sur GitHub. Un fichier ouvert dans LibreOffice crée un fichier de verrouillage temporaire qui peut gêner.

Si vous cherchez un éditeur plus léger que LibreOffice sous Windows, Modern CSV ou Rons CSV Editor sont de bonnes options, à condition de vérifier qu'ils lisent bien l'UTF-8 et utilisent la virgule comme séparateur.

Rappel sur la structure : chaque DEME est identifié par une **clé** (par exemple `deme_clic_simple`). Ce sont ces clés qui servent d'en-têtes aux colonnes de décompte dans `operateurs.csv` et `controles.csv`, et qui assurent la correspondance entre les fichiers. Ne renommez donc une clé de DEME qu'en la changeant partout de façon cohérente.

---

## 6. Sauvegarder son travail sur GitHub

Le projet est versionné avec Git et hébergé sur GitHub. Après une session de travail, pour sauvegarder vos modifications en ligne, ouvrez un terminal dans le dossier du projet et lancez, dans l'ordre :

```bash
git add .
git commit -m "Description courte de ce qui a changé"
git push
```

Rappel : fermez vos CSV dans le tableur avant de faire cela.

Vous pouvez également utiliser l'onglet de gestion de version intégré à VSCodium (icône en forme de branches, dans la barre de gauche), qui propose les mêmes actions par boutons.

### 6.1. Travail à plusieurs

Quand plusieurs personnes travaillent sur le dépôt, chacune a sa propre copie locale (obtenue par un clonage), et c'est GitHub qui fait le pont : on ne partage jamais directement le dossier entre deux personnes.

Le réflexe à prendre : **récupérer les changements des autres avant de commencer** (bouton « Pull » dans VSCodium ou GitHub Desktop, ou `git pull` en terminal), et pousser régulièrement son propre travail.

Si, au moment de pousser, un message signale que « le dépôt distant contient des commits plus récents » (*newer commits on remote*), cela veut dire qu'une autre personne a poussé entre-temps. Faites d'abord un **Pull** : cela récupère et fusionne son travail avec le vôtre, sans rien perdre. Si vous avez modifié des fichiers différents, la fusion est automatique. Si vous avez modifié les mêmes lignes des mêmes fichiers, Git signale un « conflit » à résoudre manuellement (demandez de l'aide si cela se présente). Ensuite seulement, poussez.

---

## 7. En cas de problème

**« streamlit : commande introuvable » / « n'est pas reconnu »** — l'environnement n'est pas activé. Relancez l'activation (voir 2.3).

**« No module named streamlit »** — soit l'environnement n'est pas activé, soit les bibliothèques n'ont pas été installées (voir 2.4).

**Les listes d'opérateurs ne s'affichent pas** — vous n'avez pas cliqué sur **⬇️ Charger**, ou un nom de fichier dans la barre latérale ne correspond pas à un fichier réellement présent dans le dossier.

**Les accents s'affichent mal** — le fichier n'est pas en UTF-8. Réenregistrez-le dans ce format.

**Erreur mentionnant `height` ou `st.container`** — votre version de Streamlit est trop ancienne. Mettez-la à jour avec `pip install --upgrade streamlit`.

**Erreur `numpy.core.multiarray failed to import` ou conflit numpy/pandas** — vous mélangez deux installations de Python (par exemple le Python système et un environnement). Assurez-vous d'avoir activé le bon environnement avant de lancer, et que Streamlit y est bien installé.

**L'export Word affiche « Module manquant »** — la bibliothèque `python-docx` n'est pas installée dans l'environnement actif. Lancez `pip install python-docx` (environnement activé), puis réessayez.

---

## 8. Usage avec Anaconda

Anaconda est une distribution de Python qui gère ses propres environnements avec l'outil `conda`, à la place de `venv`. Si Anaconda est déjà installé sur votre machine, vous pouvez l'utiliser au lieu de la méthode des sections 2 et 3. **N'utilisez qu'une seule des deux méthodes** pour un même projet, afin d'éviter les conflits de bibliothèques.

### 8.1. Créer l'environnement conda

Ouvrez un terminal Anaconda (« Anaconda Prompt » sous Windows) ou le terminal de VSCodium si conda y est reconnu. Créez un environnement dédié au projet, avec un nom clair :

```bash
conda create -n ckc python=3.12
```

Confirmez par `o` (ou `y`) lorsque c'est demandé.

### 8.2. Activer l'environnement

```bash
conda activate ckc
```

Le début de la ligne affiche alors `(ckc)`.

### 8.3. Installer les bibliothèques

De préférence depuis le canal conda-forge, qui fournit des versions cohérentes entre elles :

```bash
conda install -c conda-forge streamlit pandas matplotlib numpy python-docx
```

Si conda ne trouve pas un paquet, vous pouvez utiliser `pip` **à l'intérieur** de l'environnement conda activé, mais évitez de mélanger les deux sources pour un même paquet.

### 8.4. Lancer l'application

Placez-vous dans le dossier du projet, l'environnement `ckc` étant activé, puis :

```bash
streamlit run app_procedures.py
```

### 8.5. Recommandations et pièges

Préférez un environnement **nommé** (`conda create -n ckc`), qui est stocké dans votre installation Anaconda, plutôt qu'un environnement placé dans un dossier `.conda` à l'intérieur du projet. Un environnement local dans le dossier du projet risque d'être synchronisé par Nextcloud et de se corrompre d'une machine à l'autre.

Sélectionnez le bon interpréteur dans VSCodium : ouvrez la palette de commandes (`Ctrl+Shift+P`), tapez « Python: Select Interpreter » et choisissez l'environnement `ckc`. Cela garantit que le terminal et les outils utilisent la bonne version de Python.

Ne lancez jamais l'application avec le Python de base d'Anaconda (l'environnement `base`) si les bibliothèques y sont absentes : c'est la cause typique de l'erreur `No module named streamlit` ou des conflits numpy/pandas. Activez toujours l'environnement `ckc` d'abord.
