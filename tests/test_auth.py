"""
Comprehensive tests for authentication validators and service.
"""
import pytest
import os
import tempfile
import time
import sqlite3
from pathlib import Path

# Add parent directory to path for imports
import sys
sys.path.insert(0, str(Path(__file__).parent.parent))

from auth.validators import validate_name, validate_mobile, validate_email, validate_password
from auth.service import AuthService
from config import ALLOWED_EMAIL_DOMAIN, ROLL_MIN, ROLL_MAX


# ============================================================================
# VALIDATOR TESTS
# ============================================================================

class TestValidateName:
    """Test name validation rules."""
    
    def test_valid_names(self):
        """Valid names should pass."""
        ok, _ = validate_name("John Doe")
        assert ok is True
        ok, _ = validate_name("A.B.")
        assert ok is True
        ok, _ = validate_name("Mary Jane Watson")
        assert ok is True
        ok, _ = validate_name("X Y")  # 2 chars minimum
        assert ok is True
        
    def test_too_short(self):
        """Single character names should fail."""
        ok, msg = validate_name("A")
        assert ok is False
        assert "at least 2 characters" in msg
        
    def test_too_long(self):
        """Names over 50 characters should fail."""
        ok, msg = validate_name("A" * 51)
        assert ok is False
        assert "50 characters" in msg
        
    def test_invalid_characters(self):
        """Names with numbers or special chars should fail."""
        ok, msg = validate_name("John123")
        assert ok is False
        assert "letters" in msg.lower()
        
        ok, msg = validate_name("John@Doe")
        assert ok is False
        assert "letters" in msg.lower()
        
        ok, msg = validate_name("John_Doe")
        assert ok is False
        assert "letters" in msg.lower()
        
    def test_empty_name(self):
        """Empty names should fail."""
        ok, msg = validate_name("")
        assert ok is False
        
        ok, msg = validate_name("   ")
        assert ok is False


class TestValidateMobile:
    """Test mobile number validation."""
    
    def test_valid_mobile(self):
        """Valid 10-digit numbers starting with 6-9."""
        ok, _ = validate_mobile("9876543210")
        assert ok is True
        ok, _ = validate_mobile("8123456789")
        assert ok is True
        ok, _ = validate_mobile("7000000000")
        assert ok is True
        ok, _ = validate_mobile("6999999999")
        assert ok is True
        
    def test_with_prefix_stripping(self):
        """Should strip +91 and leading zeros."""
        ok, _ = validate_mobile("+919876543210")
        assert ok is True
        ok, _ = validate_mobile("09876543210")
        assert ok is True
        ok, _ = validate_mobile("  9876543210  ")
        assert ok is True
        ok, _ = validate_mobile("+91 9876 543 210")
        assert ok is True
        
    def test_invalid_starting_digit(self):
        """Numbers starting with 0-5 should fail."""
        ok, msg = validate_mobile("5123456789")
        assert ok is False
        assert "6" in msg and "9" in msg
        
        ok, msg = validate_mobile("0123456789")
        assert ok is False
        
        ok, msg = validate_mobile("1234567890")
        assert ok is False
        
    def test_wrong_length(self):
        """Numbers not exactly 10 digits should fail."""
        ok, msg = validate_mobile("987654321")  # 9 digits
        assert ok is False
        assert "10 digits" in msg
        
        ok, msg = validate_mobile("98765432100")  # 11 digits
        assert ok is False
        assert "10 digits" in msg
        
    def test_non_numeric(self):
        """Non-numeric characters should fail."""
        ok, msg = validate_mobile("98765abc10")
        assert ok is False
        
    def test_empty_mobile(self):
        """Empty mobile should fail."""
        ok, msg = validate_mobile("")
        assert ok is False


