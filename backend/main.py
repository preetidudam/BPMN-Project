import os
import re
from typing import List, Optional
from contextlib import asynccontextmanager
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

from fastapi import FastAPI, HTTPException, status, UploadFile, File, Depends
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session

from database import init_db, get_db, User, Project
from auth import hash_password, verify_password, create_access_token, get_current_user
from models import (
    ProcessExtractRequest, 
    BPMNModelResponse, 
    BPMNGenerateResponse, 
    ValidationResult,
    ValidateXmlRequest,
    ValidateXmlResponse,
    UserSignupRequest,
    UserLoginRequest,
    UserResponse,
    AuthTokenResponse,
    ProjectCreateRequest,
    ProjectUpdateRequest,
    ProjectSummaryResponse,
    ProjectDetailResponse,
    RefineRequest
)
from deepseek_extractor import (
    DeepSeekError,
    DeepSeekQuotaExceededError,
    DeepSeekServiceUnavailableError,
    DeepSeekAPIError,
    get_model_name,
    is_configured as deepseek_configured,
)
from pipeline import run_extraction, NoProcessFoundError, ExtractionOutcome
from quota import quota, AIQuotaError
import deepseek_extractor as ds
from process_validator import validate_process, validate_bpmn_xml
from semantic_validator import validate_semantics
from bpmn_generator import generate_bpmn_xml
from file_extractor import extract_process_text_from_file


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Initialize database tables on startup
    init_db()
    yield


app = FastAPI(
    title="AI-Assisted BPMN Model Generation API",
    description="Backend API built on a deterministic rule engine with DeepSeek escalation to extract structured BPMN 2.0 elements from text or uploaded documents (PDF/DOCX), validate compliance, and generate standard BPMN 2.0 XML with BPMNDI visual layout, user authentication, saved project history, and interactive feedback loops.",
    version="3.0.0",
    lifespan=lifespan
)

# Configure CORS for frontend access
origins = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
]
origins += [o.strip() for o in os.environ.get("CORS_ORIGINS", "").split(",") if o.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


EMAIL_REGEX = re.compile(r"^[\w\.-]+@[\w\.-]+\.\w+$")


def generate_project_title(input_text: Optional[str]) -> str:
    """Auto-generates a clean project title from the first few words of input text."""
    if not input_text:
        return "Untitled Process"
    clean = re.sub(r"\s+", " ", input_text.strip())
    words = clean.split(" ")
    title_words = words[:6]
    title = " ".join(title_words)
    if len(words) > 6:
        title += "..."
    return title[:100]


def to_http_error(exc: Exception) -> HTTPException:
    """Maps pipeline/provider failures to HTTP errors without leaking internals."""
    if isinstance(exc, HTTPException):
        return exc
    if isinstance(exc, AIQuotaError):
        return HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, str(exc))
    if isinstance(exc, DeepSeekQuotaExceededError):
        return HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, str(exc))
    if isinstance(exc, DeepSeekServiceUnavailableError):
        return HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc))
    if isinstance(exc, DeepSeekError):
        return HTTPException(status.HTTP_502_BAD_GATEWAY, str(exc))
    if isinstance(exc, NoProcessFoundError):
        return HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc))
    if isinstance(exc, ValueError):
        return HTTPException(status.HTTP_400_BAD_REQUEST, str(exc))
    if isinstance(exc, RuntimeError):
        return HTTPException(status.HTTP_502_BAD_GATEWAY, str(exc))
    return HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "Internal server error.")


def build_validation(outcome: ExtractionOutcome) -> ValidationResult:
    """Merges structural and behavioural validation into the single report the UI shows."""
    errors = list(outcome.structural.get("errors", []))
    warnings = list(outcome.structural.get("warnings", []))
    for e in outcome.semantic.get("errors", []):
        if e not in errors:
            errors.append(e)
    warnings += [w for w in outcome.semantic.get("warnings", []) if w not in warnings]
    if outcome.semantic.get("status") == "inconclusive":
        warnings.append("Behavioural check was inconclusive (the model is too large to simulate fully).")
    return ValidationResult(valid=outcome.valid, errors=errors, warnings=warnings)


# ---------------------------------------------------------------------------
# Public System & Health Endpoints
# ---------------------------------------------------------------------------

