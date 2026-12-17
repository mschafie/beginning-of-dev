import json
import secrets
from pathlib import Path
from typing import Optional, Dict, Any
from datetime import datetime, timedelta

from fastapi import Depends, HTTPException, status, Request
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from passlib.context import CryptContext

# Password hashing context
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# HTTP Basic Auth security
security = HTTPBasic()

# Path to data files
ADMINS_FILE = Path("data/admins.json")
USERS_FILE = Path("data/users.json")
SESSIONS_FILE = Path("data/sessions.json")

def hash_password(password: str) -> str:
    """Hash a password using bcrypt."""
    return pwd_context.hash(password)

def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a password against its hash."""
    return pwd_context.verify(plain_password, hashed_password)

# ============= ADMIN FUNCTIONS =============

def load_admins() -> dict:
    """Load admins from JSON file."""
    if not ADMINS_FILE.exists():
        return {}
    
    with open(ADMINS_FILE, "r") as f:
        return json.load(f)

def save_admins(admins: dict) -> None:
    """Save admins to JSON file."""
    ADMINS_FILE.parent.mkdir(exist_ok=True)
    with open(ADMINS_FILE, "w") as f:
        json.dump(admins, f, indent=2)

def get_admin(username: str) -> Optional[dict]:
    """Get admin by username."""
    admins = load_admins()
    return admins.get(username)

def verify_admin(credentials: HTTPBasicCredentials = Depends(security)) -> str:
    """
    Verify admin credentials using HTTP Basic Auth.
    """
    admin = get_admin(credentials.username)

    if admin is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials",
            headers={"WWW-Authenticate": "Basic"},
        )

    # Verify password
    if not verify_password(credentials.password, admin["password_hash"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials",
            headers={"WWW-Authenticate": "Basic"},
        )

    return credentials.username

def create_admin(username: str, password: str) -> dict:
    """Create a new admin user."""
    admins = load_admins()

    if username in admins:
        raise ValueError(f"Admin '{username}' already exists")

    admin = {
        "username": username,
        "password_hash": hash_password(password),
        "created_at": datetime.now().isoformat()
    }

    admins[username] = admin
    save_admins(admins)

    return {"username": username}

def delete_admin(username: str) -> bool:
    """Delete an admin user. """
    admins = load_admins()

    if username not in admins:
        return False

    del admins[username]
    save_admins(admins)

    return True

def verify_admin_cookie(admin_auth: str) -> Optional[tuple[str, str]]:
    """Verify admin from cookie value. Returns (username, password) if valid."""
    if not admin_auth:
        return None
    
    try:
        import base64
        decoded = base64.b64decode(admin_auth).decode()
        username, password = decoded.split(":", 1)
        admin = get_admin(username)
        if admin and verify_password(password, admin["password_hash"]):
            return (username, password)
    except:
        return None
    return None

def create_admin_auth_token(username: str, password: str) -> str:
    """Create an auth token for cookie storage."""
    import base64
    credentials = f"{username}:{password}"
    return base64.b64encode(credentials.encode()).decode()

# ============= USER FUNCTIONS (UPDATED) =============

def load_users() -> Dict[str, Dict[str, Any]]:
    """Load users from JSON file."""
    if not USERS_FILE.exists():
        return {}
    
    try:
        with open(USERS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, FileNotFoundError):
        return {}

def save_users(users: Dict[str, Dict[str, Any]]) -> None:
    """Save users to JSON file."""
    USERS_FILE.parent.mkdir(exist_ok=True)
    with open(USERS_FILE, "w", encoding="utf-8") as f:
        json.dump(users, f, indent=2, ensure_ascii=False)

def create_user(email: str, password: str, first_name: str = "", last_name: str = "") -> Dict[str, Any]:
    """Create a new user account with extended information."""
    users = load_users()
    
    if email in users:
        raise ValueError(f"User '{email}' already exists")
    
    # Validate password length
    if len(password) < 6:
        raise ValueError("Password must be at least 6 characters")
    
    user = {
        "email": email,
        "password_hash": hash_password(password),
        "first_name": first_name.strip(),
        "last_name": last_name.strip(),
        "created_at": datetime.now().isoformat(),
        "last_login": None,
        "order_history": [],
        "wishlist": [],
        "addresses": [],
        "preferences": {
            "newsletter": False,
            "marketing_emails": False
        }
    }
    
    users[email] = user
    save_users(users)
    
    return user

def get_user(email: str) -> Optional[Dict[str, Any]]:
    """Get user by email with full user data."""
    users = load_users()
    user = users.get(email)
    
    if user:
        # Ensure all fields exist for backward compatibility
        defaults = {
            "first_name": "",
            "last_name": "",
            "last_login": None,
            "wishlist": [],
            "addresses": [],
            "preferences": {
                "newsletter": False,
                "marketing_emails": False
            }
        }
        
        for key, value in defaults.items():
            if key not in user:
                user[key] = value
        
        # Update last login when user is retrieved
        user["last_login"] = datetime.now().isoformat()
        users[email] = user
        save_users(users)
    
    return user

def verify_user(email: str, password: str) -> bool:
    """Verify user."""
    user = get_user(email)
    if user and verify_password(password, user["password_hash"]):
        return True
    return False

def update_user_profile(email: str, **updates) -> Optional[Dict[str, Any]]:
    """Update user profile information."""
    users = load_users()
    
    if email not in users:
        return None
    
    user = users[email]
    
    # Only update allowed fields
    allowed_fields = ["first_name", "last_name", "preferences", "last_login"]
    for field, value in updates.items():
        if field in allowed_fields:
            if field == "preferences":
                user["preferences"] = {**user.get("preferences", {}), **value}
            else:
                user[field] = value
    
    users[email] = user
    save_users(users)
    
    return user

def delete_user(email: str) -> bool:
    """Delete a user from the users database."""
    users = load_users()
    
    if email not in users:
        return False
    
    del users[email]
    save_users(users)
    return True

def add_to_user_wishlist(email: str, product_id: str) -> Optional[Dict[str, Any]]:
    """Add product to user's wishlist."""
    users = load_users()
    
    if email not in users:
        return None
    
    user = users[email]
    if "wishlist" not in user:
        user["wishlist"] = []
    
    if product_id not in user["wishlist"]:
        user["wishlist"].append(product_id)
    
    users[email] = user
    save_users(users)
    
    return user

