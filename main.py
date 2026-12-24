import os
import re
import sys
import json
import shutil
import ctypes
import hashlib
import subprocess
import threading
import webbrowser
import winreg
from pathlib import Path
from tkinter import filedialog, messagebox
import psutil
import customtkinter as ctk

APP_DATA_DIR = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "Win11OptimizerPro")
os.makedirs(APP_DATA_DIR, exist_ok=True)
CONFIG_FILE = os.path.join(APP_DATA_DIR, "config.json")

ctk.set_appearance_mode("Dark")
ctk.set_default_color_theme("blue")

def is_admin():
    try:
        return ctypes.windll.shell32.IsUserAnAdmin()
    except Exception:
        return False

def format_size(bytes_size):
    for unit in ['Б', 'КБ', 'МБ', 'ГБ', 'ТБ']:
        if bytes_size < 1024.0:
            return f"{bytes_size:.2f} {unit}"
        bytes_size /= 1024.0
    return f"{bytes_size:.2f} ПБ"

def get_dir_size(path):
    total = 0
    if not path or not os.path.exists(path):
        return 0
    for root, dirs, files in os.walk(path):
        for f in files:
            try:
                total += os.path.getsize(os.path.join(root, f))
            except Exception:
                pass
    return total

def resource_path(relative_path):
    """Возвращает путь к файлу как при запуске из .py, так и внутри одного .exe."""
    base_path = getattr(sys, "_MEIPASS", os.path.abspath("."))
    return os.path.join(base_path, relative_path)