@app.get(
    "/",
    tags=["Root"],
    summary="API Root Information"
)
def read_root():
    return {
        "name": "AI-Assisted BPMN Model Generation API",
        "status": "online",
        "docs_url": "/docs",
        "redoc_url": "/redoc",
        "endpoints": {
            "auth": ["/api/auth/signup", "/api/auth/login", "/api/auth/me"],
            "projects": ["/api/projects", "/api/projects/{id}"],
            "bpmn": ["/api/extract", "/api/generate-xml", "/api/generate", "/api/extract-file", "/api/validate-xml"]
        }
    }


@app.get(
    "/api/health",
    tags=["Health"],
    summary="Health & Engine Status"
)
def health_check():
    """
    Returns the backend service health status, whether the DEEPSEEK_API_KEY
    is configured, and active database connection info.
    """
    has_key = deepseek_configured()
    model = get_model_name()
    return {
        "status": "ok",
        "ai_provider": "deepseek",
        "ai_configured": has_key,
        "gemini_api_key_configured": has_key,  # legacy field kept for older frontends
        "model": model,
        "database": "connected"
    }


# ---------------------------------------------------------------------------
# Authentication Endpoints (Signup / Login / Me)
# ---------------------------------------------------------------------------

@app.post(
    "/api/auth/signup",
    response_model=AuthTokenResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["Authentication"],
    summary="Register a new user account"
)
def signup(request: UserSignupRequest, db: Session = Depends(get_db)):
    """
    Creates a new user record with bcrypt-hashed password and returns
    an active JWT access token for authorization.
    """
    clean_name = request.name.strip()
    clean_email = request.email.strip().lower()

    if len(clean_name) < 2:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Name must be at least 2 characters long."
        )

    if not EMAIL_REGEX.match(clean_email):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please provide a valid email address."
        )

    if len(request.password) < 6:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password must be at least 6 characters long."
        )

    existing_user = db.query(User).filter(User.email == clean_email).first()
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="An account with this email address already exists."
        )

    hashed_pw = hash_password(request.password)
    new_user = User(
        name=clean_name,
        email=clean_email,
        hashed_password=hashed_pw
    )

    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    token = create_access_token(data={"sub": str(new_user.id), "email": new_user.email})

    return AuthTokenResponse(
        access_token=token,
        token_type="bearer",
        user=UserResponse(
            id=new_user.id,
            name=new_user.name,
            email=new_user.email,
            created_at=new_user.created_at
        )
    )


@app.post(
    "/api/auth/login",
    response_model=AuthTokenResponse,
    status_code=status.HTTP_200_OK,
    tags=["Authentication"],
    summary="Authenticate with email and password"
)
def login(request: UserLoginRequest, db: Session = Depends(get_db)):
    """
    Validates user credentials against the database and returns a signed JWT access token.
    """
    clean_email = request.email.strip().lower()

    if not clean_email or not request.password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email and password are required."
        )

    user = db.query(User).filter(User.email == clean_email).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password."
        )

    if not verify_password(request.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password."
        )

    token = create_access_token(data={"sub": str(user.id), "email": user.email})

    return AuthTokenResponse(
        access_token=token,
        token_type="bearer",
        user=UserResponse(
            id=user.id,
            name=user.name,
            email=user.email,
            created_at=user.created_at
        )
    )


@app.get(
    "/api/auth/me",
    response_model=UserResponse,
    status_code=status.HTTP_200_OK,
    tags=["Authentication"],
    summary="Get profile of currently logged-in user"
)
def get_me(current_user: User = Depends(get_current_user)):
    """
    Returns the user profile associated with the provided JWT bearer token.
    """
    return UserResponse(
        id=current_user.id,
        name=current_user.name,
        email=current_user.email,
        created_at=current_user.created_at
    )


# ---------------------------------------------------------------------------
# Saved Projects Endpoints (CRUD)
# ---------------------------------------------------------------------------

@app.get(
    "/api/projects",
    response_model=List[ProjectSummaryResponse],
    status_code=status.HTTP_200_OK,
    tags=["Projects"],
    summary="List all saved projects for logged-in user"
)
def list_user_projects(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Returns list of saved BPMN projects for the authenticated user, ordered by creation date descending.
    """
    projects = db.query(Project).filter(Project.user_id == current_user.id).order_by(Project.created_at.desc()).all()
    
    result = []
    for p in projects:
        snippet = None
        if p.input_text:
            snippet = p.input_text[:120] + ("..." if len(p.input_text) > 120 else "")
        result.append(
            ProjectSummaryResponse(
                id=p.id,
                title=p.title,
                input_text_snippet=snippet,
                created_at=p.created_at
            )
        )
    return result


@app.get(
    "/api/projects/{project_id}",
    response_model=ProjectDetailResponse,
    status_code=status.HTTP_200_OK,
    tags=["Projects"],
    summary="Get full details and BPMN XML of a saved project"
)
def get_project_detail(
    project_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Returns the full details of a saved project including BPMN XML.
    Enforces user ownership.
    """
    project = db.query(Project).filter(
        Project.id == project_id,
        Project.user_id == current_user.id
    ).first()

    if not project:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found or you do not have permission to view it."
        )

    return ProjectDetailResponse(
        id=project.id,
        user_id=project.user_id,
        title=project.title,
        input_text=project.input_text,
        bpmn_xml=project.bpmn_xml,
        created_at=project.created_at
    )


