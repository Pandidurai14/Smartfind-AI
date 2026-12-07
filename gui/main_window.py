import customtkinter as ctk
from tkinter import filedialog
import cv2
import numpy as np
import os
from datetime import datetime
from PIL import Image, ImageTk
from camera.camera import CameraStream
from ai_engine.detector import PersonDetector
from ai_engine.face_engine import FaceEngine
from ai_engine.quality import is_sharp, sharpness_score
from config import BLUR_THRESHOLD, FACE_MATCH_THRESHOLD
from ai_engine.low_light import adjust_brightness
from ai_engine.quality_enhance import adjust_sharpness

# How many frames a matched person may have NO detectable face (cloth, head turned,
# over-exposed) before the box turns orange 'FACE HIDDEN'. ~10 frames = about 0.3 sec.
FACE_LOST_GRACE = 10
from gui.theme import (BG, SIDEBAR, CARD, BORDER, TITLE_TXT, MUTED_TXT, 
                       ACCENT, ACCENT_HOVER, GREEN, ORANGE, RED, 
                       CANVAS_BG, CAPTURE_BG, SWITCH_ON,
                       BG_DARK, SIDEBAR_BG, CARD_BG, CARD_BORDER, MUTED)


def load_app_logo(size=40):
    """assets/logo.png AV monogram crop -> PIL image (None if missing).

    Full logo = AV mark (top) + ALPHA VISION text (bottom). Icon box ku
    AV mark mattum crop pannrom.
    """
    try:
        base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        for name in ("logo.png", "logo.jpg", "logo.jpeg"):
            p = os.path.join(base, "assets", name)
            if os.path.isfile(p):
                img = Image.open(p).convert("RGB")
                w, h = img.size
                mono = img.crop((int(w * 0.13), int(h * 0.15), int(w * 0.90), int(h * 0.60)))
                mono.thumbnail((size, size), Image.LANCZOS)
                return mono
    except Exception as e:
        print(f"Logo load failed: {e}")
    return None


