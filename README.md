# LogViewer — Visualiseur de fichiers de logs en temps réel

## 1. Présentation du projet

**LogViewer** est une application de bureau développée en Python permettant de lire, surveiller et analyser des fichiers de logs en temps réel.

L'application s'inspire de la commande Linux `tail -f`, mais propose une interface graphique intuitive permettant de surveiller plusieurs fichiers simultanément.

L'utilisateur peut sélectionner un ou plusieurs fichiers de logs, les ouvrir dans des onglets distincts et observer automatiquement les nouvelles lignes ajoutées aux fichiers.

### Objectifs

- Simplifier la surveillance des fichiers de logs.
- Éviter l'utilisation permanente du terminal.
- Surveiller plusieurs fichiers simultanément.
- Faciliter la recherche et l'identification des erreurs.
- Proposer une interface graphique légère et performante.

## 2. Technologies utilisées

| Technologie | Utilisation |
|---|---|
| Python 3.12+ | Langage principal |
| Tkinter / ttk | Interface graphique |
| Threading | Surveillance non bloquante des fichiers |
| OS / Pathlib | Gestion des fichiers |
| Queue | Communication entre threads |
| Re | Recherche et filtrage des logs |
| SQLite | Facultatif : sauvegarde des préférences |

Aucune dépendance externe ne doit être obligatoire pour la version initiale.

## 3. Fonctionnalités principales

### 3.1. Ouverture des fichiers

L'utilisateur doit pouvoir :

- Ouvrir un fichier de log via une boîte de dialogue.
- Saisir manuellement le chemin du fichier.
- Valider l'existence et l'accessibilité du fichier.
- Ouvrir plusieurs fichiers simultanément.
- Détecter si un fichier est supprimé ou inaccessible.

Formats acceptés :

- `.log`
- `.txt`
- `.out`
- `.err`
- Tout fichier texte sélectionné manuellement.

### 3.2. Gestion des onglets

Chaque fichier ouvert doit apparaître dans un onglet indépendant.

Fonctionnalités :

- Ouvrir un nouvel onglet.
- Fermer un onglet.
- Afficher le nom du fichier dans l'onglet.
- Afficher le chemin complet du fichier.
- Surveiller chaque fichier indépendamment.
- Arrêter la surveillance lors de la fermeture d'un onglet.
- Empêcher l'ouverture accidentelle de plusieurs onglets identiques (option configurable).

### 3.3. Lecture en temps réel

Le fonctionnement doit être similaire à :

```bash
tail -f /var/log/syslog
```

Comportement attendu :

1. L'application ouvre le fichier.
2. Elle affiche les dernières lignes existantes.
3. Elle se positionne à la fin du fichier.
4. Elle détecte les nouvelles lignes ajoutées.
5. Elle affiche automatiquement les nouvelles lignes.
6. Elle continue la surveillance jusqu'à son arrêt.

L'utilisateur doit pouvoir :

- Mettre en pause la lecture.
- Reprendre la lecture.
- Arrêter la surveillance.
- Recharger le fichier.
- Activer ou désactiver le défilement automatique.

**Important :** la lecture des fichiers doit être effectuée dans des threads indépendants pour ne jamais bloquer l'interface graphique.

### 3.4. Affichage des logs

Chaque onglet dispose de sa propre zone d'affichage.

Caractéristiques :

- Affichage avec police monospace.
- Défilement vertical.
- Défilement horizontal.
- Affichage des nouvelles lignes en temps réel.
- Numérotation des lignes (optionnelle).
- Conservation de l'historique visible.
- Limitation configurable du nombre de lignes en mémoire.

### 3.5. Coloration syntaxique

Identifier automatiquement certains mots-clés et appliquer des couleurs.

| Mot-clé | Couleur suggérée |
|---|---|
| ERROR | Rouge |
| CRITICAL | Rouge foncé |
| FATAL | Rouge foncé |
| WARNING / WARN | Orange |
| INFO | Vert ou bleu |
| DEBUG | Gris |
| TRACE | Gris clair |

La détection doit être insensible à la casse.

Prévoir également la possibilité de personnaliser les couleurs.

### 3.6. Recherche et filtrage

Fonctionnalités :

- Recherche d'un mot ou d'une expression.
- Recherche sensible ou insensible à la casse.
- Filtrage des lignes contenant un texte.
- Filtrage par niveau de log.
- Affichage uniquement des erreurs.
- Affichage uniquement des avertissements.
- Suppression des filtres.

Exemples :

```text
ERROR
WARNING
Connection refused
Database connection
HTTP 500
```

### 3.7. Contrôles de lecture

Ajouter une barre d'outils comprenant :

- Ouvrir un fichier.
- Mettre en pause.
- Reprendre.
- Effacer l'affichage.
- Activer / désactiver Auto-scroll.
- Recharger.
- Fermer l'onglet.

### 3.8. Informations sur le fichier

Afficher les informations suivantes :