@app.post(
    "/api/projects",
    response_model=ProjectDetailResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["Projects"],
    summary="Save a new or updated BPMN project"
)
def create_project(
    request: ProjectCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Explicitly saves a BPMN project for the logged-in user.
    """
    clean_title = request.title.strip()
    if not clean_title:
        clean_title = generate_project_title(request.input_text)

    project = Project(
        user_id=current_user.id,
        title=clean_title,
        input_text=request.input_text,
        bpmn_xml=request.bpmn_xml
    )

    db.add(project)
    db.commit()
    db.refresh(project)

    return ProjectDetailResponse(
        id=project.id,
        user_id=project.user_id,
        title=project.title,
        input_text=project.input_text,
        bpmn_xml=project.bpmn_xml,
        created_at=project.created_at
    )


@app.put(
    "/api/projects/{project_id}",
    response_model=ProjectDetailResponse,
    status_code=status.HTTP_200_OK,
    tags=["Projects"],
    summary="Update project title or BPMN XML"
)
def update_project(
    project_id: int,
    request: ProjectUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Updates the title or XML of an existing project owned by the caller.
    """
    project = db.query(Project).filter(
        Project.id == project_id,
        Project.user_id == current_user.id
    ).first()

    if not project:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found or you do not have permission to edit it."
        )

    if request.title is not None and request.title.strip():
        project.title = request.title.strip()
    if request.bpmn_xml is not None and len(request.bpmn_xml.strip()) >= 10:
        project.bpmn_xml = request.bpmn_xml

    db.commit()
    db.refresh(project)

    return ProjectDetailResponse(
        id=project.id,
        user_id=project.user_id,
        title=project.title,
        input_text=project.input_text,
        bpmn_xml=project.bpmn_xml,
        created_at=project.created_at
    )


