# Atelier Encyclopédique Universel — `warframe_lore/v1`

Pipeline universel de collecte multi-sources, d'extraction de graphe de connaissances par IA et de synthèse d'encyclopédie **Obsidian** interconnectée (**Scraper v1 → GraphEngine → ObsidianSynthesizer**).

> **Contrainte d'universalité stricte** : aucune constante, règle ou source propre à un univers particulier n'est codée en dur dans `warframe_lore/v1/`. Le moteur fonctionne à l'identique pour n'importe quel jeu vidéo, roman, film, série, manga ou jeu de rôle, piloté par la configuration utilisateur et un fichier déclaratif [`configs/blueprint.default.yaml`](configs/blueprint.default.yaml).

---

## 1. Architecture en 4 étapes (Hexagonale / DDD)

```mermaid
flowchart LR
    U["Nom d'univers + Seeds URLs / Fichiers"] --> S1["Étape 1 : Scraper v1<br/>Collecte multi-sources"]
    S1 -->|"exports_bruts/ + chunks.jsonl"| S2["Étape 2 : GraphEngine<br/>Map-Reduce IA + Louvain"]
    S2 -->|"graph_store/graph.json"| S3["Étape 3 : ObsidianSynthesizer<br/>Synthèse hybride sourcée"]
    S3 --> S4["Étape 4 : Vault Obsidian<br/>7+1 domaines interconnectés"]
```

### Étape 1 — Collecte multi-sources maximale & Typage Modal (`scraper/` + `modalities/`)
- **4 modalités universelles dès l'ingestion** (`modalities/classifier.py`, `RawArchiveStore`) :
  - `narrative_article` : pages wiki, résumés d'arcs, articles encyclopédiques.
  - `primary_archive` : textes primaires intacts (entrées de codex, journaux, lettres, fragments, transcriptions). **Jamais compactés**, conservés intacts dans `synthese_ia/raw_archives.json` et indexés par entité.
  - `dialogue_graph` : arbres de dialogues structurés (`*.dialogue.json`, Twine, Ink, scripts de quêtes + dictionnaires `i18n` `en`/`fr`) normalisés vers un schéma universel `(node_id, speaker, text, choices[], conditions[], state_deltas[])`.
  - `media_feed` : pages médias officielles (webcomics, actualités, transcriptions de trailers, dossiers de mise à jour).
