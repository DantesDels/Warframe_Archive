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

### Étape 1 — Collecte multi-sources maximale (`scraper/`)
- **4 grandes familles d'adaptateurs** (`SourceConnectorPort`) :
  1. **Wikipédia** (`MediaWikiConnector` sur `wikipedia.org/w/api.php`).
  2. **Wikis communautaires** (Fandom / MediaWiki générique : pages, catégories équilibrées, transcriptions et conversion des attributs d'infobox `| clé = valeur` en listes Markdown).
  3. **Sites officiels HTML / SPA** (`HtmlConnector`, `SitemapConnector`, `FeedConnector`, `PlaywrightConnector` optionnel, respect `robots.txt` et `ETag`).
  4. **Dépôts GitHub & fichiers locaux** (`GithubRepoConnector` via API `contents` récursive `.md/.json/.jsonl/.yaml/.csv/.txt`, support `GITHUB_TOKEN`, miroirs et manifeste incrémental `sha` ; `GithubDirectoryConnector` ; `LocalDirectoryConnector`).
- **Sorties brutes explicites (`exports_bruts/`)** :
  - `corpus_stream_rag.jsonl` (flux principal d'ingestion IA), `corpus_brut_complet.json`, `catalogue_metadonnees.csv`, `catalogue_extraits.md`, `index_urls.sql`, `import_nosql_collection.json`, accompagnés de `chunks.jsonl` et `manifest.json` (SHA-256).

### Étape 2 — Ingestion & Graphe de Connaissances (`graph_engine/`)
- **Map-Reduce incrémental** via le port agnostique `LlmPort` (`OpenAiCompatLlmAdapter`) et persistance `GraphStorePort` (`JsonGraphStore`) :
  - Cache du prompt système (`system_prompt` + `cache_prompt`) pour réutiliser le cache KV sur `llama-server`.
  - Références de provenance compactes (`C0`, `C1`, … résolues vers les `chunk_id` exacts) réduisant de ~60 % les tokens générés par lot.
  - Récupération déterministe de JSON tronqué (`json_salvage.py`) et nettoyage automatique des balises `<think>...</think>` (Qwen3 / DeepSeek).
  - Fusion d'alias, déduplication des faits/relations et détection de communautés de Louvain (`analysis.py`).

### Étape 3 — Rédaction sourcée & Maillage (`synthesizer/`)
- **Zéro hallucination** : rédaction exclusivement à partir des faits et attributs sourcés du graphe (`source_id`).
- **Mode hybride ou déterministe** : prose encyclopédique rédigée par LLM (avec repli déterministe instantané) + génération Python déterministe des tableaux relationnels, mini-graphes **Mermaid**, cartes **`.canvas` Obsidian** (JSON valide), auto-linking `[[Nom_Officiel|Alias]]` (ignorant frontmatter, titres et blocs de code), callouts `> [!cite]- Sources` et synchronisation incrémentale respectant `locked: true`.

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
# Pipeline complet (Étapes 1 à 4) depuis un nom d'univers et des URLs de départ :
uv run --no-sync python -m warframe_lore.v1.aval_cli `
  --universe "NomUnivers" `
  --seed "https://en.wikipedia.org/wiki/..." `
  --seed "https://github.com/org/repo" `
  --vault-dir .\mon_vault `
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

Exemple de lancement serveur optimal (`-c 8192`, quantification KV `q8_0`, Flash Attention) :
```powershell
llama-server.exe -m Qwen3-8B-Q5_K_M.gguf -ngl 999 -c 8192 -b 2048 -ub 512 -np 1 `
  --host 127.0.0.1 --port 8080 -ctk q8_0 -ctv q8_0 --reasoning off --flash-attn on
```
- **Endpoint dans l'application** : `http://127.0.0.1:8080/v1` (si `--host 127.0.0.1` est utilisé, n'utilisez pas l'IP LAN de la machine).
- **Passes incrémentales rapides** : laissez la case *« Rédaction narrative IA par fiche »* décochée pendant vos passes d'extraction de graphe (le Vault s'écrit en `< 1 s` en fin de passe), puis cochez-la uniquement lors de la passe finale de polissage littéraire.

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
  --workpath warframe_lore/v1/build --distpath warframe_lore/v1 `
  --specpath warframe_lore/v1/build warframe_lore/v1/scraper/UI/launcher.py
```

Documentation complémentaire dans [`docs/v1/`](../../docs/v1/) :
- [`ATLAS.md`](../../docs/v1/ATLAS.md) — Spécification de l'atelier de collecte multi-univers.
- [`AVAL.md`](../../docs/v1/AVAL.md) & [`AVAL_ARCHITECTURE.md`](../../docs/v1/AVAL_ARCHITECTURE.md) — Détails internes de `GraphEngine` et `ObsidianSynthesizer`.