@app.delete(
    "/api/projects/{project_id}",
    status_code=status.HTTP_200_OK,
    tags=["Projects"],
    summary="Delete a saved project"
)
def delete_project(
    project_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Deletes a saved project owned by the logged-in user.
    """
    project = db.query(Project).filter(
        Project.id == project_id,
        Project.user_id == current_user.id
    ).first()

    if not project:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found or you do not have permission to delete it."
        )

    db.delete(project)
    db.commit()

    return {"status": "success", "message": "Project deleted successfully."}


# ---------------------------------------------------------------------------
# Protected BPMN Generation & Validation Endpoints
# ---------------------------------------------------------------------------

@app.post(
    "/api/extract",
    response_model=BPMNModelResponse,
    status_code=status.HTTP_200_OK,
    tags=["Extraction"],
    summary="Extract BPMN 2.0 elements from process text (Protected)"
)
async def extract_bpmn(
    request: ProcessExtractRequest,
    current_user: User = Depends(get_current_user)
):
    """
    Stage 2: Extracts structured BPMN elements (tasks, events, gateways, sequence_flows)
    from a plain-text business process description with the rule engine first and DeepSeek only for constructs the rules cannot model.
    """
    text = request.process_text.strip()
    if not text:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Process text cannot be empty."
        )

    try:
        outcome = await run_extraction(text, before_ai=lambda: quota.consume(current_user.id))
        return outcome.model
    except Exception as exc:
        raise to_http_error(exc)


@app.post(
    "/api/generate-xml",
    response_model=BPMNGenerateResponse,
    status_code=status.HTTP_200_OK,
    tags=["Generation"],
    summary="Generate BPMN 2.0 XML with BPMNDI layout from validated JSON elements (Protected)"
)
async def generate_xml_endpoint(
    model_data: BPMNModelResponse,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Stage 4: Converts validated BPMN model elements (tasks, events, gateways, sequence_flows)
    into standard BPMN 2.0 XML with automatic BPMNDI visual layout coordinates,
    and automatically saves the project to the user's history if valid.
    """
    try:
        val_report = validate_process(model_data)
        semantic_report = validate_semantics(model_data)
        if semantic_report["status"] == "invalid":
            val_report = {
                "valid": False,
                "errors": list(val_report["errors"]) + [e for e in semantic_report["errors"] if e not in val_report["errors"]],
                "warnings": list(val_report["warnings"]),
            }
        xml_output = generate_bpmn_xml(model_data)

        project_id = None
        project_title = None

        if val_report.get("valid", False) and xml_output:
            try:
                # Determine title from first task name or generic title
                title_hint = "BPMN Diagram"
                if model_data.tasks:
                    title_hint = f"Process: {model_data.tasks[0].name}"

                new_proj = Project(
                    user_id=current_user.id,
                    title=title_hint[:100],
                    input_text=None,
                    bpmn_xml=xml_output
                )
                db.add(new_proj)
                db.commit()
                db.refresh(new_proj)
                project_id = new_proj.id
                project_title = new_proj.title
            except Exception as save_err:
                print(f"Warning: Auto-saving project in /generate-xml failed: {save_err}")

        return BPMNGenerateResponse(
            valid=val_report["valid"],
            bpmn_xml=xml_output,
            extracted_data=model_data,
            validation=ValidationResult(**val_report),
            attempts=1,
            project_id=project_id,
            project_title=project_title
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to generate BPMN XML: {str(exc)}"
        )


@app.post(
    "/api/generate",
    response_model=BPMNGenerateResponse,
    status_code=status.HTTP_200_OK,
    tags=["Generation"],
    summary="End-to-End: Extract, Validate, and Generate BPMN 2.0 XML with Auto-Save (Protected)"
)
async def generate_full_pipeline(
    request: ProcessExtractRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Executes the complete BPMN 2.0 generation pipeline with feedback loops:
    1. Loop 1: Extracts and validates BPMN elements with automatic structural retry.
    2. Stage 4: Generates BPMN 2.0 XML with BPMNDI visual coordinates.
    3. Auto-Saves valid BPMN model to the authenticated user's project history.
    """
    text = request.process_text.strip()
    if not text:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Process text cannot be empty."
        )

    try:
        # Loop 1: Extract with structural retry
        outcome = await run_extraction(text, before_ai=lambda: quota.consume(current_user.id))
        bpmn_data = outcome.model
        validation = build_validation(outcome)
        attempts = outcome.attempts
        is_valid = outcome.valid

        xml_output = None
        try:
            xml_output = generate_bpmn_xml(bpmn_data)
        except Exception as xml_err:
            print(f"Warning: XML generation failed: {xml_err}")
            xml_output = None

        user_message = None
        if not is_valid:
            user_message = (
                "The process description contains ambiguities or incomplete branching definitions. "
                "Please review the validation errors below, refine your text, and resubmit."
            )

        # Auto-Save to User's Project History if valid
        project_id = None
        project_title = None
        if is_valid and xml_output:
            try:
                auto_title = generate_project_title(text)
                new_proj = Project(
                    user_id=current_user.id,
                    title=auto_title,
                    input_text=text,
                    bpmn_xml=xml_output
                )
                db.add(new_proj)
                db.commit()
                db.refresh(new_proj)
                project_id = new_proj.id
                project_title = new_proj.title
            except Exception as save_err:
                print(f"Warning: Auto-saving project to database failed: {save_err}")

        return BPMNGenerateResponse(
            valid=is_valid,
            bpmn_xml=xml_output,
            extracted_data=bpmn_data,
            validation=validation,
            attempts=attempts,
            message=user_message,
            project_id=project_id,
            project_title=project_title,
            source=outcome.source,
            semantic={k: outcome.semantic.get(k) for k in ("status", "gateway_pairs", "repeatable_nodes", "simulation")},
            notes=outcome.notes,
        )
    except Exception as exc:
        raise to_http_error(exc)


@app.post(
    "/api/extract-file",
    response_model=BPMNGenerateResponse,
    status_code=status.HTTP_200_OK,
    tags=["Extraction"],
    summary="Extract and generate BPMN model from uploaded document (.pdf / .docx) (Protected)"
)
async def extract_from_file_endpoint(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Extracts text from an uploaded PDF or Word (.docx) document, executes the
    full BPMN generation pipeline, and auto-saves the project.
    """
    if not file.filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file must have a valid filename."
        )

    file_bytes = await file.read()
    
    # 1. Extract plain text from document
    extracted_text, file_type = extract_process_text_from_file(
        filename=file.filename,
        file_bytes=file_bytes,
        content_type=file.content_type or ""
    )

    # 2. Pass extracted text into the complete BPMN pipeline
    try:
        outcome = await run_extraction(extracted_text, before_ai=lambda: quota.consume(current_user.id))
        bpmn_data = outcome.model
        validation = build_validation(outcome)
        attempts = outcome.attempts
        is_valid = outcome.valid

        xml_output = None
        try:
            xml_output = generate_bpmn_xml(bpmn_data)
        except Exception as xml_err:
            print(f"Warning: XML generation from file extraction failed: {xml_err}")
            xml_output = None

        user_message = None
        if not is_valid:
            user_message = (
                f"The process description extracted from '{file.filename}' contains ambiguities or incomplete branching definitions. "
                "Please review the validation errors below, refine your document/text, and resubmit."
            )

        project_id = None
        project_title = None
        if is_valid and xml_output:
            try:
                doc_title = f"Document: {file.filename}"
                new_proj = Project(
                    user_id=current_user.id,
                    title=doc_title[:100],
                    input_text=extracted_text,
                    bpmn_xml=xml_output
                )
                db.add(new_proj)
                db.commit()
                db.refresh(new_proj)
                project_id = new_proj.id
                project_title = new_proj.title
            except Exception as save_err:
                print(f"Warning: Auto-saving file project failed: {save_err}")

        return BPMNGenerateResponse(
            valid=is_valid,
            bpmn_xml=xml_output,
            extracted_data=bpmn_data,
            validation=validation,
            attempts=attempts,
            message=user_message,
            project_id=project_id,
            project_title=project_title,
            source=outcome.source,
            semantic={k: outcome.semantic.get(k) for k in ("status", "gateway_pairs", "repeatable_nodes", "simulation")},
            notes=outcome.notes,
        )
    except Exception as exc:
        raise to_http_error(exc)


@app.post(
    "/api/validate-xml",
    response_model=ValidateXmlResponse,
    status_code=status.HTTP_200_OK,
    tags=["Validation"],
    summary="Loop 3: Re-validate BPMN XML after manual user edits in the diagram Modeler (Protected)"
)
async def validate_xml_endpoint(
    request: ValidateXmlRequest,
    current_user: User = Depends(get_current_user)
):
    """
    Loop 3: Re-validates exported BPMN 2.0 XML from the frontend diagram Modeler,
    checking structural completeness, continuity, and gateway integrity.
    """
    xml_str = request.bpmn_xml.strip()
    if not xml_str:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="BPMN XML content cannot be empty."
        )

    try:
        report = validate_bpmn_xml(xml_str)
        return ValidateXmlResponse(
            valid=report["valid"],
            errors=report["errors"],
            warnings=report["warnings"],
            element_counts=report["element_counts"]
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"XML validation failed: {str(exc)}"
        )


