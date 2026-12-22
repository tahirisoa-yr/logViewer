"""Fenêtre principale de LogViewer."""

from __future__ import annotations

import tkinter as tk
from pathlib import Path
from tkinter import filedialog, font as tkfont, messagebox, simpledialog, ttk
from typing import Callable

from app.config import AppConfig, add_recent_file, get_theme
from app.core.file_handler import FileAccessError, validate_file
from app.core.log_exporter import export_lines
from app.core.log_filter import LogFilter
from app.core.log_parser import LEVEL_PRIORITY
from app.ui.log_tab import LogTab
from app.ui.patterns_dialog import PatternsDialog
from app.ui.search_bar import SearchBar
from app.ui.status_bar import StatusBar
from app.ui.toolbar import Toolbar
from app.utils.helpers import is_valid_encoding
from app.utils.logger import get_logger

logger = get_logger(__name__)

THEME_LABELS = {"dark": "Sombre", "light": "Clair"}
THEME_KEYS = {label: key for key, label in THEME_LABELS.items()}
MAX_TAB_TITLE_LENGTH = 30


def resolve_font_family(root: tk.Misc, requested: str) -> str:
    """Retourne une police monospace disponible sur le système."""
    try:
        available = set(tkfont.families(root))
    except tk.TclError:
        available = set()
    if requested in available:
        return requested
    for candidate in (
        "Consolas",
        "DejaVu Sans Mono",
        "Liberation Mono",
        "Noto Sans Mono",
        "Courier New",
        "Courier",
    ):
        if candidate in available:
            return candidate
    return "TkFixedFont"


