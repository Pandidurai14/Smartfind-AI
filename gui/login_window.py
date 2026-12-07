"""
SmartFind AI Login and Sign-Up Window
Opens before the main application, requires authentication to proceed.
"""
import customtkinter as ctk
from tkinter import messagebox
from PIL import Image, ImageDraw
import os
import math
import threading
from auth.validators import validate_name, validate_mobile, validate_email, validate_password
from auth.service import AuthService
from gui.theme import (BG, SIDEBAR, CARD, BORDER, TITLE_TXT, MUTED_TXT,
                       ACCENT, ACCENT_HOVER, GREEN, RED)
from gui.ai_face import draw_ai_face, mix


def load_full_logo(size=120):
    """Load full assets/logo.png for the login screen."""
    try:
        base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        for name in ("logo.png", "logo.jpg", "logo.jpeg"):
            path = os.path.join(base, "assets", name)
            if os.path.isfile(path):
                img = Image.open(path).convert("RGBA")
                img.thumbnail((size, size), Image.LANCZOS)
                return ctk.CTkImage(light_image=img, dark_image=img, size=(size, size))
    except Exception as e:
        print(f"Logo load failed: {e}")
    return None


class LoginWindow(ctk.CTk):
    """Main login window with two frames: LoginFrame and SignUpFrame."""
    
    def __init__(self):
        super().__init__()
        
        ctk.set_appearance_mode("Dark")
        ctk.set_default_color_theme("blue")
        
        self.title("SmartFind AI - Login")
        self.configure(fg_color=BG)
        self.attributes("-alpha", 0.0)   # window fades in on startup

        # Resizable window that opens maximized (fills the laptop screen)
        self.resizable(True, True)
        self.minsize(900, 600)
        self.geometry("1100x700")           # fallback size if maximize is not supported
        self._is_fullscreen = False
        self.bind("<F11>", self._toggle_fullscreen)
        self.bind("<Escape>", self._exit_fullscreen)
        # CustomTkinter sets up the window after startup, so maximize slightly later
        self.after(100, self._maximize)

        self.auth_service = AuthService()
        self.user_data = None  # Will hold user dict after successful login
        self.login_success = False
        
        # Main container with two panels (grid: left 40% / right 60%)
        self.container = ctk.CTkFrame(self, fg_color=BG)
        self.container.pack(fill="both", expand=True, padx=20, pady=20)
        self.container.grid_columnconfigure(0, weight=4, uniform="cols")
        self.container.grid_columnconfigure(1, weight=6, uniform="cols")
        self.container.grid_rowconfigure(0, weight=1)

        # Left panel - Brand/Marketing
        self.left_panel = ctk.CTkFrame(self.container, fg_color=SIDEBAR, corner_radius=15)
        self.left_panel.grid(row=0, column=0, sticky="nsew", padx=(0, 10))

        self._create_brand_panel()

        # Right panel - Forms (LoginFrame or SignUpFrame)
        self.right_panel = ctk.CTkFrame(self.container, fg_color=CARD, corner_radius=15)
        self.right_panel.grid(row=0, column=1, sticky="nsew")

        # Centered form holder: max 520 px wide so fields do not stretch on big screens
        self.form_holder = ctk.CTkFrame(self.right_panel, fg_color="transparent", width=520)
        self.form_holder.pack(expand=True, fill="y", pady=20)
        self.form_holder.pack_propagate(False)
        self.right_panel.bind("<Configure>", self._resize_form)

        # Frame stack
        self.current_frame = None
        self.login_frame = LoginFrame(self.form_holder, self)
        self.signup_frame = SignUpFrame(self.form_holder, self)
        
        # Start with login frame
        self.show_login()

        # --- entrance animations (fade-in, hero loop, staggered form) ---
        self._anim_t = 0
        self._intro_done = False
        self._fade_step = 0
        self.after(60, self._fade_in)
        self.after(60, self._animate)
        self.after(500, self._intro_form)
        
        # Handle window close
        self.protocol("WM_DELETE_WINDOW", self.on_close)
    
    def _create_brand_panel(self):
        """Create the left brand panel with logo and features."""
        # Vertical centering container
        center_frame = ctk.CTkFrame(self.left_panel, fg_color="transparent")
        center_frame.place(relx=0.5, rely=0.5, anchor="center")
        
        # Logo
        logo_img = load_full_logo(160)
        if logo_img:
            logo_label = ctk.CTkLabel(center_frame, image=logo_img, text="")
            logo_label.pack(pady=(0, 20))
        
        # App name
        title = ctk.CTkLabel(center_frame, text="SmartFind AI", 
                            font=("Segoe UI", 40, "bold"),
                            text_color=TITLE_TXT)
        title.pack(pady=(0, 5))
        
        # Tagline
        tagline = ctk.CTkLabel(center_frame, text="Find • Track • Secure",
                              font=("Segoe UI", 16),
                              text_color=ACCENT)
        tagline.pack(pady=(0, 14))
        self.tagline_label = tagline

        # Animated AI-face hero graphic (half real face + half circuit + ECG)
        base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self._hero_path = os.path.join(base, "assets", "ai_face.png")
        self._hero_size = (420, 276)
        self.hero_label = ctk.CTkLabel(center_frame, text="")
        self.hero_label.pack(pady=(0, 16))
        self._render_hero(0)
        
        # Feature bullets
        features = [
            "🔍 Real-time person detection",
            "👤 Advanced face recognition",
            "📊 Intelligent tracking system"
        ]
        
        for feature in features:
            label = ctk.CTkLabel(center_frame, text=feature,
                                font=("Segoe UI", 14),
                                text_color=MUTED_TXT,
                                anchor="w")
            label.pack(pady=5, padx=20, anchor="w")

    # ------------------------------------------------------------------
    # Entrance / idle animations
    # ------------------------------------------------------------------
    def _dk(self, color):
        """Theme (light, dark) tuple -> dark-mode color (app runs Dark)."""
        return color[1] if isinstance(color, tuple) else color

    def _fade_in(self):
        """Fade the whole window in on startup."""
        self._fade_step += 1
        a = min(1.0, self._fade_step / 12.0)
        try:
            self.attributes("-alpha", a)
        except Exception:
            pass
        if a < 1.0:
            self.after(40, self._fade_in)

    def _render_hero(self, t):
        """Render one frame of the animated AI-face hero + pulsing border."""
        w, h = self._hero_size
        try:
            hero = draw_ai_face(w, h, t=t, path=getattr(self, "_hero_path", None))
            d = ImageDraw.Draw(hero)
            g = 0.5 + 0.5 * math.sin(t / 8.0)
            col = mix(self._dk(BORDER), self._dk(ACCENT), 0.35 + 0.55 * g)
            d.rounded_rectangle([(1, 1), (w - 2, h - 2)], radius=14, outline=col, width=2)
            img = ctk.CTkImage(light_image=hero, dark_image=hero, size=(w, h))
            self._hero_ctk = img           # keep a reference (avoid GC)
            self.hero_label.configure(image=img)
        except Exception:
            pass

    def _animate(self):
        """Main animation loop (~16 FPS): hero ECG/nodes, tagline pulse, typing placeholder."""
        if not self.winfo_exists():
            return
        self._anim_t += 1
        try:
            self._render_hero(self._anim_t)
            g = 0.5 + 0.5 * math.sin(self._anim_t / 10.0)
            self.tagline_label.configure(text_color=mix(self._dk(ACCENT), "#9cc6ff", g))
            if self._anim_t % 3 == 0:
                self.login_frame.tick_placeholder()
        except Exception:
            return
        self.after(60, self._animate)

    def _intro_form(self):
        """Staggered entrance: reveal login form widgets one by one."""
        if self._intro_done or not self.login_frame.winfo_exists():
            return
        self._intro_done = True
        body = self.login_frame.body
        entries = []
        for w in body.winfo_children():
            try:
                info = w.pack_info()
                info.pop("in", None)
                w.pack_forget()
                entries.append((w, info))
            except Exception:
                continue
        for i, (w, info) in enumerate(entries):
            self.after(80 * i, lambda w=w, info=info: self._repack(w, info))

    @staticmethod
    def _repack(w, info):
        try:
            if w.winfo_exists():
                w.pack(**info)
        except Exception:
            pass
    
    def show_login(self, email="", success_message=""):
        """Show login frame."""
        if self.current_frame:
            self.current_frame.pack_forget()
        self.login_frame.pack(fill="both", expand=True, padx=10, pady=10)
        self.current_frame = self.login_frame
        
        if email:
            self.login_frame.email_entry.delete(0, "end")
            self.login_frame.email_entry.insert(0, email)
        if success_message:
            self.login_frame.show_message(success_message, is_error=False)
    
    def show_signup(self):
        """Show sign-up frame."""
        if self.current_frame:
            self.current_frame.pack_forget()
        self.signup_frame.pack(fill="both", expand=True, padx=10, pady=10)
        self.current_frame = self.signup_frame
        self.signup_frame.clear_form()
        # always start at the top so Full Name and Mobile are visible
        self.signup_frame.after(60, self.signup_frame.scroll_to_top)
    
    def on_login_success(self, user_dict):
        """Called after successful login."""
        self.user_data = user_dict
        self.login_success = True
        
        # Show loading message
        self.login_frame.pack_forget()
        self.form_holder.pack_forget()
        loading_label = ctk.CTkLabel(self.right_panel, 
                                    text="Loading AI models...\nPlease wait...",
                                    font=("Segoe UI", 16),
                                    text_color=TITLE_TXT)
        loading_label.place(relx=0.5, rely=0.5, anchor="center")
        self.update()
        
        # Close after a brief moment
        self.after(800, self.destroy)
    
    def _maximize(self):
        """Open maximized on the laptop screen."""
        try:
            self.state("zoomed")                       # Windows
        except Exception:
            try:
                self.attributes("-zoomed", True)       # Linux
            except Exception:
                w, h = self.winfo_screenwidth(), self.winfo_screenheight()
                self.geometry(f"{w}x{h}+0+0")

    def _toggle_fullscreen(self, event=None):
        """F11: true fullscreen on/off."""
        self._is_fullscreen = not self._is_fullscreen
        self.attributes("-fullscreen", self._is_fullscreen)

    def _exit_fullscreen(self, event=None):
        """Esc: leave fullscreen."""
        if self._is_fullscreen:
            self._is_fullscreen = False
            self.attributes("-fullscreen", False)

    def _resize_form(self, event=None):
        """Keep the form at most 520 px wide, but never wider than the panel."""
        try:
            panel_w = self.right_panel.winfo_width()
            self.form_holder.configure(width=max(320, min(520, panel_w - 60)))
        except Exception:
            pass

    def on_close(self):
        """Handle window close - exit application if not logged in."""
        self.auth_service.close()
        self.destroy()


