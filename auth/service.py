"""
Authentication service with user registration and login.
"""
import sqlite3
import hashlib
import secrets
import time
from datetime import datetime
from config import get_data_dir
from auth.validators import validate_name, validate_mobile, validate_email, validate_password


class AuthService:
    """
    Authentication service using SQLite database.
    Handles user registration and login with password hashing and rate limiting.
    """
    
    def __init__(self, db_path=None):
        """
        Initialize the authentication service.
        
        Args:
            db_path: Optional custom database path (for testing)
        """
        if db_path is None:
            db_path = get_data_dir() + "/users.db"
        
        self.db_path = db_path
        self.conn = None  # Will hold persistent connection for tests
        self._init_db()
        
        # In-memory rate limiting: {email: (failed_count, lockout_until_timestamp)}
        self._login_attempts = {}
    
    def _init_db(self):
        """Create the users table if it doesn't exist."""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                mobile TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE COLLATE NOCASE,
                salt TEXT NOT NULL,
                pw_hash TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
        """)
        
        conn.commit()
        conn.close()
    
    def _hash_password(self, password, salt):
        """
        Hash password using PBKDF2-HMAC-SHA256.
        
        Args:
            password: Plain text password
            salt: 16-byte random salt (as hex string)
        
        Returns:
            Hashed password as hex string
        """
        return hashlib.pbkdf2_hmac(
            'sha256',
            password.encode('utf-8'),
            bytes.fromhex(salt),
            200000  # 200,000 iterations
        ).hex()
    
    def register(self, name, mobile, email, password, confirm_password=None):
        """
        Register a new user.
        
        Args:
            name: User's full name
            mobile: User's mobile number
            email: User's email address
            password: User's password
            confirm_password: Password confirmation
        
        Returns:
            (True, "Registration successful") if successful
            (False, error_message) if failed
        """
        # Validate name
        ok, result = validate_name(name)
        if not ok:
            return (False, result)
        name = result
        
        # Validate mobile
        ok, result = validate_mobile(mobile)
        if not ok:
            return (False, result)
        mobile = result
        
        # Validate email
        ok, result = validate_email(email)
        if not ok:
            return (False, result)
        email = result
        
        # Validate password
        ok, result = validate_password(password)
        if not ok:
            return (False, result)
        
        # Check password confirmation (if provided)
        if confirm_password is not None and password != confirm_password:
            return (False, "Passwords do not match")
        
        # Check for duplicate email
        try:
            # Use persistent connection if available (for tests), otherwise create new one
            if self.conn:
                conn = self.conn
                cursor = conn.cursor()
            else:
                conn = sqlite3.connect(self.db_path)
                cursor = conn.cursor()
            
            cursor.execute("SELECT id FROM users WHERE email = ? COLLATE NOCASE", (email,))
            if cursor.fetchone():
                if not self.conn:
                    conn.close()
                return (False, "Email already registered")
            
            # Generate salt and hash password
            salt = secrets.token_hex(16)  # 16 bytes = 32 hex chars
            pw_hash = self._hash_password(password, salt)
            
            # Insert user
            created_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            cursor.execute("""
                INSERT INTO users (name, mobile, email, salt, pw_hash, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (name, mobile, email, salt, pw_hash, created_at))
            
            conn.commit()
            if not self.conn:
                conn.close()
            
            return (True, "Registration successful")
        
        except Exception as e:
            if not self.conn and 'conn' in locals():
                conn.close()
            return (False, f"Registration failed: {str(e)}")
    
    def login(self, email, password):
        """
        Authenticate a user.
        
        Args:
            email: User's email address
            password: User's password
        
        Returns:
            (True, user_dict) if successful - dict contains {id, name, email}
            (False, error_message) if failed
        """
        if not email or not password:
            return (False, "Email and password are required")
        
        # Normalize email
        email = email.strip().lower()
        
        # Check rate limiting
        current_time = time.time()
        if email in self._login_attempts:
            failed_count, lockout_until = self._login_attempts[email]
            
            # Check if currently locked out
            if lockout_until > 0 and current_time < lockout_until:
                seconds_left = int(lockout_until - current_time)
                return (False, f"Too many failed attempts. Try again in {seconds_left} seconds")
        
        try:
            # Use persistent connection if available (for tests), otherwise create new one
            if self.conn:
                conn = self.conn
                cursor = conn.cursor()
            else:
                conn = sqlite3.connect(self.db_path)
                cursor = conn.cursor()
            
            cursor.execute("""
                SELECT id, name, email, salt, pw_hash
                FROM users
                WHERE email = ? COLLATE NOCASE
            """, (email,))
            
            row = cursor.fetchone()
            if not self.conn:
                conn.close()
            
            if not row:
                # User not found - still track failed attempt
                self._record_failed_attempt(email)
                return (False, "Invalid email or password")
            
            user_id, name, user_email, salt, stored_hash = row
            
            # Verify password
            computed_hash = self._hash_password(password, salt)
            
            if computed_hash != stored_hash:
                # Wrong password
                self._record_failed_attempt(email)
                return (False, "Invalid email or password")
            
            # Success - clear failed attempts
            if email in self._login_attempts:
                del self._login_attempts[email]
            
            user_dict = {
                "id": user_id,
                "name": name,
                "email": user_email
            }
            
            return (True, user_dict)
        
        except Exception as e:
            if not self.conn and 'conn' in locals():
                conn.close()
            return (False, f"Login failed: {str(e)}")
    
    def _record_failed_attempt(self, email):
        """
        Record a failed login attempt and apply lockout if necessary.
        
        Args:
            email: Email address that failed login
        """
        current_time = time.time()
        
        if email in self._login_attempts:
            failed_count, lockout_until = self._login_attempts[email]
            
            # If lockout expired, reset counter
            if lockout_until > 0 and current_time >= lockout_until:
                failed_count = 0
            
            failed_count += 1
            
            # Lock out after 5 failed attempts for 60 seconds
            if failed_count >= 5:
                lockout_until = current_time + 60
            else:
                lockout_until = 0
            
            self._login_attempts[email] = (failed_count, lockout_until)
        else:
            # First failed attempt
            self._login_attempts[email] = (1, 0)
    
    def close(self):
        """Close persistent database connection if open."""
        if self.conn:
            self.conn.close()
            self.conn = None
    
    def __enter__(self):
        """Context manager support."""
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager cleanup."""
        self.close()
        return False
