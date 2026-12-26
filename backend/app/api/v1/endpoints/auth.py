"""Authentication endpoints: register, login, guest access, current user, logout."""

from fastapi import APIRouter, HTTPException, Response, status

from app.api.dependencies import CurrentSessionDep, CurrentUserDep, DbSessionDep, SettingsDep
from app.core.logging import get_logger
from app.schemas.auth import AuthResponse, LoginRequest, RegisterRequest, UserResponse
from app.services import auth as auth_service
from app.services.auth import AuthResult

router = APIRouter(prefix="/auth", tags=["auth"])
logger = get_logger(__name__)


def _auth_response(result: AuthResult) -> AuthResponse:
    return AuthResponse(
        access_token=result.access_token,
        expires_in=result.expires_in,
        user=UserResponse.model_validate(result.user),
    )


@router.post(
    "/register",
    response_model=AuthResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create an account and sign in",
    responses={
        status.HTTP_409_CONFLICT: {"description": "The email address is already registered."}
    },
)
async def register(
    payload: RegisterRequest,
    db: DbSessionDep,
    settings: SettingsDep,
) -> AuthResponse:
    try:
        result = await auth_service.register_user(
            db,
            settings,
            email=str(payload.email),
            password=payload.password,
        )
    except auth_service.EmailAlreadyRegisteredError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        ) from exc

    logger.info("auth.registered", user_id=str(result.user.id))
    return _auth_response(result)


@router.post(
    "/login",
    response_model=AuthResponse,
    summary="Sign in with email and password",
    responses={status.HTTP_401_UNAUTHORIZED: {"description": "Invalid email or password."}},
)
async def login(
    payload: LoginRequest,
    db: DbSessionDep,
    settings: SettingsDep,
) -> AuthResponse:
    try:
        result = await auth_service.authenticate_user(
            db,
            settings,
            email=str(payload.email),
            password=payload.password,
        )
    except auth_service.InvalidCredentialsError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        ) from exc

    logger.info("auth.signed_in", user_id=str(result.user.id))
    return _auth_response(result)


@router.post(
    "/guest",
    response_model=AuthResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create an anonymous guest session",
)
async def guest_access(db: DbSessionDep, settings: SettingsDep) -> AuthResponse:
    result = await auth_service.create_guest_session(db, settings)
    logger.info("auth.guest_created", user_id=str(result.user.id))
    return _auth_response(result)


@router.get(
    "/me",
    response_model=UserResponse,
    summary="Get the currently authenticated account",
    responses={
        status.HTTP_401_UNAUTHORIZED: {"description": "Missing, expired, or revoked token."}
    },
)
async def read_current_user(current_user: CurrentUserDep) -> UserResponse:
    return UserResponse.model_validate(current_user)


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    summary="Revoke the current session",
    responses={status.HTTP_401_UNAUTHORIZED: {"description": "Not authenticated."}},
)
async def logout(session: CurrentSessionDep, db: DbSessionDep) -> Response:
    await auth_service.revoke_session(db, session)
    logger.info(
        "auth.signed_out",
        user_id=str(session.user_id),
        session_id=str(session.id),
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)