class MainWindow(ctk.CTk):
    def __init__(self, user=None):
        super().__init__()
        ctk.set_appearance_mode("Dark")
        ctk.set_default_color_theme("blue")
        self.title("SmartFind AI V5.0 - Find • Track • Secure")
        self.geometry("1380x820")
        self.configure(fg_color=BG)
        self.current_theme = "Dark"
        self.current_page = "DashboardPage"
        
        # Store current user (or use Guest if None)
        self.current_user = user if user else {"id": 0, "name": "Guest User", "email": "guest@local"}
        self.logout_requested = False

        # --- Deep-learning backend: YOLOv11 + ArcFace (InsightFace) ---
        self.yolo_ok = False
        self.face_ok = False
        try:
            self.detector = PersonDetector()
            self.yolo_ok = True
        except Exception as e:
            print(f"YOLO load failed: {e}")
            self.detector = None
        try:
            self.face_engine = FaceEngine()
            self.face_ok = True
        except Exception as e:
            print(f"Face model load failed: {e}")
            self.face_engine = None
        self.target_embedding = None
        self.current_target_image = None
        self.current_target_original = None
        self.auto_pdf_enabled = False
        self.sound_enabled = True
        self._load_app_settings()
        self.cameras_connected = 0
        self.last_fps = 0  # Track FPS for dashboard

        # ----- Top bar -----
        self.topbar = ctk.CTkFrame(self, fg_color=BG, height=62)
        self.topbar.pack(fill="x", padx=12, pady=(10, 4))
        self.topbar.pack_propagate(False)

        logo_box = ctk.CTkFrame(self.topbar, fg_color="white", width=44, height=44, corner_radius=10)
        logo_box.pack(side="left", padx=(4, 10), pady=8)
        logo_box.pack_propagate(False)
        logo_pil = load_app_logo(40)
        if logo_pil is not None:
            self._logo_ctk = ctk.CTkImage(light_image=logo_pil, dark_image=logo_pil, size=logo_pil.size)
            ctk.CTkLabel(logo_box, image=self._logo_ctk, text="", fg_color="white").pack(expand=True)
            try:
                self._logo_tk = ImageTk.PhotoImage(logo_pil.resize((32, 32), Image.LANCZOS))
                self.iconphoto(True, self._logo_tk)
            except Exception:
                pass
        else:
            ctk.CTkLabel(logo_box, text="A", font=ctk.CTkFont(size=22, weight="bold"), text_color="#0a1428").pack(expand=True)

        title_box = ctk.CTkFrame(self.topbar, fg_color="transparent")
        title_box.pack(side="left")
        ctk.CTkLabel(title_box, text="SmartFind AI", font=ctk.CTkFont(size=22, weight="bold"), text_color=TITLE_TXT).pack(anchor="w")
        ctk.CTkLabel(title_box, text="Find • Track • Secure", font=ctk.CTkFont(size=12), text_color=MUTED_TXT).pack(anchor="w")

        # right side - User profile with menu
        admin_box = ctk.CTkFrame(self.topbar, fg_color="transparent")
        admin_box.pack(side="right", padx=6)
        
        # Get user's first name and initial
        first_name = self.current_user["name"].split()[0]
        initial = first_name[0].upper()
        
        # Avatar with initial
        self.avatar_label = ctk.CTkLabel(admin_box, text=initial, font=ctk.CTkFont(size=14, weight="bold"), 
                                        text_color="black", fg_color="#b8b8f0", 
                                        width=32, height=32, corner_radius=16)
        self.avatar_label.pack(side="left", padx=(0, 8))
        
        # Username button (clickable)
        self.username_btn = ctk.CTkButton(admin_box, text=f"{first_name}  ▾", 
                                         font=ctk.CTkFont(size=14),
                                         text_color=TITLE_TXT,
                                         fg_color="transparent",
                                         hover_color=BORDER,
                                         command=self.toggle_user_menu)
        self.username_btn.pack(side="left", padx=(0, 12))
        
        # User menu (hidden by default)
        self.user_menu = None
        
        ctk.CTkLabel(admin_box, text="🔔", font=ctk.CTkFont(size=18)).pack(side="left", padx=6)
        self.backend_label = ctk.CTkLabel(admin_box, text="● Loading models...",
                                          font=ctk.CTkFont(size=13), text_color="#f0a35e")
        self.backend_label.pack(side="left", padx=10)
        self.update_backend_status()

        sep = ctk.CTkFrame(self, fg_color=BORDER, height=1)
        sep.pack(fill="x", padx=24, pady=0)

        # ----- Body: sidebar + container -----
        self.body = ctk.CTkFrame(self, fg_color="transparent")
        self.body.pack(fill="both", expand=True, padx=12, pady=6)
        self.body.grid_columnconfigure(1, weight=1)
        self.body.grid_rowconfigure(0, weight=1)

        self.sidebar = ctk.CTkFrame(self.body, fg_color=SIDEBAR, width=220, corner_radius=14)
        self.sidebar.grid(row=0, column=0, sticky="nsw", padx=(0, 10))
        self.sidebar.grid_propagate(False)
        self.sidebar.configure(width=220)

        self.nav_buttons = {}
        ctk.CTkLabel(self.sidebar, text="MENU", font=ctk.CTkFont(size=11, weight="bold"),
                     text_color=MUTED_TXT).pack(anchor="w", padx=20, pady=(14, 2))
        nav_items = [
            ("DashboardPage", "⌂  Dashboard"),
            ("LiveCameraPage", "❖  Live Cameras"),
            ("VideoSearchPage", "○  Video Search"),
            ("MatchesPage", "✔  Matches"),
            ("ReportPage", "▤  Report"),
            ("SettingsPage", "⚙  Settings"),
        ]
        for i, (key, txt) in enumerate(nav_items):
            b = ctk.CTkButton(self.sidebar, text=txt, anchor="w", height=42,
                              font=ctk.CTkFont(size=14, weight="bold" if i == 0 else "normal"),
                              fg_color=ACCENT if i == 0 else "transparent",
                              hover_color="#1a2f52", text_color=TITLE_TXT,
                              command=lambda k=key: self.show_frame(k))
            b.pack(fill="x", padx=10, pady=4 if i > 0 else (2, 4))
            self.nav_buttons[key] = b

        # Authorized box
        auth = ctk.CTkFrame(self.sidebar, fg_color="transparent", border_width=1, border_color=CARD_BORDER, corner_radius=10)
        auth.pack(side="bottom", fill="x", padx=10, pady=(6, 6))
        ctk.CTkLabel(auth, text="🛡 Authorized Access Only", font=ctk.CTkFont(size=12, weight="bold"), text_color=TITLE_TXT,
                     wraplength=180, justify="left").pack(anchor="w", padx=10, pady=(10, 4))
        ctk.CTkLabel(auth, text="This system is for security and defence use. All data is handled with strict privacy and security protocols.",
                     font=ctk.CTkFont(size=11), text_color=MUTED, wraplength=180, justify="left").pack(anchor="w", padx=10, pady=(0, 10))
        ctk.CTkLabel(self.sidebar, text="SmartFind AI V5.0\nAI-Powered Multi-Camera Search & Tracking",
                     font=ctk.CTkFont(size=11), text_color=ACCENT, justify="left").pack(side="bottom", anchor="w", padx=12, pady=(0, 12))

        self.container = ctk.CTkFrame(self.body, fg_color="transparent")
        self.container.grid(row=0, column=1, sticky="nsew")
        self.container.grid_rowconfigure(0, weight=1)
        self.container.grid_columnconfigure(0, weight=1)

        self.frames = {}
        for PageClass in (DashboardPage, LiveCameraPage, VideoSearchPage, MatchesPage, ReportPage, SettingsPage):
            page_name = PageClass.__name__
            frame = PageClass(parent=self.container, controller=self)
            self.frames[page_name] = frame
            frame.grid(row=0, column=0, sticky="nsew")

        self.show_frame("DashboardPage")

    def show_frame(self, page_name):
        self.current_page = page_name
        # highlight nav - active: blue bg + white text, inactive: transparent + theme text
        for k, btn in self.nav_buttons.items():
            if k == page_name:
                btn.configure(fg_color=ACCENT, text_color="white", font=ctk.CTkFont(size=14, weight="bold"))
            else:
                btn.configure(fg_color="transparent", text_color=TITLE_TXT, font=ctk.CTkFont(size=14))
        
        # Stop live updates on all pages first
        if "DashboardPage" in self.frames:
            try:
                self.frames["DashboardPage"]._stop_live_updates()
            except Exception:
                pass
        
        # stop streams when leaving
        if page_name != "LiveCameraPage" and "LiveCameraPage" in self.frames:
            try:
                self.frames["LiveCameraPage"].stop_camera()
            except Exception:
                pass
        if page_name != "VideoSearchPage" and "VideoSearchPage" in self.frames:
            try:
                self.frames["VideoSearchPage"].stop_video()
            except Exception:
                pass
        frame = self.frames[page_name]
        frame.tkraise()
        
        # Dashboard: full refresh + start live updates
        if page_name == "DashboardPage":
            try:
                frame.refresh()
                frame.start_live_updates()
            except Exception as e:
                print(f"Dashboard refresh error: {e}")
        
        # Matches page open panna auto-refresh - pudhu match udane theriyum
        if page_name == "MatchesPage":
            try:
                frame.refresh()
            except Exception as e:
                print(f"Matches refresh error: {e}")
        if page_name == "ReportPage":
            try:
                frame.refresh()
            except Exception as e:
                print(f"Report refresh error: {e}")

    def update_backend_status(self):
        """Top-right real status: YOLO + Face loaded? Camera on?"""
        if self.yolo_ok and self.face_ok:
            txt = f"● Backend Online | YOLO ✓ Face ✓ | {self.cameras_connected} camera(s)"
            col = "#2ecc71"
        else:
            missing = []
            if not self.yolo_ok:
                missing.append("YOLO ✗")
            if not self.face_ok:
                missing.append("Face ✗")
            txt = f"● Backend Offline ({' '.join(missing)}) | {self.cameras_connected} camera(s)"
            col = "#f0a35e"
        try:
            self.backend_label.configure(text=txt, text_color=col)
        except Exception:
            pass
    
    def toggle_user_menu(self):
        """Show/hide user menu with email and logout option."""
        if self.user_menu and self.user_menu.winfo_exists():
            self.user_menu.destroy()
            self.user_menu = None
            return
        
        # Create menu popup
        self.user_menu = ctk.CTkToplevel(self)
        self.user_menu.title("")
        self.user_menu.geometry("240x120")
        self.user_menu.resizable(False, False)
        self.user_menu.configure(fg_color=CARD)
        
        # Position below username button
        x = self.username_btn.winfo_rootx()
        y = self.username_btn.winfo_rooty() + self.username_btn.winfo_height() + 5
        self.user_menu.geometry(f"+{x}+{y}")
        
        # Remove window decorations (make it look like a dropdown)
        self.user_menu.overrideredirect(True)
        
        # Content
        content = ctk.CTkFrame(self.user_menu, fg_color=CARD, border_width=2, border_color=BORDER, corner_radius=10)
        content.pack(fill="both", expand=True, padx=2, pady=2)
        
        # User info
        name_label = ctk.CTkLabel(content, text=self.current_user["name"],
                                 font=ctk.CTkFont(size=14, weight="bold"),
                                 text_color=TITLE_TXT)
        name_label.pack(pady=(12, 4), padx=12)
        
        email_label = ctk.CTkLabel(content, text=self.current_user["email"],
                                  font=ctk.CTkFont(size=11),
                                  text_color=MUTED_TXT)
        email_label.pack(pady=(0, 12), padx=12)
        
        # Separator
        sep = ctk.CTkFrame(content, fg_color=BORDER, height=1)
        sep.pack(fill="x", padx=8, pady=4)
        
        # Logout button
        logout_btn = ctk.CTkButton(content, text="🚪 Logout",
                                  font=ctk.CTkFont(size=13),
                                  fg_color="transparent",
                                  text_color=RED,
                                  hover_color=BORDER,
                                  command=self.logout)
        logout_btn.pack(pady=(4, 8), padx=8, fill="x")
        
        # Click outside to close
        def close_menu(event=None):
            if self.user_menu and self.user_menu.winfo_exists():
                self.user_menu.destroy()
                self.user_menu = None
        
        self.user_menu.bind("<FocusOut>", close_menu)
        self.user_menu.focus_set()
    
    def logout(self):
        """Handle logout - stop resources and close window."""
        if self.user_menu:
            self.user_menu.destroy()
            self.user_menu = None
        
        # Stop all camera streams and release resources
        try:
            # Stop live camera
            if "LiveCameraPage" in self.frames:
                self.frames["LiveCameraPage"].stop_camera()
            
            # Stop video search
            if "VideoSearchPage" in self.frames:
                self.frames["VideoSearchPage"].stop_video()
            
            # Stop dashboard live updates
            if "DashboardPage" in self.frames:
                self.frames["DashboardPage"]._stop_live_updates()
        except Exception as e:
            print(f"Error during cleanup: {e}")
        
        # Mark as logout requested and close window
        self.logout_requested = True
        self.destroy()

    def set_camera_count(self, n):
        self.cameras_connected = n
        self.update_backend_status()

    def _base_dir(self):
        return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    def _report_json_path(self):
        reports_dir = os.path.join(self._base_dir(), "reports")
        os.makedirs(reports_dir, exist_ok=True)
        return os.path.join(reports_dir, "match_reports.json")

    # ---------- Important badge (shared by Matches + Report) ----------
    def _important_json_path(self):
        reports_dir = os.path.join(self._base_dir(), "reports")
        os.makedirs(reports_dir, exist_ok=True)
        return os.path.join(reports_dir, "important.json")

    def _load_important(self):
        import json
        path = self._important_json_path()
        if os.path.isfile(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, list):
                    return set(str(x) for x in data)
            except Exception as e:
                print(f"Important JSON read failed: {e}")
        return set()

    def _save_important(self, items):
        import json
        try:
            with open(self._important_json_path(), "w", encoding="utf-8") as f:
                json.dump(sorted(items), f, indent=2)
        except Exception as e:
            print(f"Important JSON save failed: {e}")

    def is_important(self, key):
        """key = match image basename (Matches file == Report record match_image)."""
        if not key:
            return False
        return str(key) in self._load_important()

    def toggle_important(self, key):
        """Flip important flag; returns new state (True = important now)."""
        items = self._load_important()
        k = str(key)
        if k in items:
            items.discard(k)
            state = False
        else:
            items.add(k)
            state = True
        self._save_important(items)
        return state

    def set_important(self, key, state=True):
        """Force-set important flag (Live/Video search session toggle ku)."""
        items = self._load_important()
        k = str(key)
        if state:
            items.add(k)
        else:
            items.discard(k)
        self._save_important(items)
        return state

    def _settings_json_path(self):
        reports_dir = os.path.join(self._base_dir(), "reports")
        os.makedirs(reports_dir, exist_ok=True)
        return os.path.join(reports_dir, "app_settings.json")

    def _load_app_settings(self):
        import json
        try:
            path = self._settings_json_path()
            if os.path.isfile(path):
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                self.auto_pdf_enabled = bool(data.get("auto_pdf_enabled", False))
                self.sound_enabled = bool(data.get("sound_enabled", True))
        except Exception as e:
            print(f"Settings load failed: {e}")

    def save_app_settings(self):
        import json
        try:
            with open(self._settings_json_path(), "w", encoding="utf-8") as f:
                json.dump({
                    "auto_pdf_enabled": self.auto_pdf_enabled,
                    "sound_enabled": self.sound_enabled,
                }, f, indent=2)
        except Exception as e:
            print(f"Settings save failed: {e}")

    def play_match_sound(self):
        if not self.sound_enabled:
            return
        try:
            import winsound
            winsound.Beep(1200, 180)
            winsound.Beep(1600, 180)
        except Exception:
            try:
                self.bell()
            except Exception:
                pass

    def _load_report_records(self):
        import json
        path = self._report_json_path()
        if not os.path.isfile(path):
            return []
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, list) else []
        except Exception as e:
            print(f"Report JSON read failed: {e}")
            return []

    def _save_report_records(self, records):
        import json
        path = self._report_json_path()
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(records, f, indent=2)
        except Exception as e:
            print(f"Report JSON save failed: {e}")

    def set_target_image(self, file_path):
        """Copy selected target into reports/targets so report is stable."""
        import shutil
        try:
            targets_dir = os.path.join(self._base_dir(), "reports", "targets")
            os.makedirs(targets_dir, exist_ok=True)
            ext = os.path.splitext(file_path)[1] or ".jpg"
            out = os.path.join(targets_dir, f"target_{datetime.now().strftime('%Y-%m-%d_%H-%M-%S')}{ext}")
            shutil.copy(file_path, out)
            self.current_target_image = out
            self.current_target_original = file_path
            return out
        except Exception as e:
            print(f"Target copy failed: {e}")
            self.current_target_image = file_path
            self.current_target_original = file_path
            return file_path

    def add_report_record(self, match_path, track_id, score, found_at, source_name):
        """Store every confirmed match with target image + found image + timing."""
        record = {
            "id": f"RPT-{datetime.now().strftime('%Y%m%d%H%M%S')}-{track_id}",
            "track_id": int(track_id),
            "score": round(float(score), 2),
            "found_at": found_at.strftime("%Y-%m-%d %H:%M:%S") if hasattr(found_at, "strftime") else str(found_at),
            "source": source_name,
            "target_image": self.current_target_image,
            "target_original": self.current_target_original,
            "match_image": match_path,
        }
        records = self._load_report_records()
        records.insert(0, record)
        self._save_report_records(records)
        self.play_match_sound()
        try:
            rp = self.frames.get("ReportPage")
            if rp is not None:
                rp.pending_refresh = True
                if self.auto_pdf_enabled:
                    rp.generate_auto_pdf(record)
        except Exception:
            pass
        
        # Refresh dashboard to show new match
        try:
            dp = self.frames.get("DashboardPage")
            if dp is not None:
                dp.refresh()
        except Exception:
            pass
        return record

    def set_theme(self, mode):
        """Dark / Light switch - called from SettingsPage. CTk tuple colors auto-switch.

        Switch-a oru solid cover frame-la mask pannrom, so full window repaint
        time-la black flash theriyaadhu (user-ku smooth transition).
        """
        if mode not in ("Dark", "Light"):
            mode = "Dark"
        if mode == self.current_theme:
            return
        self.current_theme = mode

        # --- cover: target background color screen-la paint aagiya piragu mattum switch ---
        import tkinter as tk
        new_bg = "#0a1428" if mode == "Dark" else "#dde3ec"
        cover = tk.Frame(self, bg=new_bg)
        cover.place(x=0, y=0, relwidth=1, relheight=1)
        self.update_idletasks()  # cover paint aagattum

        try:
            ctk.set_appearance_mode(mode)
            # CTkCanvas does not auto-switch, update manually
            bg = "#0b1a33" if mode == "Dark" else "#d5dce8"
            for key in ("LiveCameraPage", "VideoSearchPage"):
                try:
                    page = self.frames.get(key)
                    if page and hasattr(page, "canvas"):
                        page.canvas.configure(bg=bg)
                except Exception:
                    pass
            try:
                dash = self.frames.get("DashboardPage")
                if dash is not None and hasattr(dash, "repaint_icons"):
                    dash.repaint_icons(mode)
            except Exception:
                pass
            # refresh nav highlight, stay on same page
            self.show_frame(getattr(self, "current_page", "DashboardPage"))
            self.update_idletasks()  # new theme full-a paint aagattum
        finally:
            cover.destroy()
            self.update_idletasks()