class LoginFrame(ctk.CTkFrame):
    """Login form frame."""
    
    def __init__(self, parent, window):
        super().__init__(parent, fg_color="transparent")
        self.window = window
        self.processing = False

        # Body is centered vertically inside the frame
        self.body = ctk.CTkFrame(self, fg_color="transparent")
        self.body.place(relx=0.5, rely=0.5, anchor="center", relwidth=1)

        # Title
        title = ctk.CTkLabel(self.body, text="Welcome Back", 
                            font=("Segoe UI", 28, "bold"),
                            text_color=TITLE_TXT)
        title.pack(pady=(20, 5))
        
        subtitle = ctk.CTkLabel(self.body, text="Sign in to continue",
                               font=("Segoe UI", 13),
                               text_color=MUTED_TXT)
        subtitle.pack(pady=(0, 30))
        
        # Email field
        email_label = ctk.CTkLabel(self.body, text="Email Address",
                                   font=("Segoe UI", 12, "bold"),
                                   text_color=TITLE_TXT,
                                   anchor="w")
        email_label.pack(fill="x", pady=(0, 5))
        
        self.email_entry = ctk.CTkEntry(self.body, height=40,
                                       placeholder_text="kit28.24bcs1xx@kiit.ac.in",
                                       font=("Segoe UI", 12),
                                       fg_color=CARD,
                                       border_color=BORDER)
        self.email_entry.pack(fill="x", pady=(0, 20))
        self.email_entry.bind("<Return>", lambda e: self.submit())

        # Typing-effect placeholder state (driven by window animation loop)
        self._ph_text = "kit28.24bcs1xx@kiit.ac.in"
        self._ph_len = 0
        self._ph_dir = 1
        self._ph_pause = 0
        self._email_focused = False
        self.email_entry.bind("<FocusIn>", self._on_email_focus_in)
        self.email_entry.bind("<FocusOut>", self._on_email_focus_out)
        
        # Password field
        pass_label = ctk.CTkLabel(self.body, text="Password",
                                 font=("Segoe UI", 12, "bold"),
                                 text_color=TITLE_TXT,
                                 anchor="w")
        pass_label.pack(fill="x", pady=(0, 5))
        
        # Password entry with show/hide button
        pass_frame = ctk.CTkFrame(self.body, fg_color="transparent")
        pass_frame.pack(fill="x", pady=(0, 10))
        
        self.password_entry = ctk.CTkEntry(pass_frame, height=40,
                                          placeholder_text="Enter your password",
                                          font=("Segoe UI", 12),
                                          fg_color=CARD,
                                          border_color=BORDER,
                                          show="●")
        self.password_entry.pack(side="left", fill="x", expand=True)
        self.password_entry.bind("<Return>", lambda e: self.submit())
        
        self.show_hide_btn = ctk.CTkButton(pass_frame, text="👁", width=40, height=40,
                                          font=("Segoe UI", 14),
                                          fg_color=CARD,
                                          hover_color=BORDER,
                                          border_width=1,
                                          border_color=BORDER,
                                          command=self.toggle_password)
        self.show_hide_btn.pack(side="right", padx=(5, 0))
        self.password_visible = False
        
        # Error/Success message label
        self.message_label = ctk.CTkLabel(self.body, text="",
                                         font=("Segoe UI", 11),
                                         text_color=RED,
                                         wraplength=400)
        self.message_label.pack(pady=(0, 15))
        
        # Login button
        self.login_btn = ctk.CTkButton(self.body, text="Login", height=45,
                                      font=("Segoe UI", 14, "bold"),
                                      fg_color=ACCENT,
                                      hover_color=ACCENT_HOVER,
                                      command=self.submit)
        self.login_btn.pack(fill="x", pady=(10, 20))
        
        # Sign-up link at the bottom
        link_frame = ctk.CTkFrame(self.body, fg_color="transparent")
        link_frame.pack(pady=(0, 10))
        
        link_text = ctk.CTkLabel(link_frame, text="Don't have an account?",
                                font=("Segoe UI", 11),
                                text_color=MUTED_TXT)
        link_text.pack(side="left", padx=(0, 5))
        
        signup_link = ctk.CTkButton(link_frame, text="Sign Up", width=60,
                                   font=("Segoe UI", 11, "bold"),
                                   fg_color="transparent",
                                   text_color=ACCENT,
                                   hover_color=BORDER,
                                   command=self.window.show_signup)
        signup_link.pack(side="left")
    
    def toggle_password(self):
        """Toggle password visibility."""
        self.password_visible = not self.password_visible
        if self.password_visible:
            self.password_entry.configure(show="")
            self.show_hide_btn.configure(text="🙈")
        else:
            self.password_entry.configure(show="●")
            self.show_hide_btn.configure(text="👁")

    def _on_email_focus_in(self, event=None):
        """Stop the typing effect and show the full placeholder on focus."""
        self._email_focused = True
        try:
            self.email_entry.configure(placeholder_text=self._ph_text)
        except Exception:
            pass

    def _on_email_focus_out(self, event=None):
        """Restart the typing effect after the user leaves the field."""
        self._email_focused = False
        self._ph_len = 0
        self._ph_dir = 1
        self._ph_pause = 0

    def tick_placeholder(self):
        """Typing-effect placeholder (called ~every 180ms from the animation loop)."""
        if self._email_focused or self.email_entry.get():
            return
        if self._ph_pause > 0:
            self._ph_pause -= 1
            return
        if self._ph_dir == 1:
            self._ph_len += 1
            if self._ph_len >= len(self._ph_text):
                self._ph_len = len(self._ph_text)
                self._ph_dir = -1
                self._ph_pause = 8
        else:
            self._ph_len -= 1
            if self._ph_len <= 0:
                self._ph_len = 0
                self._ph_dir = 1
                self._ph_pause = 3
        text = self._ph_text[:self._ph_len]
        if self._ph_dir == 1 and self._ph_len < len(self._ph_text):
            text += "|"
        try:
            self.email_entry.configure(placeholder_text=text)
        except Exception:
            pass
    
    def show_message(self, text, is_error=True):
        """Show error or success message."""
        self.message_label.configure(text=text,
                                    text_color=RED if is_error else GREEN)
    
    def submit(self):
        """Handle login submission."""
        if self.processing:
            return
        
        email = self.email_entry.get().strip()
        password = self.password_entry.get()
        
        if not email or not password:
            self.show_message("Please enter both email and password")
            return
        
        # Disable button and show processing state
        self.processing = True
        self.login_btn.configure(state="disabled", text="Logging in...")
        self.show_message("")
        self.update()
        
        # Run login in thread to keep UI responsive
        def login_thread():
            success, result = self.window.auth_service.login(email, password)
            
            # Update UI in main thread
            self.after(0, lambda: self._handle_login_result(success, result))
        
        threading.Thread(target=login_thread, daemon=True).start()
    
    def _handle_login_result(self, success, result):
        """Handle login result in main thread."""
        self.processing = False
        self.login_btn.configure(state="normal", text="Login")
        
        if success:
            # result is user_dict
            self.window.on_login_success(result)
        else:
            # result is error message
            self.show_message(result)