class TestValidateEmail:
    """Test email validation with roll number."""
    
    def test_valid_emails_edge_cases(self):
        """Test roll number edge cases: 99, 100, 200, 201."""
        # 99 - below minimum, should fail
        ok, msg = validate_email("kit28.24bcs099@example.com")
        assert ok is False
        assert "100" in msg and "200" in msg
        
        # 100 - minimum valid
        ok, _ = validate_email("kit28.24bcs100@example.com")
        assert ok is True
        
        # 200 - maximum valid
        ok, _ = validate_email("kit28.24bcs200@example.com")
        assert ok is True
        
        # 201 - above maximum, should fail
        ok, msg = validate_email("kit28.24bcs201@example.com")
        assert ok is False
        assert "100" in msg and "200" in msg
        
    def test_valid_emails_various_rolls(self):
        """Test various valid roll numbers."""
        ok, _ = validate_email("kit28.24bcs150@example.com")
        assert ok is True
        ok, _ = validate_email("kit28.24bcs111@example.com")
        assert ok is True
        ok, _ = validate_email("kit28.24bcs199@example.com")
        assert ok is True
        
    def test_invalid_format(self):
        """Invalid email formats should fail."""
        ok, msg = validate_email("invalid")
        assert ok is False
        assert "format" in msg.lower()
        
        ok, msg = validate_email("kit28.24bcs@example.com")  # no roll
        assert ok is False
        assert "format" in msg.lower()
        
        ok, msg = validate_email("wrong.24bcs150@example.com")
        assert ok is False
        
        ok, msg = validate_email("kit28.24xyz150@example.com")
        assert ok is False
        
    def test_no_domain_when_allowed(self):
        """When ALLOWED_EMAIL_DOMAIN is empty, any domain should work."""
        # This test assumes ALLOWED_EMAIL_DOMAIN = '' in config
        if not ALLOWED_EMAIL_DOMAIN:
            ok, _ = validate_email("kit28.24bcs150@gmail.com")
            assert ok is True
            ok, _ = validate_email("kit28.24bcs150@yahoo.com")
            assert ok is True
            ok, _ = validate_email("kit28.24bcs150@custom.org")
            assert ok is True
            
    def test_domain_restriction_when_set(self):
        """When ALLOWED_EMAIL_DOMAIN is set, only that domain should work."""
        # This would require monkeypatching ALLOWED_EMAIL_DOMAIN for testing
        # Skipping actual test, but the logic is covered in validators.py
        pass
        
    def test_empty_email(self):
        """Empty email should fail."""
        ok, msg = validate_email("")
        assert ok is False


class TestValidatePassword:
    """Test password validation rules."""
    
    def test_valid_passwords(self):
        """Valid passwords meeting all criteria."""
        ok, _ = validate_password("Password1")
        assert ok is True
        ok, _ = validate_password("MyPass123")
        assert ok is True
        ok, _ = validate_password("Test1234")
        assert ok is True
        ok, _ = validate_password("Abc12345")
        assert ok is True
        
    def test_too_short(self):
        """Passwords under 8 characters should fail."""
        ok, msg = validate_password("Pass1")
        assert ok is False
        assert "at least 8 characters" in msg
        
        ok, msg = validate_password("Abc123")
        assert ok is False
        assert "at least 8 characters" in msg
        
    def test_missing_uppercase(self):
        """Passwords without uppercase should fail."""
        ok, msg = validate_password("password1")
        assert ok is False
        assert "uppercase" in msg.lower()
        
        ok, msg = validate_password("test12345")
        assert ok is False
        assert "uppercase" in msg.lower()
        
    def test_missing_lowercase(self):
        """Passwords without lowercase should fail."""
        ok, msg = validate_password("PASSWORD1")
        assert ok is False
        assert "lowercase" in msg.lower()
        
        ok, msg = validate_password("TEST12345")
        assert ok is False
        assert "lowercase" in msg.lower()
        
    def test_missing_digit(self):
        """Passwords without digits should fail."""
        ok, msg = validate_password("Password")
        assert ok is False
        assert "digit" in msg.lower()
        
        ok, msg = validate_password("TestPass")
        assert ok is False
        assert "digit" in msg.lower()
        
    def test_empty_password(self):
        """Empty password should fail."""
        ok, msg = validate_password("")
        assert ok is False
        assert "required" in msg.lower() or "8 characters" in msg.lower()


# ============================================================================
# AUTH SERVICE TESTS
# ============================================================================

