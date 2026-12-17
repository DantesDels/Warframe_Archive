"""Built-in fallback declaration matching ``configs/blueprint.default.yaml``."""

from __future__ import annotations

DEFAULT_BLUEPRINT_RAW = {
    "name": "Universal Encyclopedic Blueprint",
    "linker_case_sensitive_max_len": 4,
    "linker_stopwords": [
        "son",
        "sa",
        "ses",
        "leur",
        "leurs",
        "night",
        "nuit",
        "day",
        "jour",
        "child",
        "children",
        "enfant",
        "mother",
        "mère",
        "father",
        "père",
        "general",
        "général",
        "player",
        "players",
        "joueur",
        "joueurs",
        "relay",
        "relays",
        "relais",
        "quest",
        "quests",
        "quête",
        "boss",
        "event",
        "events",
        "character",
        "characters",
        "faction",
        "factions",
        "bleed",
        "slash",
        "impact",
        "puncture",
        "void",
        "war",
    ],
    "alias_stopwords": [
        "white", "purple", "red", "blue", "green", "black", "yellow",
        "friend", "orphan", "criminal", "major", "general", "boss", "quest",
        "death", "enemy", "ally", "hero", "soldier", "guard", "captain",
        "lieutenant", "councilor", "executor", "doctor", "father", "mother",
        "son", "daughter", "brother", "sister", "king", "queen", "lord",
        "master", "commander", "leader", "warrior", "player", "character",
        "faction", "location", "concept", "event", "arc", "item", "weapon",
        "armor", "ship", "station", "planet", "city", "world", "void",
        "light", "shadow", "order", "empire", "war", "battle", "mission",
        "relay", "quotes", "transcript",
        "comic", "comics", "market", "markets", "marketplace", "uncle", "aunt",
        "plains", "plain", "runner", "runners", "sectarus", "arms-dealer",
        "arms dealer", "dealer", "merchant", "shop", "store", "promo",
        "promotion", "archimedean", "archimedian",
        "secondary personality", "personality",
    ],
    "name_normalization": {
        "articles": ["the", "le", "la", "les", "l"],
        "title_prefixes": [
            "major", "captain", "lieutenant", "councilor", "dr", "doctor",
            "executor", "general", "commander", "lord", "lady", "king",
            "queen", "master", "professor", "sergeant", "admiral", "colonel",
            "archimedean", "archimedian", "house", "maison", "order of",
            "clan", "sister", "brother", "saint",
        ],
        "variant_suffixes": [
            "prime", "deluxe", "elite", "apex", "special", "limited",
            "collector", "prototype", "alpha", "beta", "gamma", "omega",
            "mark", "mk", "ii", "iii", "iv", "v", "plus", "zero", "neo",
            "proto", "corrupted", "awakened", "ascended", "exalted",
            "variant", "edition", "model", "series", "version",
        ],
    },
    "invalid_roles": [
        "player", "players", "joueur", "joueurs", "playable",
        "playable class", "playable character", "character", "characters",
        "personnage", "personnages", "npc", "boss", "mini-boss", "enemy",
        "enemies", "unit", "units", "weapon", "item", "class", "archetype",
        "avatar", "exosuit", "battlesuit", "suit", "mech", "faction",
        "concept", "event", "location", "era", "arc", "quest", "mission",
        "mechanic", "ability", "status effect", "damage type",
        "playable frame", "playable suit", "combat suit", "armor suit",
        "character class", "hero class", "game mode",
    ],
    "alias_guard": {
        "doc_frequency_factor": 3,
        "doc_frequency_floor": 3,
        "max_entity_owners": 1,
        "reject_patterns": [
            r"^\d+(?:[.,]\d+)?$",
            r"^(?:one|two|three|four|five|six|seven|eight|nine|ten|last|final|next|previous)$",
            r"^(?:first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth)$",
            r"^(?:un|deux|trois|quatre|cinq|six|sept|huit|neuf|dix|premier|première|second|seconde|troisième|dernier|dernière)$",
            r"^(?:new|old|ancient|young|elder|senior|junior|true|false|good|evil|high|low|chosen|fallen|lost|remaining|surviving)$",
            r"^\w{4,}(?:ed|ing)$",
        ],
    },
    "entity_type_priority": [
        "character", "event", "polity", "faction", "location", "concept",
        "arc", "lexicon",
    ],
    "type_guards": [
        {
            "from_type": "event",
            "to_type": "character",
            "summary_patterns": [
                r"\b(?:is\s+a(?:n)?|est\s+un(?:e)?)\s+(?:[a-zà-ÿ0-9-]+\s+){0,3}"
                r"(?:character|leader|trooper|warrior|commander|officer"
                r"|personnage|chef|guerrier|commandant|officier)\b",
            ],
        },
        {"to_type": "concept", "name_patterns": [r"\b\d+\.\d+\b"]},
    ],
    "domain_promotion": {
        "polity_from": "faction",
        "polity_to": "polity",
        "polity_attributes": [
            "regime_type", "government", "power_balance", "ideology",
            "philosophy", "objectives",
        ],
        "polity_relation": "GOVERNS",
        "lexicon_min_terms": 10,
        "lexicon_from": ["concept"],
        "lexicon_to": "lexicon",
        "lexicon_attribute": "definition",
        "lexicon_exclude_categories": [
            "mechanics", "damage types", "status effects", "gameplay",
            "game mechanics", "user interface", "account", "networking",
            "matchmaking", "trading", "controls", "guides", "tutorials",
            "soundtrack", "music",
        ],
        "lexicon_exclude_hints": [
            "gameplay", "damage type", "status effect", "mechanic", "cooldown",
            "mod slot", "matchmaking", "2fa", "two-factor", "account",
            "multiplayer", "quick start", "user interface", "keybinding",
            "trading", "play style", "soundtrack",
        ],
    },
    "content_filters": {
        "url_tokens": [
            "/merch", "/store/", "/shop/", "/promo", "/marketplace",
            "/bundle", "/bundles", "/access-pack", "/early-access",
            "/supporter-pack", "/charity", "/giveaway", "/product/",
            "/login", "/signin", "/sign-in", "/signup", "/sign-up",
            "/register", "/eula", "/volunteers", "/cosplay", "/contest",
            "/contests", "/convention", "/conventions", "/autograph",
            "/catering", "/calendar", "/mustache", "/moustache",
            "/fundraiser", "/music-policy", "/content-policy",
            "/creator-policy", "/fan-kit", "/press-kit", "/2fa",
            "/two-factor", "/account", "/matchmaking", "/multiplayer",
            "/quick-start", "/quickstart", "/getting-started", "/trading",
            "/keybindings", "/controls", "/soundtrack", "/ost",
            "github.com/search", "/.github/", "/.vscode/",
            "/.idea/", "/node_modules/", "package-lock.json", "package.json",
            "tsconfig.json", "docker-compose", "requirements.txt",
            "settings.json", "launch.json", "license.md", "readme.md",
            "contributing.md", "changelog.md",
        ],
        "title_tokens": [
            "marketplace", "store page", "product page", "official shop",
            "merchandise", "promotion", "discount", "t-shirt",
            "community contest", "community cosmetics", "charity",
            "charity event", "sign in", "log in", "create an account",
            "end user license", "start playing today", "play for free",
            "player stats", "weapon stats", "usage stats", "farming guide",
            "build guide", "leveling guide", "tier list", "quick start",
            "getting started", "multiplayer guide", "beginner guide",
            "player guide", "how to play", "account link",
            "account management", "account security", "two-factor",
            "two factor", "matchmaking", "keybindings", "controls guide",
            "trading guide", "trade system", "cosplay contest",
            "community calendar", "charity campaign", "charity stream",
            "mustache", "moustache", "music policy", "content policy",
            "streaming policy", "autograph", "catering", "panel schedule",
            "event shop", "official soundtrack", "original soundtrack",
            "tracklist", "track list", "play style", "package-lock",
            "package.json", "tsconfig.json", "docker-compose",
            "requirements.txt", "settings.json", "launch.json",
            "license.md", "readme.md", "contributing.md", "dépôts git:",
            "github search",
        ],
        "title_words": [
            "promo", "sale", "sales", "shop", "store", "merch", "shirt",
            "apparel", "giveaway", "giveaways", "charity", "login",
            "signin", "signup", "eula", "volunteers", "cosplay",
            "contest", "contests", "bundles", "dockerfile", "2fa",
            "matchmaking", "keybindings", "soundtrack", "ost", "tracklist",
            "autographs", "catering", "fundraiser", "moustache", "mustache",
        ],
        "exact_titles": [
            "stats", "statistics", "login", "sign in", "log in", "readme",
            "license", "changelog", "settings", "volunteers", "cosplay",
            "merch", "bundles", "giveaway", "guide", "guides", "account",
            "navigation", "matchmaking", "multiplayer", "controls",
            "trading", "drops", "abilities", "soundtrack", "music",
            "credits", "staff", "creators", "partners",
        ],
        "promotional_categories": [
            "merchandise", "store", "sales", "community", "cosplay",
            "contests", "legal", "builds", "farming", "conventions",
            "real-world", "charity", "soundtrack", "soundtracks", "music",
            "user interface", "account", "networking", "matchmaking",
            "trading", "tutorials", "how-to", "crossover", "collaborations",
        ],
        "stat_markers": [
            "damage per second", "dps", "base damage", "critical chance",
            "status chance", "patch history", "polarity", "aura polarity",
            "drop table", "offerings", "vendor offerings", "known bugs",
            "build requirements", "accuracy", "recoil", "noise level",
            "zoom", "disposition", "mastery rank", "sprint speed",
            "ability strength", "ability duration", "ability range",
            "ability efficiency", "play style", "playstyle", "tracklist",
            "composed by", "two-factor authentication", "account security",
            "port forwarding", "trading tax",
        ],
        "repo_skip_dirs": [
            ".git", ".github", ".vscode", ".idea", ".devcontainer",
            ".husky", "node_modules", "dist", "build", "vendor",
            "__pycache__", "coverage",
        ],
        "repo_skip_files": [
            "license", "license.md", "license.txt", "readme", "readme.md",
            "contributing.md", "code_of_conduct.md", "security.md",
            "changelog.md", "package.json", "package-lock.json", "yarn.lock",
            "pnpm-lock.yaml", "tsconfig.json", "jsconfig.json",
            "settings.json", "launch.json", "tasks.json", "extensions.json",
            "docker-compose.yml", "docker-compose.yaml", "dockerfile",
            "requirements.txt", "constraints.txt", "pyproject.toml",
            "setup.cfg", "cargo.toml", "cargo.lock", "go.mod", "go.sum",
            "makefile",
        ],
        "sync_prequel_sequel_queries": [
            "prequel origins", "sequel continuation", "spin-off chronicle",
        ],
        "sync_prequel_sequel_terms": [
            "prequel", "prequels", "sequel", "sequels", "origin", "origins",
            "spin-off", "spinoff", "prologue", "epilogue", "continuation",
        ],
        "sync_narrative_signals": [
            "lore", "story", "history", "chronology", "timeline", "quest",
            "quests", "arc", "saga", "chronicle", "codex", "biography",
            "faction", "character", "politics",
        ],
    },
    "entity_types": {
        "event": {
            "label": "Événements",
            "folder": "01_Chronologie",
            "drop_categories": [
                "trailers", "videos", "promotional", "patch notes",
                "hotfixes", "updates", "marketing", "conventions",
                "real-world", "charity", "contests", "cosplay", "soundtrack",
                "music", "user interface", "account", "tutorials", "guides",
                "trading", "matchmaking", "networking", "crossovers",
            ],
            "drop_summary_patterns": [
                r"\b(?:promotional\s+)?(?:trailer|teaser|cinematic\s+video"
                r"|bande-annonce|patch\s+notes?|hotfix|game\s+awards?"
                r"|devstream|cosplay|charity|fundraiser|mustache|moustache"
                r"|autograph|catering|convention\s+panel|music\s+policy"
                r"|content\s+policy|streaming\s+policy|two-factor|2fa"
                r"|account\s+security|matchmaking|quick\s+start"
                r"|multiplayer\s+guide|trading\s+system|user\s+interface"
                r"|soundtrack|track\s*list|crossover\s+with"
                r"|video\s+game\s+studio|game\s+developer)\b",
            ],
            "exclude_categories": [
                "enemies", "enemy", "bosses", "units", "weapons", "armor",
                "equipment", "items", "gear", "consumables", "deployables",
                "cosmetics", "mods", "mechanics", "status effects",
                "damage types", "abilities", "vehicles", "ships",
            ],
            "exclude_name_patterns": [
                r"\b(?:Specter|Golem|Turret|Drone|Trooper|Infantry|Mech|Rifle"
                r"|Shotgun|Pistol|Sword|Armor|Skin|Pack|Bundle|Collection"
                r"|Accessories|Cosmetic|Deluxe|Heirloom)\b",
            ],
            "exclude_summary_patterns": [
                r"\b(?:is\s+a(?:n)?|are|est\s+un(?:e)?|sont\s+des)\s+"
                r"(?:[a-zà-ÿ0-9-]+\s+){0,3}(?:enemy|enemies|unit|units|boss"
                r"|creature|monster|mechanic|status\s+effect|damage\s+type"
                r"|deployable|consumable|gear|item|weapon|ability|ennemi"
                r"|unité|créature|mécanique|objet|arme|capacité)\b",
            ],
            "reclassify_excluded_to": "concept",
        },
        "arc": {
            "label": "Histoire et Arcs",
            "folder": "02_Histoire_et_Arcs",
            "drop_categories": [
                "trailers", "patch notes", "hotfixes", "promotional",
                "conventions", "real-world", "charity", "contests",
                "cosplay", "soundtrack", "user interface", "account",
                "tutorials", "guides", "trading", "matchmaking",
            ],
            "drop_summary_patterns": [
                r"\b(?:promotional\s+)?(?:trailer|teaser|bande-annonce"
                r"|patch\s+notes?|hotfix|game\s+awards?|cosplay|charity"
                r"|fundraiser|mustache|moustache|autograph|catering"
                r"|convention|music\s+policy|content\s+policy|two-factor|2fa"
                r"|matchmaking|quick\s+start|multiplayer\s+guide|trading"
                r"|soundtrack|track\s*list)\b",
            ],
        },
        "character": {
            "label": "Personnages",
            "folder": "03_Personnages",
            "drop_categories": [
                "trailers", "patch notes", "hotfixes", "promotional",
            ],
            "exclude_categories": [
                "weapons", "armor", "equipment", "cosmetics", "mods",
                "upgrades", "items", "consumables", "gear", "resources",
                "vehicles", "ships", "playable classes", "playable class",
                "archetypes", "avatars", "exosuits", "battlesuits", "bosses",
                "enemies", "units", "mechanics", "status effects", "abilities",
            ],
            "exclude_name_patterns": [
                r"\b(?:MK-?\d+|Mark\s+[IVX\d]+)\b",
                r"\b(?:Lame|Blade|Armure|Armor|Rifle|Shotgun|Pistol|Launcher"
                r"|Sword|Dagger|Bow|Cannon|Blueprint|Chassis|Systems|Skin"
                r"|Helmet|Mod|Relic|Turret|Bundle|Pack|Collection|Accessories"
                r"|Cosmetic|Deluxe|Heirloom|Exosuit|Battlesuit)\b",
            ],
            "exclude_summary_patterns": [
                r"\b(?:is\s+a(?:n)?|are|est\s+un(?:e)?|sont\s+des"
                r"|variante\s+d['’]|modified\s+|ancient\s+)\s*"
                r"(?:[a-zà-ÿ0-9-]+\s+){0,3}(?:weapon|rifle|shotgun|pistol"
                r"|sword|blade|dagger|armor|equipment|cosmetic|skin|helmet"
                r"|item|consumable|gear|resource|vehicle|spaceship|mechanic"
                r"|status\s+effect|playable\s+class|exosuit|battlesuit"
                r"|biomechanical\s+suit|combat\s+suit|war-suit|exoskeleton"
                r"|avatar"
                r"|enemy\s+unit|boss\s+unit|arme|fusil|épée|lame|armure"
                r"|équipement|cosmétique|objet|ressource|véhicule|vaisseau"
                r"|mécanique|classe\s+jouable)\b",
            ],
            "reclassify_excluded_to": "concept",
        },
        "faction": {
            "label": "Factions",
            "folder": "04_Factions",
            "drop_categories": [
                "trailers", "patch notes", "hotfixes", "promotional",
                "conventions", "real-world", "charity", "contests",
                "cosplay", "soundtrack", "music", "account", "guides",
                "crossovers",
            ],
            "drop_summary_patterns": [
                r"\b(?:cosplay|charity|fundraiser|mustache|moustache"
                r"|autograph|catering|convention|music\s+policy"
                r"|content\s+policy|streaming\s+policy|video\s+game\s+studio"
                r"|game\s+developer|publisher|esports|content\s+creator"
                r"|crossover\s+with|soundtrack)\b",
            ],
            "exclude_categories": [
                "weapons", "armor", "equipment", "items", "cosmetics",
                "vehicles", "ships", "spacecraft", "units", "enemy units",
                "bosses", "boss", "mini-boss", "creatures",
                "mechanics", "status effects",
            ],
            "exclude_name_patterns": [
                r"\b(?:Dropship|Spacecraft|Starship|Cruiser|Frigate|Shuttle"
                r"|Fighter|Tank|Turret|Drone|Rifle|Shotgun|Pistol|Sword|Armor"
                r"|Blueprint|Skin|Collection|Accessories|Cosmetic|Deluxe"
                r"|Heirloom|Golem|Boss)\b",
            ],
            "exclude_summary_patterns": [
                r"\b(?:is\s+a(?:n)?|are|est\s+un(?:e)?|sont\s+des)\s+"
                r"(?:[a-zà-ÿ0-9-]+\s+){0,3}(?:spaceship|starship|dropship"
                r"|landing\s+craft|vessel|vehicle|aircraft|enemy\s+unit"
                r"|combat\s+unit|heavy\s+unit|robotic\s+unit|boss|mini-boss"
                r"|creature|monster|weapon|item|mechanic|vaisseau|navette"
                r"|véhicule|unité\s+ennemie|unité\s+de\s+combat|créature"
                r"|arme|objet|mécanique)\b",
            ],
            "reclassify_excluded_to": "concept",
        },
        "polity": {"label": "Systèmes politiques", "folder": "05_Systeme_Politique"},
        "concept": {
            "label": "Concepts",
            "folder": "06_Concepts",
            "drop_categories": [
                "patch notes", "hotfixes", "promotional", "conventions",
                "real-world", "charity", "contests", "cosplay", "soundtrack",
                "music", "user interface", "account", "tutorials", "guides",
                "trading", "matchmaking", "networking", "controls",
            ],
            "drop_summary_patterns": [
                r"\b(?:patch\s+notes?|hotfix|game\s+awards?|devstream|cosplay"
                r"|charity|fundraiser|mustache|moustache|autograph|catering"
                r"|music\s+policy|content\s+policy|two-factor|2fa"
                r"|account\s+security|matchmaking|port\s+forwarding|upnp"
                r"|quick\s+start|multiplayer\s+guide|beginner\s+guide"
                r"|keybindings?|user\s+interface|hud\s+element"
                r"|navigation\s+menu|trading\s+tax|soundtrack|track\s*list)\b",
            ],
        },
        "lexicon": {
            "label": "Lexique",
            "folder": "07_Lexique",
            "drop_categories": [
                "user interface", "account", "tutorials", "guides",
                "trading", "matchmaking", "networking", "controls",
                "soundtrack",
            ],
            "drop_summary_patterns": [
                r"\b(?:two-factor|2fa|account\s+security|matchmaking"
                r"|quick\s+start|multiplayer\s+guide|user\s+interface"
                r"|keybindings?|trading\s+tax|soundtrack|cosplay|charity)\b",
            ],
        },
        "location": {
            "label": "Lieux",
            "folder": "08_Lieux",
            "drop_categories": [
                "conventions", "real-world", "user interface", "guides",
                "account", "matchmaking",
            ],
            "drop_summary_patterns": [
                r"\b(?:convention\s+center|autograph|catering|user\s+interface"
                r"|navigation\s+menu|matchmaking|quick\s+start"
                r"|multiplayer\s+guide|two-factor|2fa)\b",
            ],
        },
    },
    "relation_types": {
        "TRIGGERS": {"label": "déclenche"},
        "CONSEQUENCE_OF": {"label": "conséquence de"},
        "SIMULTANEOUS_WITH": {"label": "simultané à"},
        "PRECEDES": {"label": "précède"},
        "INVOLVES_ACTOR": {"label": "implique l'acteur"},
        "INVOLVES_FACTION": {"label": "implique la faction"},
        "PART_OF_ARC": {"label": "appartient à l'arc"},
        "SUB_ARC_OF": {"label": "sous-arc de"},
        "OCCURRED_IN": {"label": "a eu lieu à"},
        "BELONGS_TO": {"label": "membre de"},
        "LEADS": {"label": "dirige"},
        "ALLIED_WITH": {"label": "allié de"},
        "OPPOSES": {"label": "opposé à"},
        "CREATED_BY": {"label": "créé par"},
        "LOCATED_IN": {"label": "situé à"},
        "GOVERNS": {"label": "gouverne"},
        "SUCCEEDS": {"label": "succède à"},
        "DEFINES": {"label": "définit"},
        "EXPLAINS": {"label": "illustre le concept"},
        "RELATED_TO": {"label": "lié à"},
    },
    "sections": {
        "micro": {
            "identity": "Identité",
            "narrative": "Synthèse encyclopédique",
            "facts": "Faits établis",
            "relations": "Relations",
            "sources": "Sources",
        },
        "meso": {
            "members": "Entités et acteurs de l'arc",
            "interactions": "Interactions et causalité",
            "stakes": "Enjeux et déroulement",
            "sources": "Sources",
            "arc_suffix": "Arc",
        },
        "macro": {
            "overview": "Vue d'ensemble",
            "balance": "Grands équilibres",
            "timeline": "Chronologie maîtresse",
            "bridges": "Ponts entre arcs",
        },
        "chronology": {
            "title": "Frise chronologique des événements",
            "eras": "Ères et ordre causal",
            "causal_links": "Chaîne de causalité et simultanéité",
            "actors": "Acteurs et factions impliqués",
        },
        "character": {
            "history": "Histoire complète",
            "psychology": "Psychologie, motivations et évolution",
            "actions": "Actions majeures et mineures",
            "who_is_who": "Qui est qui (tableau relationnel)",
        },
        "faction": {
            "ideology": "Idéologie, philosophie et objectifs",
            "members": "Membres connus",
            "inter_factions": "Relations inter-factions",
        },
        "politics": {
            "title": "Situation politique et évolution",
            "regimes": "Régimes et gouvernance",
            "power_balance": "Équilibres de pouvoir et conflits géopolitiques",
            "transitions": "Transitions historiques majeures",
        },
        "concept": {
            "explanation": "Nature, mécanismes et portée",
            "role": "Rôle dans le récit",
        },
        "lexicon": {
            "title": "Lexique complet de l'Univers",
            "definition": "Définition",
            "context": "Contexte d'utilisation et renvois",
        },
    },
    "styles": {
        "mermaid_direction": "LR",
        "canvas_node_width": 260,
        "canvas_node_height": 120,
        "canvas_columns": 4,
        "timeline_entity_type": "event",
    },
    "vault": {
        "chronology_folder": "01_Chronologie",
        "arcs_folder": "02_Histoire_et_Arcs",
        "characters_folder": "03_Personnages",
        "factions_folder": "04_Factions",
        "politics_folder": "05_Systeme_Politique",
        "concepts_folder": "06_Concepts",
        "lexicon_folder": "07_Lexique",
        "locations_folder": "08_Lieux",
        "macro_note": "02_Histoire_et_Arcs/00_Vue_Globale.md",
        "macro_title": "Histoire globale de l'Univers",
        "root_index": "00_Index.md",
    },
}