class SignUpFrame(ctk.CTkFrame):
    """Sign-up form frame."""
    
    def __init__(self, parent, window):
        super().__init__(parent, fg_color="transparent")
        self.window = window
        self.processing = False
        
        # Scrollable container for the form
        self.scroll = ctk.CTkScrollableFrame(self, fg_color="transparent")
        self.scroll.pack(fill="both", expand=True)
        
        # Title
        title = ctk.CTkLabel(self.scroll, text="Create Account",
                            font=("Segoe UI", 28, "bold"),
                            text_color=TITLE_TXT)
        title.pack(pady=(0, 3))
        
        subtitle = ctk.CTkLabel(self.scroll, text="Join SmartFind AI today",
                               font=("Segoe UI", 13),
                               text_color=MUTED_TXT)
        subtitle.pack(pady=(0, 12))
        
        # Full Name
        self._create_field("Full Name", "name", "John Doe")
        
        # Mobile Number
        self._create_field("Mobile Number", "mobile", "+91 9876543210")
        
        # College Email
        self._create_field("Email", "email", "kit28.24bcs1xx@kiit.ac.in")
        
        # Password
        self._create_field("Password", "password", "Min 8 chars, uppercase, lowercase, digit", is_password=True)
        
        # Confirm Password
        self._create_field("Confirm Password", "confirm", "Re-enter password", is_password=True)
        
        # Terms checkbox
        self.terms_var = ctk.BooleanVar(value=False)
        self.terms_check = ctk.CTkCheckBox(self.scroll, 
                                          text="I will use this software only for authorized purposes",
                                          variable=self.terms_var,
                                          font=("Segoe UI", 11),
                                          text_color=TITLE_TXT,
                                          fg_color=ACCENT,
                                          hover_color=ACCENT_HOVER)
        self.terms_check.pack(pady=(10, 5), anchor="w")
        
        # Error message label
        self.message_label = ctk.CTkLabel(self.scroll, text="",
                                         font=("Segoe UI", 11),
                                         text_color=RED,
                                         wraplength=450)
        self.message_label.pack(pady=(5, 10))
        
        # Create Account button
        self.signup_btn = ctk.CTkButton(self.scroll, text="Create Account", height=45,
                                       font=("Segoe UI", 14, "bold"),
                                       fg_color=ACCENT,
                                       hover_color=ACCENT_HOVER,
                                       command=self.submit)
        self.signup_btn.pack(fill="x", pady=(10, 15))
        
        # Login link at the bottom
        link_frame = ctk.CTkFrame(self.scroll, fg_color="transparent")
        link_frame.pack(pady=(5, 10))
        
        link_text = ctk.CTkLabel(link_frame, text="Already have an account?",
                                font=("Segoe UI", 11),
                                text_color=MUTED_TXT)
        link_text.pack(side="left", padx=(0, 5))
        
        login_link = ctk.CTkButton(link_frame, text="Login", width=60,
                                  font=("Segoe UI", 11, "bold"),
                                  fg_color="transparent",
                                  text_color=ACCENT,
                                  hover_color=BORDER,
                                  command=self.window.show_login)
        login_link.pack(side="left")
    
    def scroll_to_top(self):
        """Scroll the form back to the top (Full Name is the first field)."""
        try:
            self.scroll._parent_canvas.yview_moveto(0)
        except Exception:
            pass

    def _create_field(self, label_text, field_name, placeholder, is_password=False):
        """Create a form field with label, entry, and error label."""
        # Label
        label = ctk.CTkLabel(self.scroll, text=label_text,
                            font=("Segoe UI", 12, "bold"),
                            text_color=TITLE_TXT,
                            anchor="w")
        label.pack(fill="x", pady=(2, 3))
        
        # Entry
        entry = ctk.CTkEntry(self.scroll, height=40,
                            placeholder_text=placeholder,
                            font=("Segoe UI", 12),
                            fg_color=CARD,
                            border_color=BORDER,
                            show="●" if is_password else "")
        entry.pack(fill="x", pady=(0, 3))
        
        # Store reference
        setattr(self, f"{field_name}_entry", entry)
        
        # Error label for this field
        error_label = ctk.CTkLabel(self.scroll, text="",
                                   font=("Segoe UI", 10),
                                   text_color=RED,
                                   anchor="w")
        error_label.pack(fill="x", pady=(0, 4))
        setattr(self, f"{field_name}_error", error_label)
        
        # Validate on focus out
        entry.bind("<FocusOut>", lambda e, fn=field_name: self.validate_field(fn))
    
    def validate_field(self, field_name):
        """Validate a single field and show error if any."""
        entry = getattr(self, f"{field_name}_entry")
        error_label = getattr(self, f"{field_name}_error")
        value = entry.get().strip()
        
        if not value:
            error_label.configure(text="")
            return True
        
        if field_name == "name":
            ok, msg = validate_name(value)
            if not ok:
                error_label.configure(text=msg)
                return False
        elif field_name == "mobile":
            ok, msg = validate_mobile(value)
            if not ok:
                error_label.configure(text=msg)
                return False
        elif field_name == "email":
            ok, msg = validate_email(value)
            if not ok:
                error_label.configure(text=msg)
                return False
        elif field_name == "password":
            ok, msg = validate_password(value)
            if not ok:
                error_label.configure(text=msg)
                return False
        elif field_name == "confirm":
            password = self.password_entry.get()
            if value != password:
                error_label.configure(text="Passwords do not match")
                return False
        
        error_label.configure(text="")
        return True
    
    def clear_form(self):
        """Clear all form fields and errors."""
        self.name_entry.delete(0, "end")
        self.mobile_entry.delete(0, "end")
        self.email_entry.delete(0, "end")
        self.password_entry.delete(0, "end")
        self.confirm_entry.delete(0, "end")
        self.terms_var.set(False)
        
        for field in ["name", "mobile", "email", "password", "confirm"]:
            getattr(self, f"{field}_error").configure(text="")
        
        self.message_label.configure(text="")
    
    def submit(self):
        """Handle sign-up submission."""
        if self.processing:
            return
        
        # Get values
        name = self.name_entry.get().strip()
        mobile = self.mobile_entry.get().strip()
        email = self.email_entry.get().strip()
        password = self.password_entry.get()
        confirm = self.confirm_entry.get()
        
        # Clear all error labels
        for field in ["name", "mobile", "email", "password", "confirm"]:
            getattr(self, f"{field}_error").configure(text="")
        self.message_label.configure(text="")
        
        # Validate all fields
        has_error = False
        
        if not name:
            self.name_error.configure(text="Full name is required")
            has_error = True
        else:
            ok, msg = validate_name(name)
            if not ok:
                self.name_error.configure(text=msg)
                has_error = True
        
        if not mobile:
            self.mobile_error.configure(text="Mobile number is required")
            has_error = True
        else:
            ok, msg = validate_mobile(mobile)
            if not ok:
                self.mobile_error.configure(text=msg)
                has_error = True
        
        if not email:
            self.email_error.configure(text="Email is required")
            has_error = True
        else:
            ok, msg = validate_email(email)
            if not ok:
                self.email_error.configure(text=msg)
                has_error = True
        
        if not password:
            self.password_error.configure(text="Password is required")
            has_error = True
        else:
            ok, msg = validate_password(password)
            if not ok:
                self.password_error.configure(text=msg)
                has_error = True
        
        if not confirm:
            self.confirm_error.configure(text="Please confirm your password")
            has_error = True
        elif password != confirm:
            self.confirm_error.configure(text="Passwords do not match")
            has_error = True
        
        if not self.terms_var.get():
            self.message_label.configure(text="You must agree to use this software only for authorized purposes")
            has_error = True
        
        if has_error:
            return
        
        # Disable button and show processing state
        self.processing = True
        self.signup_btn.configure(state="disabled", text="Creating account...")
        self.update()
        
        # Run registration in thread
        def register_thread():
            success, msg = self.window.auth_service.register(
                name=name,
                mobile=mobile,
                email=email,
                password=password,
                confirm_password=confirm
            )
            
            # Update UI in main thread
            self.after(0, lambda: self._handle_register_result(success, msg, email))
        
        threading.Thread(target=register_thread, daemon=True).start()
    
    def _handle_register_result(self, success, msg, email):
        """Handle registration result in main thread."""
        self.processing = False
        self.signup_btn.configure(state="normal", text="Create Account")
        
        if success:
            # Go to login with pre-filled email and success message
            self.window.show_login(email=email, 
                                  success_message="Account created successfully! Please log in.")
        else:
            # Show error
            self.message_label.configure(text=msg)


if __name__ == "__main__":
    # Test the login window
    ctk.set_appearance_mode("Dark")
    app = LoginWindow()
    app.mainloop()
    
    if app.login_success:
        print(f"Login successful! User: {app.user_data}")
    else:
        print("Login window closed without logging in")