class DashboardPage(ctk.CTkFrame):
    # NOTE: outer must stay a plain CTkFrame - CTkScrollableFrame binds its
    # object to an INNER canvas frame, so tkraise() page-switching silently
    # fails on it. Scrolling is provided by inner self.scroll instead.
    def __init__(self, parent, controller):
        super().__init__(parent, fg_color="transparent")
        self.controller = controller
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)
        self.scroll = ctk.CTkScrollableFrame(self, fg_color="transparent", scrollbar_button_color=CARD_BORDER)
        self.scroll.grid(row=0, column=0, sticky="nsew")
        self.scroll.grid_columnconfigure(0, weight=1)

        # ----- 1. Welcome card -----
        welcome = ctk.CTkFrame(self.scroll, fg_color=CARD_BG, corner_radius=14, border_width=1, border_color=CARD_BORDER)
        welcome.grid(row=0, column=0, sticky="ew", padx=4, pady=(6, 8))
        welcome.grid_columnconfigure(1, weight=1)
        
        # Left accent bar
        accent = ctk.CTkFrame(welcome, fg_color=ACCENT, width=4, corner_radius=2)
        accent.grid(row=0, column=0, sticky="ns", padx=(14, 0), pady=10)
        accent.grid_propagate(False)
        
        # Center text
        text_frame = ctk.CTkFrame(welcome, fg_color="transparent")
        text_frame.grid(row=0, column=1, sticky="w", padx=16, pady=12)
        
        # Get user's first name from controller
        first_name = self.controller.current_user["name"].split()[0]
        ctk.CTkLabel(text_frame, text=f"Welcome back, {first_name}", font=ctk.CTkFont(size=22, weight="bold"), 
                     text_color=TITLE_TXT).pack(anchor="w")
        ctk.CTkLabel(text_frame, text="Search camera feeds, track movement and get verified results.",
                     font=ctk.CTkFont(size=12), text_color=MUTED).pack(anchor="w", pady=(4, 0))
        
        # Right buttons
        btn_frame = ctk.CTkFrame(welcome, fg_color="transparent")
        btn_frame.grid(row=0, column=2, sticky="e", padx=14, pady=12)
        
        ctk.CTkButton(btn_frame, text="Start Live Search", width=140, height=36, 
                      fg_color=ACCENT, hover_color=ACCENT_HOVER,
                      command=lambda: controller.show_frame("LiveCameraPage")).pack(side="left", padx=4)
        
        ctk.CTkButton(btn_frame, text="Search Video", width=120, height=36,
                      fg_color="transparent", border_width=1, border_color=CARD_BORDER, hover_color=CARD_BORDER,
                      command=lambda: controller.show_frame("VideoSearchPage")).pack(side="left", padx=4)
        
        ctk.CTkButton(btn_frame, text="Upload Target", width=120, height=36,
                      fg_color="transparent", border_width=1, border_color=CARD_BORDER, hover_color=CARD_BORDER,
                      command=self._upload_target_handler).pack(side="left", padx=4)

        # ----- 2. KPI row (4 cards) -----
        kpi_row = ctk.CTkFrame(self.scroll, fg_color="transparent")
        kpi_row.grid(row=1, column=0, sticky="ew", padx=4, pady=8)
        for i in range(4):
            kpi_row.grid_columnconfigure(i, weight=1, uniform="kpi")
        
        self.kpi_labels = {}  # Store references for updates
        self.kpi_sublines = {}  # Store subline labels
        kpi_specs = [
            ("cameras", "Cameras connected", "📹", GREEN),
            ("matches", "Candidate matches", "✓", ACCENT),
            ("targets", "Targets loaded", "👤", ORANGE),
            ("fps", "Live speed (FPS)", "⚡", ACCENT)
        ]
        
        for idx, (key, label, icon, color) in enumerate(kpi_specs):
            card = ctk.CTkFrame(kpi_row, fg_color=CARD_BG, corner_radius=12, border_width=1, border_color=CARD_BORDER)
            card.grid(row=0, column=idx, sticky="ew", padx=(0, 8) if idx < 3 else (0, 0))
            
            # Icon badge
            badge = ctk.CTkLabel(card, text=icon, font=ctk.CTkFont(size=18), 
                                fg_color=color, width=36, height=36, corner_radius=18, text_color="white")
            badge.pack(pady=(14, 8))
            
            # Value
            value_lbl = ctk.CTkLabel(card, text="0", font=ctk.CTkFont(size=28, weight="bold"), text_color=TITLE_TXT)
            value_lbl.pack(pady=2)
            self.kpi_labels[key] = value_lbl
            
            # Label
            ctk.CTkLabel(card, text=label, font=ctk.CTkFont(size=11), text_color=MUTED).pack(pady=(2, 4))
            
            # Subline
            subline_lbl = ctk.CTkLabel(card, text="—", font=ctk.CTkFont(size=10), text_color=MUTED)
            subline_lbl.pack(pady=(0, 14))
            self.kpi_sublines[key] = subline_lbl

        # ----- 3. Two-column layout: Recent matches + System health -----
        two_col = ctk.CTkFrame(self.scroll, fg_color="transparent")
        two_col.grid(row=2, column=0, sticky="nsew", padx=4, pady=8)
        two_col.grid_columnconfigure(0, weight=62)
        two_col.grid_columnconfigure(1, weight=38)
        two_col.grid_rowconfigure(0, weight=1)
        
        # Left: Recent matches (62%)
        matches_card = ctk.CTkFrame(two_col, fg_color=CARD_BG, corner_radius=14, border_width=1, border_color=CARD_BORDER)
        matches_card.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        
        # Header with "View all" link
        header = ctk.CTkFrame(matches_card, fg_color="transparent")
        header.pack(fill="x", padx=18, pady=(14, 8))
        ctk.CTkLabel(header, text="Recent matches", font=ctk.CTkFont(size=16, weight="bold"),
                     text_color=TITLE_TXT).pack(side="left")
        view_all_btn = ctk.CTkButton(header, text="View all →", width=80, height=24, font=ctk.CTkFont(size=11),
                                     fg_color="transparent", text_color=ACCENT, hover_color=CARD_BORDER,
                                     command=lambda: controller.show_frame("MatchesPage"))
        view_all_btn.pack(side="right")
        
        # Scrollable area for match rows
        self.matches_scroll = ctk.CTkScrollableFrame(matches_card, fg_color="transparent", height=200)
        self.matches_scroll.pack(fill="both", expand=True, padx=18, pady=(0, 14))
        
        # Cache for CTkImage objects
        self._match_image_cache = {}
        
        # Right: System health (38%)
        health_card = ctk.CTkFrame(two_col, fg_color=CARD_BG, corner_radius=14, border_width=1, border_color=CARD_BORDER)
        health_card.grid(row=0, column=1, sticky="nsew")
        
        ctk.CTkLabel(health_card, text="System health", font=ctk.CTkFont(size=16, weight="bold"),
                     text_color=TITLE_TXT).pack(anchor="w", padx=18, pady=(14, 8))
        
        # Health indicators container
        self.health_container = ctk.CTkFrame(health_card, fg_color="transparent")
        self.health_container.pack(fill="both", expand=True, padx=18, pady=(0, 14))
        
        # Store references for updates
        self.health_items = {}

        # ----- 4. How it works (numbered steps) -----
        how = ctk.CTkFrame(self.scroll, fg_color=CARD_BG, corner_radius=14, border_width=1, border_color=CARD_BORDER)
        how.grid(row=3, column=0, sticky="ew", padx=4, pady=8)
        
        ctk.CTkLabel(how, text="How it works", font=ctk.CTkFont(size=16, weight="bold"),
                     text_color=TITLE_TXT).pack(anchor="w", padx=18, pady=(14, 8))
        
        steps_row = ctk.CTkFrame(how, fg_color="transparent")
        steps_row.pack(fill="x", padx=12, pady=(0, 14))
        
        steps = [
            ("1", "Target", "Reference photo"),
            ("2", "Detect", "YOLO11n"),
            ("3", "Track", "ByteTrack"),
            ("4", "Match", "ArcFace 512-D"),
            ("5", "Report", "PDF + snapshot")
        ]
        
        for idx, (num, title, desc) in enumerate(steps):
            # Step card
            sc = ctk.CTkFrame(steps_row, fg_color="transparent", border_width=1, 
                             border_color=CARD_BORDER, corner_radius=10)
            sc.pack(side="left", fill="both", expand=True, padx=4)
            
            # Number badge
            badge = ctk.CTkLabel(sc, text=num, font=ctk.CTkFont(size=16, weight="bold"),
                                fg_color=ACCENT, width=32, height=32, corner_radius=16, text_color="white")
            badge.pack(pady=(12, 8))
            
            # Title and description
            ctk.CTkLabel(sc, text=title, font=ctk.CTkFont(size=13, weight="bold"),
                        text_color=TITLE_TXT).pack()
            ctk.CTkLabel(sc, text=desc, font=ctk.CTkFont(size=11),
                        text_color=MUTED).pack(pady=(2, 12))
            
            # Arrow between steps
            if idx < len(steps) - 1:
                arrow = ctk.CTkLabel(steps_row, text="→", font=ctk.CTkFont(size=18, weight="bold"), 
                                    text_color=ACCENT)
                arrow.pack(side="left", padx=2)

    def _upload_target_handler(self):
        """Reuse target upload logic from VideoSearchPage"""
        try:
            from tkinter import filedialog
            file_path = filedialog.askopenfilename(
                title="Select Target Image",
                filetypes=[("Image Files", "*.jpg *.jpeg *.png")]
            )
            if file_path:
                import cv2
                target_img = cv2.imread(file_path)
                if target_img is not None and self.controller.face_engine is not None:
                    embedding = self.controller.face_engine.get_embedding(target_img)
                    if embedding is not None:
                        self.controller.target_embedding = embedding
                        self.controller.set_target_image(file_path)
                        print(f"✓ Target loaded: {file_path}")
                    else:
                        print("❌ No face found in target image")
                else:
                    print("❌ Could not read image or face engine not loaded")
        except Exception as e:
            print(f"Target upload error: {e}")

    def refresh_stats(self):
        """Update KPI values from controller state"""
        try:
            # === 1. CAMERAS CONNECTED ===
            try:
                cams = getattr(self.controller, "cameras_connected", 0)
                self.kpi_labels["cameras"].configure(text=str(cams))
                if cams > 0:
                    # TODO: Get actual resolution from camera
                    self.kpi_sublines["cameras"].configure(text="Camera 0 · 640×480")
                else:
                    self.kpi_sublines["cameras"].configure(text="No camera connected")
            except Exception as e:
                print(f"Cameras KPI error: {e}")
                self.kpi_labels["cameras"].configure(text="0")
                self.kpi_sublines["cameras"].configure(text="No camera connected")
            
            # === 2. CANDIDATE MATCHES ===
            try:
                base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
                mdir = os.path.join(base, "saved_matches")
                n = len([f for f in os.listdir(mdir) if f.lower().endswith((".jpg", ".jpeg", ".png"))]) if os.path.isdir(mdir) else 0
                self.kpi_labels["matches"].configure(text=str(n))
                
                # Count today's records
                today_count = 0
                try:
                    records = self.controller._load_report_records()
                    from datetime import datetime
                    today_str = datetime.now().strftime("%Y-%m-%d")
                    today_count = sum(1 for r in records if r.get("found_at", "").startswith(today_str))
                except Exception:
                    pass
                
                self.kpi_sublines["matches"].configure(text=f"{today_count} today")
            except Exception as e:
                print(f"Matches KPI error: {e}")
                self.kpi_labels["matches"].configure(text="0")
                self.kpi_sublines["matches"].configure(text="0 today")
            
            # === 3. TARGETS LOADED ===
            try:
                target_path = getattr(self.controller, "current_target_image", None)
                targets = 1 if target_path and os.path.isfile(target_path) else 0
                self.kpi_labels["targets"].configure(text=str(targets))
                if targets > 0:
                    self.kpi_sublines["targets"].configure(text="1 photo · 512-D embedding")
                else:
                    self.kpi_sublines["targets"].configure(text="Upload a target photo")
            except Exception as e:
                print(f"Targets KPI error: {e}")
                self.kpi_labels["targets"].configure(text="0")
                self.kpi_sublines["targets"].configure(text="Upload a target photo")
            
            # === 4. LIVE SPEED (FPS) ===
            try:
                fps = getattr(self.controller, "last_fps", 0)
                if fps > 0:
                    self.kpi_labels["fps"].configure(text=str(fps))
                else:
                    self.kpi_labels["fps"].configure(text="—")
                self.kpi_sublines["fps"].configure(text="YOLO11n + ArcFace")
            except Exception as e:
                print(f"FPS KPI error: {e}")
                self.kpi_labels["fps"].configure(text="—")
                self.kpi_sublines["fps"].configure(text="YOLO11n + ArcFace")
            
            # === RECENT MATCHES ===
            self._refresh_recent_matches()
            
            # === SYSTEM HEALTH ===
            self._refresh_system_health()
            
        except Exception as e:
            print(f"Dashboard refresh error: {e}")

    def _refresh_recent_matches(self):
        """Update recent matches list with real data"""
        try:
            # Clear existing widgets
            for widget in self.matches_scroll.winfo_children():
                widget.destroy()
            
            # Load recent records (first 5)
            try:
                records = self.controller._load_report_records()[:5]
            except Exception:
                records = []
            
            if not records:
                # Empty state
                empty = ctk.CTkFrame(self.matches_scroll, fg_color="transparent")
                empty.pack(fill="x", pady=20)
                ctk.CTkLabel(empty, text="No matches yet", font=ctk.CTkFont(size=13, weight="bold"),
                            text_color=MUTED).pack()
                ctk.CTkLabel(empty, text="Start a live search", font=ctk.CTkFont(size=11),
                            text_color=MUTED).pack(pady=(4, 0))
                return
            
            # Display each record
            from datetime import datetime
            today = datetime.now().date()
            
            for record in records:
                try:
                    row = ctk.CTkFrame(self.matches_scroll, fg_color="transparent")
                    row.pack(fill="x", pady=4)
                    row.grid_columnconfigure(1, weight=1)
                    
                    # Thumbnail
                    match_img_path = record.get("match_image", "")
                    thumb_key = match_img_path
                    
                    if thumb_key not in self._match_image_cache:
                        if match_img_path and os.path.isfile(match_img_path):
                            try:
                                from PIL import Image
                                img = Image.open(match_img_path)
                                img.thumbnail((50, 50))
                                self._match_image_cache[thumb_key] = ctk.CTkImage(light_image=img, dark_image=img, size=(50, 50))
                            except Exception:
                                # Grey placeholder
                                self._match_image_cache[thumb_key] = None
                        else:
                            self._match_image_cache[thumb_key] = None
                    
                    thumb_img = self._match_image_cache.get(thumb_key)
                    if thumb_img:
                        thumb_lbl = ctk.CTkLabel(row, image=thumb_img, text="")
                        thumb_lbl.image = thumb_img
                    else:
                        thumb_lbl = ctk.CTkLabel(row, text="", width=50, height=50, fg_color=CARD_BORDER, corner_radius=6)
                    thumb_lbl.grid(row=0, column=0, rowspan=3, padx=(0, 12), pady=4)
                    
                    # ID and source
                    track_id = record.get("track_id", "?")
                    source = record.get("source", "Unknown")
                    id_text = f"ID {track_id} · {source}"
                    ctk.CTkLabel(row, text=id_text, font=ctk.CTkFont(size=12, weight="bold"),
                                text_color=TITLE_TXT, anchor="w").grid(row=0, column=1, sticky="w", pady=(4, 0))
                    
                    # Time
                    try:
                        found_at_str = record.get("found_at", "")
                        found_dt = datetime.strptime(found_at_str, "%Y-%m-%d %H:%M:%S")
                        if found_dt.date() == today:
                            time_text = found_dt.strftime("%I:%M %p").lstrip("0")  # "2:30 PM"
                            time_text = "Today " + time_text
                        else:
                            time_text = found_dt.strftime("%Y-%m-%d")
                    except Exception:
                        time_text = record.get("found_at", "—")
                    
                    ctk.CTkLabel(row, text=time_text, font=ctk.CTkFont(size=10),
                                text_color=MUTED, anchor="w").grid(row=1, column=1, sticky="w")
                    
                    # Score row: MATCH pill + score + progress bar
                    score_row = ctk.CTkFrame(row, fg_color="transparent")
                    score_row.grid(row=2, column=1, sticky="ew", pady=(2, 4))
                    score_row.grid_columnconfigure(2, weight=1)
                    
                    # Green MATCH pill
                    pill = ctk.CTkLabel(score_row, text="MATCH", font=ctk.CTkFont(size=9, weight="bold"),
                                       fg_color=GREEN, text_color="white", corner_radius=8, padx=8, pady=2)
                    pill.grid(row=0, column=0, padx=(0, 8))
                    
                    # Score text
                    score = record.get("score", 0)
                    score_text = f"{score:.1f}%"
                    ctk.CTkLabel(score_row, text=score_text, font=ctk.CTkFont(size=10, weight="bold"),
                                text_color=TITLE_TXT).grid(row=0, column=1, padx=(0, 8))
                    
                    # Progress bar
                    progress = ctk.CTkProgressBar(score_row, height=6, fg_color=CARD_BORDER, progress_color=GREEN)
                    progress.set(min(score / 100.0, 1.0))
                    progress.grid(row=0, column=2, sticky="ew")
                    
                except Exception as e:
                    print(f"Match row render error: {e}")
                    continue
            
        except Exception as e:
            print(f"Recent matches refresh error: {e}")

    def _refresh_system_health(self):
        """Update system health indicators with real data"""
        try:
            # Clear existing widgets
            for widget in self.health_container.winfo_children():
                widget.destroy()
            
            self.health_items = {}
            
            # Import config
            from config import TRACKER_CONFIG, BLUR_THRESHOLD, FACE_MATCH_THRESHOLD
            
            # Health checks
            health_checks = []
            
            # 1. YOLO11n detector
            try:
                yolo_ok = getattr(self.controller, "yolo_ok", False)
                status = "✓" if yolo_ok else "✗"
                color = GREEN if yolo_ok else RED
                health_checks.append(("yolo", "YOLO11n detector", status, color))
            except Exception:
                health_checks.append(("yolo", "YOLO11n detector", "✗", RED))
            
            # 2. ArcFace
            try:
                face_ok = getattr(self.controller, "face_ok", False)
                status = "✓" if face_ok else "✗"
                color = GREEN if face_ok else RED
                health_checks.append(("arcface", "ArcFace", status, color))
            except Exception:
                health_checks.append(("arcface", "ArcFace", "✗", RED))
            
            # 3. ByteTrack tracker
            try:
                bytetrack_active = "bytetrack" in TRACKER_CONFIG.lower()
                status = "Active" if bytetrack_active else "Inactive"
                color = GREEN if bytetrack_active else ORANGE
                health_checks.append(("tracker", "ByteTrack tracker", status, color))
            except Exception:
                health_checks.append(("tracker", "ByteTrack tracker", "—", MUTED))
            
            # 4. Blur filter
            try:
                status = f"ON · {BLUR_THRESHOLD:.0f}"
                health_checks.append(("blur", "Blur filter", status, GREEN))
            except Exception:
                health_checks.append(("blur", "Blur filter", "—", MUTED))
            
            # 5. Match threshold
            try:
                status = f"{FACE_MATCH_THRESHOLD:.2f}"
                health_checks.append(("threshold", "Match threshold", status, ACCENT))
            except Exception:
                health_checks.append(("threshold", "Match threshold", "—", MUTED))
            
            # 6. Sound alert
            try:
                sound_on = getattr(self.controller, "sound_enabled", False)
                status = "ON" if sound_on else "OFF"
                color = GREEN if sound_on else MUTED
                health_checks.append(("sound", "Sound alert", status, color))
            except Exception:
                health_checks.append(("sound", "Sound alert", "—", MUTED))
            
            # 7. Camera
            try:
                cams = getattr(self.controller, "cameras_connected", 0)
                status = "Connected" if cams > 0 else "Not connected"
                color = GREEN if cams > 0 else RED
                health_checks.append(("camera", "Camera", status, color))
            except Exception:
                health_checks.append(("camera", "Camera", "Not connected", RED))
            
            # Render health rows
            for key, label, status, color in health_checks:
                try:
                    row = ctk.CTkFrame(self.health_container, fg_color="transparent")
                    row.pack(fill="x", pady=4)
                    row.grid_columnconfigure(1, weight=1)
                    
                    # Colored dot
                    dot = ctk.CTkLabel(row, text="●", font=ctk.CTkFont(size=12), text_color=color, width=20)
                    dot.grid(row=0, column=0, sticky="w")
                    
                    # Label
                    ctk.CTkLabel(row, text=label, font=ctk.CTkFont(size=11), text_color=TITLE_TXT, anchor="w").grid(
                        row=0, column=1, sticky="w", padx=(4, 0))
                    
                    # Status
                    status_lbl = ctk.CTkLabel(row, text=status, font=ctk.CTkFont(size=11), text_color=color, anchor="e")
                    status_lbl.grid(row=0, column=2, sticky="e", padx=(8, 0))
                    
                    self.health_items[key] = status_lbl
                except Exception as e:
                    print(f"Health row {key} error: {e}")
            
        except Exception as e:
            print(f"System health refresh error: {e}")

    def refresh(self):
        """Main refresh method - re-reads all dashboard data"""
        try:
            self.refresh_stats()
        except Exception as e:
            print(f"Dashboard refresh error: {e}")
    
    def start_live_updates(self):
        """Start periodic updates for FPS and camera status"""
        self._stop_live_updates()  # Cancel any existing timer
        self._update_live_kpis()
    
    def _update_live_kpis(self):
        """Update only FPS and cameras KPIs (no disk reads)"""
        try:
            # Update FPS
            try:
                fps = getattr(self.controller, "last_fps", 0)
                if fps > 0:
                    self.kpi_labels["fps"].configure(text=str(fps))
                else:
                    self.kpi_labels["fps"].configure(text="—")
            except Exception:
                pass
            
            # Update cameras
            try:
                cams = getattr(self.controller, "cameras_connected", 0)
                self.kpi_labels["cameras"].configure(text=str(cams))
                if cams > 0:
                    self.kpi_sublines["cameras"].configure(text="Camera 0 · 640×480")
                else:
                    self.kpi_sublines["cameras"].configure(text="No camera connected")
            except Exception:
                pass
            
            # Schedule next update
            self._live_update_timer = self.after(1500, self._update_live_kpis)
        except Exception as e:
            print(f"Live KPI update error: {e}")
    
    def _stop_live_updates(self):
        """Cancel the live update timer"""
        if hasattr(self, '_live_update_timer') and self._live_update_timer:
            try:
                self.after_cancel(self._live_update_timer)
            except Exception:
                pass
            self._live_update_timer = None

    def repaint_icons(self, mode):
        """Theme switch compatibility - no canvas icons in new design"""
        pass


