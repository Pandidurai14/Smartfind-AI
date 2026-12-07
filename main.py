import customtkinter as ctk
import sys

def main():
    """
    SmartFind AI entry point with logout support.
    1. Show login window (lightweight, no torch imports)
    2. After login, import heavy modules and launch main app
    3. If logout, go back to step 1 (login again)
    4. If window closed normally, exit
    """
    ctk.set_appearance_mode("Dark")
    ctk.set_default_color_theme("blue")
    
    # Import login window (lightweight - no torch/AI imports yet)
    from gui.login_window import LoginWindow
    
    # Main loop: login → app → logout → login (repeat until window closed)
    while True:
        # Show login window
        login_window = LoginWindow()
        login_window.mainloop()
        
        # Check if user logged in successfully
        if not login_window.login_success:
            print("Login cancelled. Exiting...")
            sys.exit(0)
        
        user_data = login_window.user_data
        print(f"✓ Login successful: {user_data['name']} ({user_data['email']})")
        
        # Import heavy modules (torch, ultralytics, insightface, etc.)
        # This only happens once on first login
        try:
            from gui.main_window import MainWindow
            import config  # Creates empty folders if needed
        except ImportError:
            pass  # Already imported
        
        # Launch main application with user data
        print("Launching main application...")
        app = MainWindow(user=user_data)
        app.mainloop()
        
        # Check if logout was requested
        if not hasattr(app, 'logout_requested') or not app.logout_requested:
            # Window was closed normally (not logout) - exit program
            print("Application closed. Exiting...")
            sys.exit(0)
        
        # Logout was requested - loop back to login
        print("Logout requested. Returning to login...")
        del app  # Clean up

if __name__ == "__main__":
    main()