def remove_from_user_wishlist(email: str, product_id: str) -> Optional[Dict[str, Any]]:
    """Remove product from user's wishlist."""
    users = load_users()
    
    if email not in users:
        return None
    
    user = users[email]
    if "wishlist" in user and product_id in user["wishlist"]:
        user["wishlist"].remove(product_id)
    
    users[email] = user
    save_users(users)
    
    return user

def add_user_address(email: str, address: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Add address to user's address book."""
    users = load_users()
    
    if email not in users:
        return None
    
    user = users[email]
    if "addresses" not in user:
        user["addresses"] = []
    
    # Generate address ID
    address_id = f"addr_{secrets.token_hex(8)}"
    address["id"] = address_id
    address["created_at"] = datetime.now().isoformat()
    address["is_default"] = len(user["addresses"]) == 0  # First address is default
    
    user["addresses"].append(address)
    
    users[email] = user
    save_users(users)
    
    return user

def update_user_preferences(email: str, preferences: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Update user preferences."""
    users = load_users()
    
    if email not in users:
        return None
    
    user = users[email]
    if "preferences" not in user:
        user["preferences"] = {}
    
    user["preferences"].update(preferences)
    
    users[email] = user
    save_users(users)
    
    return user

# ============= SESSION MANAGEMENT =============

def load_sessions() -> Dict[str, Dict[str, Any]]:
    """Load sessions from JSON file."""
    if not SESSIONS_FILE.exists():
        return {}
    
    try:
        with open(SESSIONS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, FileNotFoundError):
        return {}

def save_sessions(sessions: Dict[str, Dict[str, Any]]) -> None:
    """Save sessions to JSON file."""
    SESSIONS_FILE.parent.mkdir(exist_ok=True)
    with open(SESSIONS_FILE, "w", encoding="utf-8") as f:
        json.dump(sessions, f, indent=2, ensure_ascii=False)

def create_user_auth_token(email: str, password: str) -> str:
    """Create a secure auth token with user metadata."""
    # Verify credentials first
    user = get_user(email)
    if not user or not verify_password(password, user["password_hash"]):
        return ""
    
    # Generate a secure session token
    session_token = secrets.token_hex(32)
    
    # Store session server-side
    sessions = load_sessions()
    sessions[session_token] = {
        "email": email,
        "created_at": datetime.now().isoformat(),
        "expires_at": (datetime.now() + timedelta(days=30)).isoformat()
    }
    save_sessions(sessions)
    
    # Create user data for cookie (no password!)
    user_data = {
        "email": email,
        "name": f"{user.get('first_name', '')} {user.get('last_name', '')}".strip() or email.split('@')[0],
        "member_since": user.get("created_at", "")[:10] if user.get("created_at") else datetime.now().strftime("%Y-%m-%d"),
        "session_token": session_token
    }
    
    return json.dumps(user_data)

def verify_user_cookie(user_auth: str) -> Optional[str]:
    """Verify user from cookie value. Returns email if valid."""
    if not user_auth:
        return None
    
    try:
        # Parse the JSON user data
        user_data = json.loads(user_auth)
        
        email = user_data.get("email")
        session_token = user_data.get("session_token")
        
        if not email or not session_token:
            return None
        
        # Verify session token exists and is valid
        sessions = load_sessions()
        session = sessions.get(session_token)
        
        if not session:
            return None
        
        # Check if session belongs to this email
        if session.get("email") != email:
            return None
        
        # Check if session has expired
        expires_at = session.get("expires_at")
        if expires_at:
            expiry_date = datetime.fromisoformat(expires_at)
            if datetime.now() > expiry_date:
                # Remove expired session
                del sessions[session_token]
                save_sessions(sessions)
                return None
        
        return email
    except (json.JSONDecodeError, KeyError, ValueError):
        return None

def invalidate_user_session(user_auth: str) -> bool:
    """Invalidate a user session (for logout)."""
    if not user_auth:
        return False
    
    try:
        user_data = json.loads(user_auth)
        session_token = user_data.get("session_token")
        
        if session_token:
            sessions = load_sessions()
            if session_token in sessions:
                del sessions[session_token]
                save_sessions(sessions)
                return True
    except:
        pass
    
    return False

def cleanup_expired_sessions() -> int:
    """Remove expired sessions. Returns count of removed sessions."""
    sessions = load_sessions()
    now = datetime.now()
    expired = []
    
    for token, session in sessions.items():
        expires_at = session.get("expires_at")
        if expires_at:
            try:
                if now > datetime.fromisoformat(expires_at):
                    expired.append(token)
            except:
                expired.append(token)
    
    for token in expired:
        del sessions[token]
    
    if expired:
        save_sessions(sessions)
    
    return len(expired)

def get_user_data_from_cookie(user_auth: str) -> Optional[Dict[str, Any]]:
    """Extract user data from cookie for frontend use."""
    if not user_auth:
        return None
    
    try:
        user_data = json.loads(user_auth)
        # Return only safe fields for frontend
        return {
            "email": user_data.get("email"),
            "name": user_data.get("name"),
            "member_since": user_data.get("member_since")
        }
    except:
        return None

def get_user_stats(email: str) -> Dict[str, Any]:
    """Get user statistics."""
    user = get_user(email)
    if not user:
        return {}
    
    # Load purchases for order count
    purchases = []
    try:
        from main import load_purchases
        purchases = load_purchases()
    except:
        pass
    
    user_orders = [p for p in purchases if isinstance(p, dict) and p.get("customer_id") == email]
    
    return {
        "total_orders": len(user_orders),
        "wishlist_count": len(user.get("wishlist", [])),
        "member_since": user.get("created_at", "")[:10] if user.get("created_at") else "Recently",
        "last_login": user.get("last_login", ""),
        "address_count": len(user.get("addresses", []))
    }

# ============= MIGRATION HELPER =============

def migrate_existing_users():
    """Migrate existing users to include new fields."""
    users = load_users()
    
    migrated = False
    for email, user in users.items():
        # Add missing fields
        if "first_name" not in user:
            user["first_name"] = ""
            migrated = True
        
        if "last_name" not in user:
            user["last_name"] = ""
            migrated = True
        
        if "last_login" not in user:
            user["last_login"] = None
            migrated = True
        
        if "wishlist" not in user:
            user["wishlist"] = []
            migrated = True
        
        if "addresses" not in user:
            user["addresses"] = []
            migrated = True
        
        if "preferences" not in user:
            user["preferences"] = {
                "newsletter": False,
                "marketing_emails": False
            }
            migrated = True
    
    if migrated:
        save_users(users)
        print(f"✓ Migrated {len(users)} users to new schema")
    
    return migrated

# ============= STARTUP MIGRATION =============

def initialize_auth_system():
    """Initialize auth system on startup."""
    # Ensure data directory exists
    Path("data").mkdir(exist_ok=True)
    
    # Migrate existing users
    migrate_existing_users()
    
    # Cleanup expired sessions
    try:
        expired_count = cleanup_expired_sessions()
        if expired_count > 0:
            print(f"✓ Cleaned up {expired_count} expired sessions")
    except Exception as e:
        print(f"✗ Error cleaning up sessions: {e}")
    
# Run initialization
initialize_auth_system()