class MainWindow(ttk.Frame):
    """Assemble les menus, la barre d'outils, les onglets et la barre d'état."""

    def __init__(
        self,
        master: tk.Tk,
        config: AppConfig,
        on_close: Callable[[], None] | None = None,
    ) -> None:
        super().__init__(master)
        self.root = master
        self.config = config
        self._on_close_callback = on_close
        self.tabs: list[LogTab] = []
        self._theme = get_theme(config.theme)
        self._font_family = resolve_font_family(self.root, config.font_family)

        self._syncing_auto_scroll = False
        self._syncing_search = False
        self._closing = False
        self._menus: list[tk.Menu] = []

        self.auto_scroll_var = tk.BooleanVar(value=bool(config.auto_scroll))
        self.line_numbers_var = tk.BooleanVar(value=bool(config.show_line_numbers))
        self.search_visible_var = tk.BooleanVar(value=False)
        self.theme_var = tk.StringVar(value=config.theme)
        self.notifications_var = tk.BooleanVar(
            value=bool(config.notifications_enabled)
        )

        self.root.title("LogViewer")
        self.root.geometry("1100x700")
        self.root.minsize(800, 500)

        self.pack(fill="both", expand=True)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        self._build_menu()
        self._build_widgets()
        self._bind_shortcuts()
        self._apply_theme()
        self._update_controls()
        self._update_status()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close_request)

    # ------------------------------------------------------------------ #
    # Construction
    # ------------------------------------------------------------------ #
    def _build_menu(self) -> None:
        self.menubar = tk.Menu(self.root, tearoff=0)
        self._menus = [self.menubar]

        # Fichier
        self.file_menu = self._add_menu("Fichier")
        self.file_menu.add_command(
            label="Ouvrir un fichier…",
            accelerator="Ctrl+O",
            command=self.open_file_dialog,
        )
        self.file_menu.add_command(
            label="Ouvrir un chemin…",
            command=self.open_path_dialog,
        )
        self.file_menu.add_command(
            label="Exporter les lignes filtrées…",
            accelerator="Ctrl+E",
            command=self.export_current_tab,
        )
        self.file_menu.add_separator()
        self.file_menu.add_command(
            label="Fermer l'onglet",
            accelerator="Ctrl+W",
            command=self.close_current_tab,
        )
        self.file_menu.add_separator()
        self.recent_menu = tk.Menu(self.file_menu, tearoff=0)
        self._menus.append(self.recent_menu)
        self.file_menu.add_cascade(label="Fichiers récents", menu=self.recent_menu)
        self.file_menu.add_separator()
        self.file_menu.add_command(
            label="Quitter",
            accelerator="Ctrl+Q",
            command=self._on_close_request,
        )
        self._rebuild_recent_menu()

        # Affichage
        self.view_menu = self._add_menu("Affichage")
        self.view_menu.add_command(
            label="Pause",
            accelerator="Ctrl+P",
            command=self.pause_current_tab,
        )
        self.view_menu.add_command(
            label="Reprendre",
            command=self.resume_current_tab,
        )
        self.view_menu.add_separator()
        self.view_menu.add_command(label="Effacer l'affichage", command=self.clear_current_tab)
        self.view_menu.add_command(
            label="Recharger",
            accelerator="F5",
            command=self.reload_current_tab,
        )
        self.view_menu.add_separator()
        self.view_menu.add_checkbutton(
            label="Auto-scroll",
            variable=self.auto_scroll_var,
            command=self._on_auto_scroll_changed,
        )
        self.view_menu.add_checkbutton(
            label="Numérotation des lignes",
            variable=self.line_numbers_var,
            command=self._on_line_numbers_changed,
        )
        self.view_menu.add_separator()
        self.view_menu.add_command(
            label="Statistiques des erreurs…",
            command=self.show_statistics_dialog,
        )
        self.theme_menu = tk.Menu(self.menubar, tearoff=0)
        self._menus.append(self.theme_menu)
        self.theme_menu.add_radiobutton(
            label="Sombre",
            variable=self.theme_var,
            value="dark",
            command=lambda: self._on_theme_changed("dark"),
        )
        self.theme_menu.add_radiobutton(
            label="Clair",
            variable=self.theme_var,
            value="light",
            command=lambda: self._on_theme_changed("light"),
        )
        self.view_menu.add_cascade(label="Thème", menu=self.theme_menu)

        # Recherche
        self.search_menu = self._add_menu("Recherche")
        self.search_menu.add_checkbutton(
            label="Afficher la barre de recherche",
            accelerator="Ctrl+F",
            variable=self.search_visible_var,
            command=self._toggle_search_bar,
        )
        self.search_menu.add_command(
            label="Effacer les filtres",
            command=self.clear_filters,
        )

        # Paramètres
        self.settings_menu = self._add_menu("Paramètres")
        self.settings_menu.add_command(
            label="Configuration…",
            command=self.open_settings_dialog,
        )
        self.settings_menu.add_command(
            label="Motifs Regex…",
            command=self.open_patterns_dialog,
        )
        self.settings_menu.add_checkbutton(
            label="Notifications d'erreurs",
            variable=self.notifications_var,
            command=self._on_notifications_toggled,
        )

        # Aide
        self.help_menu = self._add_menu("Aide")
        self.help_menu.add_command(label="À propos", command=self.show_about)

        self.root.configure(menu=self.menubar)

    def _add_menu(self, label: str) -> tk.Menu:
        menu = tk.Menu(self.menubar, tearoff=0)
        self._menus.append(menu)
        self.menubar.add_cascade(label=label, menu=menu)
        return menu

    def _build_widgets(self) -> None:
        self.toolbar = Toolbar(
            self,
            on_open=self.open_file_dialog,
            on_pause=self.pause_current_tab,
            on_resume=self.resume_current_tab,
            on_clear=self.clear_current_tab,
            on_reload=self.reload_current_tab,
            on_close_tab=self.close_current_tab,
            on_auto_scroll=self._on_auto_scroll_changed,
            auto_scroll_var=self.auto_scroll_var,
        )
        self.toolbar.grid(row=0, column=0, sticky="ew")

        self.search_bar = SearchBar(self, on_change=self._on_search_change)
        self.search_bar.grid(row=1, column=0, sticky="ew")
        self.search_bar.grid_remove()

        self.notebook = ttk.Notebook(self)
        self.notebook.grid(row=2, column=0, sticky="nsew")
        self.notebook.bind("<<NotebookTabChanged>>", self._on_tab_changed)

        self.status_bar = StatusBar(self)
        self.status_bar.grid(row=3, column=0, sticky="ew")

    def _bind_shortcuts(self) -> None:
        bindings = {
            "<Control-o>": self._shortcut_open,
            "<Control-w>": self._shortcut_close,
            "<Control-f>": self._shortcut_search,
            "<Control-p>": self._shortcut_pause,
            "<Control-q>": self._shortcut_quit,
            "<Control-e>": self._shortcut_export,
            "<F5>": self._shortcut_reload,
        }
        for sequence, handler in bindings.items():
            self.root.bind(sequence, handler)

    # ------------------------------------------------------------------ #
    # Thème et configuration
    # ------------------------------------------------------------------ #
    def _apply_theme(self) -> None:
        theme = get_theme(self.config.theme)
        self._theme = theme
        self._font_family = resolve_font_family(self.root, self.config.font_family)
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass

        bg = theme["bg"]
        fg = theme["fg"]
        disabled_fg = theme["level_colors"]["debug"]

        try:
            self.root.configure(bg=bg)
        except tk.TclError:
            pass

        style.configure("TFrame", background=bg)
        style.configure("TLabel", background=bg, foreground=fg)
        style.configure("Toolbar.TFrame", background=theme["toolbar_bg"])
        style.configure(
            "Toolbar.TLabel", background=theme["toolbar_bg"], foreground=fg
        )
        style.configure(
            "Toolbar.TCheckbutton", background=theme["toolbar_bg"], foreground=fg
        )
        style.map(
            "Toolbar.TCheckbutton",
            background=[("active", theme["toolbar_bg"])],
            foreground=[("active", fg)],
        )
        style.configure("Status.TFrame", background=theme["status_bg"])
        style.configure(
            "Status.TLabel", background=theme["status_bg"], foreground=theme["status_fg"]
        )
        style.configure(
            "TButton",
            background=theme["button_bg"],
            foreground=theme["button_fg"],
            padding=(10, 5),
            relief="flat",
            bordercolor=theme["button_bg"],
            focuscolor=theme["button_bg"],
        )
        style.map(
            "TButton",
            background=[("active", theme["button_active_bg"])],
            foreground=[("disabled", disabled_fg)],
        )
        style.configure("TCheckbutton", background=bg, foreground=fg)
        style.map(
            "TCheckbutton",
            background=[("active", bg)],
            foreground=[("disabled", disabled_fg)],
        )
        style.configure("TNotebook", background=bg, borderwidth=0, tabmargins=(2, 2, 2, 0))
        style.configure(
            "TNotebook.Tab",
            background=theme["tab_bg"],
            foreground=fg,
            padding=(12, 5),
        )
        style.map(
            "TNotebook.Tab",
            background=[("selected", theme["tab_selected_bg"])],
            foreground=[("selected", fg)],
        )
        style.configure(
            "TEntry",
            fieldbackground=theme["input_bg"],
            foreground=theme["input_fg"],
            insertcolor=fg,
            bordercolor=theme["button_bg"],
            lightcolor=theme["input_bg"],
            darkcolor=theme["input_bg"],
        )
        style.configure(
            "TCombobox",
            fieldbackground=theme["input_bg"],
            background=theme["button_bg"],
            foreground=theme["input_fg"],
            arrowcolor=fg,
        )
        style.map(
            "TCombobox",
            fieldbackground=[("readonly", theme["input_bg"])],
            foreground=[("readonly", theme["input_fg"])],
            selectbackground=[("readonly", theme["input_bg"])],
            selectforeground=[("readonly", theme["input_fg"])],
            background=[("active", theme["button_active_bg"])],
        )
        style.configure("TSpinbox", fieldbackground=theme["input_bg"], foreground=theme["input_fg"], arrowcolor=fg)
        style.configure(
            "TScrollbar",
            background=theme["button_bg"],
            troughcolor=bg,
            arrowcolor=fg,
            bordercolor=bg,
        )
        style.map("TScrollbar", background=[("active", theme["button_active_bg"])])
        style.configure(
            "Treeview",
            background=theme["input_bg"],
            fieldbackground=theme["input_bg"],
            foreground=theme["input_fg"],
            bordercolor=theme["button_bg"],
            rowheight=24,
        )
        style.map(
            "Treeview",
            background=[("selected", theme["select_bg"])],
            foreground=[("selected", theme["select_fg"])],
        )
        style.configure(
            "Treeview.Heading",
            background=theme["button_bg"],
            foreground=fg,
            relief="flat",
        )
        style.configure("TLabelframe", background=bg, foreground=fg)
        style.configure("TLabelframe.Label", background=bg, foreground=fg)
        style.configure("TSeparator", background=theme["button_bg"])

        self.root.option_add("*TCombobox*Listbox.background", theme["input_bg"])
        self.root.option_add("*TCombobox*Listbox.foreground", theme["input_fg"])
        self.root.option_add("*TCombobox*Listbox.selectBackground", theme["select_bg"])
        self.root.option_add("*TCombobox*Listbox.selectForeground", theme["select_fg"])

        for menu in self._menus:
            try:
                menu.configure(
                    bg=theme["menu_bg"],
                    fg=theme["menu_fg"],
                    activebackground=theme["menu_active_bg"],
                    activeforeground=theme["menu_active_fg"],
                    disabledforeground=disabled_fg,
                    selectcolor=fg,
                )
            except tk.TclError:
                pass

        for tab in self.tabs:
            tab.apply_theme(theme, self._font_family)

    def _apply_configuration(self) -> None:
        self._apply_theme()
        for tab in self.tabs:
            tab.apply_config_changes()
        self._update_controls()
        self._update_status()

    def _on_theme_changed(self, theme_name: str) -> None:
        self.config.theme = theme_name
        self._apply_theme()

    def _on_line_numbers_changed(self) -> None:
        self.config.show_line_numbers = bool(self.line_numbers_var.get())
        for tab in self.tabs:
            tab.apply_config_changes()

    def _on_auto_scroll_changed(self) -> None:
        if self._syncing_auto_scroll:
            return
        value = bool(self.auto_scroll_var.get())
        self.config.auto_scroll = value
        tab = self._active_tab()
        if tab is not None:
            tab.set_auto_scroll(value)

    # ------------------------------------------------------------------ #
    # Onglets et fichiers
    # ------------------------------------------------------------------ #
    def _tab_title(self, path: Path) -> str:
        name = path.name
        if len(name) > MAX_TAB_TITLE_LENGTH:
            return name[: MAX_TAB_TITLE_LENGTH - 1] + "…"
        return name

    def _find_tab(self, path: Path) -> LogTab | None:
        for tab in self.tabs:
            if tab.path == path:
                return tab
        return None

    def _active_tab(self) -> LogTab | None:
        try:
            selected = self.notebook.select()
        except tk.TclError:
            return None
        if not selected:
            return None
        for tab in self.tabs:
            try:
                if str(tab) == selected:
                    return tab
            except tk.TclError:
                continue
        return None

    def open_file_dialog(self) -> None:
        """Ouvre une boîte de dialogue de sélection multi-fichiers."""
        paths = filedialog.askopenfilenames(
            parent=self.root,
            title="Ouvrir un fichier de log",
            filetypes=(
                ("Fichiers de logs", "*.log *.txt *.out *.err"),
                ("Tous les fichiers", "*"),
            ),
        )
        for path in paths or ():
            self.open_file(path)

    def open_path_dialog(self) -> None:
        """Permet de saisir manuellement le chemin d'un fichier."""
        raw_path = simpledialog.askstring(
            "Ouvrir un chemin",
            "Chemin du fichier de log :",
            parent=self.root,
        )
        if raw_path and raw_path.strip():
            self.open_file(raw_path.strip().strip('"'))

    def open_file(self, raw_path: str | Path) -> LogTab | None:
        """Valide et ouvre un fichier dans un nouvel onglet."""
        try:
            path = validate_file(raw_path)
        except FileAccessError as exc:
            messagebox.showerror(
                "Impossible d'ouvrir le fichier",
                str(exc),
                parent=self.root,
            )
            return None

        add_recent_file(self.config, path)
        self._rebuild_recent_menu()

        existing = self._find_tab(path)
        if existing is not None and self.config.prevent_duplicate_tabs:
            try:
                self.notebook.select(existing)
            except tk.TclError:
                pass
            return existing

        tab = LogTab(
            self.notebook,
            path,
            self.config,
            font_family=self._font_family,
            on_state_change=self._on_tab_state_changed,
        )
        self.tabs.append(tab)
        self.notebook.add(tab, text=self._tab_title(path))
        self.notebook.select(tab)
        self._update_controls()
        self._update_status()
        return tab

    def close_current_tab(self) -> None:
        """Ferme l'onglet actif et arrête sa surveillance."""
        tab = self._active_tab()
        if tab is None:
            return
        index = self.notebook.index(tab)
        tab.close()
        self.notebook.forget(tab)
        tab.destroy()
        if tab in self.tabs:
            self.tabs.remove(tab)
        if self.tabs:
            self.notebook.select(min(index, len(self.tabs) - 1))
        self._update_controls()
        self._update_status()

    def close_all_tabs(self) -> None:
        """Arrête et ferme tous les onglets ouverts."""
        for tab in list(self.tabs):
            tab.close()

    def _rebuild_recent_menu(self) -> None:
        self.recent_menu.delete(0, "end")
        if not self.config.recent_files:
            self.recent_menu.add_command(
                label="Aucun fichier récent", state="disabled"
            )
            return
        for path in self.config.recent_files:
            label = path if len(path) <= 60 else "…" + path[-59:]
            self.recent_menu.add_command(
                label=label,
                command=lambda value=path: self.open_file(value),
            )
        self.recent_menu.add_separator()
        self.recent_menu.add_command(
            label="Effacer l'historique",
            command=self.clear_recent_files,
        )

    def clear_recent_files(self) -> None:
        """Vide l'historique des fichiers récents."""
        self.config.recent_files = []
        self._rebuild_recent_menu()

    def _on_tab_changed(self, _event: tk.Event | None = None) -> None:
        tab = self._active_tab()
        self._sync_search_from_tab(tab)
        self._update_controls()
        self._update_status()

    def _on_tab_state_changed(self, tab: LogTab) -> None:
        if self._closing:
            return
        if tab is self._active_tab():
            self._update_controls()
            self._update_status()

    def _update_controls(self) -> None:
        tab = self._active_tab()
        has_tab = tab is not None
        paused = bool(tab.paused) if tab is not None else False
        self.toolbar.set_tab_state(has_tab, paused)
        if tab is not None and not self._syncing_auto_scroll:
            self._syncing_auto_scroll = True
            try:
                self.auto_scroll_var.set(bool(tab.auto_scroll))
            finally:
                self._syncing_auto_scroll = False

    def _update_status(self) -> None:
        tab = self._active_tab()
        self.status_bar.set_info(tab.get_info() if tab is not None else None)

    # ------------------------------------------------------------------ #
    # Commandes de l'onglet actif
    # ------------------------------------------------------------------ #
    def pause_current_tab(self) -> None:
        tab = self._active_tab()
        if tab is not None:
            tab.pause()

    def resume_current_tab(self) -> None:
        tab = self._active_tab()
        if tab is not None:
            tab.resume()

    def toggle_pause_current_tab(self) -> None:
        tab = self._active_tab()
        if tab is not None:
            tab.toggle_pause()

    def clear_current_tab(self) -> None:
        tab = self._active_tab()
        if tab is not None:
            tab.clear_display()

    def reload_current_tab(self) -> None:
        tab = self._active_tab()
        if tab is not None:
            tab.reload()

    def export_current_tab(self) -> None:
        """Exporte les lignes filtrées de l'onglet actif en TXT ou CSV."""
        tab = self._active_tab()
        if tab is None:
            return
        default_name = f"{tab.path.stem}_export.txt"
        filename = filedialog.asksaveasfilename(
            parent=self.root,
            title="Exporter les lignes filtrées",
            defaultextension=".txt",
            initialfile=default_name,
            filetypes=(
                ("Fichier texte", "*.txt"),
                ("Fichier CSV", "*.csv"),
            ),
        )
        if not filename:
            return
        lines = tab.export_lines()
        try:
            count = export_lines(lines, filename)
        except OSError as exc:
            messagebox.showerror(
                "Erreur d'export",
                f"Impossible d'exporter les lignes :\n{exc}",
                parent=self.root,
            )
            return
        messagebox.showinfo(
            "Export terminé",
            f"{count} ligne(s) exportée(s) vers :\n{filename}",
            parent=self.root,
        )

    # ------------------------------------------------------------------ #
    # Statistiques, motifs personnalisés et notifications
    # ------------------------------------------------------------------ #
    def show_statistics_dialog(self) -> None:
        """Affiche les statistiques des niveaux de log de l'onglet actif."""
        tab = self._active_tab()
        if tab is None:
            messagebox.showinfo(
                "Statistiques des erreurs",
                "Aucun fichier ouvert.",
                parent=self.root,
            )
            return
        stats = tab.get_statistics()
        counts = stats["level_counts"]
        errors = counts.get("ERROR", 0) + counts.get("CRITICAL", 0)
        warnings = counts.get("WARNING", 0)
        lines = [
            f"Fichier : {stats['path']}",
            f"Statut : {stats['status_label']}",
            f"Encodage : {stats['encoding']}",
            f"Lignes en mémoire : {stats['total']}",
            f"Lignes affichées : {stats['displayed']}",
            "",
            f"Erreurs (ERROR + CRITICAL) : {errors}",
            f"Avertissements (WARNING) : {warnings}",
            "",
            "Répartition par niveau :",
        ]
        for level in LEVEL_PRIORITY:
            lines.append(f"  {level} : {counts.get(level, 0)}")
        messagebox.showinfo(
            "Statistiques des erreurs", "\n".join(lines), parent=self.root
        )

    def open_patterns_dialog(self) -> None:
        """Ouvre la gestion des motifs Regex personnalisés."""
        PatternsDialog(
            self.root,
            self.config.custom_patterns,
            on_change=self._on_patterns_changed,
            bg=self._theme["bg"],
        )

    def _on_patterns_changed(self, patterns: list[dict]) -> None:
        self.config.custom_patterns = patterns
        self.config.validate()
        for tab in self.tabs:
            tab.apply_config_changes()

    def _on_notifications_toggled(self) -> None:
        self.config.notifications_enabled = bool(self.notifications_var.get())

    # ------------------------------------------------------------------ #
    # Recherche et filtrage
    # ------------------------------------------------------------------ #
    def _toggle_search_bar(self) -> None:
        if self.search_visible_var.get():
            self.search_bar.grid()
            self.search_bar.focus_entry()
        else:
            self.search_bar.grid_remove()

    def show_search(self) -> None:
        self.search_visible_var.set(True)
        self.search_bar.grid()
        self.search_bar.focus_entry()

    def _on_search_change(self, log_filter: LogFilter) -> None:
        if self._syncing_search:
            return
        tab = self._active_tab()
        if tab is not None:
            tab.set_filter(log_filter)

    def _sync_search_from_tab(self, tab: LogTab | None) -> None:
        self._syncing_search = True
        try:
            self.search_bar.set_filter(tab.filter if tab is not None else LogFilter())
        finally:
            self._syncing_search = False

    def clear_filters(self) -> None:
        """Réinitialise la recherche et le filtrage de l'onglet actif."""
        self.search_bar.reset()

    # ------------------------------------------------------------------ #
    # Boîte de dialogue de configuration
    # ------------------------------------------------------------------ #
    def open_settings_dialog(self) -> None:
        """Ouvre une fenêtre de modification des paramètres."""
        dialog = tk.Toplevel(self.root)
        dialog.title("Paramètres")
        dialog.transient(self.root)
        dialog.resizable(False, False)
        dialog.configure(bg=self._theme["bg"])
        dialog.grab_set()

        theme_var = tk.StringVar(
            value=THEME_LABELS.get(self.config.theme, "Sombre")
        )
        font_var = tk.StringVar(value=self.config.font_family)
        font_size_var = tk.StringVar(value=str(self.config.font_size))
        poll_var = tk.StringVar(value=str(self.config.poll_interval))
        max_lines_var = tk.StringVar(value=str(self.config.max_display_lines))
        tail_var = tk.StringVar(value=str(self.config.tail_lines))
        encoding_var = tk.StringVar(value=self.config.default_encoding)
        auto_var = tk.BooleanVar(value=self.config.auto_scroll)
        errors_var = tk.BooleanVar(value=self.config.highlight_errors)
        warnings_var = tk.BooleanVar(value=self.config.highlight_warnings)
        numbers_var = tk.BooleanVar(value=self.config.show_line_numbers)
        duplicates_var = tk.BooleanVar(value=self.config.prevent_duplicate_tabs)
        notifications_var = tk.BooleanVar(value=self.config.notifications_enabled)
        cooldown_var = tk.StringVar(value=str(self.config.notification_cooldown))

        form = ttk.Frame(dialog, padding=16)
        form.pack(fill="both", expand=True)
        form.columnconfigure(1, weight=1)

        row = 0

        def add_row(label: str, widget: tk.Widget) -> None:
            nonlocal row
            ttk.Label(form, text=label).grid(
                row=row, column=0, sticky="w", padx=(0, 12), pady=4
            )
            widget.grid(row=row, column=1, sticky="ew", pady=4)
            row += 1

        theme_combo = ttk.Combobox(
            form,
            textvariable=theme_var,
            values=list(THEME_LABELS.values()),
            state="readonly",
            width=28,
        )
        add_row("Thème :", theme_combo)

        add_row("Police :", ttk.Entry(form, textvariable=font_var, width=30))
        add_row("Taille de police :", ttk.Entry(form, textvariable=font_size_var, width=30))
        add_row(
            "Intervalle de surveillance (s) :",
            ttk.Entry(form, textvariable=poll_var, width=30),
        )
        add_row(
            "Lignes max en mémoire :",
            ttk.Entry(form, textvariable=max_lines_var, width=30),
        )
        add_row(
            "Lignes affichées au démarrage :",
            ttk.Entry(form, textvariable=tail_var, width=30),
        )
        encoding_combo = ttk.Combobox(
            form,
            textvariable=encoding_var,
            values=("utf-8", "utf-8-sig", "latin-1", "cp1252", "auto"),
            width=28,
        )
        add_row("Encodage par défaut :", encoding_combo)
        add_row(
            "Délai entre notifications (s) :",
            ttk.Entry(form, textvariable=cooldown_var, width=30),
        )

        checks = ttk.Frame(form)
        checks.grid(row=row, column=0, columnspan=2, sticky="w", pady=(10, 4))
        row += 1
        for text, variable in (
            ("Défilement automatique", auto_var),
            ("Coloration des erreurs", errors_var),
            ("Coloration des avertissements", warnings_var),
            ("Numérotation des lignes", numbers_var),
            ("Empêcher les onglets en double", duplicates_var),
            ("Notifications d'erreurs", notifications_var),
        ):
            ttk.Checkbutton(checks, text=text, variable=variable).pack(
                anchor="w", pady=2
            )

        buttons = ttk.Frame(form)
        buttons.grid(row=row, column=0, columnspan=2, sticky="e", pady=(12, 0))

        def cancel() -> None:
            dialog.grab_release()
            dialog.destroy()

        def save() -> None:
            try:
                font_size = int(font_size_var.get().strip())
                poll_interval = float(poll_var.get().strip().replace(",", "."))
                max_lines = int(max_lines_var.get().strip())
                tail_lines = int(tail_var.get().strip())
                cooldown = float(cooldown_var.get().strip().replace(",", "."))
            except ValueError:
                messagebox.showerror(
                    "Paramètres invalides",
                    "Veuillez saisir des valeurs numériques valides.",
                    parent=dialog,
                )
                return
            encoding = encoding_var.get().strip() or "utf-8"
            if encoding.lower() != "auto" and not is_valid_encoding(encoding):
                messagebox.showerror(
                    "Paramètres invalides",
                    f"Encodage inconnu : {encoding}",
                    parent=dialog,
                )
                return
            if not 6 <= font_size <= 48:
                messagebox.showerror(
                    "Paramètres invalides",
                    "La taille de police doit être comprise entre 6 et 48.",
                    parent=dialog,
                )
                return
            if not 0.05 <= poll_interval <= 10:
                messagebox.showerror(
                    "Paramètres invalides",
                    "L'intervalle de surveillance doit être compris entre 0,05 et 10 secondes.",
                    parent=dialog,
                )
                return
            if max_lines < 100 or tail_lines < 1:
                messagebox.showerror(
                    "Paramètres invalides",
                    "Le nombre de lignes max doit être ≥ 100 et les lignes initiales ≥ 1.",
                    parent=dialog,
                )
                return
            if not 0 <= cooldown <= 300:
                messagebox.showerror(
                    "Paramètres invalides",
                    "Le délai entre notifications doit être compris entre 0 et 300 secondes.",
                    parent=dialog,
                )
                return

            self.config.theme = THEME_KEYS.get(theme_var.get(), "dark")
            self.config.font_family = font_var.get().strip() or "Consolas"
            self.config.font_size = font_size
            self.config.poll_interval = poll_interval
            self.config.max_display_lines = max_lines
            self.config.tail_lines = tail_lines
            self.config.default_encoding = encoding
            self.config.auto_scroll = bool(auto_var.get())
            self.config.highlight_errors = bool(errors_var.get())
            self.config.highlight_warnings = bool(warnings_var.get())
            self.config.show_line_numbers = bool(numbers_var.get())
            self.config.prevent_duplicate_tabs = bool(duplicates_var.get())
            self.config.notifications_enabled = bool(notifications_var.get())
            self.config.notification_cooldown = cooldown
            self.config.validate()

            self.theme_var.set(self.config.theme)
            self.line_numbers_var.set(self.config.show_line_numbers)
            self.auto_scroll_var.set(self.config.auto_scroll)
            self.notifications_var.set(self.config.notifications_enabled)
            self._apply_configuration()
            dialog.grab_release()
            dialog.destroy()

        ttk.Button(buttons, text="Annuler", command=cancel).pack(side="right", padx=(6, 0))
        ttk.Button(buttons, text="Enregistrer", command=save).pack(side="right")

        dialog.bind("<Escape>", lambda _e: cancel())
        dialog.update_idletasks()
        try:
            x = self.root.winfo_rootx() + 80
            y = self.root.winfo_rooty() + 80
            dialog.geometry(f"+{x}+{y}")
        except tk.TclError:
            pass

    def show_about(self) -> None:
        messagebox.showinfo(
            "À propos de LogViewer",
            "LogViewer 1.0\n\n"
            "Visualiseur de fichiers de logs en temps réel.\n"
            "Écrit en Python avec Tkinter.",
            parent=self.root,
        )

    # ------------------------------------------------------------------ #
    # Raccourcis clavier
    # ------------------------------------------------------------------ #
    def _shortcut_open(self, _event: tk.Event | None = None) -> str:
        self.open_file_dialog()
        return "break"

    def _shortcut_close(self, _event: tk.Event | None = None) -> str:
        self.close_current_tab()
        return "break"

    def _shortcut_search(self, _event: tk.Event | None = None) -> str:
        self.show_search()
        return "break"

    def _shortcut_pause(self, _event: tk.Event | None = None) -> str:
        self.toggle_pause_current_tab()
        return "break"

    def _shortcut_reload(self, _event: tk.Event | None = None) -> str:
        self.reload_current_tab()
        return "break"

    def _shortcut_export(self, _event: tk.Event | None = None) -> str:
        self.export_current_tab()
        return "break"

    def _shortcut_quit(self, _event: tk.Event | None = None) -> str:
        self._on_close_request()
        return "break"

    # ------------------------------------------------------------------ #
    # Fermeture
    # ------------------------------------------------------------------ #
    def _on_close_request(self) -> None:
        if self._closing:
            return
        self._closing = True
        self.close_all_tabs()
        if self._on_close_callback is not None:
            self._on_close_callback()
        else:
            try:
                self.root.destroy()
            except tk.TclError:
                pass