if __name__ == "__main__":
    import uvicorn
    init_db()
    port = int(os.environ.get("PORT", 8001))
    uvicorn.run("main:app", host="0.0.0.0", port=port, reload=True)


@app.post(
    "/api/refine",
    response_model=BPMNGenerateResponse,
    tags=["Generation"],
    summary="Edit an existing model from a plain-language instruction (AI, validated) (Protected)"
)
async def refine_model(request: RefineRequest, current_user: User = Depends(get_current_user)):
    """Second legitimate AI use: e.g. 'add a manager approval before payment'. The edited model must
    pass both validators; the result is returned for review and is not saved automatically."""
    try:
        if not deepseek_configured():
            raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE,
                                "AI editing needs DEEPSEEK_API_KEY to be configured on the server.")
        quota.consume(current_user.id)
        model, structural, semantic, attempts = await ds.refine_with_ai(request.model, request.instruction.strip())
        outcome = ExtractionOutcome(model, structural, semantic, attempts, "deepseek", None, ["Edited by DeepSeek."])
        validation = build_validation(outcome)
        xml_output = generate_bpmn_xml(model) if outcome.valid else None
        return BPMNGenerateResponse(
            valid=outcome.valid, bpmn_xml=xml_output, extracted_data=model, validation=validation,
            attempts=attempts, source="deepseek", notes=outcome.notes,
            semantic={k: semantic.get(k) for k in ("status", "gateway_pairs", "repeatable_nodes", "simulation")},
            message=None if outcome.valid else "The edit could not be made valid; review the errors and rephrase.",
        )
    except Exception as exc:
        raise to_http_error(exc)
