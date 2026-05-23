"""Intelligent document analysis for flexible data ingestion.

This module provides automatic detection and categorization of:
- Document type (HR, Finance, Medical, Legal, Technical, etc.)
- Sensitive data patterns (PERSON, SALARY, MEDICAL_RECORD, etc.)
- Data relationships (who, what, salary, department, etc.)
- Document structure (structured vs unstructured)

Allows the system to work with ANY document format and automatically
identify sensitive fields without predefined schemas.
"""
from __future__ import annotations

import logging
import re
from collections import defaultdict
from typing import Optional

from app.security.entity_detection import detect_entities

logger = logging.getLogger(__name__)

# --- Document Type Detection -----------------------------------------------
# Heuristic keywords to classify document types

_DOC_TYPE_KEYWORDS = {
    "HR": {
        "keywords": ["employee", "salary", "payroll", "hr", "human resources",
                     "designation", "department", "joining", "resignation", "eid"],
        "weight": 1.0
    },
    "Finance": {
        "keywords": ["invoice", "receipt", "transaction", "account", "bank",
                     "credit", "debit", "payment", "budget", "financial",
                     "expense", "revenue", "transfer", "fund"],
        "weight": 1.0
    },
    "Medical": {
        "keywords": ["patient", "doctor", "hospital", "diagnosis", "treatment",
                     "prescription", "medication", "medical", "health", "clinic",
                     "physician", "disease", "symptom", "dosage", "icd", "procedure"],
        "weight": 1.0
    },
    "Legal": {
        "keywords": ["contract", "agreement", "clause", "legal", "law", "court",
                     "attorney", "plaintiff", "defendant", "case", "judgment",
                     "liability", "compliance", "regulation"],
        "weight": 1.0
    },
    "Technical": {
        "keywords": ["server", "database", "api", "endpoint", "credential",
                     "password", "key", "token", "configuration", "deploy",
                     "infrastructure", "microservice", "logging"],
        "weight": 1.0
    },
    "Customer": {
        "keywords": ["customer", "client", "account", "order", "purchase",
                     "invoice", "billing", "subscription", "email", "contact"],
        "weight": 1.0
    }
}

# --- Sensitivity Classification -----------------------------------------------

_ENTITY_SENSITIVITY = {
    "PASSWORD": "CRITICAL",
    "API_KEY": "CRITICAL",
    "DATABASE_CRED": "CRITICAL",
    "SSN": "CRITICAL",
    "CREDIT_CARD": "CRITICAL",
    "ACCOUNT_NUMBER": "CRITICAL",
    
    "SALARY": "HIGH",
    "MEDICAL_RECORD": "HIGH",
    "EMPLOYEE_ID": "HIGH",
    
    "EMAIL": "MEDIUM",
    "PHONE": "MEDIUM",
    "ADDRESS": "MEDIUM",
    
    "PERSON": "LOW",
    "ORGANIZATION": "LOW",
    "PROJECT_NAME": "LOW",
}


def classify_document_type(text: str) -> dict:
    """Classify document type based on keyword analysis.
    
    Returns:
        {
            "type": "HR" | "Finance" | "Medical" | "Legal" | "Technical" | "Other",
            "confidence": 0.0-1.0,
            "matched_keywords": [...],
            "recommended_security_level": "L0" | "L1" | "L2" | "L3"
        }
    """
    text_lower = text.lower()
    scores = defaultdict(lambda: {"matches": 0, "keywords": []})
    
    for doc_type, config in _DOC_TYPE_KEYWORDS.items():
        for keyword in config["keywords"]:
            # Count occurrences and weight
            count = len(re.findall(rf"\b{re.escape(keyword)}\b", text_lower))
            if count > 0:
                scores[doc_type]["matches"] += count
                scores[doc_type]["keywords"].append(keyword)
    
    if not scores:
        return {
            "type": "Other",
            "confidence": 0.0,
            "matched_keywords": [],
            "recommended_security_level": "L1"
        }
    
    # Find best match
    best_type = max(scores.items(), key=lambda x: x[1]["matches"])
    doc_type = best_type[0]
    match_count = best_type[1]["matches"]
    total_words = len(text.split())
    confidence = min(1.0, match_count / (total_words / 100) if total_words > 0 else 0.0)
    
    # Recommend security level based on document type
    type_to_level = {
        "HR": "L2",
        "Finance": "L2",
        "Medical": "L3",
        "Legal": "L2",
        "Technical": "L3",
        "Customer": "L1"
    }
    
    return {
        "type": doc_type,
        "confidence": confidence,
        "matched_keywords": list(set(best_type[1]["keywords"])),
        "recommended_security_level": type_to_level.get(doc_type, "L1")
    }


def analyze_sensitivity(text: str) -> dict:
    """Analyze and categorize sensitive data in text.
    
    Returns:
        {
            "entity_summary": {
                "CRITICAL": [...entities...],
                "HIGH": [...entities...],
                "MEDIUM": [...entities...],
                "LOW": [...entities...]
            },
            "critical_fields_count": int,
            "field_types": set,
            "recommended_security_level": "L0" | "L1" | "L2" | "L3"
        }
    """
    entities = detect_entities(text)
    
    # Group by sensitivity
    by_sensitivity = defaultdict(list)
    entity_types = set()
    
    for entity in entities:
        entity_type = entity["type"]
        entity_types.add(entity_type)
        sensitivity = _ENTITY_SENSITIVITY.get(entity_type, "MEDIUM")
        by_sensitivity[sensitivity].append({
            "text": entity["text"][:20] + "..." if len(entity["text"]) > 20 else entity["text"],
            "type": entity_type,
            "source": entity["source"]
        })
    
    # Determine overall security level
    if by_sensitivity["CRITICAL"]:
        recommended_level = "L3"
    elif by_sensitivity["HIGH"]:
        recommended_level = "L2"
    elif by_sensitivity["MEDIUM"]:
        recommended_level = "L1"
    else:
        recommended_level = "L0"
    
    return {
        "entity_summary": dict(by_sensitivity),
        "critical_fields_count": len(by_sensitivity["CRITICAL"]),
        "field_types": entity_types,
        "recommended_security_level": recommended_level
    }


def generate_document_metadata(text: str, filename: str = "") -> dict:
    """Generate comprehensive metadata for ingested document.
    
    Analyzes:
    - Document type
    - Sensitive data present
    - Suggested security level
    - Data categories found
    
    Returns:
        {
            "filename": str,
            "document_type": str,
            "type_confidence": float,
            "suggested_security_level": str,
            "sensitive_entities": {...},
            "data_categories": [...],
            "summary": str
        }
    """
    doc_type_info = classify_document_type(text)
    sensitivity_info = analyze_sensitivity(text)
    
    # Determine final security level
    doc_type_level = doc_type_info["recommended_security_level"]
    entity_level = sensitivity_info["recommended_security_level"]
    final_level = max([doc_type_level, entity_level], 
                     key=lambda x: {"L0": 0, "L1": 1, "L2": 2, "L3": 3}[x])
    
    return {
        "filename": filename,
        "document_type": doc_type_info["type"],
        "type_confidence": round(doc_type_info["confidence"], 2),
        "suggested_security_level": final_level,
        "sensitive_entities": sensitivity_info["entity_summary"],
        "data_categories": list(sensitivity_info["field_types"]),
        "critical_fields": sensitivity_info["critical_fields_count"],
        "summary": (
            f"Document contains {len(sensitivity_info['field_types'])} "
            f"sensitive data types. Recommended level: {final_level}"
        )
    }
