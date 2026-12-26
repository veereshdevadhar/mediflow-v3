from pydantic import BaseModel, Field
from typing import Optional, Any, Literal

class PatientCreate(BaseModel):
    first_name: str = Field(min_length=1,max_length=80); last_name: str = ""; dob: Optional[str]=None; sex: Optional[str]=None
    blood_group: Optional[str]=None; phone: Optional[str]=None; email: Optional[str]=None; address: Optional[str]=None
    emergency_contact: dict = Field(default_factory=dict); demographics: dict = Field(default_factory=dict)
    medical_history: list = Field(default_factory=list); chronic_conditions: list = Field(default_factory=list); allergies: list = Field(default_factory=list)
    medication_history: list = Field(default_factory=list); diagnoses: list = Field(default_factory=list); procedures: list = Field(default_factory=list)
    consents: dict = Field(default_factory=dict); privacy_preferences: dict = Field(default_factory=dict)

class TriageCreate(BaseModel):
    patient_id: Optional[str]=None; patient_name: str="Unknown patient"; symptoms: list[str]=Field(default_factory=list)
    vitals: dict=Field(default_factory=dict); nurse_assessment: str=""; acuity: str="needs_assessment"; assigned_to: Optional[str]=None

class NoteCreate(BaseModel):
    patient_id: str; author: str; role: str="clinician"; note_type: str="progress"
    subjective: str=""; objective: str=""; assessment: str=""; plan: str=""; generated_draft: bool=False

class LabOrderCreate(BaseModel):
    patient_id: str; patient_name: str=""; test_name: str; ordered_by: str=""; priority: str="routine"

class LabResultCreate(BaseModel):
    order_id: str; patient_id: str; result_value: str=""; unit: str=""; reference_range: str=""; flag: str="unreviewed"
    report_text: str=""; report_file_name: Optional[str]=None; critical: bool=False

class PrescriptionCreate(BaseModel):
    patient_id: str; medication: str; strength: str=""; dose: str=""; route: str="oral"; frequency: str=""; duration: str=""
    quantity: Optional[int]=None; instructions: str=""; prescribed_by: str=""

class AdmissionCreate(BaseModel):
    patient_id: str; patient_name: str=""; ward: str="General Ward"; requested_by: str=""

class VitalsCreate(BaseModel):
    patient_id: str; source: str="manual"; heart_rate: Optional[float]=None; systolic_bp: Optional[float]=None; diastolic_bp: Optional[float]=None
    spo2: Optional[float]=None; temperature: Optional[float]=None; respiratory_rate: Optional[float]=None; glucose: Optional[float]=None
    notes: str=""; recorded_by: str=""

class QueueCreate(BaseModel):
    patient_id: str; patient_name: str=""; doctor_id: Optional[str]=None; department: str="General Medicine"; priority: Literal["routine","authorized_priority","urgent_clinician_assessed"]="routine"; appointment_id: Optional[str]=None