class _BaseSearchPage(ctk.CTkFrame):
    """Shared styled container + AI logic for Live / Video pages."""
    def __init__(self, parent, controller, title="Search"):
        super().__init__(parent, fg_color="transparent")
        self.controller = controller
        self.source_name = title
        self.camera_stream = None
        self.is_running = False
        self.brightness_level = 0     # manual picture controls (0 = original picture)
        self.sharpness_level = 0

        self.sim_history = [0] * 20
        self.track_scores = {}
        self.matched_ids = set()
        self.id_grace_timers = {}

        self.last_best_score = 0.0
        self.missing_frames = 0

        self.save_dir = "saved_matches"
        os.makedirs(self.save_dir, exist_ok=True)
        self.saved_ids = set()

        # Blur detection counter
        self.blur_skip_count = 0
        self.total_detections = 0
        self.no_face_frames = {}      # track_id -> consecutive frames without a detectable face

        # Important session toggle - ON aana pudhu match ellam important-a save aagum
        self.mark_important = False
        self.imp_btn = None

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        top_frame = ctk.CTkFrame(self, fg_color=CARD_BG, corner_radius=12, border_width=1, border_color=CARD_BORDER)
        top_frame.grid(row=0, column=0, columnspan=2, sticky="ew", pady=6, padx=4)

        self.back_btn = ctk.CTkButton(top_frame, text="← Dashboard", width=130, height=34, fg_color="#243a5e",
                                      hover_color="#2f4d7a", command=lambda: controller.show_frame("DashboardPage"))
        self.back_btn.pack(side="left", padx=10, pady=10)
        ctk.CTkLabel(top_frame, text=title, font=ctk.CTkFont(size=20, weight="bold"), text_color=TITLE_TXT).pack(side="left", padx=16)

        left_frame = ctk.CTkFrame(self, fg_color=CARD_BG, corner_radius=12, border_width=1, border_color=CARD_BORDER)
        left_frame.grid(row=1, column=0, sticky="nsew", padx=4, pady=4)

        self.controls_frame = ctk.CTkFrame(left_frame, fg_color="transparent")
        self.controls_frame.pack(pady=12)

        self.video_label = ctk.CTkLabel(left_frame, text="Upload Image to turn on camera...", fg_color="black",
                                        corner_radius=10)
        self.video_label.pack(fill="both", expand=True, padx=10, pady=10)

        right_frame = ctk.CTkFrame(self, fg_color=CARD_BG, corner_radius=12, width=300,
                                   border_width=1, border_color=CARD_BORDER)
        right_frame.grid(row=1, column=1, sticky="ns", padx=4, pady=4)
        right_frame.grid_propagate(False)

        ctk.CTkLabel(right_frame, text="Live Similarity", font=ctk.CTkFont(size=16), text_color=TITLE_TXT).pack(pady=(18, 4))
        self.sim_label = ctk.CTkLabel(right_frame, text="0.00%", width=200, font=ctk.CTkFont(size=42, weight="bold"), text_color=GREEN)
        self.sim_label.pack(pady=4)
        ctk.CTkLabel(right_frame, text="Match Graph", font=ctk.CTkFont(size=14), text_color=MUTED).pack(pady=(14, 4))

        self.canvas = ctk.CTkCanvas(right_frame, bg="#0b1a33", height=140, width=260, highlightthickness=0)
        self.canvas.pack(pady=4)
        # sync canvas with current theme at creation
        try:
            mode = ctk.get_appearance_mode()
            if mode == "Light":
                self.canvas.configure(bg="#d5dce8")
        except Exception:
            pass

        ctk.CTkLabel(right_frame, text="Enhanced Match Capture", font=ctk.CTkFont(size=14), text_color=TITLE_TXT).pack(pady=(22, 4))
        self.capture_label = ctk.CTkLabel(right_frame, text="👤", font=ctk.CTkFont(size=46), fg_color=CAPTURE_BG, width=140, height=140, corner_radius=10)
        self.capture_label.pack(pady=4)

        self.update_graph()

    # ---------- shared AI pipeline (preserved from V4) ----------
    def _process_and_display(self, frame):
        import time
        
        # Track FPS
        if not hasattr(self, '_frame_start_time'):
            self._frame_start_time = time.time()
            self._frame_count = 0
        
        self._frame_count += 1
        elapsed = time.time() - self._frame_start_time
        
        if elapsed >= 1.0:  # Update FPS every second
            fps = self._frame_count / elapsed
            try:
                self.controller.last_fps = round(fps, 1)
            except Exception:
                pass
            self._frame_start_time = time.time()
            self._frame_count = 0
        
        if self.controller.detector is None or self.controller.face_engine is None:
            self.video_label.configure(image="", text="⚠ AI models not loaded. Check terminal for YOLO/Face errors.")
            return
        detections = self.controller.detector.detect_and_track(frame)
        best_score = 0.0
        current_ids = [track_id for (*_, track_id, _) in detections]

        for tid in list(self.id_grace_timers.keys()):
            if tid not in current_ids:
                self.id_grace_timers[tid] -= 1
                if self.id_grace_timers[tid] <= 0:
                    del self.id_grace_timers[tid]
                    self.track_scores.pop(tid, None)
                    self.matched_ids.discard(tid)
            else:
                self.id_grace_timers[tid] = 30
        for tid in current_ids:
            if tid not in self.id_grace_timers:
                self.id_grace_timers[tid] = 30

        for (x1, y1, x2, y2, track_id, conf) in detections:
            self.total_detections += 1
            box_color = (0, 0, 255)
            label = f"ID:{track_id} | Unknown"
            smooth_score = 0.0
            if self.controller.target_embedding is not None:
                h, w = frame.shape[:2]
                x1, y1 = max(0, x1), max(0, y1)
                x2, y2 = min(w, x2), min(h, y2)
                if x2 > x1 and y2 > y1:
                    crop = frame[y1:y2, x1:x2]
                    
                    # Blur detection - skip embedding extraction if too blurry
                    if not is_sharp(crop, threshold=BLUR_THRESHOLD):
                        self.blur_skip_count += 1
                        # Log every 50 skips to help tune threshold
                        if self.blur_skip_count % 50 == 0:
                            skip_rate = (self.blur_skip_count / self.total_detections) * 100
                            print(f"[Blur Skip] Count: {self.blur_skip_count}, Rate: {skip_rate:.1f}%, Threshold: {BLUR_THRESHOLD}")
                        
                        # Use existing smooth_score from history if available (don't reset match state)
                        if track_id in self.track_scores and len(self.track_scores[track_id]) > 0:
                            smooth_score = sum(self.track_scores[track_id]) / len(self.track_scores[track_id])
                        # Continue to drawing - skip only embedding extraction
                    else:
                        # Sharp enough - proceed with face recognition
                        # NOTE: Target embedding comes from raw uploaded image,
                        # while probe embedding comes from CLAHE + sharpening enhanced crop.
                        # This may affect threshold tuning (enhancement increases similarity).
                        lab = cv2.cvtColor(crop, cv2.COLOR_BGR2LAB)
                        l, a, b = cv2.split(lab)
                        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
                        cl = clahe.apply(l)
                        limg = cv2.merge((cl, a, b))
                        light_corrected = cv2.cvtColor(limg, cv2.COLOR_LAB2BGR)
                        kernel = np.array([[0, -1, 0], [-1, 5, -1], [0, -1, 0]])
                        enhanced_crop = cv2.filter2D(light_corrected, -1, kernel)
                        face_emb = self.controller.face_engine.get_embedding(enhanced_crop)
                        if face_emb is not None:
                            self.no_face_frames[track_id] = 0
                            raw_score = self.controller.face_engine.compare_faces(self.controller.target_embedding, face_emb)
                            if track_id not in self.track_scores:
                                self.track_scores[track_id] = []
                            self.track_scores[track_id].append(raw_score)
                            if len(self.track_scores[track_id]) > 5:
                                self.track_scores[track_id].pop(0)
                            smooth_score = sum(self.track_scores[track_id]) / len(self.track_scores[track_id])
                            if smooth_score > best_score:
                                best_score = smooth_score
                            if smooth_score >= FACE_MATCH_THRESHOLD * 100:  # Convert 0-1 threshold to percentage
                                self.matched_ids.add(track_id)
                                crop_rgb = cv2.cvtColor(enhanced_crop, cv2.COLOR_BGR2RGB)
                                pil_crop = Image.fromarray(crop_rgb)
                                ctk_crop = ctk.CTkImage(light_image=pil_crop, dark_image=pil_crop, size=(140, 140))
                                self.capture_label.configure(image=ctk_crop, text="")
                                self.capture_label.image = ctk_crop
                                if track_id not in self.saved_ids:
                                    found_at = datetime.now()
                                    timestamp = found_at.strftime("%Y-%m-%d_%H-%M-%S")
                                    filename = f"match_ID{track_id}_{smooth_score:.1f}pct_{timestamp}.jpg"
                                    filepath = os.path.join(self.save_dir, filename)
                                    cv2.imwrite(filepath, enhanced_crop)
                                    self.saved_ids.add(track_id)
                                    # session important ON aana match file-aiyum important mark
                                    if self.mark_important:
                                        try:
                                            self.controller.set_important(filename, True)
                                            mp = self.controller.frames.get("MatchesPage")
                                            if mp is not None:
                                                mp.pending_refresh = True
                                        except Exception as e:
                                            print(f"Important mark failed: {e}")
                                    try:
                                        self.controller.add_report_record(filepath, track_id, smooth_score, found_at, self.source_name)
                                    except Exception as e:
                                        print(f"Report record save failed: {e}")
                                    # Matches page auto-refresh ku flag
                                    try:
                                        mp = self.controller.frames.get("MatchesPage")
                                        if mp is not None:
                                            mp.pending_refresh = True
                                    except Exception:
                                        pass
                        else:
                            # No face found in this frame (cloth over mouth, head turned, over-exposed).
                            # Keep the recent score for a few frames instead of dropping to 0 at once.
                            nf = self.no_face_frames.get(track_id, 0) + 1
                            self.no_face_frames[track_id] = nf
                            if nf <= FACE_LOST_GRACE and self.track_scores.get(track_id):
                                smooth_score = sum(self.track_scores[track_id]) / len(self.track_scores[track_id])
            if track_id in self.matched_ids:
                if smooth_score >= FACE_MATCH_THRESHOLD * 100:  # Convert 0-1 threshold to percentage
                    box_color = (0, 255, 0)
                    label = f"ID:{track_id} | MATCH {smooth_score:.1f}%"
                else:
                    box_color = (0, 165, 255)
                    label = f"ID:{track_id} | TARGET (FACE HIDDEN)"
            cv2.rectangle(frame, (x1, y1), (x2, y2), box_color, 2)
            cv2.putText(frame, label, (x1, y1 - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.6, box_color, 2)

        if best_score > 0:
            self.last_best_score = best_score
            self.missing_frames = 0
        else:
            self.missing_frames += 1
            if self.missing_frames < 15:
                best_score = self.last_best_score
            else:
                self.last_best_score = 0.0
                best_score = 0.0

        is_target_hidden = any(tid in self.matched_ids for tid in current_ids) and best_score < FACE_MATCH_THRESHOLD * 100
        if best_score >= FACE_MATCH_THRESHOLD * 100:  # Convert 0-1 threshold to percentage
            ui_color = GREEN
        elif is_target_hidden:
            ui_color = ORANGE
        else:
            ui_color = RED
        self.sim_label.configure(text=f"{best_score:.2f}%", text_color=ui_color)
        self.sim_history.append(best_score)
        self.sim_history.pop(0)
        self.update_graph()

        frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        img = Image.fromarray(frame_rgb)
        ctk_img = ctk.CTkImage(light_image=img, dark_image=img, size=(640, 480))
        self.video_label.configure(image=ctk_img, text="")
        self.video_label.image = ctk_img

    def update_graph(self):
        try:
            self.canvas.delete("all")
            width, height = 260, 140
            for i in range(len(self.sim_history) - 1):
                x1 = int((i / 19) * width)
                y1 = int(height - (self.sim_history[i] / 100) * height)
                x2 = int(((i + 1) / 19) * width)
                y2 = int(height - (self.sim_history[i+1] / 100) * height)
                line_color = GREEN if self.sim_history[i+1] >= self.sim_history[i] else RED
                self.canvas.create_line(x1, y1, x2, y2, fill=line_color, width=2)
        except Exception:
            pass

    def _reset_state(self):
        self.sim_history = [0] * 20
        self.track_scores.clear()
        self.matched_ids.clear()
        self.id_grace_timers.clear()
        self.last_best_score = 0.0
        self.missing_frames = 0
        self.saved_ids.clear()
        self.no_face_frames.clear()
        self.blur_skip_count = 0
        self.total_detections = 0
        self.update_graph()
        self.sim_label.configure(text="0.00%", text_color=GREEN)
        self.capture_label.configure(image="", text="👤")

    # ---- Important toggle (shared by Live Camera + Video Search) ----
    # ---------- manual picture controls (Live Camera + Video Search) ----------
    def _add_picture_controls(self):
        """Brightness + Sharpness sliders under the buttons.
        Nothing is automatic: 0 = original picture. What you set is what the app sees AND shows."""
        self.enhance_frame = ctk.CTkFrame(self.video_label.master, fg_color="transparent")
        self.enhance_frame.pack(pady=(0, 8), before=self.video_label)

        def make_row(col, text, command):
            box = ctk.CTkFrame(self.enhance_frame, fg_color="transparent")
            box.grid(row=0, column=col, padx=14)
            ctk.CTkLabel(box, text=text, text_color=TITLE_TXT).pack(side="left", padx=(0, 8))
            slider = ctk.CTkSlider(box, from_=0, to=100, number_of_steps=20, width=170, command=command)
            slider.set(0)
            slider.pack(side="left")
            value = ctk.CTkLabel(box, text="0", width=34, text_color=TITLE_TXT)
            value.pack(side="left", padx=(6, 0))
            return slider, value

        self.brightness_slider, self.brightness_value = make_row(0, "☀ Brightness", self._on_brightness)
        self.sharpness_slider, self.sharpness_value = make_row(1, "◈ Sharpness", self._on_sharpness)
        ctk.CTkButton(self.enhance_frame, text="Reset", width=64, height=28, fg_color="transparent",
                      border_width=1, border_color=BORDER, text_color=TITLE_TXT,
                      command=self._reset_picture_controls).grid(row=0, column=2, padx=10)

    def _on_brightness(self, value):
        self.brightness_level = int(value)
        self.brightness_value.configure(text=str(self.brightness_level))

    def _on_sharpness(self, value):
        self.sharpness_level = int(value)
        self.sharpness_value.configure(text=str(self.sharpness_level))

    def _reset_picture_controls(self):
        self.brightness_slider.set(0)
        self.sharpness_slider.set(0)
        self._on_brightness(0)
        self._on_sharpness(0)

    def _apply_picture_controls(self, frame):
        frame = adjust_brightness(frame, self.brightness_level)
        frame = adjust_sharpness(frame, self.sharpness_level)
        return frame

    def _add_important_button(self, parent, padx=8):
        self.imp_btn = ctk.CTkButton(
            parent, text="☆ Important", height=38, width=140,
            fg_color="transparent", hover_color="#d68910",
            border_width=1, border_color=BORDER, text_color=TITLE_TXT,
            command=self._toggle_important_mode,
        )
        self.imp_btn.pack(side="left", padx=padx)
        return self.imp_btn

    def _toggle_important_mode(self):
        self.mark_important = not self.mark_important
        if self.mark_important:
            self.imp_btn.configure(text="⭐ Important ON", fg_color=ORANGE,
                                   hover_color="#d68910", border_width=0,
                                   text_color="#0a1428")
        else:
            self.imp_btn.configure(text="☆ Important", fg_color="transparent",
                                   hover_color="#d68910", border_width=1,
                                   border_color=BORDER, text_color=TITLE_TXT)


class LiveCameraPage(_BaseSearchPage):
    def __init__(self, parent, controller):
        super().__init__(parent, controller, title="Live Cameras")
        self.upload_btn = ctk.CTkButton(self.controls_frame, text="⬆ Upload Target Image", height=38, width=200,
                                        fg_color=ACCENT, hover_color=ACCENT_HOVER, command=self.upload_image)
        self.upload_btn.pack(side="left", padx=8)
        self.stop_btn = ctk.CTkButton(self.controls_frame, text="⏹ Stop Camera", height=38, width=150,
                                      command=self.stop_camera, state="disabled", fg_color=RED, hover_color="#c0392b")
        self.stop_btn.pack(side="left", padx=8)
        self._add_important_button(self.controls_frame)

        self._add_picture_controls()   # manual Brightness + Sharpness sliders

    def upload_image(self):
        file_path = filedialog.askopenfilename(title="Select Target Image", filetypes=[("Image Files", "*.jpg *.jpeg *.png")])
        if file_path:
            target_img = cv2.imread(file_path)
            if target_img is not None:
                self.controller.target_embedding = self.controller.face_engine.get_embedding(target_img)
                if self.controller.target_embedding is not None:
                    self.controller.set_target_image(file_path)
                    self.upload_btn.configure(text="✅ Target Face Set", fg_color="#27ae60")
                    self.start_camera()
                else:
                    self.upload_btn.configure(text="❌ No Face Found!", fg_color="red")

    def start_camera(self):
        self.video_label.configure(image="", text="Starting Camera...")
        self._reset_state()
        self.upload_btn.configure(state="disabled")
        self.stop_btn.configure(state="normal")
        if self.camera_stream is None:
            self.camera_stream = CameraStream(0)
        self.is_running = True
        try:
            self.controller.set_camera_count(1)
        except Exception:
            pass
        self.update_frame()

    def update_frame(self):
        if not self.is_running:
            return
        try:
            ret, frame = self.camera_stream.get_frame()
            if not ret:
                self.after(30, self.update_frame)
                return
            frame = self._apply_picture_controls(frame)   # manual brightness + sharpness
            self._process_and_display(frame)
        except Exception as e:
            print(f"Camera Error: {e}")
        self.after(30, self.update_frame)

    def stop_camera(self):
        self.is_running = False
        if self.camera_stream:
            try:
                self.camera_stream.release()
            except Exception:
                pass
            self.camera_stream = None
        try:
            self.controller.set_camera_count(0)
        except Exception:
            pass
        try:
            self.video_label.configure(image="", text="Camera Stopped. Please upload a Target to start again.")
            self.upload_btn.configure(text="⬆ Upload Target Image", fg_color=ACCENT, state="normal")
            self.stop_btn.configure(state="disabled")
            self._reset_state()
        except Exception:
            pass


class VideoSearchPage(_BaseSearchPage):
    def __init__(self, parent, controller):
        super().__init__(parent, controller, title="Video Search")
        self.video_cap = None
        self.controls_frame.pack_forget()
        self.vid_controls_frame = ctk.CTkFrame(self.video_label.master, fg_color="transparent")
        self.vid_controls_frame.pack(pady=10, before=self.video_label)
        self.target_btn = ctk.CTkButton(self.vid_controls_frame, text="1. ⬆ Target Image", height=38, width=150,
                                        fg_color=ACCENT, hover_color=ACCENT_HOVER, command=self.upload_target)
        self.target_btn.pack(side="left", padx=5)
        self.video_btn = ctk.CTkButton(self.vid_controls_frame, text="2. 🎬 Select Video", height=38, width=150,
                                       command=self.upload_video, state="disabled")
        self.video_btn.pack(side="left", padx=5)
        self.stop_video_btn = ctk.CTkButton(self.vid_controls_frame, text="⏹ Stop Video", height=38, width=130,
                                            command=self.stop_video, state="disabled", fg_color=RED, hover_color="#c0392b")
        self.stop_video_btn.pack(side="left", padx=5)
        self._add_important_button(self.vid_controls_frame, padx=5)
        self._add_picture_controls()   # manual Brightness + Sharpness sliders
        self.video_label.configure(text="Upload Target and Video to begin search...")

    def upload_target(self):
        file_path = filedialog.askopenfilename(title="Select Target Image", filetypes=[("Image Files", "*.jpg *.jpeg *.png")])
        if file_path:
            target_img = cv2.imread(file_path)
            if target_img is not None:
                self.controller.target_embedding = self.controller.face_engine.get_embedding(target_img)
                if self.controller.target_embedding is not None:
                    self.controller.set_target_image(file_path)
                    self.target_btn.configure(text="✅ Target Set", fg_color="#27ae60")
                    self.video_btn.configure(state="normal", fg_color=ACCENT)
                else:
                    self.target_btn.configure(text="❌ No Face Found!", fg_color="red")

    def upload_video(self):
        file_path = filedialog.askopenfilename(title="Select Video File", filetypes=[("Video Files", "*.mp4 *.avi *.mkv")])
        if file_path:
            self.video_btn.configure(text="✅ Video Loaded", fg_color="#27ae60")
            self.start_video(file_path)

    def start_video(self, path):
        self.stop_video()
        self._reset_state()
        self.target_btn.configure(state="disabled")
        self.video_btn.configure(state="disabled")
        self.stop_video_btn.configure(state="normal")
        self.video_cap = cv2.VideoCapture(path)
        self.is_running = True
        self.update_video_frame()

    def update_video_frame(self):
        if not self.is_running or not self.video_cap:
            return
        ret, frame = self.video_cap.read()
        if ret:
            frame = self._apply_picture_controls(frame)   # manual brightness + sharpness
            self._process_and_display(frame)
            self.after(30, self.update_video_frame)
        else:
            self.is_running = False
            if self.video_cap:
                self.video_cap.release()
                self.video_cap = None
            self.video_label.configure(image="", text="🎬 Video Processing Completed!")
            self.target_btn.configure(text="1. ⬆ Target Image", fg_color=ACCENT, state="normal")
            self.video_btn.configure(text="2. 🎬 Select Video", fg_color=ACCENT, state="disabled")
            self.stop_video_btn.configure(state="disabled")

    def stop_video(self):
        self.is_running = False
        if getattr(self, "video_cap", None):
            try:
                self.video_cap.release()
            except Exception:
                pass
            self.video_cap = None
        try:
            self.video_label.configure(image="", text="Upload Target and Video to begin search...")
            self.target_btn.configure(text="1. ⬆ Target Image", fg_color=ACCENT, state="normal")
            self.video_btn.configure(text="2. 🎬 Select Video", fg_color=ACCENT, state="disabled")
            self.stop_video_btn.configure(state="disabled")
            self._reset_state()
        except Exception:
            pass

    def stop_camera(self):
        pass


class MatchesPage(ctk.CTkFrame):
    """Sidebar 'Matches' - match aana pictures time-oda gallery."""
    def __init__(self, parent, controller):
        super().__init__(parent, fg_color="transparent")
        self.controller = controller
        base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self.save_dir = os.path.join(base, "saved_matches")
        os.makedirs(self.save_dir, exist_ok=True)
        self.pending_refresh = False
        self._imgs = []

        header = ctk.CTkFrame(self, fg_color=CARD, corner_radius=12, border_width=1, border_color=BORDER)
        header.pack(fill="x", padx=4, pady=6)
        ctk.CTkLabel(header, text="✔ Matches", font=ctk.CTkFont(size=20, weight="bold"), text_color=TITLE_TXT).pack(side="left", padx=16, pady=12)
        self.count_label = ctk.CTkLabel(header, text="0 photos", font=ctk.CTkFont(size=13), text_color=MUTED_TXT)
        self.count_label.pack(side="left", padx=8)
        ctk.CTkButton(header, text="⟳ Refresh", width=110, height=32, fg_color=ACCENT, hover_color=ACCENT_HOVER,
                      command=self.refresh).pack(side="right", padx=(6, 6), pady=10)
        ctk.CTkButton(header, text="📁 Open Folder", width=120, height=32, fg_color="#243a5e", hover_color="#2f4d7a",
                      command=self.open_folder).pack(side="right", padx=6, pady=10)

        ctk.CTkLabel(self, text="Match aana photo + time inga auto-save aagum. Live / Video search la match vantha udane inga varum.",
                     font=ctk.CTkFont(size=12), text_color=MUTED_TXT).pack(anchor="w", padx=10, pady=(0, 4))

        self.scroll = ctk.CTkScrollableFrame(self, fg_color=CARD, corner_radius=12, border_width=1, border_color=BORDER)
        self.scroll.pack(fill="both", expand=True, padx=4, pady=4)
        self.refresh()

    def _parse(self, fname):
        # new: match_ID2_87.5pct_2026-09-22_15-57-01.jpg | old: match_ID2_2026-09-22_15-57-01.jpg
        import re
        m = re.match(r"match_ID(\d+)_(?:([\d.]+)pct_)?(\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2})", fname)
        if not m:
            return None
        tid, score, ts = m.groups()
        pretty = ts.replace("_", " ").replace("-", ":", 2) if False else ts  # keep raw below
        # 2026-09-22_15-57-01 -> 2026-09-22 15:57:01
        try:
            d_part, t_part = ts.split("_")
            pretty = f"{d_part} {t_part.replace('-', ':')}"
        except Exception:
            pretty = ts
        return {"id": tid, "score": score, "time": pretty, "raw_ts": ts}

    def refresh(self):
        for w in self.scroll.winfo_children():
            w.destroy()
        self._imgs = []
        try:
            files = [f for f in os.listdir(self.save_dir) if f.lower().endswith((".jpg", ".jpeg", ".png"))]
        except Exception:
            files = []
        # latest first - filename timestamp sort
        files.sort(reverse=True)
        self.count_label.configure(text=f"{len(files)} photos")
        self.pending_refresh = False
        if not files:
            ctk.CTkLabel(self.scroll, text="Innum match illa. Live Camera / Video Search run pannunga.",
                         font=ctk.CTkFont(size=13), text_color=MUTED_TXT).pack(pady=30)
            return
        for fname in files:
            info = self._parse(fname)
            fpath = os.path.join(self.save_dir, fname)
            row = ctk.CTkFrame(self.scroll, fg_color="transparent", border_width=1, border_color=BORDER, corner_radius=10)
            row.pack(fill="x", padx=8, pady=6)
            try:
                pil = Image.open(fpath)
                pil.thumbnail((140, 140))
                cimg = ctk.CTkImage(light_image=pil, dark_image=pil, size=pil.size)
                il = ctk.CTkLabel(row, image=cimg, text="")
                il.image = cimg
                self._imgs.append(cimg)
                il.pack(side="left", padx=10, pady=10)
            except Exception:
                ctk.CTkLabel(row, text="🖼", font=ctk.CTkFont(size=40)).pack(side="left", padx=10, pady=10)
            txt = fname
            if info:
                score_txt = f"{float(info['score']):.1f}% match" if info["score"] else "match"
                txt = f"Track ID: {info['id']}\n{score_txt}\n🕒 {info['time']}\n{fname}"
            else:
                try:
                    mt = datetime.fromtimestamp(os.path.getmtime(fpath)).strftime("%Y-%m-%d %H:%M:%S")
                    txt = f"🕒 {mt}\n{fname}"
                except Exception:
                    pass
            ctk.CTkLabel(row, text=txt, font=ctk.CTkFont(size=12), text_color=TITLE_TXT, justify="left").pack(side="left", padx=10, pady=10)
            # ---- Important toggle (single indicator: button mattum) ----
            imp_key = fname
            imp = self.controller.is_important(imp_key)
            if imp:
                row.configure(border_width=2, border_color=ORANGE)
            star_txt = "⭐ Important" if imp else "☆ Important"
            star_btn = ctk.CTkButton(
                row, text=star_txt, width=110, height=30,
                fg_color=(ORANGE if imp else "transparent"),
                hover_color="#d68910",
                border_width=(0 if imp else 1),
                border_color=BORDER,
                text_color=("#0a1428" if imp else TITLE_TXT),
                command=lambda p=imp_key: self.toggle_important(p),
            )
            star_btn.pack(side="right", padx=6)
            ctk.CTkButton(row, text="🗑", width=44, fg_color="transparent", hover_color="#5a1f1f", text_color="#e74c3c",
                          command=lambda p=fpath: self.delete_one(p)).pack(side="right", padx=10)

    def toggle_important(self, key):
        self.controller.toggle_important(key)
        self.refresh()

    def delete_one(self, path):
        try:
            os.remove(path)
        except Exception as e:
            print(f"Delete failed: {e}")
        self.refresh()

    def open_folder(self):
        import subprocess, sys
        try:
            if sys.platform.startswith("win"):
                os.startfile(self.save_dir)
            elif sys.platform == "darwin":
                subprocess.Popen(["open", self.save_dir])
            else:
                subprocess.Popen(["xdg-open", self.save_dir])
        except Exception as e:
            print(f"Open folder failed: {e}")


import os

class ReportPage(ctk.CTkFrame):
    """Report page: target image + found image + found timing + PDF export."""
    def __init__(self, parent, controller):
        super().__init__(parent, fg_color="transparent")
        self.controller = controller
        self.pending_refresh = False
        self._imgs = []
        self._selected = set()

        header = ctk.CTkFrame(self, fg_color=CARD_BG, corner_radius=14, border_width=1, border_color=CARD_BORDER)
        header.pack(fill="x", padx=4, pady=6)
        ctk.CTkLabel(header, text="Report", font=ctk.CTkFont(size=22, weight="bold"), text_color=TITLE_TXT).pack(side="left", padx=16, pady=12)
        self.count_label = ctk.CTkLabel(header, text="0 records", font=ctk.CTkFont(size=13), text_color=MUTED_TXT)
        self.count_label.pack(side="left", padx=10)
        ctk.CTkButton(header, text="🗑 Delete Selected", width=140, fg_color="#e74c3c", hover_color="#c0392b",
                      command=self.delete_selected).pack(side="right", padx=8, pady=10)
        ctk.CTkButton(header, text="📄 Generate PDF", fg_color=ACCENT, hover_color=ACCENT_HOVER,
                      command=self.generate_report).pack(side="right", padx=6, pady=10)
        ctk.CTkButton(header, text="⟳ Refresh", fg_color="#243a5e", hover_color="#2f4d7a",
                      command=self.refresh).pack(side="right", padx=6, pady=10)

        # Select All row
        select_row = ctk.CTkFrame(self, fg_color="transparent")
        select_row.pack(fill="x", padx=10, pady=(0, 4))
        self._select_all_var = ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(select_row, text="Select All", variable=self._select_all_var,
                        command=self.toggle_select_all).pack(side="left")
        self._selected_label = ctk.CTkLabel(select_row, text="0 selected", font=ctk.CTkFont(size=12), text_color=MUTED_TXT)
        self._selected_label.pack(side="left", padx=10)

        ctk.CTkLabel(self, text="Live Camera / Video Search la target find aana udane: target image, found image, timing inga varum.",
                     font=ctk.CTkFont(size=12), text_color=MUTED_TXT).pack(anchor="w", padx=10, pady=(0, 4))

        self.scroll = ctk.CTkScrollableFrame(self, fg_color=CARD_BG, corner_radius=14, border_width=1, border_color=CARD_BORDER)
        self.scroll.pack(fill="both", expand=True, padx=4, pady=4)
        self.refresh()

    def _records(self):
        return self.controller._load_report_records()

    def refresh(self):
        for w in self.scroll.winfo_children():
            w.destroy()
        self._imgs = []
        records = self._records()
        self.count_label.configure(text=f"{len(records)} records")
        self.pending_refresh = False
        if not records:
            ctk.CTkLabel(self.scroll, text="Innum report data illa. Live Camera / Video Search la target find pannunga.",
                         text_color=MUTED_TXT, font=ctk.CTkFont(size=13)).pack(pady=35)
            return
        for rec in records:
            row = ctk.CTkFrame(self.scroll, fg_color="transparent", border_width=1,
                               border_color=BORDER, corner_radius=12)
            row.pack(fill="x", padx=10, pady=8)

            # Checkbox for selection
            key = self._key(rec)
            var = ctk.BooleanVar(value=key in self._selected)
            cb = ctk.CTkCheckBox(row, text="", variable=var, width=30,
                                 command=lambda k=key, v=var: self._toggle_select(k, v))
            cb.pack(side="left", padx=(10, 0), pady=12)

            self._image_box(row, rec.get("target_image"), "Target Person")
            self._image_box(row, rec.get("match_image"), "Found Picture")

            score = rec.get("score", 0)
            info = (
                f"Track ID: {rec.get('track_id', '-') }\n"
                f"Match: {score}%\n"
                f"Found Time: {rec.get('found_at', '-') }\n"
                f"Source: {rec.get('source', '-') }"
            )
            ctk.CTkLabel(row, text=info, font=ctk.CTkFont(size=13), text_color=TITLE_TXT,
                         justify="left").pack(side="left", padx=16, pady=12, fill="x", expand=True)

            ctk.CTkButton(row, text="PDF", width=70, fg_color=ACCENT, hover_color=ACCENT_HOVER,
                          command=lambda r=rec: self.generate_report([r])).pack(side="right", padx=10)

    def _key(self, rec):
        """Shared important key with Matches page = match image basename."""
        mi = rec.get("match_image")
        return os.path.basename(mi) if mi else rec.get("id", "")

    def _toggle_select(self, key, var):
        if var.get():
            self._selected.add(key)
        else:
            self._selected.discard(key)
        self._selected_label.configure(text=f"{len(self._selected)} selected")

    def toggle_select_all(self):
        select_all = self._select_all_var.get()
        self._selected.clear()
        if select_all:
            for rec in self._records():
                self._selected.add(self._key(rec))
        self._selected_label.configure(text=f"{len(self._selected)} selected")
        self.refresh()

    def delete_selected(self):
        if not self._selected:
            return
        import tkinter.messagebox as mb
        if not mb.askyesno("Delete", f"Delete {len(self._selected)} selected records?"):
            return
        records = self._records()
        remaining = [r for r in records if self._key(r) not in self._selected]
        self.controller._save_report_records(remaining)
        self._selected.clear()
        self._select_all_var.set(False)
        self.refresh()

    def _image_box(self, parent, path, title):
        box = ctk.CTkFrame(parent, fg_color="transparent")
        box.pack(side="left", padx=10, pady=10)
        ctk.CTkLabel(box, text=title, font=ctk.CTkFont(size=11, weight="bold"), text_color=MUTED_TXT).pack()
        try:
            if path and os.path.isfile(path):
                img = Image.open(path).convert("RGB")
                img.thumbnail((120, 120), Image.LANCZOS)
                cimg = ctk.CTkImage(light_image=img, dark_image=img, size=img.size)
                self._imgs.append(cimg)
                ctk.CTkLabel(box, image=cimg, text="", fg_color=CANVAS_BG, width=128, height=128, corner_radius=10).pack(pady=4)
                return
        except Exception as e:
            print(f"Report image load failed: {e}")
        ctk.CTkLabel(box, text="No Image", fg_color=CANVAS_BG, text_color=MUTED_TXT,
                     width=128, height=128, corner_radius=10).pack(pady=4)

    def generate_report(self, records=None):
        """Create PDF using Pillow only: centered logo + target/found images + timing."""
        from tkinter import filedialog, messagebox
        from PIL import ImageDraw, ImageFont, ImageOps

        records = records or self._records()
        if not records:
            messagebox.showwarning("No Report Data", "Report generate panna match data illa.")
            return
        out = filedialog.asksaveasfilename(
            defaultextension=".pdf",
            filetypes=[("PDF Files", "*.pdf")],
            initialfile=f"SmartFind_AI_Report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"
        )
        if not out:
            return

        pages = []
        for rec in records:
            pages.append(self._make_pdf_page(rec))
        try:
            pages[0].save(out, "PDF", save_all=True, append_images=pages[1:], resolution=100.0)
            messagebox.showinfo("Report Generated", f"PDF report generated successfully!\n{out}")
        except Exception as e:
            messagebox.showerror("PDF Error", f"PDF generate failed:\n{e}")

    def generate_auto_pdf(self, record):
        """Automatically save a one-match PDF without asking location."""
        try:
            out_dir = os.path.join(self.controller._base_dir(), "reports", "auto_pdfs")
            os.makedirs(out_dir, exist_ok=True)
            safe_time = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
            track_id = record.get("track_id", "unknown")
            out = os.path.join(out_dir, f"match_report_ID{track_id}_{safe_time}.pdf")
            page = self._make_pdf_page(record)
            page.save(out, "PDF", resolution=100.0)
            print(f"Auto PDF saved: {out}")
            return out
        except Exception as e:
            print(f"Auto PDF save failed: {e}")
            return None

    def _make_pdf_page(self, rec):
        from PIL import ImageDraw, ImageFont, ImageOps
        W, H = 1240, 1754  # A4-ish at 150 dpi
        page = Image.new("RGB", (W, H), "white")
        draw = ImageDraw.Draw(page)
        try:
            title_font = ImageFont.truetype("arialbd.ttf", 42)
            h_font = ImageFont.truetype("arialbd.ttf", 28)
            body_font = ImageFont.truetype("arial.ttf", 24)
            small_font = ImageFont.truetype("arial.ttf", 20)
        except Exception:
            title_font = h_font = body_font = small_font = ImageFont.load_default()

        # Center logo
        logo_path = os.path.join(self.controller._base_dir(), "assets", "logo.png")
        if os.path.isfile(logo_path):
            logo = Image.open(logo_path).convert("RGB")
            logo = ImageOps.contain(logo, (260, 180))
            page.paste(logo, ((W - logo.width) // 2, 55))

        draw.text((W // 2, 260), "SmartFind AI - Match Report", fill=(10, 20, 40), font=title_font, anchor="mm")
        draw.line((90, 310, W - 90, 310), fill=(47, 128, 237), width=4)

        # Important = corner-la chinna star mattum (big stamp illa)
        if self.controller.is_important(self._key(rec)):
            import math
            cx, cy, R, r = W - 78, 78, 26, 11
            pts = []
            for i in range(10):
                ang = -math.pi / 2 + i * math.pi / 5
                rad = R if i % 2 == 0 else r
                pts.append((cx + rad * math.cos(ang), cy + rad * math.sin(ang)))
            draw.polygon(pts, fill=(243, 156, 18), outline=(217, 136, 12))

        draw.text((110, 360), f"Report ID: {rec.get('id', '-')}", fill=(20, 30, 50), font=body_font)
        draw.text((110, 400), f"Found Time: {rec.get('found_at', '-')}", fill=(20, 30, 50), font=body_font)
        draw.text((110, 440), f"Source: {rec.get('source', '-')}", fill=(20, 30, 50), font=body_font)
        draw.text((110, 480), f"Track ID: {rec.get('track_id', '-')}    Match: {rec.get('score', '-')}%", fill=(20, 30, 50), font=body_font)

        # Image cards
        self._draw_pdf_image_card(page, draw, rec.get("target_image"), 110, 580, "Target Person Image", h_font, small_font)
        self._draw_pdf_image_card(page, draw, rec.get("match_image"), 650, 580, "Found Picture", h_font, small_font)

        draw.line((90, H - 130, W - 90, H - 130), fill=(220, 226, 235), width=2)
        draw.text((W // 2, H - 85), "Generated by SmartFind AI • Find • Track • Secure", fill=(90, 100, 120), font=small_font, anchor="mm")
        draw.text((W // 2, H - 55), datetime.now().strftime("Generated: %Y-%m-%d %H:%M:%S"), fill=(90, 100, 120), font=small_font, anchor="mm")
        return page

    def _draw_pdf_image_card(self, page, draw, path, x, y, title, title_font, small_font):
        from PIL import ImageOps
        draw.rounded_rectangle((x, y, x + 480, y + 600), radius=24, outline=(210, 222, 235), width=3, fill=(247, 250, 252))
        draw.text((x + 240, y + 40), title, fill=(15, 32, 60), font=title_font, anchor="mm")
        if path and os.path.isfile(path):
            try:
                img = Image.open(path).convert("RGB")
                img = ImageOps.contain(img, (400, 420))
                page.paste(img, (x + 40 + (400 - img.width) // 2, y + 90 + (420 - img.height) // 2))
                draw.text((x + 240, y + 545), os.path.basename(path), fill=(90, 100, 120), font=small_font, anchor="mm")
                return
            except Exception as e:
                print(f"PDF image failed: {e}")
        draw.text((x + 240, y + 300), "No Image", fill=(120, 130, 145), font=title_font, anchor="mm")


class SettingsPage(ctk.CTkFrame):
    """Professional settings: section cards + system status + appearance + alerts."""
    def __init__(self, parent, controller):
        super().__init__(parent, fg_color="transparent")
        self.controller = controller
        self._imgs = []

        outer = ctk.CTkScrollableFrame(self, fg_color="transparent")
        outer.pack(fill="both", expand=True, padx=4, pady=6)

        # ---- Header ----
        head = ctk.CTkFrame(outer, fg_color=CARD, corner_radius=14, border_width=1, border_color=BORDER)
        head.pack(fill="x", pady=(0, 10))
        ctk.CTkLabel(head, text="⚙  Settings", font=ctk.CTkFont(size=24, weight="bold"),
                     text_color=TITLE_TXT).pack(anchor="w", padx=22, pady=(18, 2))
        ctk.CTkLabel(head, text="SmartFind AI V5.0 — Appearance, alerts aur system status manage pannunga.",
                     font=ctk.CTkFont(size=13), text_color=MUTED_TXT).pack(anchor="w", padx=22, pady=(0, 18))

        # ---- Section: Appearance ----
        sec1 = self._section(outer, "🎨  Appearance", "Dark / Light mode — full UI color maarum")
        self.theme_switch = ctk.CTkSegmentedButton(sec1, values=["Dark", "Light"],
                                                   command=self.on_theme_change,
                                                   selected_color=ACCENT,
                                                   selected_hover_color=ACCENT_HOVER,
                                                   unselected_color=CARD,
                                                   unselected_hover_color=BORDER,
                                                   text_color=TITLE_TXT,
                                                   font=ctk.CTkFont(size=14, weight="bold"),
                                                   width=260, height=34)
        try:
            self.theme_switch.set(controller.current_theme)
        except Exception:
            self.theme_switch.set("Dark")
        self.theme_switch.pack(anchor="w", padx=22, pady=(0, 6))
        cur = controller.current_theme
        self.status_label = ctk.CTkLabel(sec1,
                                         text=f"Current: {cur} mode",
                                         font=ctk.CTkFont(size=12), text_color=MUTED_TXT)
        self.status_label.pack(anchor="w", padx=22, pady=(0, 16))

        # ---- Section: Alerts & Reports ----
        sec2 = self._section(outer, "🔔  Alerts & Reports", "Target found aana udane enna nadakum nu settings")

        self.auto_pdf_switch = self._switch_row(
            sec2,
            "Automatically PDF download",
            "Match found aana odane PDF auto-a reports/auto_pdfs/ la save aagum",
            controller.auto_pdf_enabled,
            self.on_auto_pdf_toggle,
        )
        self._divider(sec2)

        self.sound_switch = self._switch_row(
            sec2,
            "Sound alert on match",
            "Target found aana podhu beep sound varum",
            controller.sound_enabled,
            self.on_sound_toggle,
        )
        sec2.pack_configure(pady=(0, 10))

        # ---- Section: System Status ----
        sec3 = self._section(outer, "🖥  System Status", "AI backend + threshold info")
        grid = ctk.CTkFrame(sec3, fg_color="transparent")
        grid.pack(fill="x", padx=18, pady=(0, 8))
        grid.grid_columnconfigure((0, 1, 2), weight=1)
        self._stat_card(grid, 0, "YOLOv11", "Person Detect + Track", controller.yolo_ok)
        self._stat_card(grid, 1, "ArcFace", "Face Embedding 512-d", controller.face_ok)
        self._stat_card(grid, 2, "Cameras", f"{controller.cameras_connected} connected", controller.cameras_connected > 0)

        ctk.CTkLabel(sec3,
                     text=f"Thresholds (config.py):  FACE {FACE_MATCH_THRESHOLD:.2f}  |  Blur {BLUR_THRESHOLD:.0f}  |  Match score ≥ {FACE_MATCH_THRESHOLD * 100:.1f}%",
                     font=ctk.CTkFont(size=12), text_color=MUTED_TXT).pack(anchor="w", padx=22, pady=(2, 16))

    # ---------- helpers ----------
    def _section(self, parent, title, subtitle):
        box = ctk.CTkFrame(parent, fg_color=CARD, corner_radius=14, border_width=1, border_color=BORDER)
        box.pack(fill="x", pady=(0, 10))
        ctk.CTkLabel(box, text=title, font=ctk.CTkFont(size=16, weight="bold"),
                     text_color=TITLE_TXT).pack(anchor="w", padx=22, pady=(16, 0))
        ctk.CTkLabel(box, text=subtitle, font=ctk.CTkFont(size=12),
                     text_color=MUTED_TXT).pack(anchor="w", padx=22, pady=(2, 10))
        return box

    def _divider(self, parent):
        ctk.CTkFrame(parent, fg_color=BORDER, height=1).pack(fill="x", padx=22, pady=4)

    def _switch_row(self, parent, title, desc, enabled, command):
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", padx=18, pady=8)
        txt = ctk.CTkFrame(row, fg_color="transparent")
        txt.pack(side="left", fill="x", expand=True)
        ctk.CTkLabel(txt, text=title, font=ctk.CTkFont(size=14, weight="bold"),
                     text_color=TITLE_TXT).pack(anchor="w")
        ctk.CTkLabel(txt, text=desc, font=ctk.CTkFont(size=11),
                     text_color=MUTED_TXT).pack(anchor="w")
        sw = ctk.CTkSwitch(row, text="", command=command,
                           progress_color=ACCENT, button_color="white",
                           width=44)
        sw.pack(side="right", padx=6)
        if enabled:
            sw.select()
        return sw

    def _stat_card(self, parent, col, title, desc, ok):
        card = ctk.CTkFrame(parent, fg_color=BG, corner_radius=10, border_width=1, border_color=BORDER)
        card.grid(row=0, column=col, sticky="ew", padx=4, pady=4)
        top = ctk.CTkFrame(card, fg_color="transparent")
        top.pack(fill="x", padx=12, pady=(10, 0))
        ctk.CTkLabel(top, text=title, font=ctk.CTkFont(size=14, weight="bold"),
                     text_color=TITLE_TXT).pack(side="left")
        dot = "🟢" if ok else "🔴"
        ctk.CTkLabel(top, text=dot, font=ctk.CTkFont(size=13)).pack(side="right")
        ctk.CTkLabel(card, text=desc, font=ctk.CTkFont(size=11),
                     text_color=MUTED_TXT).pack(anchor="w", padx=12, pady=(2, 10))

    def on_theme_change(self, mode):
        self.controller.set_theme(mode)
        if mode == "Light":
            self.status_label.configure(text="Current: Light mode — soft grey-blue (no over-bright)")
        else:
            self.status_label.configure(text="Current: Dark mode")

    def on_auto_pdf_toggle(self):
        self.controller.auto_pdf_enabled = bool(self.auto_pdf_switch.get())
        self.controller.save_app_settings()

    def on_sound_toggle(self):
        self.controller.sound_enabled = bool(self.sound_switch.get())
        self.controller.save_app_settings()
        if self.controller.sound_enabled:
            self.controller.play_match_sound()


# Backward compat: old HomeDashboard name
HomeDashboard = DashboardPage