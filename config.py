"""
Configuration settings Loads from environment variables (.env file) for security.
"""

import os
from pathlib import Path

# Try to load from .env file
try:
    from dotenv import load_dotenv
    env_path = Path(__file__).parent / ".env"
    load_dotenv(env_path)
except ImportError:
    print("⚠️  python-dotenv not installed. Using environment variables directly.")

# =============================================================================
# STRIPE CONFIGURATION (Sandbox/Test Mode)
# =============================================================================
STRIPE_PUBLISHABLE_KEY = os.getenv(
    "STRIPE_PUBLISHABLE_KEY", 
    " "
)
STRIPE_SECRET_KEY = os.getenv(
    "STRIPE_SECRET_KEY", 
    " "
)

# =============================================================================
# MAILTRAP CONFIGURATION (Sandbox/Test Mode)
# =============================================================================
MAIL_HOST = os.getenv("MAIL_HOST", "sandbox.smtp.mailtrap.io")
MAIL_PORT = int(os.getenv("MAIL_PORT", "2525"))
MAIL_USERNAME = os.getenv("MAIL_USERNAME", " ")
MAIL_PASSWORD = os.getenv("MAIL_PASSWORD", " ")
MAIL_FROM = os.getenv("MAIL_FROM", " ")
MAIL_FROM_NAME = os.getenv("MAIL_FROM_NAME", "Huckberry Store")

# Aliases for backward compatibility
MAILTRAP_HOST = MAIL_HOST
MAILTRAP_PORT = MAIL_PORT
MAILTRAP_USERNAME = MAIL_USERNAME
MAILTRAP_PASSWORD = MAIL_PASSWORD
MAILTRAP_SENDER_EMAIL = MAIL_FROM
MAILTRAP_SENDER_NAME = MAIL_FROM_NAME

# =============================================================================
# APPLICATION SETTINGS
# =============================================================================
APP_NAME = os.getenv("APP_NAME", "Huckberry")
APP_URL = os.getenv("APP_URL", "http://127.0.0.1:8000")
CURRENCY = os.getenv("CURRENCY", "usd")

# =============================================================================
# VALIDATION
# =============================================================================
def validate_config():
    """Validate that required configuration is present"""
    errors = []
    
    if not STRIPE_SECRET_KEY or STRIPE_SECRET_KEY == "":
        errors.append("STRIPE_SECRET_KEY is not set")
    if not STRIPE_PUBLISHABLE_KEY or STRIPE_PUBLISHABLE_KEY == "":
        errors.append("STRIPE_PUBLISHABLE_KEY is not set")
    if not MAIL_USERNAME or MAIL_USERNAME == "":
        errors.append("MAIL_USERNAME is not set")
    if not MAIL_PASSWORD or MAIL_PASSWORD == "":
        errors.append("MAIL_PASSWORD is not set")
    
    if errors:
        print("⚠️  Configuration warnings:")
        for error in errors:
            print(f"   - {error}")
        return False
    
    print("✓ Configuration loaded successfully")
    print(f"  - Stripe: Configured (test mode)")
    print(f"  - Mailtrap: {MAIL_HOST}:{MAIL_PORT}")
    return True

# Run validation on import
validate_config()