class Win11OptimizerPro(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title("Win11 Cleaner & Optimizer Pro v2.3")
        self.geometry("920x760")
        self.minsize(880, 710)

        icon_file = resource_path("cleaner_icon.ico")
        if os.path.exists(icon_file):
            self.after(200, lambda: self.iconbitmap(icon_file))

        self.config_data = self.load_config()
        ctk.set_appearance_mode(self.config_data.get("theme", "Dark"))

        self.create_header()
        self.create_tabs()
        self.create_progress_area()
        self.create_log_area()

        self.update_stats_loop()

        if not is_admin():
            self.log("⚠️ ВНИМАНИЕ: Программа запущена без прав Администратора. Системная очистка, DISM, SFC и часть твиков недоступны.")
        else:
            self.log("✅ Права Администратора подтверждены. Все модули активны.")

    def load_config(self):
        if os.path.exists(CONFIG_FILE):
            try:
                with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                pass
        return {}

    def save_config(self):
        data = {
            "theme": self.theme_menu.get(),
            "clean_vars": {k: v.get() for k, v in self.clean_vars.items()},
            "tweak_vars": {k: v.get() for k, v in self.tweak_vars.items()},
        }
        try:
            with open(CONFIG_FILE, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    # ================= УПРАВЛЕНИЕ ПРОГРЕСС-БАРОМ =================
    def create_progress_area(self):
        prog_frame = ctk.CTkFrame(self)
        prog_frame.pack(fill="x", padx=15, pady=(4, 2))

        top_row = ctk.CTkFrame(prog_frame, fg_color="transparent")
        top_row.pack(fill="x", padx=10, pady=(6, 2))

        self.status_label = ctk.CTkLabel(
            top_row,
            text="Статус: Ожидание задачи",
            font=ctk.CTkFont(size=12, weight="bold"),
            anchor="w"
        )
        self.status_label.pack(side="left")

        self.percent_label = ctk.CTkLabel(
            top_row,
            text="0%",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color="#4ea8de",
            anchor="e"
        )
        self.percent_label.pack(side="right")

        self.progress_bar = ctk.CTkProgressBar(prog_frame, height=12)
        self.progress_bar.pack(fill="x", padx=10, pady=(2, 8))
        self.progress_bar.set(0)
        self.is_indeterminate = False

    def set_progress(self, value, text=None):
        """Безопасное обновление прогресс-бара из любого потока (value от 0.0 до 1.0)."""
        def _update():
            if self.is_indeterminate:
                self.progress_bar.stop()
                self.progress_bar.configure(mode="determinate")
                self.is_indeterminate = False
            clamped = max(0.0, min(1.0, float(value)))
            self.progress_bar.set(clamped)
            self.percent_label.configure(text=f"{int(clamped * 100)}%")
            if text is not None:
                self.status_label.configure(text=f"Статус: {text}")
        self.after(0, _update)

    def start_busy_progress(self, text="Выполнение..."):
        """Включает бегущую полоску для задач с неизвестным заранее временем."""
        def _start():
            if not self.is_indeterminate:
                self.progress_bar.configure(mode="indeterminate")
                self.progress_bar.start()
                self.is_indeterminate = True
            self.percent_label.configure(text="⏳")
            self.status_label.configure(text=f"Статус: {text}")
        self.after(0, _start)

    # ================= ШАПКА С МОНИТОРИНГОМ =================
    def create_header(self):
        top_frame = ctk.CTkFrame(self)
        top_frame.pack(fill="x", padx=15, pady=(12, 6))

        left_box = ctk.CTkFrame(top_frame, fg_color="transparent")
        left_box.pack(side="left", padx=12, pady=8)

        ctk.CTkLabel(
            left_box,
            text="Win11 Cleaner & Optimizer Pro",
            font=ctk.CTkFont(size=20, weight="bold")
        ).pack(anchor="w")

        self.stats_label = ctk.CTkLabel(
            left_box,
            text="Загрузка данных системы...",
            font=ctk.CTkFont(size=12),
            text_color="#4ea8de"
        )
        self.stats_label.pack(anchor="w")

        right_box = ctk.CTkFrame(top_frame, fg_color="transparent")
        right_box.pack(side="right", padx=12, pady=8)

        ctk.CTkLabel(right_box, text="Тема:").pack(side="left", padx=(0, 6))
        self.theme_menu = ctk.CTkOptionMenu(
            right_box,
            values=["Dark", "Light", "System"],
            width=100,
            command=self.change_theme
        )
        self.theme_menu.set(self.config_data.get("theme", "Dark"))
        self.theme_menu.pack(side="left", padx=(0, 10))

        ctk.CTkButton(
            right_box,
            text="🛡️ Точка восстановления",
            fg_color="#8b5a2b",
            hover_color="#6e4620",
            width=170,
            command=lambda: threading.Thread(target=self.create_restore_point, daemon=True).start()
        ).pack(side="left")

    def change_theme(self, choice):
        ctk.set_appearance_mode(choice)
        self.save_config()

    def update_stats_loop(self):
        try:
            disk = psutil.disk_usage("C:\\")
            ram = psutil.virtual_memory()
            cpu = psutil.cpu_percent(interval=None)
            free_gb = disk.free / (1024 ** 3)
            total_gb = disk.total / (1024 ** 3)
            self.stats_label.configure(
                text=f"Диск C: свободно {free_gb:.1f} ГБ из {total_gb:.1f} ГБ  |  ОЗУ: {ram.percent}%  |  CPU: {cpu}%"
            )
        except Exception:
            pass
        self.after(2500, self.update_stats_loop)

    # ================= ВКЛАДКИ =================
    def create_tabs(self):
        self.tabview = ctk.CTkTabview(self, height=370)
        self.tabview.pack(fill="both", expand=True, padx=15, pady=2)

        self.tab_clean = self.tabview.add("🧹 Очистка")
        self.tab_tweaks = self.tabview.add("⚡ Твики Win 11")
        self.tab_files = self.tabview.add("📁 Файлы и папки")
        self.tab_apps = self.tabview.add("🚀 Автозагрузка и UWP")
        self.tab_sys = self.tabview.add("🛠️ Система и диагностика")

        self.build_clean_tab()
        self.build_tweaks_tab()
        self.build_files_tab()
        self.build_apps_tab()
        self.build_sys_tab()

    # ----------------- ВКЛАДКА 1: ОЧИСТКА -----------------
    def build_clean_tab(self):
        saved = self.config_data.get("clean_vars", {})
        self.clean_vars = {
            "temp": ctk.BooleanVar(value=saved.get("temp", True)),
            "win_update": ctk.BooleanVar(value=saved.get("win_update", True)),
            "prefetch": ctk.BooleanVar(value=saved.get("prefetch", True)),
            "logs_wer": ctk.BooleanVar(value=saved.get("logs_wer", True)),
            "thumbnails": ctk.BooleanVar(value=saved.get("thumbnails", False)),
            "recycle": ctk.BooleanVar(value=saved.get("recycle", False)),
            "browsers": ctk.BooleanVar(value=saved.get("browsers", True)),
            "gpu_games": ctk.BooleanVar(value=saved.get("gpu_games", True)),
            "gpu_drivers": ctk.BooleanVar(value=saved.get("gpu_drivers", True)),
            "dns": ctk.BooleanVar(value=saved.get("dns", True)),
            "dism_clean": ctk.BooleanVar(value=saved.get("dism_clean", False)),
        }

        cols = ctk.CTkFrame(self.tab_clean, fg_color="transparent")
        cols.pack(fill="both", expand=True, padx=10, pady=5)

        left = ctk.CTkFrame(cols)
        left.pack(side="left", fill="both", expand=True, padx=(0, 6))
        ctk.CTkLabel(left, text="Системный мусор Windows", font=ctk.CTkFont(weight="bold")).pack(pady=6)

        items_left = [
            ("temp", "Временные файлы (%TEMP% и Windows\\Temp)"),
            ("win_update", "Кэш обновлений Windows (SoftwareDistribution)"),
            ("prefetch", "Кэш запуска программ (Prefetch)"),
            ("logs_wer", "Логи Windows и отчёты об ошибках (WER)"),
            ("thumbnails", "Кэш миниатюр Проводника (Explorer Thumbnails)"),
            ("recycle", "Очистить Корзину"),
        ]
        for key, text in items_left:
            ctk.CTkCheckBox(left, text=text, variable=self.clean_vars[key]).pack(anchor="w", padx=12, pady=4)

        right = ctk.CTkFrame(cols)
        right.pack(side="right", fill="both", expand=True, padx=(6, 0))
        ctk.CTkLabel(right, text="Браузеры, Игры и Сеть", font=ctk.CTkFont(weight="bold")).pack(pady=6)

        items_right = [
            ("browsers", "Кэш браузеров (Chrome, Edge, Яндекс, Brave, Opera)"),
            ("gpu_games", "Кэш шейдеров NVIDIA/AMD, Steam, Epic Games и Discord"),
            ("gpu_drivers", "Старые установщики драйверов (C:\\NVIDIA, C:\\AMD, Intel)"),
            ("dns", "Сброс DNS-кэша (ipconfig /flushdns)"),
            ("dism_clean", "Очистка старых компонентов WinSxS (DISM — долго)"),
        ]
        for key, text in items_right:
            ctk.CTkCheckBox(right, text=text, variable=self.clean_vars[key]).pack(anchor="w", padx=12, pady=4)

        btn_bar = ctk.CTkFrame(self.tab_clean, fg_color="transparent")
        btn_bar.pack(fill="x", padx=10, pady=8)

        ctk.CTkButton(
            btn_bar,
            text="🔍 Анализировать объём мусора",
            fg_color="#3a6ea5",
            command=lambda: threading.Thread(target=self.run_cleanup, args=(True,), daemon=True).start()
        ).pack(side="left", expand=True, fill="x", padx=(0, 6))

        ctk.CTkButton(
            btn_bar,
            text="🧹 Выполнить очистку",
            fg_color="#2e8b57",
            command=lambda: threading.Thread(target=self.run_cleanup, args=(False,), daemon=True).start()
        ).pack(side="right", expand=True, fill="x", padx=(6, 0))

    def get_clean_targets(self):
        local = os.environ.get("LOCALAPPDATA", "")
        roaming = os.environ.get("APPDATA", "")
        win = os.environ.get("SystemRoot", "C:\\Windows")

        return {
            "temp": [os.environ.get("TEMP", ""), os.path.join(win, "Temp")],
            "win_update": [os.path.join(win, "SoftwareDistribution", "Download")],
            "prefetch": [os.path.join(win, "Prefetch")],
            "logs_wer": [
                os.path.join(win, "Logs"),
                os.path.join(local, "Microsoft", "Windows", "WER"),
                r"C:\ProgramData\Microsoft\Windows\WER",
            ],
            "thumbnails": [os.path.join(local, "Microsoft", "Windows", "Explorer")],
            "browsers": [
                os.path.join(local, r"Google\Chrome\User Data\Default\Cache"),
                os.path.join(local, r"Google\Chrome\User Data\Default\Code Cache"),
                os.path.join(local, r"Microsoft\Edge\User Data\Default\Cache"),
                os.path.join(local, r"Microsoft\Edge\User Data\Default\Code Cache"),
                os.path.join(local, r"Yandex\YandexBrowser\User Data\Default\Cache"),
                os.path.join(local, r"BraveSoftware\Brave-Browser\User Data\Default\Cache"),
                os.path.join(roaming, r"Opera Software\Opera Stable\Cache"),
            ],
            "gpu_games": [
                os.path.join(local, r"NVIDIA\DXCache"),
                os.path.join(local, r"NVIDIA\GLCache"),
                os.path.join(local, r"AMD\DxCache"),
                os.path.join(roaming, r"discord\Cache"),
                os.path.join(roaming, r"discord\Code Cache"),
                os.path.join(local, r"EpicGamesLauncher\Saved\webcache"),
                r"C:\Program Files (x86)\Steam\appcache\httpcache",
            ],     
            "gpu_drivers": [
                r"C:\NVIDIA",
                r"C:\ProgramData\NVIDIA Corporation\Downloader",
                r"C:\AMD",
                r"C:\ProgramData\Intel\DSA\Downloads",
            ],
        }
        
    def run_cleanup(self, dry_run=False):
        self.save_config()
        mode_name = "АНАЛИЗ (без удаления)" if dry_run else "ОЧИСТКА"
        self.log(f"\n--- Запуск: {mode_name} ---")
        targets = self.get_clean_targets()

        selected_keys = [k for k in targets if self.clean_vars[k].get()]
        extra_steps = int(self.clean_vars["recycle"].get()) + int(self.clean_vars["dns"].get() and not dry_run) + int(self.clean_vars["dism_clean"].get() and not dry_run)
        total_steps = max(1, len(selected_keys) + extra_steps)
        step = 0

        self.set_progress(0.02, f"{mode_name}: подготовка...")
        total_bytes = 0

        for key in selected_keys:
            self.set_progress(step / total_steps, f"{mode_name}: проверка [{key}]...")
            category_bytes = 0
            for p in targets[key]:
                if not p or not os.path.exists(p):
                    continue
                if dry_run:
                    category_bytes += get_dir_size(p)
                else:
                    category_bytes += self.clean_directory(p, only_thumbs=(key == "thumbnails"))
            total_bytes += category_bytes
            action = "Найдено" if dry_run else "Очищено"
            self.log(f"• [{key}] {action}: {format_size(category_bytes)}")
            step += 1
            self.set_progress(step / total_steps)

        if self.clean_vars["recycle"].get():
            self.set_progress(step / total_steps, "Очистка Корзины...")
            if dry_run:
                self.log("• [recycle] Корзина будет очищена при запуске.")
            else:
                try:
                    ctypes.windll.shell32.SHEmptyRecycleBinW(None, None, 1 | 2 | 4)
                    self.log("• [recycle] Корзина очищена.")
                except Exception as e:
                    self.log(f"❌ Ошибка очистки корзины: {e}")
            step += 1
            self.set_progress(step / total_steps)

        if self.clean_vars["dns"].get() and not dry_run:
            self.set_progress(step / total_steps, "Сброс DNS-кэша...")
            subprocess.run(["ipconfig", "/flushdns"], capture_output=True)
            self.log("• [dns] Кэш DNS успешно сброшен.")
            step += 1
            self.set_progress(step / total_steps)

        if self.clean_vars["dism_clean"].get() and not dry_run:
            self.log("⏳ Запуск DISM StartComponentCleanup (ожидайте)...")
            self.run_cmd_live(["dism.exe", "/Online", "/Cleanup-Image", "/StartComponentCleanup"], "Очистка WinSxS (DISM)")

        summary = "Всего найдено мусора" if dry_run else "Всего освобождено"
        self.set_progress(1.0, f"{mode_name} завершена ({format_size(total_bytes)})")
        self.log(f"🎉 {summary}: {format_size(total_bytes)}")

    def clean_directory(self, folder_path, only_thumbs=False):
        freed = 0
        for root, dirs, files in os.walk(folder_path, topdown=False):
            for name in files:
                if only_thumbs and not name.lower().startswith("thumbcache"):
                    continue
                fp = os.path.join(root, name)
                try:
                    sz = os.path.getsize(fp)
                    os.remove(fp)
                    freed += sz
                except Exception:
                    pass
            if not only_thumbs:
                for name in dirs:
                    try:
                        os.rmdir(os.path.join(root, name))
                    except Exception:
                        pass
        return freed

    # ----------------- ВКЛАДКА 2: ТВИКИ WIN 11 -----------------
    def build_tweaks_tab(self):
        saved = self.config_data.get("tweak_vars", {})
        self.tweak_vars = {
            "classic_menu": ctk.BooleanVar(value=saved.get("classic_menu", True)),
            "telemetry": ctk.BooleanVar(value=saved.get("telemetry", True)),
            "ads": ctk.BooleanVar(value=saved.get("ads", True)),
            "copilot_widgets": ctk.BooleanVar(value=saved.get("copilot_widgets", True)),
            "bing_search": ctk.BooleanVar(value=saved.get("bing_search", True)),
            "game_mode": ctk.BooleanVar(value=saved.get("game_mode", True)),
            "sticky_keys": ctk.BooleanVar(value=saved.get("sticky_keys", True)),
            "show_ext": ctk.BooleanVar(value=saved.get("show_ext", True)),
            "power_high": ctk.BooleanVar(value=saved.get("power_high", False)),
            "disable_hiber": ctk.BooleanVar(value=saved.get("disable_hiber", False)),
        }

        cols = ctk.CTkFrame(self.tab_tweaks, fg_color="transparent")
        cols.pack(fill="both", expand=True, padx=10, pady=5)

        left = ctk.CTkFrame(cols)
        left.pack(side="left", fill="both", expand=True, padx=(0, 6))
        ctk.CTkLabel(left, text="Интерфейс и Приватность", font=ctk.CTkFont(weight="bold")).pack(pady=6)

        t_left = [
            ("classic_menu", "Классическое контекстное меню (как в Windows 10)"),
            ("telemetry", "Отключить телеметрию и сбор данных"),
            ("ads", "Убрать рекламу и советы в меню «Пуск»"),
            ("copilot_widgets", "Скрыть Copilot и Виджеты с панели задач"),
            ("bing_search", "Отключить веб-поиск Bing в меню «Пуск»"),
        ]
        for k, txt in t_left:
            ctk.CTkCheckBox(left, text=txt, variable=self.tweak_vars[k]).pack(anchor="w", padx=12, pady=4)

        right = ctk.CTkFrame(cols)
        right.pack(side="right", fill="both", expand=True, padx=(6, 0))
        ctk.CTkLabel(right, text="Производительность и Удобство", font=ctk.CTkFont(weight="bold")).pack(pady=6)

        t_right = [
            ("game_mode", "Включить Игровой режим (Game Mode)"),
            ("sticky_keys", "Отключить залипание клавиш (5x Shift)"),
            ("show_ext", "Показывать расширения файлов (.exe, .txt) в Проводнике"),
            ("power_high", "Схема питания «Высокая производительность»"),
            ("disable_hiber", "Отключить гибернацию (освободит ГБ файла hiberfil.sys)"),
        ]
        for k, txt in t_right:
            ctk.CTkCheckBox(right, text=txt, variable=self.tweak_vars[k]).pack(anchor="w", padx=12, pady=4)

        btn_bar = ctk.CTkFrame(self.tab_tweaks, fg_color="transparent")
        btn_bar.pack(fill="x", padx=10, pady=8)

        ctk.CTkButton(
            btn_bar,
            text="⚡ Применить выбранные твики",
            fg_color="#2e8b57",
            command=self.apply_tweaks
        ).pack(side="left", expand=True, fill="x", padx=(0, 6))

        ctk.CTkButton(
            btn_bar,
            text="🔄 Перезапустить Проводник",
            fg_color="#3a6ea5",
            width=200,
            command=self.restart_explorer
        ).pack(side="left", padx=6)

        ctk.CTkButton(
            btn_bar,
            text="↩️ Откатить все твики",
            fg_color="#a83232",
            hover_color="#822424",
            width=180,
            command=self.revert_tweaks
        ).pack(side="right", padx=(6, 0))

    def set_reg(self, root, path, name, val, reg_type=winreg.REG_DWORD):
        key = winreg.CreateKey(root, path)
        winreg.SetValueEx(key, name, 0, reg_type, val)
        winreg.CloseKey(key)

    def del_reg_key(self, root, path):
        try:
            winreg.DeleteKey(root, path)
        except Exception:
            pass

    def apply_tweaks(self):
        self.save_config()
        self.set_progress(0.2, "Применение твиков реестра...")
        self.log("\n--- Применение твиков Windows 11 ---")

        if self.tweak_vars["classic_menu"].get():
            try:
                self.set_reg(winreg.HKEY_CURRENT_USER, r"Software\Classes\CLSID\{86ca1aa0-34aa-4e8b-a509-50c905bae2a2}\InprocServer32", "", "", winreg.REG_SZ)
                self.log("✔ Классическое контекстное меню включено.")
            except Exception as e:
                self.log(f"❌ Ошибка классического меню: {e}")

        if self.tweak_vars["telemetry"].get():
            try:
                self.set_reg(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Policies\Microsoft\Windows\DataCollection", "AllowTelemetry", 0)
                self.log("✔ Телеметрия отключена.")
            except Exception as e:
                self.log(f"❌ Ошибка отключения телеметрии: {e}")

        if self.tweak_vars["ads"].get():
            try:
                for v in ["SubscribedContent-338388Enabled", "SubscribedContent-338389Enabled", "SystemPaneSuggestionsEnabled"]:
                    self.set_reg(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager", v, 0)
                self.log("✔ Реклама в меню «Пуск» отключена.")
            except Exception as e:
                self.log(f"❌ Ошибка отключения рекламы: {e}")

        if self.tweak_vars["copilot_widgets"].get():
            try:
                self.set_reg(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Policies\Microsoft\Dsh", "AllowNewsAndInterests", 0)
                self.set_reg(winreg.HKEY_CURRENT_USER, r"Software\Policies\Microsoft\Windows\WindowsCopilot", "TurnOffWindowsCopilot", 1)
                self.log("✔ Copilot и Виджеты отключены через политики.")
            except Exception as e:
                self.log(f"❌ Ошибка отключения Copilot/Виджетов: {e}")

        if self.tweak_vars["bing_search"].get():
            try:
                self.set_reg(winreg.HKEY_CURRENT_USER, r"Software\Policies\Microsoft\Windows\Explorer", "DisableSearchBoxSuggestions", 1)
                self.log("✔ Веб-поиск Bing в меню «Пуск» отключён.")
            except Exception as e:
                self.log(f"❌ Ошибка отключения Bing: {e}")

        self.set_progress(0.65, "Применение параметров системы...")

        if self.tweak_vars["game_mode"].get():
            try:
                self.set_reg(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\GameBar", "AutoGameModeEnabled", 1)
                self.log("✔ Игровой режим активирован.")
            except Exception as e:
                self.log(f"❌ Ошибка Игрового режима: {e}")

        if self.tweak_vars["sticky_keys"].get():
            try:
                self.set_reg(winreg.HKEY_CURRENT_USER, r"Control Panel\Accessibility\StickyKeys", "Flags", "506", winreg.REG_SZ)
                self.log("✔ Залипание клавиш отключено.")
            except Exception as e:
                self.log(f"❌ Ошибка настройки залипания клавиш: {e}")

        if self.tweak_vars["show_ext"].get():
            try:
                self.set_reg(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced", "HideFileExt", 0)
                self.log("✔ Отображение расширений файлов включено.")
            except Exception as e:
                self.log(f"❌ Ошибка показа расширений: {e}")

        if self.tweak_vars["power_high"].get():
            try:
                subprocess.run(["powercfg", "/setactive", "8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c"], check=False)
                self.log("✔ Включена схема «Высокая производительность».")
            except Exception as e:
                self.log(f"❌ Ошибка схемы питания: {e}")

        if self.tweak_vars["disable_hiber"].get():
            try:
                subprocess.run(["powercfg", "-h", "off"], check=False)
                self.log("✔ Гибернация отключена (файл hiberfil.sys удалён).")
            except Exception as e:
                self.log(f"❌ Ошибка отключения гибернации: {e}")

        self.set_progress(1.0, "Применение твиков завершено")
        self.log("💡 Совет: нажмите «Перезапустить Проводник», чтобы изменения меню вступили в силу.")

    def revert_tweaks(self):
        self.set_progress(0.3, "Откат твиков Windows 11...")
        self.log("\n--- Откат твиков к стандартным настройкам Windows 11 ---")
        try:
            self.del_reg_key(winreg.HKEY_CURRENT_USER, r"Software\Classes\CLSID\{86ca1aa0-34aa-4e8b-a509-50c905bae2a2}\InprocServer32")
            self.del_reg_key(winreg.HKEY_CURRENT_USER, r"Software\Classes\CLSID\{86ca1aa0-34aa-4e8b-a509-50c905bae2a2}")
            self.set_reg(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Policies\Microsoft\Dsh", "AllowNewsAndInterests", 1)
            self.set_reg(winreg.HKEY_CURRENT_USER, r"Software\Policies\Microsoft\Windows\WindowsCopilot", "TurnOffWindowsCopilot", 0)
            self.set_reg(winreg.HKEY_CURRENT_USER, r"Software\Policies\Microsoft\Windows\Explorer", "DisableSearchBoxSuggestions", 0)
            self.set_reg(winreg.HKEY_CURRENT_USER, r"Control Panel\Accessibility\StickyKeys", "Flags", "510", winreg.REG_SZ)
            subprocess.run(["powercfg", "-h", "on"], check=False)
            self.set_progress(1.0, "Твики возвращены к стандартным настройкам")
            self.log("✔ Основные твики возвращены в исходное состояние. Перезапустите Проводник.")
        except Exception as e:
            self.set_progress(0.0, "Ошибка отката твиков")
            self.log(f"❌ Ошибка отката: {e}")

    def restart_explorer(self):
        self.set_progress(0.5, "Перезапуск Проводника...")
        subprocess.run(["taskkill", "/f", "/im", "explorer.exe"], capture_output=True)
        subprocess.Popen(["explorer.exe"])
        self.set_progress(1.0, "Проводник перезапущен")
        self.log("🔄 Проводник Windows перезапущен.")

    # ----------------- ВКЛАДКА 3: ФАЙЛЫ И ПАПКИ -----------------
    def build_files_tab(self):
        grid = ctk.CTkFrame(self.tab_files, fg_color="transparent")
        grid.pack(fill="both", expand=True, padx=15, pady=10)

        tools = [
            ("📁 Удалить пустые папки", "Рекурсивно удаляет все пустые подпапки в выбранной директории.", self.tool_empty_folders),
            ("👯 Найти и удалить дубликаты", "Ищет полные копии файлов по SHA-256 хешу и удаляет дубли.", lambda: threading.Thread(target=self.tool_duplicates, daemon=True).start()),
            ("🐘 Топ-15 самых больших файлов", "Показывает 15 самых тяжёлых файлов в выбранной папке или на диске.", lambda: threading.Thread(target=self.tool_largest_files, daemon=True).start()),
            ("📦 Разобрать папку «Загрузки»", "Сортирует файлы в Downloads по подпапкам (Архивы, Видео, Установщики).", self.tool_sort_downloads),
            ("🔗 Удалить сломанные ярлыки", "Проверяет Рабочий стол и удаляет .lnk ярлыки, ведущие в никуда.", self.tool_broken_shortcuts),
        ]

        for title, desc, cmd in tools:
            row = ctk.CTkFrame(grid)
            row.pack(fill="x", pady=4)
            ctk.CTkLabel(row, text=title, font=ctk.CTkFont(size=14, weight="bold"), width=250, anchor="w").pack(side="left", padx=(12, 6), pady=9)
            ctk.CTkButton(row, text="Запустить", width=110, command=cmd).pack(side="right", padx=12)
            ctk.CTkLabel(row, text=desc, text_color="gray", anchor="w", justify="left", wraplength=380).pack(side="left", fill="x", expand=True, padx=5)

    def is_protected_dir(self, path):
        norm = os.path.normpath(path).lower()
        return norm in ["c:\\", "c:\\windows", "c:\\program files", "c:\\program files (x86)", "c:\\users"]

    def tool_empty_folders(self):
        target = filedialog.askdirectory(title="Выберите папку для поиска пустых подпапок")
        if not target:
            return
        if self.is_protected_dir(target):
            messagebox.showwarning("Защита", "Нельзя запускать в корне диска C: или системных папках.")
            return
        self.set_progress(0.3, "Поиск пустых папок...")
        removed = 0
        for root, dirs, _ in os.walk(target, topdown=False):
            for d in dirs:
                fp = os.path.join(root, d)
                try:
                    if not os.listdir(fp):
                        os.rmdir(fp)
                        removed += 1
                except Exception:
                    pass
        self.set_progress(1.0, f"Удалено пустых папок: {removed}")
        self.log(f"\n📁 Проверка '{target}': удалено пустых папок — {removed}")

    def tool_duplicates(self):
        target = filedialog.askdirectory(title="Выберите папку для поиска дубликатов")
        if not target:
            return
        if self.is_protected_dir(target):
            messagebox.showwarning("Защита", "Выберите конкретную папку (например, Загрузки или Документы).")
            return

        self.start_busy_progress("Сканирование дубликатов по SHA-256...")
        self.log(f"\n👯 Сканирование дубликатов в '{target}'...")
        hashes = {}
        duplicates = []

        for root, _, files in os.walk(target):
            for f in files:
                fp = os.path.join(root, f)
                try:
                    sz = os.path.getsize(fp)
                    if sz == 0:
                        continue
                    h = hashlib.sha256()
                    with open(fp, "rb") as file_obj:
                        for chunk in iter(lambda: file_obj.read(65536), b""):
                            h.update(chunk)
                    digest = h.hexdigest()
                    if digest in hashes:
                        duplicates.append((fp, sz))
                    else:
                        hashes[digest] = fp
                except Exception:
                    pass

        if not duplicates:
            self.set_progress(1.0, "Дубликаты не найдены")
            self.log("✔ Дубликаты не найдены.")
            return

        total_dup_size = sum(x[1] for x in duplicates)
        self.set_progress(1.0, f"Найдено дубликатов: {len(duplicates)} шт.")
        self.log(f"Найдено дубликатов: {len(duplicates)} шт. на сумму {format_size(total_dup_size)}")
        if messagebox.askyesno("Удаление дубликатов", f"Найдено {len(duplicates)} копий файлов ({format_size(total_dup_size)}).\nУдалить все копии, оставив по одному оригиналу?"):
            deleted = 0
            for idx, (fp, _) in enumerate(duplicates, 1):
                try:
                    os.remove(fp)
                    deleted += 1
                except Exception:
                    pass
                self.set_progress(idx / len(duplicates), f"Удаление дубликатов ({idx}/{len(duplicates)})...")
            self.set_progress(1.0, f"Удалено дубликатов: {deleted} шт.")
            self.log(f"✔ Удалено дубликатов: {deleted} шт.")

    def tool_largest_files(self):
        target = filedialog.askdirectory(title="Выберите папку для поиска самых больших файлов")
        if not target:
            return
        self.start_busy_progress("Поиск самых больших файлов...")
        self.log(f"\n🐘 Поиск 15 самых больших файлов в '{target}'...")
        file_list = []
        for root, _, files in os.walk(target):
            for f in files:
                fp = os.path.join(root, f)
                try:
                    file_list.append((os.path.getsize(fp), fp))
                except Exception:
                    pass
        file_list.sort(reverse=True, key=lambda x: x[0])
        for idx, (sz, fp) in enumerate(file_list[:15], 1):
            self.log(f"{idx}. [{format_size(sz)}] {fp}")
        self.set_progress(1.0, "Поиск тяжёлых файлов завершён")

    def tool_sort_downloads(self):
        downloads = str(Path.home() / "Downloads")
        if not os.path.exists(downloads):
            self.log("❌ Папка Загрузки не найдена.")
            return
        categories = {
            "Архивы": [".zip", ".rar", ".7z", ".tar", ".gz"],
            "Установщики": [".exe", ".msi", ".iso"],
            "Изображения": [".jpg", ".jpeg", ".png", ".gif", ".webp", ".svg"],
            "Документы": [".pdf", ".doc", ".docx", ".xls", ".xlsx", ".txt", ".ppt", ".pptx"],
            "Видео и Аудио": [".mp4", ".mkv", ".avi", ".mp3", ".wav", ".flac"],
        }
        items = os.listdir(downloads)
        total = max(1, len(items))
        moved = 0
        for idx, item in enumerate(items, 1):
            self.set_progress(idx / total, "Сортировка папки Загрузки...")
            src = os.path.join(downloads, item)
            if not os.path.isfile(src):
                continue
            ext = os.path.splitext(item)[1].lower()
            for folder_name, exts in categories.items():
                if ext in exts:
                    dest_dir = os.path.join(downloads, folder_name)
                    os.makedirs(dest_dir, exist_ok=True)
                    dest = os.path.join(dest_dir, item)
                    if not os.path.exists(dest):
                        shutil.move(src, dest)
                        moved += 1
                    break
        self.set_progress(1.0, f"Сортировка завершена (перемещено: {moved})")
        self.log(f"\n🗂️ Сортировка Загрузок завершена. Перемещено файлов: {moved}")

    def tool_broken_shortcuts(self):
        self.set_progress(0.4, "Проверка ярлыков Рабочего стола...")
        desktop = str(Path.home() / "Desktop")
        ps_script = f'''
$shell = New-Object -ComObject WScript.Shell
$removed = 0
Get-ChildItem -Path "{desktop}" -Filter *.lnk | ForEach-Object {{
    $target = $shell.CreateShortcut($_.FullName).TargetPath
    if ($target -and -not (Test-Path $target)) {{
        Remove-Item $_.FullName -Force
        $removed++
    }}
}}
Write-Output $removed
'''
        res = subprocess.run(["powershell", "-Command", ps_script], capture_output=True, text=True)
        count = res.stdout.strip() or "0"
        self.set_progress(1.0, f"Удалено битых ярлыков: {count}")
        self.log(f"\n🔗 Проверка Рабочего стола завершена. Удалено битых ярлыков: {count}")

    # ----------------- ВКЛАДКА 4: АВТОЗАГРУЗКА И UWP -----------------
    def build_apps_tab(self):
        cols = ctk.CTkFrame(self.tab_apps, fg_color="transparent")
        cols.pack(fill="both", expand=True, padx=10, pady=5)

        left = ctk.CTkFrame(cols)
        left.pack(side="left", fill="both", expand=True, padx=(0, 6))
        ctk.CTkLabel(left, text="Автозагрузка текущего пользователя (Run)", font=ctk.CTkFont(weight="bold")).pack(pady=6)

        self.startup_scroll = ctk.CTkScrollableFrame(left, height=210)
        self.startup_scroll.pack(fill="both", expand=True, padx=10, pady=5)

        ctk.CTkButton(left, text="🔄 Обновить список автозагрузки", command=self.load_startup_items).pack(pady=6, padx=10, fill="x")
        self.load_startup_items()

        right = ctk.CTkFrame(cols)
        right.pack(side="right", fill="both", expand=True, padx=(6, 0))
        ctk.CTkLabel(right, text="Удаление встроенного мусора (Bloatware)", font=ctk.CTkFont(weight="bold")).pack(pady=6)

        self.uwp_apps = {
            "Microsoft.BingNews": "Новости (Bing News)",
            "Microsoft.BingWeather": "Погода (Bing Weather)",
            "Microsoft.MicrosoftSolitaireCollection": "Коллекция пасьянсов (Solitaire)",
            "Clipchamp.Clipchamp": "Видеоредактор Clipchamp",
            "Microsoft.549981C3F5F10": "Голосовой помощник Cortana",
            "Microsoft.WindowsMaps": "Карты Windows",
            "Microsoft.People": "Люди (People)",
            "Microsoft.GetHelp": "Техническая поддержка (Get Help)",
        }
        self.uwp_vars = {}
        uwp_scroll = ctk.CTkScrollableFrame(right, height=210)
        uwp_scroll.pack(fill="both", expand=True, padx=10, pady=5)

        for pkg, label in self.uwp_apps.items():
            var = ctk.BooleanVar(value=False)
            self.uwp_vars[pkg] = var
            ctk.CTkCheckBox(uwp_scroll, text=label, variable=var).pack(anchor="w", padx=8, pady=4)

        ctk.CTkButton(
            right,
            text="🗑️ Удалить выбранные приложения",
            fg_color="#a83232",
            hover_color="#822424",
            command=lambda: threading.Thread(target=self.remove_uwp_apps, daemon=True).start()
        ).pack(pady=6, padx=10, fill="x")

    def load_startup_items(self):
        for w in self.startup_scroll.winfo_children():
            w.destroy()
        try:
            key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run", 0, winreg.KEY_READ)
            i = 0
            while True:
                try:
                    name, val, _ = winreg.EnumValue(key, i)
                    row = ctk.CTkFrame(self.startup_scroll)
                    row.pack(fill="x", pady=3)
                    ctk.CTkLabel(row, text=name, font=ctk.CTkFont(weight="bold"), anchor="w").pack(side="left", padx=8)
                    ctk.CTkButton(
                        row,
                        text="Убрать",
                        width=65,
                        fg_color="#a83232",
                        command=lambda n=name: self.delete_startup_item(n)
                    ).pack(side="right", padx=6, pady=4)
                    i += 1
                except OSError:
                    break
            winreg.CloseKey(key)
        except Exception as e:
            ctk.CTkLabel(self.startup_scroll, text=f"Ошибка чтения: {e}").pack()

    def delete_startup_item(self, name):
        try:
            key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run", 0, winreg.KEY_SET_VALUE)
            winreg.DeleteValue(key, name)
            winreg.CloseKey(key)
            self.log(f"🚀 Удалено из автозагрузки: {name}")
            self.load_startup_items()
        except Exception as e:
            self.log(f"❌ Не удалось удалить {name}: {e}")

    def remove_uwp_apps(self):
        selected = [pkg for pkg, var in self.uwp_vars.items() if var.get()]
        if not selected:
            self.log("⚠️ Выберите хотя бы одно приложение для удаления.")
            return
        self.log("\n--- Удаление встроенных UWP-приложений ---")
        for idx, pkg in enumerate(selected, 1):
            self.set_progress((idx - 1) / len(selected), f"Удаление {pkg} ({idx}/{len(selected)})...")
            self.log(f"⏳ Удаление {pkg}...")
            cmd = f'Get-AppxPackage *{pkg}* | Remove-AppxPackage'
            res = subprocess.run(["powershell", "-Command", cmd], capture_output=True, text=True)
            if res.returncode == 0:
                self.log(f"✔ Пакет {pkg} удалён.")
            else:
                self.log(f"❌ Ошибка при удалении {pkg}.")
        self.set_progress(1.0, "Удаление выбранных приложений завершено")

    # ----------------- ВКЛАДКА 5: СИСТЕМА И ДИАГНОСТИКА -----------------
    def build_sys_tab(self):
        box = ctk.CTkFrame(self.tab_sys, fg_color="transparent")
        box.pack(fill="both", expand=True, padx=15, pady=10)

        sys_tools = [
            ("🩺 Проверка системных файлов (SFC)", "Запускает sfc /scannow для восстановления повреждённых файлов Windows.", lambda: threading.Thread(target=self.run_cmd_live, args=(["sfc", "/scannow"], "Проверка SFC"), daemon=True).start()),
            ("🧱 Восстановление образа системы (DISM)", "Запускает DISM /Online /Cleanup-Image /RestoreHealth.", lambda: threading.Thread(target=self.run_cmd_live, args=(["dism", "/Online", "/Cleanup-Image", "/RestoreHealth"], "Восстановление DISM"), daemon=True).start()),
            ("🔋 Отчёт об износе батареи (для ноутбуков)", "Генерирует battery-report.html и открывает его в браузере.", self.generate_battery_report),
            ("🌐 Сброс сетевого стека (Winsock + IP)", "Помогает при проблемах с интернетом после VPN или сбоев сети.", self.reset_network),
        ]

        for title, desc, cmd in sys_tools:
            row = ctk.CTkFrame(box)
            row.pack(fill="x", pady=5)
            ctk.CTkLabel(row, text=title, font=ctk.CTkFont(size=14, weight="bold"), width=290, anchor="w").pack(side="left", padx=(12, 6), pady=10)
            ctk.CTkButton(row, text="Выполнить", width=110, command=cmd).pack(side="right", padx=12)
            ctk.CTkLabel(row, text=desc, text_color="gray", anchor="w", justify="left", wraplength=350).pack(side="left", fill="x", expand=True, padx=5)

    def run_cmd_live(self, cmd_list, title):
        """Запуск DISM / SFC с живым перехватом процентов выполнения в реальном времени."""
        self.log(f"\n⏳ Запуск: {title} (отслеживание процентов в реальном времени)...")
        self.start_busy_progress(f"{title}: инициализация...")
        try:
            proc = subprocess.Popen(
                cmd_list,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                bufsize=0
            )
            buffer = b""
            while True:
                chunk = proc.stdout.read(64)
                if not chunk and proc.poll() is not None:
                    break
                if chunk:
                    buffer += chunk
                    text = buffer.decode("cp866", errors="ignore")
                    matches = re.findall(r"(\d+(?:[.,]\d+)?)\s*%", text)
                    if matches:
                        pct_str = matches[-1].replace(",", ".")
                        try:
                            pct_val = float(pct_str)
                            self.set_progress(pct_val / 100.0, f"{title}: {pct_val:.1f}%")
                        except ValueError:
                            pass
                    if len(buffer) > 4096:
                        buffer = buffer[-1024:]

            if proc.returncode == 0:
                self.set_progress(1.0, f"{title}: успешно завершено")
                self.log(f"✔ {title} успешно завершена!")
            else:
                self.set_progress(0.0, f"{title}: завершено с ошибкой")
                self.log(f"❌ {title} завершилась с ошибкой (убедитесь, что запущено от Администратора).")
        except Exception as e:
            self.set_progress(0.0, f"Ошибка запуска {title}")
            self.log(f"❌ Ошибка запуска: {e}")

    def generate_battery_report(self):
        self.set_progress(0.5, "Создание отчёта о батарее...")
        report_path = os.path.join(APP_DATA_DIR, "battery-report.html")
        subprocess.run(["powercfg", "/batteryreport", "/output", report_path], capture_output=True, text=True)
        if os.path.exists(report_path):
            self.set_progress(1.0, "Отчёт о батарее готов")
            self.log(f"\n🔋 Отчёт о батарее сохранён: {report_path}")
            webbrowser.open(f"file://{report_path}")
        else:
            self.set_progress(0.0, "Батарея не обнаружена")
            self.log("\n⚠️ Не удалось создать отчёт (возможно, это стационарный ПК без аккумулятора).")

    def reset_network(self):
        self.set_progress(0.4, "Сброс Winsock и DNS...")
        subprocess.run(["netsh", "winsock", "reset"], capture_output=True)
        subprocess.run(["ipconfig", "/flushdns"], capture_output=True)
        self.set_progress(1.0, "Сетевой стек сброшен")
        self.log("\n🌐 Сетевой стек Winsock и DNS сброшены. Рекомендуется перезагрузить ПК.")

    # ----------------- ТОЧКА ВОССТАНОВЛЕНИЯ И ЛОГИ -----------------
    def create_restore_point(self):
        self.start_busy_progress("Создание точки восстановления системы...")
        self.log("\n🛡️ Создание точки восстановления системы (ожидайте 15–30 сек)...")
        cmd = 'Checkpoint-Computer -Description "Win11_Optimizer_Pro_Backup" -RestorePointType "MODIFY_SETTINGS"'
        try:
            res = subprocess.run(["powershell", "-Command", cmd], capture_output=True, text=True)
            if res.returncode == 0:
                self.set_progress(1.0, "Точка восстановления создана")
                self.log("✔ Точка восстановления успешно создана!")
            else:
                self.set_progress(0.0, "Ошибка создания точки восстановления")
                self.log(f"❌ Ошибка создания точки восстановления (проверьте права Администратора и защиту диска C:).\n{res.stderr.strip()}")
        except Exception as e:
            self.set_progress(0.0, "Ошибка PowerShell")
            self.log(f"❌ Ошибка PowerShell: {e}")

    def create_log_area(self):
        log_header = ctk.CTkFrame(self, fg_color="transparent")
        log_header.pack(fill="x", padx=15, pady=(2, 0))
        ctk.CTkLabel(log_header, text="Журнал операций:", font=ctk.CTkFont(size=13, weight="bold")).pack(side="left")
        ctk.CTkButton(log_header, text="Очистить лог", width=100, height=24, fg_color="gray30", command=lambda: self.log_box.delete("1.0", "end")).pack(side="right")

        self.log_box = ctk.CTkTextbox(self, height=135, font=ctk.CTkFont(family="Consolas", size=12))
        self.log_box.pack(fill="both", expand=False, padx=15, pady=(4, 12))

    def log(self, message):
        self.log_box.insert("end", message + "\n")
        self.log_box.see("end")

if __name__ == "__main__":
    if not is_admin():
        ctypes.windll.shell32.ShellExecuteW(
            None, "runas", sys.executable, f'"{os.path.abspath(__file__)}"', None, 1
        )
        sys.exit(0)

    app = Win11OptimizerPro()
    app.mainloop()
