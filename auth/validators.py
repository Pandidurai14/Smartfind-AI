"""
Pure validation functions for authentication.
All functions return (ok: bool, message_or_cleaned_value: str).
"""
import re
from config import ALLOWED_EMAIL_DOMAIN, ROLL_MIN, ROLL_MAX


def validate_name(name):
    """
    Validate name: 2-50 chars, letters, spaces and dots only.
    
    Returns:
        (True, cleaned_name) if valid
        (False, error_message) if invalid
    """
    if not name:
        return (False, "Name is required")
    
    name = name.strip()
    
    if len(name) < 2:
        return (False, "Name must be at least 2 characters")
    
    if len(name) > 50:
        return (False, "Name must not exceed 50 characters")
    
    # Only letters, spaces, and dots allowed
    if not re.match(r'^[A-Za-z\s.]+$', name):
        return (False, "Name can only contain letters, spaces, and dots")
    
    return (True, name)


def validate_mobile(mobile):
    """
    Validate mobile: strip spaces and leading +91 or 0, then must match ^[6-9]\\d{9}$.
    
    Returns:
        (True, cleaned_mobile) if valid
        (False, error_message) if invalid
    """
    if not mobile:
        return (False, "Mobile number is required")
    
    # Strip all spaces
    mobile = mobile.replace(" ", "").replace("-", "")
    
    # Remove leading +91 or 0
    if mobile.startswith("+91"):
        mobile = mobile[3:]
    elif mobile.startswith("0"):
        mobile = mobile[1:]
    
    # Must match Indian mobile pattern: starts with 6-9, followed by 9 digits
    if not re.match(r'^[6-9]\d{9}$', mobile):
        return (False, "Mobile number must be 10 digits starting with 6-9")
    
    return (True, mobile)


def validate_email(email):
    """
    Validate email: lowercase and trim. Local part must match ^kit28\\.24bcs(\\d{3})$
    and the number must be between ROLL_MIN and ROLL_MAX inclusive.
    If ALLOWED_EMAIL_DOMAIN is not empty, the domain must match it.
    
    Returns:
        (True, cleaned_email) if valid
        (False, error_message) if invalid
    """
    if not email:
        return (False, "Email is required")
    
    # Lowercase and trim
    email = email.strip().lower()
    
    # Split into local and domain parts
    if "@" not in email:
        return (False, "Invalid email format")
    
    parts = email.split("@")
    if len(parts) != 2:
        return (False, "Invalid email format")
    
    local, domain = parts
    
    # Validate local part: kit28.24bcs<number>
    match = re.match(r'^kit28\.24bcs(\d{3})$', local)
    if not match:
        return (False, "Email must be in format kit28.24bcs<roll>@domain (e.g., kit28.24bcs100@kiit.ac.in)")
    
    # Extract and validate roll number
    roll_num = int(match.group(1))
    if roll_num < ROLL_MIN or roll_num > ROLL_MAX:
        return (False, f"Roll number must be between {ROLL_MIN} and {ROLL_MAX}")
    
    # Validate domain if required
    if ALLOWED_EMAIL_DOMAIN and domain != ALLOWED_EMAIL_DOMAIN:
        return (False, f"Email domain must be {ALLOWED_EMAIL_DOMAIN}")
    
    return (True, email)


def validate_password(password):
    """
    Validate password: min 8 chars, at least one upper, one lower, one digit.
    
    Returns:
        (True, password) if valid
        (False, error_message) if invalid
    """
    if not password:
        return (False, "Password is required")
    
    if len(password) < 8:
        return (False, "Password must be at least 8 characters")
    
    if not re.search(r'[A-Z]', password):
        return (False, "Password must contain at least one uppercase letter")
    
    if not re.search(r'[a-z]', password):
        return (False, "Password must contain at least one lowercase letter")
    
    if not re.search(r'\d', password):
        return (False, "Password must contain at least one digit")
    
    return (True, password)