- Nom du fichier.
- Chemin complet.
- Taille du fichier.
- État de surveillance.
- Date de dernière modification.
- Nombre de lignes affichées.
- Nombre d'erreurs détectées.

## 4. Interface graphique

L'interface doit être moderne, simple et ergonomique.

### Organisation de la fenêtre

```text
+----------------------------------------------------------+
| LogViewer                               [-] [□] [X]      |
+----------------------------------------------------------+
| Fichier | Affichage | Recherche | Paramètres | Aide       |
+----------------------------------------------------------+
| [ Ouvrir ] [ Pause ] [ Reprendre ] [ Auto-scroll ]       |
+----------------------------------------------------------+
|                                                          |
|  [syslog] [application.log] [database.log] [+]           |
|----------------------------------------------------------|
|                                                          |
|  10:30:01 INFO Application started                       |
|  10:30:02 INFO Database connected                        |
|  10:30:05 WARNING Memory usage is high                   |
|  10:30:07 ERROR Connection refused                       |
|  10:30:08 INFO Retrying connection                       |
|                                                          |
|                                                          |
|                                                          |
+----------------------------------------------------------+
| Fichier : /var/log/application.log                       |
| Statut : Surveillance active | Erreurs : 1               |
+----------------------------------------------------------+
```

### Composants graphiques

- `ttk.Notebook` : gestion des onglets.
- `ttk.Frame` : organisation des panneaux.
- `tk.Text` : affichage des logs.
- `ttk.Scrollbar` : défilement.
- `ttk.Button` : commandes.
- `ttk.Entry` : recherche et saisie du chemin.
- `tkinter.filedialog` : sélection des fichiers.

Prévoir un thème clair et un thème sombre.

## 5. Architecture du projet

Le code doit être organisé en modules indépendants.

```text
logviewer/
│
├── main.py
├── README.md
├── requirements.txt
│
├── app/
│   ├── __init__.py
│   ├── application.py
│   ├── config.py
│   │
│   ├── ui/
│   │   ├── __init__.py
│   │   ├── main_window.py
│   │   ├── toolbar.py
│   │   ├── log_tab.py
│   │   ├── search_bar.py
│   │   ├── patterns_dialog.py
│   │   └── status_bar.py
│   │
│   ├── core/
│   │   ├── __init__.py
│   │   ├── log_reader.py
│   │   ├── log_monitor.py
│   │   ├── log_filter.py
│   │   ├── log_parser.py
│   │   ├── log_exporter.py
│   │   └── file_handler.py
│   │
│   ├── utils/
│   │   ├── __init__.py
│   │   ├── logger.py
│   │   ├── notifications.py
│   │   └── helpers.py
│   │
│   └── resources/
│       └── icons/
│
└── tests/
    ├── test_config.py
    ├── test_log_exporter.py
    ├── test_log_reader.py
    ├── test_log_monitor.py
    └── test_log_filter.py
```

## 6. Fonctionnement technique

### 6.1. Surveillance des fichiers

Créer une classe `LogMonitor` responsable de surveiller un fichier.

Responsabilités :

- Ouvrir le fichier.
- Lire les nouvelles lignes.
- Détecter les modifications.
- Détecter la troncature du fichier.
- Gérer la rotation des fichiers.
- Gérer les erreurs d'accès.
- Arrêter proprement le thread.

La surveillance peut utiliser une boucle avec une temporisation configurable, par exemple 300 à 500 ms.

### 6.2. Gestion des threads

Chaque onglet doit disposer de son propre processus de surveillance logique.

Utiliser :

- `threading.Thread`
- `threading.Event`
- `queue.Queue`

**Règle importante :** aucun thread secondaire ne doit modifier directement les composants Tkinter.

Les nouvelles lignes doivent être transmises à l'interface via une `Queue`, puis affichées depuis le thread principal avec `after()`.

### 6.3. Gestion de la rotation des fichiers

Certains services remplacent ou recréent leurs fichiers de logs.

L'application doit détecter :

