"""Pydantic schemas for bill upload, OCR extraction, validation, and consumption analysis."""

from typing import Dict, List, Literal, Optional
from pydantic import BaseModel, Field


FieldConfidenceStatus = Literal["high", "medium", "low", "missing"]


class ExtractedField(BaseModel):
    value: Optional[str | float | int] = None
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    status: FieldConfidenceStatus = "missing"
    source_snippet: Optional[str] = None


class StructuredBillData(BaseModel):
    consumer_name: Optional[str] = None
    consumer_number: Optional[str] = None
    electricity_provider: Optional[str] = None
    service_address: Optional[str] = None
    tariff_category: str = "Domestic"
    billing_period: Optional[str] = None
    previous_reading: Optional[float] = Field(default=None, ge=0.0)
    current_reading: Optional[float] = Field(default=None, ge=0.0)
    units_consumed: Optional[float] = Field(default=None, ge=0.0)
    fixed_charges: Optional[float] = Field(default=None, ge=0.0)
    energy_charges: Optional[float] = Field(default=None, ge=0.0)
    demand_charges: Optional[float] = Field(default=None, ge=0.0)
    other_charges: Optional[float] = Field(default=None, ge=0.0)
    total_bill_amount: Optional[float] = Field(default=None, ge=0.0)
    sanctioned_load: Optional[float] = Field(default=None, ge=0.0)
    billing_days: Optional[int] = Field(default=None, ge=1, le=366)


class BillUploadResponse(BaseModel):
    upload_status: Literal["accepted", "rejected"]
    document_id: str
    filename: str
    content_type: str
    file_size_bytes: int
    page_count: int = 1
    validation_message: str


class BillOcrRequest(BaseModel):
    document_id: str
    client_ocr_text: Optional[str] = None
    preferred_provider: Optional[Literal["auto", "local", "google_vision"]] = None


class BillOcrResponse(BaseModel):
    document_id: str
    ocr_provider_used: str
    extraction_method: str
    extracted_text: str
    structured_data: StructuredBillData
    field_confidence: Dict[str, ExtractedField]
    overall_confidence: float = Field(ge=0.0, le=1.0)
    needs_user_confirmation: bool
    validation_warnings: List[str] = Field(default_factory=list)


class ConsumptionMetrics(BaseModel):
    billed_units_kwh: float
    billing_days: int
    monthly_units_kwh: float
    daily_consumption_kwh: float
    estimated_annual_kwh: float
    average_monthly_bill_inr: float
    average_energy_cost_per_unit_inr: Optional[float] = None
    total_bill_effective_rate_inr: Optional[float] = None
    is_single_bill_estimate: bool = True
    single_bill_note: str
    billing_cycle_note: str


class BillValidateRequest(BaseModel):
    document_id: Optional[str] = None
    bill_data: StructuredBillData
    user_confirmed: bool = True


class BillValidateResponse(BaseModel):
    is_valid: bool
    validated_data: StructuredBillData
    consumption_metrics: ConsumptionMetrics
    warnings: List[str] = Field(default_factory=list)