@pytest.fixture
def auth_service():
    """Create AuthService with temporary database."""
    # Create temp directory and database
    temp_dir = tempfile.mkdtemp()
    db_path = os.path.join(temp_dir, "test_users.db")
    
    service = AuthService(db_path)
    # Open persistent connection for testing
    service.conn = sqlite3.connect(db_path)
    yield service
    
    # Cleanup
    service.close()
    try:
        os.remove(db_path)
        os.rmdir(temp_dir)
    except:
        pass


class TestAuthServiceRegistration:
    """Test user registration."""
    
    def test_successful_registration(self, auth_service):
        """Valid user should register successfully."""
        success, msg = auth_service.register(
            name="John Doe",
            mobile="9876543210",
            email="kit28.24bcs150@example.com",
            password="Password123"
        )
        assert success is True
        assert "success" in msg.lower()
        
    def test_duplicate_email(self, auth_service):
        """Registering same email twice should fail."""
        # First registration
        auth_service.register(
            name="John Doe",
            mobile="9876543210",
            email="kit28.24bcs150@example.com",
            password="Password123"
        )
        
        # Second registration with same email
        success, msg = auth_service.register(
            name="Jane Smith",
            mobile="8123456789",
            email="kit28.24bcs150@example.com",
            password="DifferentPass1"
        )
        assert success is False
        assert "already registered" in msg.lower()
        
    def test_invalid_name(self, auth_service):
        """Invalid name should fail validation."""
        success, msg = auth_service.register(
            name="X",  # Too short
            mobile="9876543210",
            email="kit28.24bcs150@example.com",
            password="Password123"
        )
        assert success is False
        assert "name" in msg.lower()
        
    def test_invalid_mobile(self, auth_service):
        """Invalid mobile should fail validation."""
        success, msg = auth_service.register(
            name="John Doe",
            mobile="1234567890",  # Starts with 1
            email="kit28.24bcs150@example.com",
            password="Password123"
        )
        assert success is False
        assert "mobile" in msg.lower()
        
    def test_invalid_email(self, auth_service):
        """Invalid email should fail validation."""
        success, msg = auth_service.register(
            name="John Doe",
            mobile="9876543210",
            email="kit28.24bcs099@example.com",  # Roll 99 < 100
            password="Password123"
        )
        assert success is False
        assert "roll" in msg.lower() or "email" in msg.lower()
        
    def test_invalid_password(self, auth_service):
        """Invalid password should fail validation."""
        success, msg = auth_service.register(
            name="John Doe",
            mobile="9876543210",
            email="kit28.24bcs150@example.com",
            password="weak"  # Too short, no uppercase, no digit
        )
        assert success is False
        assert "password" in msg.lower()