- La modification de taille.
- La troncature du fichier.
- Le remplacement du fichier (changement d'identifiant inode sur les systèmes qui le supportent).

Après une rotation, l'application doit pouvoir reprendre la surveillance du nouveau fichier.

### 6.4. Encodage

Prévoir la lecture de fichiers avec différents encodages :

- UTF-8.
- UTF-8 avec BOM.
- Latin-1.
- Windows-1252.

L'application ne doit pas planter lorsqu'elle rencontre des caractères invalides.

Prévoir une configuration de l'encodage par onglet.

## 7. Configuration

Créer un fichier de configuration permettant de personnaliser :

```json
{
    "theme": "dark",
    "font_family": "Consolas",
    "font_size": 10,
    "poll_interval": 0.5,
    "max_display_lines": 10000,
    "auto_scroll": true,
    "highlight_errors": true,
    "highlight_warnings": true,
    "default_encoding": "utf-8"
}
```

Les paramètres doivent être modifiables depuis l'interface.

## 8. Performance et sécurité

L'application doit respecter les exigences suivantes :

- Ne jamais charger intégralement un gros fichier en mémoire.
- Lire uniquement les nouvelles données.
- Limiter le nombre de lignes affichées.
- Éviter les boucles CPU intensives.
- Ne jamais bloquer l'interface graphique.
- Gérer les fichiers supprimés ou inaccessibles.
- Arrêter proprement les threads lors de la fermeture.
- Gérer les fichiers volumineux (plusieurs Go).
- Prévoir une gestion correcte des lignes incomplètes.

## 9. Fonctionnalités futures

Prévoir une architecture extensible pour ajouter :

- Surveillance de plusieurs dossiers.
- Surveillance de fichiers distants via SSH.
- Export des logs filtrés en TXT ou CSV.
- Statistiques sur les erreurs.
- Notifications lorsqu'une erreur apparaît.
- Détection de motifs personnalisés avec Regex.
- Comparaison de plusieurs fichiers.
- Tableau de bord des erreurs.
- Historique des fichiers récemment ouverts.
- Support de formats JSON Logs.
- Support de logs structurés.

## 10. Installation et exécution

### Prérequis

- Python 3.12 ou supérieur.
- Tkinter installé.

Sur Fedora :

```bash
sudo dnf install python3 python3-tkinter
```

### Cloner le projet

```bash
git clone https://github.com/USERNAME/LogViewer.git
cd LogViewer
```

### Créer l'environnement virtuel

```bash
python -m venv venv
```

Activer l'environnement :

```bash
source venv/bin/activate
```

### Installer les dépendances

```bash
pip install -r requirements.txt
```

### Lancer l'application

```bash
python main.py
```

## 11. Tests

Prévoir des tests unitaires pour :

- L'ouverture des fichiers.
- La lecture des nouvelles lignes.
- La détection des modifications.
- La détection des troncatures.
- La rotation des fichiers.
- Le filtrage des logs.
- La gestion des erreurs.
- L'arrêt des threads.

Tester également avec :

- Un fichier vide.
- Un fichier volumineux.
- Un fichier supprimé pendant la surveillance.
- Un fichier modifié rapidement.
- Plusieurs fichiers surveillés simultanément.

## 12. Roadmap de développement

### Version 1.0 — MVP

- [x] Interface graphique Tkinter.
- [x] Ouverture des fichiers.
- [x] Gestion des onglets.
- [x] Lecture en temps réel.
- [x] Pause et reprise.
- [x] Auto-scroll.
- [x] Coloration ERROR / WARNING / INFO.
- [x] Gestion des threads.
- [x] Gestion des erreurs d'accès.

### Version 1.1 — Améliorations

- [x] Recherche dans les logs.
- [x] Filtrage par niveau.
- [x] Thème sombre et clair.
- [x] Configuration personnalisable.
- [x] Limitation des lignes affichées.
- [x] Historique des fichiers récents.

### Version 1.2 — Fonctionnalités avancées

- [x] Gestion de la rotation des fichiers.
- [x] Export des logs.
- [x] Détection des motifs Regex.
- [x] Statistiques des erreurs.
- [x] Notifications.

## 13. Instructions pour Codex

Codex doit respecter les règles suivantes :

1. Développer une application desktop Python avec Tkinter.
2. Respecter strictement l'architecture modulaire définie.
3. Séparer la logique métier de l'interface graphique.
4. Utiliser des threads pour surveiller les fichiers.
5. Utiliser `Queue` pour transmettre les nouvelles lignes à l'interface.
6. Ne jamais manipuler Tkinter depuis un thread secondaire.
7. Éviter les dépendances externes inutiles.
8. Documenter les classes et les méthodes importantes.
9. Écrire des tests unitaires pour les modules du cœur.
10. Prévoir une gestion robuste des erreurs.
11. Ne pas implémenter toutes les fonctionnalités futures dans le MVP.
12. Développer progressivement en suivant la roadmap.

**Priorité absolue :** obtenir une application stable, légère et capable de surveiller plusieurs fichiers de logs simultanément sans ralentissement de l'interface graphique.

## 14. Résultat attendu

À la fin de la première version, l'utilisateur doit pouvoir :

1. Démarrer LogViewer.
2. Cliquer sur « Ouvrir un fichier ».
3. Sélectionner `/var/log/syslog`.
4. Visualiser immédiatement les dernières lignes.
5. Ouvrir un deuxième fichier dans un nouvel onglet.
6. Voir les nouvelles lignes apparaître automatiquement.
7. Identifier facilement les erreurs grâce aux couleurs.
8. Mettre en pause ou reprendre chaque surveillance indépendamment.

LogViewer doit devenir un outil pratique de diagnostic et de surveillance des applications et systèmes Linux, avec une interface graphique accessible aux développeurs et administrateurs système.
