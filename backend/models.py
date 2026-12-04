from typing import List, Optional, Literal, Dict, Any
from pydantic import BaseModel, Field, ConfigDict


class ProcessExtractRequest(BaseModel):
    process_text: str = Field(
        ...,
        description="Plain-text business process description",
        min_length=5
    )


class TaskItem(BaseModel):
    id: str = Field(..., description="Unique task identifier, e.g. task_1, task_2")
    name: str = Field(..., description="Actionable name of the task, e.g. 'Submit leave request'")
    actor: str = Field(..., description="The role or person performing the task, e.g. 'Employee', 'Manager', 'HR'")


class EventItem(BaseModel):
    id: str = Field(..., description="Unique event identifier, e.g. event_start, event_end")
    type: Literal["start", "end"] = Field(..., description="Type of event: 'start' or 'end'")
    name: str = Field(..., description="Descriptive name of the event, e.g. 'Leave Requested', 'Process Ended'")


class GatewayItem(BaseModel):
    id: str = Field(..., description="Unique gateway identifier, e.g. gateway_1")
    type: Literal["exclusive", "parallel"] = Field(..., description="Type of gateway: 'exclusive' (XOR) or 'parallel' (AND)")
    condition: str = Field(..., description="Decision condition or branching question, e.g. 'Is request approved?'")


class SequenceFlowItem(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    from_node: str = Field(..., alias="from", description="Source node ID")
    to_node: str = Field(..., alias="to", description="Target node ID")
    label: Optional[str] = Field(default=None, description="Optional condition or label on the sequence flow, e.g. 'Approved', 'Rejected'")


class BPMNModelResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    tasks: List[TaskItem] = Field(default_factory=list, description="List of tasks/activities in the process")
    events: List[EventItem] = Field(default_factory=list, description="List of start and end events")
    gateways: List[GatewayItem] = Field(default_factory=list, description="List of decision or parallel gateways")
    sequence_flows: List[SequenceFlowItem] = Field(default_factory=list, description="List of directed sequence flows connecting elements")


class ValidationResult(BaseModel):
    valid: bool = Field(..., description="Whether the process model is structurally valid BPMN 2.0")
    errors: List[str] = Field(default_factory=list, description="List of human-readable error messages")
    warnings: List[str] = Field(default_factory=list, description="List of non-fatal issues or suggestions")


class BPMNGenerateResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    valid: bool = Field(..., description="Overall validity of the generated model")
    bpmn_xml: Optional[str] = Field(default=None, description="Generated BPMN 2.0 XML with BPMNDI layout")
    extracted_data: BPMNModelResponse = Field(..., description="Structured BPMN model elements")
    validation: ValidationResult = Field(..., description="Detailed validation report")
    attempts: int = Field(default=1, description="Number of extraction attempts performed (Loop 1 tracking)")
    message: Optional[str] = Field(default=None, description="Informational or refinement message for user (Loop 2)")
    project_id: Optional[int] = Field(default=None, description="Database ID of the auto-saved project")
    project_title: Optional[str] = Field(default=None, description="Title of the auto-saved project")
    source: Optional[str] = Field(default=None, description="Who built the model: 'engine' (rules), 'deepseek' (AI) or 'demo'")
    semantic: Optional[Dict[str, Any]] = Field(default=None, description="Behavioural validation report (soundness, gateway pairing, simulation)")
    notes: List[str] = Field(default_factory=list, description="How the model was produced (engine/AI routing)")


class RefineRequest(BaseModel):
    model: "BPMNModelResponse" = Field(..., description="The current model to edit")
    instruction: str = Field(..., min_length=3, max_length=1000, description="Change to apply, in plain language")


class ValidateXmlRequest(BaseModel):
    bpmn_xml: str = Field(..., description="BPMN 2.0 XML string to validate", min_length=10)


class ValidateXmlResponse(BaseModel):
    valid: bool = Field(..., description="Whether the parsed BPMN XML is structurally valid BPMN 2.0")
    errors: List[str] = Field(default_factory=list, description="List of fatal structural errors")
    warnings: List[str] = Field(default_factory=list, description="List of non-fatal warnings")
    element_counts: Dict[str, int] = Field(
        default_factory=dict,
        description="Counts of parsed elements: tasks, events, gateways, sequence_flows"
    )


# -------------------------------------------------------------
# Authentication Schemas (Login / Signup / User)
# -------------------------------------------------------------

class UserSignupRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=100, description="Full name of the user")
    email: str = Field(..., description="Valid email address")
    password: str = Field(..., min_length=6, max_length=128, description="User password (minimum 6 characters)")


class UserLoginRequest(BaseModel):
    email: str = Field(..., description="User email address")
    password: str = Field(..., min_length=1, description="User password")


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: str
    created_at: Optional[Any] = None


class AuthTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


# -------------------------------------------------------------
# Project History Schemas (CRUD)
# -------------------------------------------------------------

class ProjectCreateRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=255, description="Title of the BPMN project")
    input_text: Optional[str] = Field(default=None, description="Original workflow text description")
    bpmn_xml: str = Field(..., min_length=10, description="Standard BPMN 2.0 XML content")


class ProjectUpdateRequest(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=255, description="Updated project title")
    bpmn_xml: Optional[str] = Field(default=None, min_length=10, description="Updated BPMN 2.0 XML content")


class ProjectSummaryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    input_text_snippet: Optional[str] = None
    created_at: Optional[Any] = None


class ProjectDetailResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    title: str
    input_text: Optional[str] = None
    bpmn_xml: str
    created_at: Optional[Any] = None