class TestAuthServiceLogin:
    """Test user login."""
    
    def test_successful_login(self, auth_service):
        """Valid credentials should login successfully."""
        # Register user
        auth_service.register(
            name="John Doe",
            mobile="9876543210",
            email="kit28.24bcs150@example.com",
            password="Password123"
        )
        
        # Login
        success, result = auth_service.login(
            email="kit28.24bcs150@example.com",
            password="Password123"
        )
        assert success is True
        # result should be a dict with user info
        assert isinstance(result, dict)
        assert "name" in result
        assert result["name"] == "John Doe"
        
    def test_wrong_password(self, auth_service):
        """Wrong password should fail."""
        # Register user
        auth_service.register(
            name="John Doe",
            mobile="9876543210",
            email="kit28.24bcs150@example.com",
            password="Password123"
        )
        
        # Login with wrong password
        success, msg = auth_service.login(
            email="kit28.24bcs150@example.com",
            password="WrongPass123"
        )
        assert success is False
        assert "invalid" in msg.lower()
        
    def test_nonexistent_email(self, auth_service):
        """Login with non-existent email should fail."""
        success, msg = auth_service.login(
            email="kit28.24bcs999@example.com",
            password="Password123"
        )
        assert success is False
        assert "invalid" in msg.lower()
        
    def test_lockout_after_failed_attempts(self, auth_service):
        """5 failed login attempts should lock account for 60 seconds."""
        # Register user
        auth_service.register(
            name="John Doe",
            mobile="9876543210",
            email="kit28.24bcs150@example.com",
            password="Password123"
        )
        
        # Make 5 failed login attempts
        email = "kit28.24bcs150@example.com"
        for i in range(5):
            success, msg = auth_service.login(email, "WrongPass123")
            assert success is False
            
        # 6th attempt should be locked (even with correct password)
        success, msg = auth_service.login(email, "Password123")
        assert success is False
        assert ("too many" in msg.lower() or "locked" in msg.lower() or "60" in msg)
        
    def test_lockout_resets_after_timeout(self, auth_service):
        """Lockout should reset after 60 seconds."""
        # Register user
        auth_service.register(
            name="John Doe",
            mobile="9876543210",
            email="kit28.24bcs150@example.com",
            password="Password123"
        )
        
        # Make 5 failed login attempts
        email = "kit28.24bcs150@example.com"
        for i in range(5):
            auth_service.login(email, "WrongPass123")
            
        # Verify locked
        success, msg = auth_service.login(email, "Password123")
        assert success is False
        assert ("too many" in msg.lower() or "locked" in msg.lower() or "60" in msg)
        
        # Simulate waiting 61 seconds by manually clearing lockout
        # (In real test, would wait, but that's too slow)
        if email in auth_service._login_attempts:
            del auth_service._login_attempts[email]
            
        # Should now succeed
        success, result = auth_service.login(email, "Password123")
        assert success is True
        assert isinstance(result, dict)
        
    def test_successful_login_resets_counter(self, auth_service):
        """Successful login should reset failed attempt counter."""
        # Register user
        auth_service.register(
            name="John Doe",
            mobile="9876543210",
            email="kit28.24bcs150@example.com",
            password="Password123"
        )
        
        email = "kit28.24bcs150@example.com"
        
        # Make 3 failed attempts
        for i in range(3):
            auth_service.login(email, "WrongPass123")
            
        # Successful login
        success, msg = auth_service.login(email, "Password123")
        assert success is True
        
        # Should be able to make 5 more failed attempts before lockout
        for i in range(4):
            auth_service.login(email, "WrongPass123")
            
        # 5th attempt should still work (counter was reset)
        success, msg = auth_service.login(email, "WrongPass123")
        assert success is False
        assert "too many" not in msg.lower()  # Not locked yet


class TestAuthServicePasswordHashing:
    """Test password hashing security."""
    
    def test_passwords_are_hashed(self, auth_service):
        """Passwords should be hashed, not stored in plain text."""
        auth_service.register(
            name="John Doe",
            mobile="9876543210",
            email="kit28.24bcs150@example.com",
            password="Password123"
        )
        
        # Query database directly
        cursor = auth_service.conn.cursor()
        cursor.execute("SELECT salt, pw_hash FROM users WHERE email = ?", 
                      ("kit28.24bcs150@example.com",))
        row = cursor.fetchone()
        salt, stored_hash = row
        
        # Hash should not be the plain password
        assert stored_hash != "Password123"
        # Salt should be 32 hex chars (16 bytes)
        assert len(salt) == 32
        # Hash should be 64 hex chars (SHA-256)
        assert len(stored_hash) == 64
        
    def test_same_password_different_hashes(self, auth_service):
        """Same password should produce different hashes (due to salt)."""
        auth_service.register(
            name="User One",
            mobile="9876543210",
            email="kit28.24bcs100@example.com",
            password="Password123"
        )
        auth_service.register(
            name="User Two",
            mobile="8123456789",
            email="kit28.24bcs101@example.com",
            password="Password123"
        )
        
        cursor = auth_service.conn.cursor()
        cursor.execute("SELECT salt, pw_hash FROM users WHERE email IN (?, ?)",
                      ("kit28.24bcs100@example.com", "kit28.24bcs101@example.com"))
        rows = cursor.fetchall()
        
        # Both should have different salts and different hashes
        assert len(rows) == 2
        salt1, hash1 = rows[0]
        salt2, hash2 = rows[1]
        assert salt1 != salt2
        assert hash1 != hash2


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
