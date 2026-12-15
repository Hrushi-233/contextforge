"""Authentication endpoints: register / login / logout / me."""
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import settings
from app.core.database import get_db
from app.core.security import create_access_token, hash_password, verify_password
from app.models.auth import User
from app.schemas.auth import LoginRequest, RegisterRequest, UserOut
from app.schemas.common import OkResponse, TokenResponse
from app.services.audit import record_audit
from app.services.ratelimit import rate_limit

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, request: Request, db: Session = Depends(get_db)):
    rate_limit(request, bucket="register")
    email = payload.email.lower().strip()
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")
    user = User(
        email=email,
        hashed_password=hash_password(payload.password),
        full_name=payload.full_name.strip(),
    )
    db.add(user)
    db.flush()
    record_audit(
        db,
        action="user.register",
        user_id=user.id,
        resource_type="user",
        resource_id=str(user.id),
        ip_address=request.client.host if request.client else "",
    )
    db.commit()
    db.refresh(user)
    return user


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    rate_limit(request, bucket="login")
    user = db.query(User).filter(User.email == payload.email.lower().strip()).first()
    if user is None or not verify_password(payload.password, user.hashed_password):
        record_audit(
            db,
            action="user.login_failed",
            details={"email": payload.email.lower().strip()},
            ip_address=request.client.host if request.client else "",
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password"
        )
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account disabled")
    token = create_access_token(str(user.id))
    record_audit(
        db,
        action="user.login",
        user_id=user.id,
        resource_type="user",
        resource_id=str(user.id),
        ip_address=request.client.host if request.client else "",
    )
    db.commit()
    return TokenResponse(
        access_token=token,
        expires_in=settings.contextforge_access_token_expire_minutes * 60,
    )


@router.post("/logout", response_model=OkResponse)
def logout(user: User = Depends(get_current_user)):
    """JWT is stateless: the client discards the token.

    Token expiry is enforced server-side (CONTEXTFORGE_ACCESS_TOKEN_EXPIRE_MINUTES).
    """
    return OkResponse(message="Token discarded client-side; server-side expiry applies")


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user