- **4 grandes familles d'adaptateurs** (`SourceConnectorPort`) :
  1. **Wikipédia** (`MediaWikiConnector` sur `wikipedia.org/w/api.php`).
  2. **Wikis communautaires** (Fandom / MediaWiki générique : pages, catégories équilibrées, transcriptions et conversion des attributs d'infobox `| clé = valeur` en listes Markdown).
  3. **Sites officiels HTML / SPA** (`HtmlConnector`, `SitemapConnector`, `FeedConnector`, `PlaywrightConnector` optionnel, respect `robots.txt` et `ETag`).
  4. **Dépôts GitHub & fichiers locaux** (`GithubRepoConnector` via API `contents` récursive `.md/.json/.jsonl/.yaml/.csv/.txt`, support `GITHUB_TOKEN`, miroirs et manifeste incrémental `sha` ; `GithubDirectoryConnector` ; `LocalDirectoryConnector`).
- **Sorties brutes explicites (`exports_bruts/`)** :
  - `corpus_stream_rag.jsonl` (flux principal d'ingestion IA), `corpus_brut_complet.json`, `catalogue_metadonnees.csv`, `catalogue_extraits.md`, `index_urls.sql`, `import_nosql_collection.json`, accompagnés de `chunks.jsonl`, `manifest.json` (SHA-256) et `synthese_ia/raw_archives.json`.

### Étape 2 — Ingestion & Graphe de Connaissances (`graph_engine/`)
- **Triage encyclopédique universel & déduplication inter-miroirs** (`graph_engine/triage/`) :
  - Filtrage déterministe ultra-rapide (`~1 s` sur `11 000` chunks) réservé à la **Passe A** (découverte d'entités et relations), sans jamais altérer les archives primaires conservées dans `RawArchiveStore`.
  - Typage strict piloté par blueprint (`exclude_categories`, `exclude_name_patterns`, `reclassify_excluded_to`) empêchant les objets/variantes d'équipement d'entrer dans `03_Personnages/`, et fusion automatique des micro-communautés Louvain partageant le même arc ou la même ère.
- **Map-Reduce incrémental haute vitesse** via `LlmPort` (`OpenAiCompatLlmAdapter`) et `GraphStorePort` (`JsonGraphStore`) :
  - Protocole filaire tabulaire compact (`E|` / `R|`) réduisant de ~3× les tokens générés par rapport au JSON verbeux, tout en restant 100 % rétro-compatible JSON (`json_salvage.py`).
  - Cache KV du prompt système (`cache_prompt: true`), désactivation automatique des blocs `<think>` (`chat_template_kwargs.enable_thinking = false`), et parallélisme auto-adaptatif (`detect_parallel_slots` interrogeant `/props` pour exploiter `-np 2..4`).
  - Arbitrage IA groupé des conflits inter-sources (`scraper/truth/` + onglet **`Conflits`** → **`Analyser les conflits`** / **`Arbitrer par IA`**), distinguant les vraies contradictions factuelles des simples oppositions narratives entre personnages.

### Étape 3 — Synthèse à Deux Vitesses, Dialogues Mermaid & Grimoire (`synthesizer/`)
- **Deux modes de rédaction complémentaires** (`depth_mode`) :
  - **`fast_batch`** : rédaction encyclopédique IA groupée par lots de 8 fiches en parallèle (~3 min 30 à 6 min sur GPU local `Qwen3-8B`).
  - **`deep_rag`** : rédaction profonde section par section assistée par retriever hybride local (BM25 + index d'entités sur `RawArchiveStore` et `DialogueGraph`), pilotée par `narrator_persona`.
- **Compilateur déterministe `DialogueGraph -> Mermaid` (`0` appel LLM)** (`synthesizer/grimoire/dialogue_mermaid.py`) :
  - Compression des chaînes linéaires sans choix, conservation explicite des embranchements, conditions (`CheckBoolean` / `CheckMultiBoolean`) et impacts (`ChemistryDelta`, drapeaux, fins), plus callout repliable `> [!quote]- Transcription complète` contenant l'intégrale verbatim.
- **Auto-linker chirurgical & Double Sortie Native (`Vault` + `GrimoireCompiler`)** :
  - Protection stricte des chemins techniques (`/Folder/Sub/Item`), URLs, blocs Mermaid/code, titres et frontmatter YAML, avec liste générique de stopwords.
  - Assemblage déterministe (`< 1 s`) du Vault en un **Méga-Grimoire unique** (`Grimoire_Complet.md` : couverture, sommaire général ancré et les 7+1 livres ordonnés).

### Étape 4 — Les 7+1 livrables du Vault Obsidian (`configs/blueprint.default.yaml`)

| Dossier | Contenu généré |
|---|---|
| `01_Chronologie/` | `_Index.md` (frise triée par ères et DAG causal `PRECEDES`/`TRIGGERS`/`CONSEQUENCE_OF`), `chronologie.canvas`, diagramme Mermaid causal et fiches d'événements détaillant acteurs et factions. |
| `02_Histoire_et_Arcs/` | `00_Vue_Globale.md` + `00_Vue_Globale.canvas` (histoire globale), `_Index.md`, fiches d'arcs principaux, sous-arcs (`SUB_ARC_OF`) et communautés narratives. |
| `03_Personnages/` | Biographie complète, psychologie/motivations/évolution, actions majeures et mineures, tableau « Qui est qui » + mini-graphe Mermaid. |
| `04_Factions/` | Histoire, idéologie, philosophie, objectifs, relations inter-factions et liste complète des membres connus. |
| `05_Systeme_Politique/` | `00_Situation_Politique.md` (équilibres de pouvoir, conflits, transitions) + fiches par régime politique des origines à l'état actuel. |
| `06_Concepts/` | Concepts scientifiques, technologiques, philosophiques ou surnaturels (réels ou fictifs) et leur rôle dans le récit. |
| `07_Lexique/` | `_Index.md` (glossaire alphabétique exhaustif A–Z) + fiches terminologiques maillées vers concepts, factions et événements. |
| `08_Lieux/` | Encyclopédie géographique et cosmologique des lieux de l'univers. |

---

## 2. Utilisation

### Application Desktop (`PySide6` / `AtelierV1.exe`)
```powershell
# Depuis l'exécutable autonome empaqueté :
.\warframe_lore\v1\AtelierV1.exe

# Ou depuis l'environnement Python :
uv run --no-sync python -m warframe_lore.v1.scraper.UI.launcher
```
1. Créez ou sélectionnez un **Univers** dans la barre latérale.
2. Ajoutez des sources via **Découvrir** ou **`+ Ajouter une source`** / **`+ Ajouter un candidat`** (URL Wiki, Wikipédia, site web, dépôt GitHub, fichier ou dossier local).
3. Lancez **Exécuter** avec le **Couplage RAG** activé.
4. Ouvrez l'onglet **`Data`** → **`Traiter par IA & Rédiger`** :
   - Cliquez sur **`Auto local`** (détecte automatiquement `llama-server` `:8080`, `LM Studio` `:1234`, `Ollama` `:11434`) ou **`Tester & lister`**.
   - Ajustez **`Chunks / appel`** (recommandé : `6` à `8` pour `-c 8192`) et **`Appels LLM max`** (ex. `50` à `100` par passe incrémentale, ou `0` pour illimité).
   - Pendant l'exécution, cliquez à tout moment sur **`⏹ Arrêter (...)`** pour stopper proprement après le lot en cours tout en générant immédiatement le graphe et le Vault acquis.

### Interface en ligne de commande (`aval_cli.py`)
```powershell
# Manifeste déclaratif d'univers (Vault Obsidian + Méga-Grimoire en 1 commande) :
uv run --no-sync python -m warframe_lore.v1.aval_cli `
  --manifest .\warframe_lore\v1\configs\universe.example.yaml `
  --endpoint http://127.0.0.1:8080/v1 `
  --model Qwen3-8B-Q5_K_M.gguf

# Pipeline complet (Étapes 1 à 4) depuis un nom d'univers et des URLs de départ :
uv run --no-sync python -m warframe_lore.v1.aval_cli `
  --universe "NomUnivers" `
  --seed "https://en.wikipedia.org/wiki/..." `
  --seed "https://github.com/org/repo" `
  --vault-dir .\mon_vault `
  --mega-grimoire .\out\Grimoire_Complet.md `
  --depth-mode deep_rag `
  --endpoint http://127.0.0.1:8080/v1 `
  --model Qwen3-8B-Q5_K_M.gguf

# Étapes aval seules (Étapes 2 à 4) sur un dossier run-* existant :
uv run --no-sync python -m warframe_lore.v1.aval_cli `
  --export-dir .\warframe_lore\v1\data\exports\mon_univers\run-... `
  --store-dir .\graph_store `
  --vault-dir .\mon_vault `
  --endpoint http://127.0.0.1:8080/v1 `
  --model Qwen3-8B-Q5_K_M.gguf
```

---

## 3. Recommandations pour `llama-server.exe` (`Qwen3-8B`)

Exemple de lancement serveur optimal avec **2 slots parallèles (`-np 2 -c 14336`)**, quantification KV `q8_0` et Flash Attention (permet un traitement complet d'un univers de >600 documents en **~4 à 6 minutes** sur une RTX 4060 8 Go) :
```powershell
$env:PATH = "C:\ProgramData\ajean\backends\engine\b12257\runtime;$env:PATH"
llama-server.exe -m Qwen3-8B-Q5_K_M.gguf -ngl 999 -c 14336 -b 2048 -ub 512 -np 2 `
  --host 127.0.0.1 --port 8080 -ctk q8_0 -ctv q8_0 --reasoning off --flash-attn on
```
- **Endpoint dans l'application** : `http://127.0.0.1:8080/v1` (avec `-np 1 -c 8192`, le pipeline s'adapte automatiquement à 1 slot et termine en ~6 minutes).
- **Rédaction encyclopédique IA groupée** : activée par défaut, elle rédige les synthèses narratives par lots de 8 fiches centrales tout en générant instantanément l'ensemble du maillage Obsidian.

---

## 4. Qualité, Tests & Build

```powershell
# Lint Ruff (0 erreur)
uv run --no-sync ruff check warframe_lore/v1 tests/v1

# Vérification de typage statique Pyright
uv run --no-sync pyright warframe_lore/v1

# Suite complète de tests unitaires et bout-en-bout v1
uv run --no-sync pytest tests/v1

# Mise à jour de la carte structurelle Graphify
graphify update warframe_lore/v1 --force

# Build de l'exécutable autonome Windows AtelierV1.exe
$env:PYTHONPATH=".venv\Lib\site-packages;."
python -m PyInstaller --noconfirm --onefile --windowed --name AtelierV1 `
  --paths .venv/Lib/site-packages --collect-submodules warframe_lore.v1 `
  --add-data "warframe_lore/v1/configs/blueprint.default.yaml;warframe_lore/v1/configs" `
  --add-data "warframe_lore/v1/configs/blueprints/encyclopedia_7_books.yaml;warframe_lore/v1/configs/blueprints" `
  --workpath warframe_lore/v1/build --distpath warframe_lore/v1 `
  --specpath warframe_lore/v1/build warframe_lore/v1/scraper/UI/launcher.py
```

Documentation complémentaire dans [`docs/v1/`](../../docs/v1/) :
- [`ATLAS.md`](../../docs/v1/ATLAS.md) — Spécification de l'atelier de collecte multi-univers.
- [`AVAL.md`](../../docs/v1/AVAL.md) & [`AVAL_ARCHITECTURE.md`](../../docs/v1/AVAL_ARCHITECTURE.md) — Détails internes de `GraphEngine` et `ObsidianSynthesizer`.
